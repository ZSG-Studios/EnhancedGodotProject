"""Portable source controls for the timed linked-level fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASES = NATIVE / "timed_level_cases.h"


class TimedLevelCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_fork_images_preserve_cancellation_and_foreign_handle_refusal(self):
        def verify(source):
            require_order(body(source, "bool forks("),
                          "full->components != input::seeds()",
                          "full->tags != TagSnapshot{ { tag, { f::west_child, f::east_child } } }",
                          "donor->schedule(owner, source, 1, 77, 2) != 1",
                          "donor->schedule(owner, source, 1, 78, 2) != 2",
                          "!donor->cancel(2) || donor->cancel(2) || !donor->unload(f::east)",
                          "const auto pending = donor->capture();",
                          "const TimerSnapshot due{ 7, 10, 2, { { event, 20 } } };",
                          "const TimerSnapshot empty{ 7, 10, 2, {} };",
                          "reduced->tags != TagSnapshot{ { tag, { f::west_child } } }",
                          "reduced->retired_ids != std::vector<StableId>{ f::east_root, f::east_child }",
                          "!pending || pending->timers() != due",
                          "!donor->cancel(1) || donor->snapshot() != reduced",
                          "const auto cancelled = donor->capture();", "donor.reset();",
                          "cancelled->timers() != empty || pending->timers() != due",
                          "TimedLevel::restore(types, *pending, required, &tags.policy)",
                          "TimedLevel::restore(types, *pending, plan)",
                          "auto a = TimedLevel::restore(types, *pending, plan, &tags.policy);",
                          "auto b = TimedLevel::restore(types, *cancelled, plan, &tags.policy);",
                          "a->snapshot() != reduced || b->snapshot() != reduced",
                          "root.epoch == owner.epoch || peer_root.epoch == owner.epoch || root.epoch == peer_root.epoch",
                          "link(*a, source) != CellLinkResult{ CellLinkFailure::InvalidSource }",
                          "link(*a, child) != CellLinkResult{ CellLinkFailure::Unloaded }",
                          "link(*b, peer_child) != CellLinkResult{ CellLinkFailure::Unloaded }",
                          "a->schedule(owner, child, 1, 77, 1) || a->schedule(root, source, 1, 77, 1)",
                          "a->schedule(peer_root, child, 1, 77, 1) || a->schedule(root, peer_child, 1, 77, 1)",
                          "!matches(*a, due) || !matches(*b, empty)")
        self.check(verify,
                   ("!donor->cancel(2) || ", ""),
                   ("full->components != input::seeds() || ", ""),
                   ("full->tags != TagSnapshot{ { tag, { f::west_child, f::east_child } } } || ", ""),
                   ("!donor->cancel(1) || ", ""),
                   ("reduced->retired_ids != std::vector<StableId>{ f::east_root, f::east_child } ||", ""),
                   ("TimedLevel::restore(types, *pending, required, &tags.policy) || ", ""),
                   ("auto a = TimedLevel::restore(types, *pending, plan, &tags.policy);",
                    "auto a = TimedLevel::restore(types, *cancelled, plan, &tags.policy);"),
                   ("auto b = TimedLevel::restore(types, *cancelled, plan, &tags.policy);",
                    "auto b = TimedLevel::restore(types, *pending, plan, &tags.policy);"),
                   ("root.epoch == peer_root.epoch || ", ""),
                   ("a->schedule(root, source, 1, 77, 1) || ", ""),
                   ("a->schedule(peer_root, child, 1, 77, 1) || ", ""))

    def test_pending_cancelled_and_drained_clocks_have_independent_observations(self):
        def verify(source):
            self.assertIn(compact("TimerEvent event{ 1, f::west_root, f::west_child, 1, 77 };"), source)
            require_order(body(source, "bool matches("),
                          "const auto image = level.snapshot();", "const auto pair = level.capture();",
                          "return image && image->tick == expected.tick && pair && pair->timers() == expected;")
            require_order(body(source, "bool forks("), """
                if (a->advance_one() != Events{} || !matches(*a, { 8, 10, 2, { { event, 10 } } }) ||
                    !matches(*b, empty) || b->advance_one() != Events{} || !matches(*b, { 8, 10, 2, {} })) { return false; }
            """, """
                const auto delivered = a->advance_one();
                const auto drained = a->capture();
                const TimerSnapshot at_nine{ 9, 10, 2, {} };
                if (delivered != Events{ event } || !drained || drained->timers() != at_nine || a->cancel(1) ||
                    b->advance_one() != Events{} || !matches(*b, at_nine) || a->snapshot() != b->snapshot() ||
                    link(*a, child) != CellLinkResult{ CellLinkFailure::Unloaded } ||
                    a->schedule(root, child, 1, 79, 1) != 3 || !matches(*b, at_nine)) { return false; }
            """, "a.reset();", "auto tail = TimedLevel::restore(types, *drained, plan, &tags.policy);", """
                if (!tail || tail->find(f::west_child).epoch == child.epoch ||
                    link(*tail, child) != CellLinkResult{ CellLinkFailure::InvalidSource } ||
                    delivered != Events{ event } || tail->advance_one() != Events{} ||
                    !matches(*tail, { 10, 10, 2, {} }) || !matches(*b, at_nine) ||
                    b->advance_one() != Events{} || !matches(*b, { 10, 10, 2, {} })) { return false; }
            """, """
                auto returned = *full;
                returned.tick = 10;
                for (auto *level : { tail.get(), b.get() }) {
                    const auto live = level->find(f::west_child);
                    if (!level->reload(f::east) || level->snapshot() != returned || level->find(f::west_child) != live) {
                        return false;
                    }
                    const auto fresh = level->find(f::east_child);
                    if (fresh == Handle{} || fresh == target || fresh.epoch != live.epoch ||
                        link(*level, live) != CellLinkResult{ fresh } || level->schedule(live, target, 1, 77, 1) ||
                        level->schedule(level->find(f::west_root), live, 1, 79, 1) != 3) { return false; }
                }
                return pending->timers() == due && cancelled->timers() == empty;
            """)
        self.check(verify,
                   ("image->tick == expected.tick && ", ""),
                   ("event{ 1, f::west_root, f::west_child, 1, 77 }", "event{ 1, f::west_root, f::west_child, 1, 78 }"),
                   ("at_nine{ 9, 10, 2, {} }", "at_nine{ 8, 10, 2, {} }"),
                   ("delivered != Events{ event } || !drained", "!drained"),
                   ("delivered != Events{ event } || tail->advance_one()", "tail->advance_one()"),
                   ("a->schedule(root, child, 1, 79, 1) != 3", "a->schedule(root, child, 1, 79, 1) != 2"),
                   ("a.reset();", ""),
                   ("auto tail = TimedLevel::restore(types, *drained, plan, &tags.policy);",
                    "auto tail = TimedLevel::restore(types, *pending, plan, &tags.policy);"),
                   ("!matches(*tail, { 10, 10, 2, {} }) || ", ""),
                   ("auto *level : { tail.get(), b.get() }", "auto *level : { tail.get() }"),
                   ("level->snapshot() != returned || ", ""),
                   ("level->schedule(level->find(f::west_root), live, 1, 79, 1) != 3", "false"))

    def test_deferred_and_required_reentry_use_original_topology_and_payload(self):
        topology = compact((NATIVE / "cell_cases.h").read_text(encoding="utf-8"))
        require_order(topology, "StableId west_root = 10;", "StableId west_child = 11;",
                      "StableId east_root = 12;", "StableId east_child = 13;")
        inputs = compact((NATIVE / "cell_link_inputs.h").read_text(encoding="utf-8"))
        require_order(body(inputs, "std::optional<Endpoints> endpoints("),
                      "source->id != f::west_child || source->cell != f::west",
                      "target->id != f::east_child || target->cell != f::east")
        self.assertEqual(body(inputs, "ComponentSnapshot seeds(ComponentSwitch number = ComponentSwitch{ false })"),
                         compact("""
            return {
                { reference_id, { { f::west_child, StableId{ 13 } } } },
                { opaque, { { f::west_child, StableId{ 13 }, number } } },
            };
        """))

        def verify(source):
            require_order(body(source, "bool exercise("),
                          "input::endpoints(draft)",
                          "LinkRequirement::Deferred }, { { refs->source, refs->target } }",
                          "LinkRequirement::Required }, deferred.bindings")
            self.assertEqual(body(source, "bool run_timed_level_cases()"),
                             compact("return egp::native_world_test::timed_level_cases::exercise();"))
            require_order(body(source, "bool departures("), """
                level->schedule(root, target, 1, 80, 1) != 1 || level->schedule(target, source, 1, 81, 1) != 2
            """, """
                if (plan.schema.requirement == LinkRequirement::Deferred) {
                    if (!level->unload(f::east) || level->cancel(1) || level->cancel(2) || !matches(*level, { 7, 10, 2, {} }) ||
                        !level->reload(f::east) || level->snapshot() != full || level->find(f::east_child) == target ||
                        level->schedule(target, source, 1, 81, 1) || level->schedule(root, target, 1, 80, 1)) { return false; }
                    return link(*level, source) == CellLinkResult{ level->find(f::east_child) } &&
                        level->advance_one() == Events{} && matches(*level, { 8, 10, 2, {} });
                }
            """, """
                const Events both{ { 1, f::west_root, f::east_child, 1, 80 }, { 2, f::east_child, f::west_child, 1, 81 } };
                if (level->unload(f::east) || level->snapshot() != full || level->advance_one() != both ||
                    !level->unload(f::west, &input::opaque) || !level->unload(f::east)) { return false; }
            """, """
                const auto saved = level->capture();
                level.reset();
                if (!saved) { return false; }
                auto restored = TimedLevel::restore(types, *saved, plan);
                const TimerSnapshot quiet{ 8, 10, 2, {} };
                if (!restored || restored->reload(f::west, &input::opaque) || !matches(*restored, quiet) ||
                    !restored->reload(f::east) || restored->reload(f::west, &input::reference_id) ||
                    !matches(*restored, quiet) || !restored->reload(f::west, &input::opaque)) { return false; }
            """, """
                auto expected = *full;
                expected.tick = 8;
                return east != Handle{} && east != target && child != source && link(*restored, child) == CellLinkResult{ east } &&
                    link(*restored, source) == CellLinkResult{ CellLinkFailure::InvalidSource } &&
                    !restored->unload(f::east) && restored->snapshot() == expected && matches(*restored, quiet);
            """)
        self.check(verify,
                   ("{ { refs->source, refs->target } }", "{ { refs->target, refs->source } }"),
                   ("|| level->cancel(2) ", " "),
                   ("level->advance_one() != both || ", ""),
                   ("!level->unload(f::west, &input::opaque)", "!level->unload(f::west, &input::reference_id)"),
                   ("!restored->reload(f::east) || ", ""),
                   ("restored->reload(f::west, &input::reference_id) || ", ""),
                   ("link(*restored, source) == CellLinkResult{ CellLinkFailure::InvalidSource } && ", ""),
                   ("restored->snapshot() == expected && ", ""))


    def test_all_seven_cases_run_independently_and_are_required(self):
        calls = (
            ("invalid_duration", "!TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), deferred, 0, 7)"),
            ("exhausted", """end && !end->schedule(end->find(f::west_root), end->find(f::west_child), 1, 77, 1) &&
                !end->advance_one() && matches(*end, { last, 10, 0, {} })"""),
            ("zero", "from_zero(types, draft, deferred)"),
            ("terminal", "terminal_reopen(types, draft, deferred)"),
            ("paired", "forks(types, draft, deferred, required)"),
            ("deferred_departure", "departures(types, draft, deferred)"),
            ("required_departure", "departures(types, draft, required)"),
        )
        names = [name for name, _ in calls]
        declarations = [f"const bool {name} = {call};" for name, call in calls]
        conjunction = "return " + " && ".join(names) + ";"
        tail = compact(" ".join((*declarations, conjunction)))

        def verify(source):
            exercise = body(source, "bool exercise(")
            entry = compact("""
                constexpr auto last = (std::numeric_limits<FixedStep::Count>::max)();
                auto end = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), deferred, 10, last);
            """)
            self.assertEqual(exercise.split(entry), [
                compact("""
                    TypeRegistry types;
                    const documents::Draft draft(f::fixture_scene(), f::west_root);
                    const auto refs = input::endpoints(draft);
                    if (!refs || !input::register_types(types)) { return false; }
                    const CellLinkPlan deferred{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
                        { { refs->source, refs->target } } };
                    const CellLinkPlan required{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
                        deferred.bindings };
                """), tail,
            ])

        omit_results = [
            (conjunction, "return " + " && ".join(other for other in names if other != name) + ";")
            for name in names
        ]
        self.check(verify, *omit_results, *((declaration, "") for declaration in declarations),
                   ("const bool zero = from_zero(types, draft, deferred);",
                    "const bool zero = exhausted && from_zero(types, draft, deferred);"),
                   ("const bool terminal = terminal_reopen(types, draft, deferred);",
                    "const bool terminal = zero && terminal_reopen(types, draft, deferred);"))

    def test_zero_tick_reopen_delivers_the_first_event(self):
        def verify(source):
            self.assertEqual(body(source, "bool from_zero("), compact("""
                auto first = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, 0);
                if (!first || !matches(*first, { 0, 10, 0, {} }) ||
                    first->schedule(first->find(f::west_root), first->find(f::west_child), 1, 77, 1) != 1) {
                    return false;
                }
                const auto saved = first->capture();
                first.reset();
                const TimerSnapshot waiting{ 0, 10, 1, { { event, 10 } } };
                if (!saved || saved->timers() != waiting) { return false; }
                auto receiver = TimedLevel::restore(types, *saved, plan);
                return receiver && matches(*receiver, waiting) && receiver->advance_one() == Events{ event } &&
                    matches(*receiver, { 1, 10, 1, {} });
            """))

        self.check(verify,
                   ("plan, 10, 0);", "plan, 10, 1);"),
                   ("!matches(*first, { 0, 10, 0, {} }) || ", ""),
                   ("first.reset();", ""),
                   ("waiting{ 0, 10, 1, { { event, 10 } } }", "waiting{ 0, 10, 0, {} }"),
                   ("matches(*receiver, waiting) && ", ""),
                   ("receiver->advance_one() == Events{ event } && ", ""),
                   ("matches(*receiver, { 1, 10, 1, {} })", "matches(*receiver, { 1, 10, 0, {} })"))

    def test_terminal_reopen_keeps_delivered_id_and_refuses_new_work(self):
        def verify(source):
            self.assertEqual(body(source, "bool terminal_reopen("), compact("""
                constexpr auto last = (std::numeric_limits<FixedStep::Count>::max)();
                auto donor = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, last - 1);
                if (!donor || donor->schedule(donor->find(f::west_root), donor->find(f::west_child), 1, 77, 1) != 1 ||
                    donor->advance_one() != Events{ event }) { return false; }
                const auto previous = donor->find(f::west_child);
                const auto image = donor->snapshot();
                const auto saved = donor->capture();
                donor.reset();
                const TimerSnapshot exhausted{ last, 10, 1, {} };
                if (!image || image->tick != last || !saved || saved->timers() != exhausted) { return false; }
                auto receiver = TimedLevel::restore(types, *saved, plan);
                if (!receiver || receiver->snapshot() != image || !matches(*receiver, exhausted)) { return false; }
                const auto root = receiver->find(f::west_root), child = receiver->find(f::west_child);
                return root != Handle{} && child != Handle{} && child.epoch != previous.epoch &&
                    !receiver->schedule(root, child, 1, 77, 1) && !receiver->advance_one() && !receiver->cancel(1) &&
                    receiver->snapshot() == image && matches(*receiver, exhausted);
            """))

        self.check(verify,
                   ("plan, 10, last - 1);", "plan, 10, last);"),
                   ("donor->advance_one() != Events{ event }", "false"),
                   ("donor.reset(); const TimerSnapshot exhausted", "const TimerSnapshot exhausted"),
                   ("exhausted{ last, 10, 1, {} }", "exhausted{ last, 10, 0, {} }"),
                   ("child.epoch != previous.epoch && ", ""),
                   ("!receiver->schedule(root, child, 1, 77, 1) && ", ""),
                   ("!receiver->advance_one() && ", ""),
                   ("!receiver->cancel(1) && ", ""),
                   ("receiver->snapshot() == image && matches(*receiver, exhausted)", "true"))


if __name__ == "__main__":
    unittest.main()
