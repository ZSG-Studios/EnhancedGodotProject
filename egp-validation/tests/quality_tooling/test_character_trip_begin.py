"""Portable source controls for the applied receiver handoff into CharacterTrip."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
TRIP = "character_publication.cpp"


class CharacterTripBeginTests(unittest.TestCase):
    def check(self, filename, verify, *mutations, signature=None):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        if signature:
            source = body(source, signature)
        verify(source)
        for before, after in mutations:
            with self.subTest(file=filename, mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def exact(self, filename, signature, expected, *mutations):
        def verify(function):
            self.assertEqual(function, compact(expected))

        self.check(filename, verify, *mutations, signature=signature)

    def test_receiver_grants_only_private_trip_clock_access(self):
        friend = "friend class CharacterTrip;"
        declaration = "FixedStep *trip_clock(const TypeRegistry &types) const;"

        def verify(source):
            definition = source[source.index("classCharacterReceiver{"):]
            receiver = body(definition, "class CharacterReceiver")
            self.assertEqual(receiver.count(compact(friend)), 1)
            self.assertEqual(receiver.count("trip_clock("), 1)
            sections = re.split(r"(public|protected|private):", receiver)
            private = [text for access, text in zip(sections[1::2], sections[2::2]) if access == "private"]
            containing = [text for text in private if compact(friend) in text]
            self.assertEqual(len(containing), 1)
            require_order(containing[0], friend, declaration, "enum class Phase")

        self.check("character_receiver.h", verify,
                   (friend, ""),
                   (declaration, ""),
                   (f"private: {friend} {declaration}", f"{friend} private: {declaration}"),
                   (f"{friend} {declaration}", f"{friend} public: {declaration} private:"),
                   (f"{friend} {declaration}", f"{friend} protected: {declaration} private:"),
                   (declaration, "FixedStep *trip_clock(TypeRegistry &types) const;"),
                   (declaration, "FixedStep *trip_clock(const TypeRegistry types) const;"),
                   (declaration, "FixedStep *trip_clock(const TypeRegistry &&types) const;"),
                   (declaration, "FixedStep *trip_clock(const TypeRegistry &types);"),
                   (declaration, f"{declaration} {declaration}"))

    def test_borrows_clock_only_from_applied_receiver_and_reads_its_settled_pair(self):
        self.exact(TRIP, "CharacterReceiver::trip_clock(", """
            const auto &runtime = *receiver.runtime;
            if (phase != Phase::Applied || output || !barrier() || &runtime.scene.types() != &types ||
                runtime.dispatch != RestoredRuntime::DispatchState::Started || tick() != due.tick) {
                return nullptr;
            }
            return runtime.timer.get();
        """, ("Phase::Applied", "Phase::Ready"),
            (" || output", ""), (" || !barrier()", ""), (" || &runtime.scene.types() != &types", ""),
            ("DispatchState::Started", "DispatchState::Ready"), (" || tick() != due.tick", ""),
            ("runtime.timer.get()", "nullptr"))
        self.exact("character_receiver.cpp", "CharacterReceiver::capture(", """
            if ((phase != Phase::Ready && phase != Phase::Applied) || !barrier()) {
                return std::nullopt;
            }
            auto timed = receiver.timers.capture(*receiver.runtime);
            if (!timed) { return std::nullopt; }
            return CharacterCheckpoint{ player_record, due.event.owner, current, std::move(*timed) };
        """, (" || !barrier()", ""), ("receiver.timers.capture(*receiver.runtime)", "std::nullopt"),
            ("due.event.owner, current", "due.event.owner, due.event.target"))

    def test_requires_matching_lineage_and_a_fresh_authored_replacement_key(self):
        self.exact(TRIP, "bool same_key(", "return !(a < b) && !(b < a);",
                   (" && !(b < a)", ""))
        self.exact(TRIP, "bool root_role(", """
            const auto &roles = draft.scene().roles;
            return roles && matches(draft, root) &&
                std::any_of(roles->nodes.begin(), roles->nodes.end(), [&](const SceneNodeBinding &node) {
                    return node.role == SceneNodeRole::scene_root && same_key(node.key, root.key);
                });
        """, (" && matches(draft, root)", ""),
            (" && same_key(node.key, root.key)", ""), ("SceneNodeRole::scene_root", "SceneNodeRole::behavior_player"))
        self.exact(TRIP, "bool successor(", """
            const auto &old = before.current();
            const auto &next = after.current();
            const auto &image = saved.timed.world();
            const auto prior = encode_authoring(before);
            const auto current = encode_authoring(after);
            if (!prior || !current || old.scene().instance != next.scene().instance ||
                old.scene().entry.doc != next.scene().entry.doc || old.scene().entry.revision >= next.scene().entry.revision ||
                !root_role(next, root) || selected.role != SceneNodeRole::behavior_player ||
                old.id(selected.key) || next.id(actor.key) || next.member(actor.id) || next.id(selected.key) != saved.character ||
                saved.character <= prior->high_water || !one_placement(next, root, image.records) ||
                next.activation_snapshot() != image.records || prior->bindings.size() != image.records.size() ||
                current->bindings.size() != image.records.size() ||
                !std::binary_search(image.retired_ids.begin(), image.retired_ids.end(), actor.id)) {
                return false;
            }
            for (const auto &binding : prior->bindings) {
                if (binding.id != actor.id && next.id(binding.key) != binding.id) { return false; }
            }
            for (const auto id : image.retired_ids) {
                if (id > current->high_water || next.member(id)) { return false; }
            }
            auto rows = old.activation_snapshot();
            if (!rows) { return false; }
            for (auto &row : *rows) {
                if (row.id == actor.id) { row.id = saved.character; }
            }
            std::sort(rows->begin(), rows->end(), [](const auto &a, const auto &b) { return a.id < b.id; });
            return *rows == image.records;
        """, *((f" || {guard}", "") for guard in (
            "!current", "old.scene().instance != next.scene().instance",
            "old.scene().entry.doc != next.scene().entry.doc", "!root_role(next, root)",
            "selected.role != SceneNodeRole::behavior_player", "old.id(selected.key)", "next.id(actor.key)",
            "next.member(actor.id)", "next.id(selected.key) != saved.character",
            "saved.character <= prior->high_water", "!one_placement(next, root, image.records)",
            "next.activation_snapshot() != image.records", "prior->bindings.size() != image.records.size()",
            "current->bindings.size() != image.records.size()",
            "!std::binary_search(image.retired_ids.begin(), image.retired_ids.end(), actor.id)",
        )), ("entry.revision >=", "entry.revision >"),
            ("next.id(binding.key) != binding.id", "false"), (" || next.member(id)", ""),
            ("id > current->high_water", "false"), ("row.id = saved.character;", ""),
            ("return *rows == image.records;", "return rows->size() == image.records.size();"))

    def test_private_level_and_publisher_require_full_checkpoint_before_publication(self):
        self.exact(TRIP, "LevelTransition::prepare_resident_for(", """
            if (!owner || active || pending || !registry.frozen() || image.tags || !at_boundary() || clock.paused() ||
                clock.outstanding() || clock.remainder() || clock.completed() != image.tick) { return 0; }
            auto candidate = std::make_unique<Level>(registry, draft);
            if (!candidate->scene.restore(image, image.tick)) { return 0; }
            candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
            candidate->cells->resume_origin = false;
            if (!candidate->cells->bind_resident(image.records, { cell }) ||
                candidate->scene.capture(image.tick) != image) { return 0; }
            prepared_tick = image.tick;
            source_epoch = 0;
            pending = std::move(candidate);
            pending_owner = owner;
            return pending->scene.world().epoch();
        """, (" || pending", ""), (" || image.tags", ""), (" || !at_boundary()", ""),
            (" || clock.outstanding()", ""), (" || clock.remainder()", ""), (" || clock.completed() != image.tick", ""),
            ("if (!candidate->scene.restore(image, image.tick)) { return 0; }", ""),
            ("resume_origin = false", "resume_origin = true"),
            ("bind_resident(image.records, { cell })", "bind_resident(image.records, {})"),
            ("candidate->scene.capture(image.tick) != image", "candidate->scene.capture(image.tick)->records != image.records"),
            ("prepared_tick = image.tick;", ""),
            ("pending_owner = owner;", "pending_owner = nullptr;"))
        self.exact(TRIP, "AuthoringPublisher::publish_resident(", """
            if (pending.ticket || active.ticket || revision != source.revision()) { return 0; }
            const auto &draft = source.current();
            const auto ticket = destination.prepare_resident_for(this, draft, image, cell);
            if (!ticket) { return 0; }
            pending = { revision, draft.scene().entry, draft.scene().instance, ticket };
            return publish(ticket) ? ticket : 0;
        """, (" || active.ticket", ""), (" || revision != source.revision()", ""),
            ("prepare_resident_for(this, draft, image, cell)", "prepare_resident_for(nullptr, draft, image, cell)"),
            ("if (!ticket) { return 0; }", ""), ("return publish(ticket) ? ticket : 0;", "return ticket;"))
        for filename, name, friend, declaration in (
            ("level_transition.h", "LevelTransition", "documents::AuthoringPublisher", "prepare_resident_for"),
            ("authoring_publication.h", "AuthoringPublisher", "egp::CharacterTrip", "publish_resident"),
        ):
            def verify(source):
                signature = f"class {name}"
                definition = source[source.index(compact(signature) + "{"):]
                public, private = body(definition, signature).split("private:", 1)
                self.assertNotIn(declaration, public)
                require_order(private, f"friend class {friend};", f"Ticket {declaration}(")
                self.assertNotIn("public:", private.split(declaration, 1)[0])
            self.check(filename, verify,
                       (f"friend class {friend};", ""),
                       (f"friend class {friend};", f"friend class {friend}; public:"))

    def test_post_edit_role_bind_precedes_the_only_receiver_transfer(self):
        self.exact(TRIP, "CharacterTrip::begin(", """
            if (!receiver || !source || !destination || !origin.original || source->revision() != revision ||
                source->current().scene().instance == destination->current().scene().instance ||
                origin.reopened != receiver->player || origin.root.id != receiver->due.event.owner ||
                origin.actor.id != receiver->due.event.target) { return nullptr; }
            auto *clock = receiver->trip_clock(types);
            if (!clock) { return nullptr; }
            auto saved = receiver->capture();
            if (!saved || saved->character == origin.actor.id || !saved->timed.timers().pending.empty() ||
                saved->timed.timers().duration != clock->duration() || saved->timed.timers().tick != clock->completed() ||
                !successor(*origin.original, *source, origin.root, origin.actor, selected, *saved)) { return nullptr; }

            auto trip = std::unique_ptr<CharacterTrip>(new CharacterTrip(types, *clock, origin, std::move(*saved),
                std::move(source), std::move(destination)));
            const auto &image = trip->settled.timed.world();
            const Ticket ticket = trip->publisher.publish_resident(revision, image, origin.root.cell);
            if (!ticket || ticket == origin.reopened.epoch || trip->levels.capture() != image) { return nullptr; }
            trip->travel = documents::PlayerTravel::bind(trip->settled.record, trip->publisher, *trip->source,
                *trip->destination, trip->levels, ticket, selected);
            if (!trip->travel) { return nullptr; }
            const auto actor = trip->travel->resolve(ticket);
            if (!actor || actor->id != trip->settled.character || actor->handle.epoch != ticket ||
                actor->player.key != trip->settled.record.key || actor->player.value != trip->settled.record.value) {
                return nullptr;
            }
            trip->active = ticket;
            trip->applied = std::move(receiver);
            return trip;
        """, ("!receiver ||", ""), (" || !origin.original", ""), (" || source->revision() != revision", ""),
            ("origin.reopened != receiver->player", "origin.reopened.slot != receiver->player.slot"),
            (" || origin.root.id != receiver->due.event.owner", ""), (" || origin.actor.id != receiver->due.event.target", ""),
            ("if (!clock) { return nullptr; }", ""), (" || saved->character == origin.actor.id", ""),
            (" || !saved->timed.timers().pending.empty()", ""),
            (" || saved->timed.timers().duration != clock->duration()", ""),
            (" || saved->timed.timers().tick != clock->completed()", ""),
            ("!successor(*origin.original, *source, origin.root, origin.actor, selected, *saved)", "false"),
            (" || ticket == origin.reopened.epoch", ""), (" || trip->levels.capture() != image", ""),
            ("trip->levels, ticket, selected", "trip->levels, ticket, {}"),
            ("if (!trip->travel) { return nullptr; }", "if (!trip->travel) { receiver.reset(); return nullptr; }"),
            ("const auto actor = trip->travel->resolve(ticket);",
             "trip->applied = std::move(receiver); const auto actor = trip->travel->resolve(ticket);"),
            (" || actor->id != trip->settled.character", ""), (" || actor->handle.epoch != ticket", ""),
            (" || actor->player.key != trip->settled.record.key", ""),
            (" || actor->player.value != trip->settled.record.value", ""),
            ("trip->applied = std::move(receiver);", ""))

        def verify_role(source):
            describe = body(source, "PlayerTravel::describe(")
            bind = body(source, "PlayerTravel::bind(")
            require_order(describe, "same_key(entry.key, role.key) && entry.identity == role.identity && "
                          "entry.role == role.role && entry.behavior_tree == role.behavior_tree",
                          "capture_authoring_reference(draft, node->key)", "return std::make_unique<Binding>")
            require_order(bind, "describe(source.current(), departure)", "if (!binding) { return {}; }",
                          "if (!owner->resolve(donor)) { return {}; }", "return owner;")
        self.check("player_travel.cpp", verify_role,
                   (" && entry.identity == role.identity", ""), (" && entry.behavior_tree == role.behavior_tree", ""),
                   ("describe(source.current(), departure)", "describe(destination.current(), departure)"),
                   ("if (!owner->resolve(donor)) { return {}; }", ""))

        def verify_owners(source):
            definition = source[source.index("classCharacterTrip{"):]
            private = body(definition, "class CharacterTrip").split("private:", 1)[1]
            require_order(private, "std::unique_ptr<CharacterReceiver> applied;", "const CharacterOrigin origin;",
                          "const CharacterCheckpoint settled;", "const std::shared_ptr<const documents::History> source;",
                          "const std::shared_ptr<const documents::History> destination;", "LevelTransition levels;",
                          "documents::AuthoringPublisher publisher;", "std::unique_ptr<documents::PlayerTravel> travel;")
        self.check("character_publication.h", verify_owners,
                   ("const CharacterOrigin origin;", "const CharacterOrigin &origin;"),
                   ("const std::shared_ptr<const documents::History> source;", "const documents::History &source;"),
                   ("std::unique_ptr<CharacterReceiver> applied;", ""),
                   ("LevelTransition levels; documents::AuthoringPublisher publisher;",
                    "documents::AuthoringPublisher publisher; LevelTransition levels;"))
