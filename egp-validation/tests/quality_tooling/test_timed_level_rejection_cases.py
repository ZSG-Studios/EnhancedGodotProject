"""Portable source controls for the TimedLevel refusal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/timed_level_rejection_cases.h"


class TimedLevelRejectionCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, verify, *mutations):
        verify(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                mutant = self.source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, self.source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_required_plan_and_stale_identity_refusals_leave_no_residual_request(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool matches("), compact("""
                const auto pair = level.capture();
                return pair && pair->timers() == timers && level.snapshot() == world;
            """))
            case = body(source, "inline bool required_refusals(")
            self.assertNotIn("returntrue;", case)
            require_order(
                case,
                "auto donor = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), required, 10, 12);",
                "const auto old_owner = donor->find(f::west_root), old_target = donor->find(f::east_child);",
                "const TimerEvent event{ 1, f::west_root, f::east_child, 2, 81 };",
                "if (donor->schedule(old_owner, old_target, 2, 81, 1) != 1) { return false; }",
                """const auto saved = donor->capture();
                const auto resident = donor->snapshot();
                const TimerSnapshot pending{ 12, 10, 1, { { event, 10 } } };
                if (!saved || !resident || saved->timers() != pending || TimedLevel::restore(types, *saved, deferred) ||
                        !matches(*donor, *resident, pending)) { return false; }""",
                "auto level = TimedLevel::restore(types, *saved, required);",
                "const auto owner = level->find(f::west_root), target = level->find(f::east_child);",
                "const auto source = level->find(f::west_child);",
                """if (!owner.epoch || owner.epoch == old_owner.epoch || target.epoch != owner.epoch ||
                        level->schedule(old_owner, target, 2, 82, 1) || level->schedule(owner, old_target, 2, 83, 1) ||
                        level->cancel(0) || level->cancel(2) || level->unload(f::east) ||
                        level->find(f::west_root) != owner || level->find(f::east_child) != target ||
                        level->resolve_link(source, input::reference_id.id, field) != CellLinkResult{ target } ||
                        !matches(*level, *resident, pending)) { return false; }""",
                """const auto delivered = level->advance_one();
                if (!delivered || *delivered != std::vector<TimerEvent>{ event } || level->cancel(1) ||
                        !matches(*donor, *resident, pending)) { return false; }""",
                "if (!level->unload(f::west, &input::opaque) || !level->unload(f::east)) { return false; }",
                "const TimerSnapshot consumed{ 13, 10, 1, {} };",
                """const auto dormant = level->snapshot();
                if (!dormant || level->reload(f::west, &input::opaque) || !matches(*level, *dormant, consumed) ||
                        !level->reload(f::east)) { return false; }""",
                """const auto east_only = level->snapshot();
                if (!east_only || level->reload(f::west, &input::reference_id) || !matches(*level, *east_only, consumed) ||
                        !level->reload(f::west, &input::opaque)) { return false; }""",
                """auto expected = *resident;
                expected.tick = 13;
                const auto fresh = level->find(f::east_child);
                return fresh != target && fresh.epoch == target.epoch && level->find(f::west_child) != source &&
                       level->resolve_link(level->find(f::west_child), input::reference_id.id, field) == CellLinkResult{ fresh } &&
                       matches(*level, expected, consumed);""",
            )

        self.check_mutations(
            verify,
            ("TimedLevel::restore(types, *saved, deferred) ||", ""),
            ("auto level = TimedLevel::restore(types, *saved, required);", "auto level = TimedLevel::restore(types, *saved, deferred);"),
            ("owner.epoch == old_owner.epoch ||", ""),
            ("level->schedule(old_owner, target, 2, 82, 1) ||", ""),
            ("level->schedule(owner, old_target, 2, 83, 1) ||", ""),
            ("level->cancel(0) ||", ""),
            ("level->cancel(2) || level->unload(f::east) ||", "level->unload(f::east) ||"),
            ("level->cancel(2) || level->unload(f::east) ||", "level->cancel(2) || level->unload(f::west) ||"),
            ("level->find(f::east_child) != target ||", ""),
            ("pair->timers() == timers && level.snapshot() == world", "pair->timers() == timers"),
            ("pair->timers() == timers && level.snapshot() == world", "level.snapshot() == world"),
            ("*delivered != std::vector<TimerEvent>{ event } ||", ""),
            ("|| level->cancel(1) || !matches(*donor, *resident, pending)", "|| !matches(*donor, *resident, pending)"),
            ("|| level->cancel(1) || !matches(*donor, *resident, pending)", "|| level->cancel(1)"),
            ("level->reload(f::west, &input::opaque) || !matches(*level, *dormant, consumed)", "!matches(*level, *dormant, consumed)"),
            ("|| !matches(*level, *dormant, consumed)", ""),
            ("level->reload(f::west, &input::reference_id)", "level->reload(f::west, &input::opaque)"),
            ("|| !matches(*level, *east_only, consumed)", ""),
            ("|| !level->reload(f::west, &input::opaque)", ""),
            ("fresh != target && fresh.epoch == target.epoch", "fresh != target"),
            ("const auto dormant = level->snapshot(); if (!dormant || level->reload",
             "return true; const auto dormant = level->snapshot(); if (!dormant || level->reload"),
        )

    def test_dead_timer_endpoints_are_rejected_before_capture_and_ids_remain_monotonic(self):
        def verify(source):
            case = body(source, "inline bool retirement(")
            self.assertNotIn("returntrue;", case)
            require_order(
                case,
                "auto level = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, 3);",
                "const auto root = level->find(f::west_root), child = level->find(f::west_child), retired = level->find(f::east_child);",
                """if (level->schedule(root, retired, 1, 91, 1) != 1 || level->schedule(retired, child, 1, 92, 1) != 2 ||
                        level->schedule(root, child, 1, 93, 1) != 3 || !level->unload(f::east)) { return false; }
                const TimerEvent survivor{ 3, f::west_root, f::west_child, 1, 93 };
                const TimerSnapshot pending{ 3, 10, 3, { { survivor, 10 } } };
                const auto dormant = level->snapshot();
                if (!dormant || level->cancel(1) || level->cancel(2) || !matches(*level, *dormant, pending) ||
                        !level->reload(f::east)) { return false; }""",
                """const auto fresh = level->find(f::east_child);
                const auto resident = level->snapshot();
                if (!resident || fresh == retired || fresh.epoch != retired.epoch ||
                        level->resolve_link(child, input::reference_id.id, field) != CellLinkResult{ fresh } ||
                        level->schedule(retired, child, 1, 94, 1) || level->schedule(root, retired, 1, 95, 1) ||
                        !matches(*level, *resident, pending)) { return false; }""",
                """const auto due = level->advance_one();
                return due && *due == std::vector<TimerEvent>{ survivor } && level->schedule(root, fresh, 1, 96, 1) == 4 &&
                       level->cancel(4) && !level->cancel(4);""",
            )

        self.check_mutations(
            verify,
            ("level->schedule(retired, child, 1, 92, 1) != 2", "level->schedule(root, child, 1, 92, 1) != 2"),
            ("level->schedule(root, retired, 1, 91, 1) != 1", "level->schedule(root, child, 1, 91, 1) != 1"),
            ("level->cancel(1) || level->cancel(2) ||", "level->cancel(2) ||"),
            ("level->cancel(1) || level->cancel(2) ||", "level->cancel(1) ||"),
            ("if (!dormant || level->cancel(1) || level->cancel(2) || !matches(*level, *dormant, pending)",
             "if (!dormant || !matches(*level, *dormant, pending) || level->cancel(1) || level->cancel(2)"),
            ("if (!dormant || level->cancel(1) || level->cancel(2)", "level->advance_one(); if (!dormant || level->cancel(1) || level->cancel(2)"),
            ("TimerSnapshot pending{ 3, 10, 3, { { survivor, 10 } } }", "TimerSnapshot pending{ 3, 10, 2, { { survivor, 10 } } }"),
            ("fresh == retired || fresh.epoch != retired.epoch ||", "fresh == retired ||"),
            ("level->schedule(retired, child, 1, 94, 1) ||", ""),
            ("level->schedule(root, retired, 1, 95, 1) ||", ""),
            ("*due == std::vector<TimerEvent>{ survivor }", "due->size() == 1"),
            ("level->schedule(root, fresh, 1, 96, 1) == 4", "level->schedule(root, fresh, 1, 96, 1) != 0"),
            ("level->cancel(4) && !level->cancel(4)", "level->cancel(4)"),
        )

    def test_terminal_tick_is_reached_once_via_the_public_boundary_and_all_routes_run(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool exhausted("), compact("""
                constexpr auto last = (std::numeric_limits<FixedStep::Count>::max)();
                if (TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 0, 0)) {
                    return false;
                }
                auto level = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 1, last - 1);
                if (!level) { return false; }
                const auto owner = level->find(f::west_root), target = level->find(f::west_child);
                if (level->schedule(owner, target, 1, 101, 2) || level->schedule(owner, target, 1, 102, 1) != 1) {
                    return false;
                }
                const auto due = level->advance_one();
                const auto final_image = level->snapshot();
                const TimerSnapshot final_queue{ last, 1, 1, {} };
                return due && *due == std::vector<TimerEvent>{ { 1, f::west_root, f::west_child, 1, 102 } } &&
                       final_image && final_image->tick == last && !level->schedule(owner, target, 1, 103, 1) &&
                       !level->advance_one() && !level->cancel(1) && matches(*level, *final_image, final_queue);
            """))
            require_order(
                body(source, "inline bool run_timed_level_rejection_cases()"),
                "const auto refs = input::endpoints(draft); if (!refs || !input::register_types(types)) { return false; }",
                """const CellLinkPlan required{ refs->entry, { input::reference_id, cases::field, LinkRequirement::Required },
                    { { refs->source, refs->target } } };""",
                """const CellLinkPlan deferred{ refs->entry, { input::reference_id, cases::field, LinkRequirement::Deferred },
                    { { refs->source, refs->target } } };""",
                "const bool refused = cases::required_refusals(types, draft, required, deferred);",
                "const bool retired = cases::retirement(types, draft, deferred);",
                "const bool terminal = cases::exhausted(types, draft, required);",
                "return refused && retired && terminal;",
            )

        self.check_mutations(
            verify,
            ("(std::numeric_limits<FixedStep::Count>::max)()", "(std::numeric_limits<unsigned>::max)()"),
            ("if (TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 0, 0)) { return false; }", ""),
            ("plan, 1, last - 1", "plan, 1, last - 2"),
            ("level->schedule(owner, target, 1, 101, 2) ||", ""),
            ("level->schedule(owner, target, 1, 102, 1) != 1", "level->schedule(owner, target, 1, 102, 1) == 0"),
            ("final_image->tick == last", "final_image->tick == last - 1"),
            ("!level->schedule(owner, target, 1, 103, 1) &&", ""),
            ("!level->advance_one() && !level->cancel(1) &&", "!level->cancel(1) &&"),
            ("!level->advance_one() && !level->cancel(1) &&", "!level->advance_one() &&"),
            ("TimerSnapshot final_queue{ last, 1, 1, {} };", "TimerSnapshot final_queue{ last, 1, 0, {} };"),
            ("LinkRequirement::Deferred", "LinkRequirement::Required"),
            ("cases::retirement(types, draft, deferred)", "cases::retirement(types, draft, required)"),
            ("return refused && retired && terminal;", "return refused && retired;"),
        )


if __name__ == "__main__":
    unittest.main()
