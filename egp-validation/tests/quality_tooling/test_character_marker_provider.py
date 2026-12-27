"""Pending source controls for the optional, same-barrier arrival marker."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED, body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
ARRIVAL = "character_arrival.cpp"
PUBLIC = "SwitchResult enable_actor_marker(const documents::PlayerActor &expected)"
PRIVATE = "SwitchResult enable_arrival_marker(CharacterArrival &arrival, const documents::PlayerActor &expected)"
ENTRY = PUBLIC.replace("enable_actor_marker", "CharacterArrival::enable_actor_marker")
PROVIDER = PRIVATE.replace("enable_arrival_marker", "CharacterReceiver::enable_arrival_marker")


class CharacterMarkerProviderTests(unittest.TestCase):
    @staticmethod
    def read(filename):
        return compact((WORLD / filename).read_text(encoding="utf-8"))

    def test_public_entry_forwards_only_to_the_private_receiver_helper(self):
        arrival = body(self.read("character_arrival.h"), "class CharacterArrival")
        receiver_file = self.read("character_receiver.h")
        receiver = body(receiver_file[receiver_file.index("classCharacterReceiver{"):], "class CharacterReceiver")
        public, private = arrival.split("private:", 1)
        signature = compact(f"[[nodiscard]] {PUBLIC};")
        self.assertEqual(public.count(signature), 1)
        self.assertNotIn("enable_actor_marker", private)
        require_order(public, "std::optional<ArrivalObservation> observation() const;", signature)

        public, private = receiver.split("private:", 1)
        self.assertNotIn("enable_arrival_marker", public)
        declaration = f"[[nodiscard]] static {PRIVATE};"
        self.assertEqual(private.count(compact(declaration)), 1)
        require_order(private, "bool stage_arrival(", declaration, "static ArrivalState arrival_state(")
        self.assertNotRegex(private, r"public:|protected:")
        self.assertEqual(body(self.read(ARRIVAL), ENTRY),
                         compact("return CharacterReceiver::enable_arrival_marker(*this, expected);"))

    @staticmethod
    def rejection_predicates(source, *, top_level=False):
        pattern = r"if\(([^;]*?)\)\{returnSwitchResult::Rejected;\}"
        for match in re.finditer(pattern, source):
            if top_level:
                prefix = source[:match.start()]
                braces = re.findall(QUOTED + r"|[{}]", prefix)
                if braces.count("{") != braces.count("}") or (prefix and prefix[-1] not in ";}"):
                    continue
            yield match[1]

    @staticmethod
    def disjuncts(predicate):
        """Keep conjunctions intact so a guarded-away expression earns no credit."""
        depth = 0
        start = 0
        wrapped = predicate.startswith("(")
        for token in re.finditer(QUOTED + r"|\|\||[(){}\[\]]", predicate):
            symbol = token[0]
            if symbol in {"(", "{", "["}:
                depth += 1
            elif symbol in {")", "}", "]"}:
                depth -= 1
                if depth == 0:
                    if wrapped and token.end() == len(predicate):
                        yield from CharacterMarkerProviderTests.disjuncts(predicate[1:-1])
                        return
                    wrapped = False
            elif symbol == "||" and depth == 0:
                yield from CharacterMarkerProviderTests.disjuncts(predicate[start:token.start()])
                start = token.end()
        if start:
            yield from CharacterMarkerProviderTests.disjuncts(predicate[start:])
        else:
            yield predicate

    def mandatory_rejection_terms(self, source):
        terms = {
            term
            for predicate in self.rejection_predicates(source, top_level=True)
            for term in self.disjuncts(predicate)
        }
        for term in terms:
            self.assertNotRegex(term, r"\A(?:true|[1-9]\d*[uUlL]*)\Z",
                                "an unconditional refusal makes the marker path vacuous")
        return terms

    def assert_mandatory_rejections(self, source, *required):
        terms = self.mandatory_rejection_terms(source)
        for term in required:
            self.assertIn(term, terms)

    def refusal_conditions(self, source):
        return "".join(self.rejection_predicates(source))

    def assert_clock_rejections(self, source):
        self.assert_mandatory_rejections(source, "clock.paused()", "arrival.observed.count!=1")

    def assert_marker_rejections(self, source):
        arguments = r"\(actor,arrival\.opaque_type\.id\)"
        bindings = {}
        for member in ("activation", "find"):
            names = re.findall(r"(?:const)?auto([a-zA-Z_]\w*)=store\." + member + arguments + ";", source)
            self.assertEqual(len(names), 1, member)
            bindings[member] = names[0]

        live_switch, live_value = bindings["activation"], bindings["find"]
        terms = self.mandatory_rejection_terms(source)
        equal_payload = re.compile(
            rf"(\w+)(->|\.)value!=\*{live_value}$|\*{live_value}!=(\w+)(->|\.)value$"
        )
        owners = []
        for term in terms:
            match = equal_payload.fullmatch(term)
            if match:
                owners.append((match[1] or match[3], match[2] or match[4]))
        self.assertEqual(len(owners), 1, "one historical row must supply the live opaque payload")
        previous, access = owners[0]
        require_order(
            source,
            "const auto &history = settled.timed.world().components;",
            "const auto column = std::ranges::find(history, arrival.opaque_type, &ComponentColumn::type);",
            "if (column == history.end()) { return SwitchResult::Rejected; }",
            f"const auto {previous} = std::ranges::find(column->rows, settled.character, &ComponentRecord::owner);",
        )
        self.assertEqual(access, "->")
        self.assertIn(f"{previous}==column->rows.end()", terms)
        disabled_checks = (f"{previous}{access}activation.enabled()", f"{live_switch}->enabled()")
        self.assert_mandatory_rejections(source, *disabled_checks, f"!{live_switch}", f"!{live_value}")
        return disabled_checks

    def check_guard_patterns(self, source, *patterns):
        guards = self.refusal_conditions(source)

        def verify(candidate):
            for pattern in patterns:
                self.assertRegex(candidate, pattern)

        verify(guards)
        for pattern in patterns:
            with self.subTest(guard=pattern):
                stripped, count = re.subn(pattern, "", guards)
                self.assertGreater(count, 0)
                with self.assertRaises(AssertionError):
                    verify(stripped)

    def test_mutation_requires_current_completed_clean_single_observation(self):
        source = body(self.read(ARRIVAL), PROVIDER)
        current = body(self.read(ARRIVAL), "bool CharacterArrival::current() const")
        self.assertIn(compact("destination->revision() == revision"), current)
        self.assertIn("runtime->running()", current)
        self.check_guard_patterns(
            source, r"!arrival\.complete(?=\|\||\))", r"!arrival\.current\(\)",
            r"arrival\.observed\.tick!=clock\.completed\(\)",
            r"arrival\.observed\.delta!=clock\.duration\(\)",
            r"runtime\.dispatch!=RestoredRuntime::DispatchState::Started",
            r"runtime\.completion(?=\|\||\))", r"!clock\.valid\(\)",
            r"clock\.outstanding\(\)", r"clock\.remainder\(\)",
            r"clock\.begun\(\)!=clock\.completed\(\)",
        )
        self.assert_clock_rejections(source)
        for guard in ("clock.paused()", "arrival.observed.count!=1"):
            for replacement in (f"!({guard})", f"(false&&{guard})"):
                with self.subTest(guard=guard, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_clock_rejections(source.replace(guard, replacement))

    def test_request_and_saved_identity_are_compared_before_live_store_access(self):
        source = body(self.read(ARRIVAL), PROVIDER)
        self.check_guard_patterns(
            source, r"expected\.player\.key!=binding\.player\.key",
            r"expected\.player\.value!=binding\.player\.value",
            r"binding\.player\.key!=settled\.record\.key",
            r"binding\.player\.value!=settled\.record\.value",
            r"expected\.role\.key<binding\.role\.key",
            r"binding\.role\.key<expected\.role\.key",
            r"expected\.role\.identity!=binding\.role\.identity",
            r"expected\.role\.role!=binding\.role\.role",
            r"expected\.role\.behavior_tree!=binding\.role\.behavior_tree",
            r"expected\.task!=binding\.task", r"expected\.id!=binding\.id",
            r"expected\.handle!=binding\.handle",
            r"binding\.role\.role!=documents::SceneNodeRole::behavior_player",
            r"!binding\.role\.behavior_tree",
        )
        require_order(source, "const auto &draft = arrival.destination->current();",
                      "capture_authoring_reference(draft, binding.role.key)",
                      "draft.member(binding.id)", "runtime.scene.components()")
        self.assertIn("SceneNodeRole::scene_root", source)
        self.assertIn("placed_root", self.refusal_conditions(source))
        self.assertRegex(source, r"\.find\(binding\.id\)")
        self.check_guard_patterns(source, r"actor!=binding\.handle", r"!world\.alive\(actor\)")

    def test_arrival_owns_descriptors_before_transferring_clock_and_pool(self):
        arrival = body(self.read("character_arrival.h"), "class CharacterArrival")

        def verify(fields, source):
            require_order(fields.split("private:", 1)[1], "documents::PlayerActor binding;",
                          "const TypeDescriptor link_type;", "const TypeDescriptor opaque_type;",
                          "bool attempted = false;")
            require_order(source, "binding(std::move(actor))",
                          "link_type(trip.applied->columns.link)", "opaque_type(trip.applied->columns.opaque)",
                          "CharacterArrival::continue_arrival(", "CharacterReceiver::stage_arrival(")

        source = self.read(ARRIVAL)
        verify(arrival, source)
        for before, after in (
            ("link_type(trip.applied->columns.link)", "link_type(trip.applied->columns.opaque)"),
            ("opaque_type(trip.applied->columns.opaque)", ""),
        ):
            with self.subTest(descriptor=before), self.assertRaises(AssertionError):
                verify(arrival, source.replace(compact(before), compact(after), 1))

    def test_opaque_and_link_guards_precede_the_only_terminal_store_mutation(self):
        source = body(self.read(ARRIVAL), PROVIDER)

        def verify(candidate):
            self.assertEqual(candidate.count(".set_enabled("), 1)
            ending = re.search(r"return(\w+\.set_enabled\(([^,;]+),([^,;]+),true\));$", candidate)
            self.assertIsNotNone(ending, "the sole marker write must be the final returned operation")
            write, owner, marker = ending.groups()
            self.assertEqual(write, compact("store.set_enabled(actor, arrival.opaque_type.id, true)"))
            preflight = candidate[:ending.start()]
            self.assertIn(f".find({owner},{marker})", preflight)
            self.assertIn(f".activation({owner},{marker})", preflight)
            returns = re.findall(r"\breturn([^;]+);", candidate)
            # No extra refusal path may make the terminal setter unreachable.
            self.assertEqual(len(returns[:-1]), 10)
            self.assertEqual(len(tuple(self.rejection_predicates(candidate, top_level=True))), len(returns[:-1]))
            self.assertEqual(set(returns[:-1]), {"SwitchResult::Rejected"})
            self.assertEqual(returns[-1], write)
            self.assertNotRegex(candidate, r"\.(?:add|remove|set|clear|step_one|advance|schedule|cancel|capture)\(")

        verify(source)
        require_order(source, "runtime.scene.types()", "runtime.scene.components()",
                      "settled.timed.world().components", "settled.character", "store.set_enabled(")
        self.assertIn("arrival.link_type.id", source)
        self.assertIn("arrival.opaque_type.id", source)
        self.check_guard_patterns(source, r"enabled\(\)", r"ComponentValue\{binding\.id\}")
        disabled_checks = self.assert_marker_rejections(source)
        for guard in disabled_checks:
            for replacement in ("false", f"!({guard})", f"(false&&{guard})"):
                with self.subTest(guard=guard, replacement=replacement), self.assertRaises(AssertionError):
                    self.assert_marker_rejections(source.replace(guard, replacement))
        lookup = compact("const auto prior = std::ranges::find(column->rows, settled.character, &ComponentRecord::owner);")
        for wrong_owner in ("settled.player", "binding.id"):
            with self.subTest(historical_owner=wrong_owner):
                self.assertEqual(source.count(lookup), 1)
                decoy = compact("const auto unused = settled.character;")
                changed = source.replace(lookup, decoy + lookup.replace("settled.character", wrong_owner), 1)
                with self.assertRaises(AssertionError):
                    self.assert_marker_rejections(changed)
        self.assertGreaterEqual(source.count(".activation("), 2)
        self.assertGreaterEqual(source.count(".find("), 2)
        final_write = re.search(r"return\w+\.set_enabled\([^;]+,true\);$", source)[0]
        for changed in (
            final_write.replace(",true)", ",false)"),
            final_write + "returnSwitchResult::Rejected;",
            final_write + final_write,
            "returnSwitchResult::Unchanged;" + final_write,
            "if(1){returnSwitchResult::Rejected;}" + final_write,
            "if(true){returnSwitchResult::Rejected;}" + final_write,
        ):
            with self.subTest(mutation=changed), self.assertRaises(AssertionError):
                verify(source.removesuffix(final_write) + changed)
