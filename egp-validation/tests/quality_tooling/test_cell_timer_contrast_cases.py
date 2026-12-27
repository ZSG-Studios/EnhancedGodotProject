"""Portable source controls for the three linked-level timer forks."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_timer_contrast_cases.h"
CAPTURE = "inline std::optional<Saved> capture_pair()"
RECOVER = "inline bool recover(const Saved &saved, Branch branch)"


class CellTimerContrastCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original = compact(original)
                replacement = compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_donor_saves_same_level_at_tick_seven_with_distinct_timer_rows(self):
        def verify(source):
            self.assertIn(compact("TimerEvent first{ 1, f::west_root, f::west_child, 1, 77 };"), source)
            require_order(
                body(source, CAPTURE),
                """const auto source = level.world()->find(f::west_child);
                   const auto target = level.world()->find(f::east_child);
                   TimerQueue queue(*level.world(), *clock);
                   if (!input::target_matches(level, target) ||
                       level.resolve_link(source, input::reference_id.id, field) != CellLinkResult{ target } ||
                       queue.schedule(f::west_root, f::west_child, 1, 77, 2) != 1 ||
                       queue.schedule(f::west_root, f::west_child, 1, 78, 2) != 2 || !queue.cancel(2) ||
                       !level.deactivate_for_resume_with_links(f::east) || !dormant(level, source)) {
                       return std::nullopt;
                   }""",
                """const auto west = level.capture();
                   const auto before = level.capture_resume();
                   const auto pending = queue.capture();
                   if (!west || !before || before->tick() != 7 || !pending ||
                       *pending != TimerSnapshot{ 7, 10, 2, { { first, 20 } } } || !queue.cancel(1)) {
                       return std::nullopt;
                   }
                   const auto after = level.capture_resume();
                   const auto cancelled = queue.capture();
                   if (!after || after->tick() != 7 || !cancelled || *cancelled != TimerSnapshot{ 7, 10, 2, {} } ||
                       level.capture() != west || !dormant(level, source)) {
                       return std::nullopt;
                   }
                   return Saved{ plan, *west, *before, *after, *pending, *cancelled, target };""",
            )

        self.check_mutations(
            verify,
            ("TimerEvent first{ 1, f::west_root, f::west_child, 1, 77 };", "TimerEvent first{ 1, f::west_root, f::east_child, 1, 77 };"),
            ("|| !queue.cancel(2)", ""),
            ("!level.deactivate_for_resume_with_links(f::east) ||", ""),
            ("before->tick() != 7 ||", ""),
            ("|| !queue.cancel(1)", ""),
            ("TimerSnapshot{ 7, 10, 2, { { first, 20 } } }", "TimerSnapshot{ 7, 10, 1, { { first, 20 } } }"),
            ("TimerSnapshot{ 7, 10, 2, {} }", "TimerSnapshot{ 7, 10, 0, {} }"),
            ("after->tick() != 7 ||", ""),
            ("level.capture() != west ||", ""),
            ("*before, *after, *pending", "*after, *after, *pending"),
        )

    def test_each_fork_reopens_the_level_and_advances_its_own_clock(self):
        def verify(source):
            require_order(
                body(source, RECOVER),
                """TypeRegistry types;
                   auto clock = FixedStep::from_completed(10, 2, 7);
                   if (!clock || !input::register_types(types)) { return false; }
                   LevelTransition level(types, *clock);
                   const auto epoch = level.prepare_resume_linked(branch == Branch::Cancelled ? saved.after : saved.before, saved.plan);
                   if (!epoch || epoch == saved.old_target.epoch || !level.publish(epoch) || !level.world() || !level.cells() ||
                       level.capture() != saved.west) { return false; }""",
                """const auto source = level.world()->find(f::west_child);
                   const bool fresh = branch == Branch::LevelOnly;
                   const bool deliver = branch == Branch::Pending;
                   const auto &snapshot = deliver ? saved.pending : saved.cancelled;
                   auto queue = fresh ? std::make_unique<TimerQueue>(*level.world(), *clock) :
                       TimerQueue::restore(*level.world(), *clock, snapshot);
                   if (!queue || !dormant(level, source) ||
                       queue->capture() != (fresh ? TimerSnapshot{ 7, 10, 0, {} } : snapshot)) { return false; }""",
                """for (FixedStep::Count tick = 8; tick <= 9; ++tick) {
                       const Events expected = deliver && tick == 9 ? Events{ first } : Events{};
                       if (!clock->advance(10) || clock->begin_tick() != tick || !clock->complete_tick(tick) ||
                           queue->poll() != expected || queue->poll() != Events{} || !dormant(level, source)) {
                           return false;
                       }
                   }""",
            )

        self.check_mutations(
            verify,
            ("TypeRegistry types; auto clock = FixedStep::from_completed(10, 2, 7); if", "TypeRegistry types; static auto clock = FixedStep::from_completed(10, 2, 7); if"),
            ("Branch::Cancelled ? saved.after : saved.before", "Branch::Cancelled ? saved.before : saved.after"),
            ("|| level.capture() != saved.west", ""),
            ("const bool fresh = branch == Branch::LevelOnly;", "const bool fresh = branch != Branch::Pending;"),
            ("const bool deliver = branch == Branch::Pending;", "const bool deliver = branch != Branch::LevelOnly;"),
            ("deliver ? saved.pending : saved.cancelled", "saved.pending"),
            ("fresh ? TimerSnapshot{ 7, 10, 0, {} } : snapshot", "snapshot"),
            ("!clock->advance(10)", "!clock->advance(20)"),
            ("clock->begin_tick() != tick ||", ""),
            ("!clock->complete_tick(tick) ||", ""),
            ("deliver && tick == 9 ? Events{ first }", "deliver && tick == 8 ? Events{ first }"),
            ("queue->poll() != expected ||", ""),
            ("queue->poll() != Events{} || !dormant(level, source)", "!dormant(level, source)"),
        )

    def test_dormant_target_returns_through_the_live_source_without_reviving_old_timer(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool dormant(LevelTransition &level, Handle source)"),
                compact("""return input::source_intact(level, source) && input::absent(level, { f::east_root, f::east_child }) &&
                           level.resolve_link(source, input::reference_id.id, field) == CellLinkResult{ CellLinkFailure::Unloaded };"""),
            )
            require_order(
                body(source, RECOVER),
                """const TimerId next = fresh ? 1 : 3;
                   if (queue->schedule(f::west_root, f::west_child, 1, 79, 2) != next) { return false; }
                   const auto ticket = level.cells()->prepare(f::east);
                   if (!ticket || !level.activate_for_resume_with_links(epoch, f::east, ticket)) { return false; }
                   const auto target = level.world()->find(f::east_child);
                   const TimerEvent newer{ next, f::west_root, f::west_child, 1, 79 };
                   return input::fresh_target(level, saved.old_target, target, epoch) && input::source_intact(level, source) &&
                       level.resolve_link(source, input::reference_id.id, field) == CellLinkResult{ target } &&
                       !queue->cancel(2) && queue->poll() == Events{} &&
                       queue->capture() == TimerSnapshot{ 9, 10, next, { { newer, 20 } } };""",
            )

        self.check_mutations(
            verify,
            ("&& input::absent(level, { f::east_root, f::east_child })", ""),
            ("CellLinkFailure::Unloaded", "CellLinkFailure::Missing"),
            ("const TimerId next = fresh ? 1 : 3;", "const TimerId next = 1;"),
            ("const auto ticket = level.cells()->prepare(f::east);", "const auto ticket = level.cells()->prepare(f::west);"),
            ("|| !level.activate_for_resume_with_links(epoch, f::east, ticket)", ""),
            ("input::fresh_target(level, saved.old_target, target, epoch) &&", ""),
            ("== CellLinkResult{ target } &&", "!= CellLinkResult{ target } &&"),
            ("!queue->cancel(2) &&", ""),
            ("TimerSnapshot{ 9, 10, next, { { newer, 20 } } }", "TimerSnapshot{ 9, 10, next, { { newer, 10 } } }"),
        )

    def test_wrapper_requires_all_three_independent_recoveries(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool run_cell_timer_contrast_cases()"),
                compact("""namespace cases = egp::native_world_test::cell_timer_contrast_cases;
                           const auto saved = cases::capture_pair();
                           if (!saved) { return false; }
                           const bool level_only = cases::recover(*saved, cases::Branch::LevelOnly);
                           const bool pending = cases::recover(*saved, cases::Branch::Pending);
                           const bool cancelled = cases::recover(*saved, cases::Branch::Cancelled);
                           return level_only && pending && cancelled;"""),
            )

        self.check_mutations(
            verify,
            ("if (!saved) { return false; }", ""),
            ("cases::recover(*saved, cases::Branch::Pending)", "cases::recover(*saved, cases::Branch::Cancelled)"),
            ("const bool cancelled = cases::recover", "const bool cancelled = pending && cases::recover"),
            ("return level_only && pending && cancelled;", "return level_only && pending;"),
        )


if __name__ == "__main__":
    unittest.main()
