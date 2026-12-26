"""Portable source controls for the native player action scheduler fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "player_action_schedule_cases.h"


class PlayerActionScheduleCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_empty_jobs_preserve_the_original_receipt_and_tick_debt(self):
        def check(source):
            require_order(body(source, "inline bool schedule("),
                          "FixedStep clock(10, 1);",
                          "const auto receipt = actions.queue_enabled(player, ticket, f::marker.id, false);",
                          """
                if (!player || !receipt || scheduler.started() != workers || !marker(true) || !clock.advance(10) ||
                        actions.run(player, *receipt, clock, scheduler, {}) != Result::Blocked ||
                        clock.scheduled() != 1 || clock.begun() || clock.completed() || clock.outstanding() != 1 ||
                        calls != Counts{} || !marker(true) || levels.capture() != donor->checkpoint ||
                        actions.queue_enabled(player, ticket, f::marker.id, true)) {
                    return false;
                }
                if (duplicate) {
            """)

        self.assert_controls(check,
                             ("scheduler, {}) != Result::Blocked", "scheduler, valid) != Result::Blocked"),
                             ("!= Result::Blocked", "!= Result::Failed"),
                             ("|| clock.begun() || clock.completed()", ""),
                             ("calls != Counts{} || !marker(true) || levels.capture() != donor->checkpoint", "false"),
                             ("actions.queue_enabled(player, ticket, f::marker.id, true))", "false)"),
                             ("\n\tif (duplicate) {", "\n\tclock.advance(10);\n\tif (duplicate) {"))

    def test_duplicate_same_phase_producer_fails_without_delivery_or_ack(self):
        def check(source):
            schedule = body(source, "inline bool schedule(")
            require_order(schedule, """
                const std::vector<Job> valid{
                    { Phase::Simulate, 1, producer(0) },
                    { Phase::Simulate, 2, producer(1) },
                };
            """)
            self.assertEqual(body(schedule, "if (duplicate)"), compact("""
                auto invalid = valid;
                invalid[1].producer = invalid[0].producer;
                const auto failed_open = [&] {
                    return calls == Counts{} && clock.scheduled() == 1 && clock.begun() == 1 &&
                            clock.completed() == 0 && clock.outstanding() == 1 && !levels.capture() &&
                            marker(true) && levels.world()->snapshot() == donor->checkpoint.records;
                };
                return actions.run(player, *receipt, clock, scheduler, invalid) == Result::Failed && failed_open() &&
                        actions.run(player, *receipt, clock, scheduler, valid) == Result::Failed &&
                        !actions.queue_enabled(player, ticket, f::marker.id, false) && failed_open();
            """))

        self.assert_controls(check,
                             ("{ Phase::Simulate, 2, producer(1) }", "{ Phase::Finish, 2, producer(1) }"),
                             ("invalid[1].producer = invalid[0].producer;", ""),
                             ("scheduler, invalid) == Result::Failed", "scheduler, valid) == Result::Failed"),
                             ("calls == Counts{} &&", ""),
                             ("clock.completed() == 0 &&", ""),
                             ("&& !levels.capture()", ""),
                             ("marker(true) && levels.world()->snapshot() == donor->checkpoint.records", "true"),
                             ("scheduler, valid) == Result::Failed", "scheduler, valid) == Result::Stale"),
                             ("!actions.queue_enabled(player, ticket, f::marker.id, false) && failed_open()", "true"))

    def test_valid_retry_delivers_once_and_replay_is_stale(self):
        def check(source):
            schedule = body(source, "inline bool schedule(")
            require_order(schedule, """
                const auto marker = [&](bool enabled) {
                    const auto *store = levels.components();
                    return levels.world() && levels.world()->find(70) == actor && levels.world()->alive(actor) && store &&
                            store->activation(actor, f::marker.id) == ComponentSwitch{ enabled } &&
                            store->find(actor, f::marker.id) == ComponentValue{ StableId{ 212 } };
                };
                using Counts = std::array<unsigned, 2>;
                Counts calls{};
                Scheduler scheduler(workers);
                const auto producer = [&](std::size_t index) {
                    return [&, index](const Snapshot &rows) {
                        ++calls[index];
                        return rows == donor->checkpoint.records ? Commands{} : Commands{ Destroy{ 999 } };
                    };
                };
            """)
            self.assertTrue(schedule.endswith(compact("""
                auto expected = donor->checkpoint;
                expected.tick = 1;
                expected.components.at(0).rows.at(2).activation = ComponentSwitch{ false };
                const auto delivered = [&] {
                    return calls == Counts{ 1, 1 } && clock.scheduled() == 1 && clock.begun() == 1 &&
                            clock.completed() == 1 && !clock.outstanding() && marker(false) && levels.capture() == expected;
                };
                return actions.run(player, *receipt, clock, scheduler, valid) == Result::Changed && delivered() &&
                        actions.run(player, *receipt, clock, scheduler, valid) == Result::Stale && delivered();
            """)))

        self.assert_controls(check,
                             ("== ComponentValue{ StableId{ 212 } }", "!= ComponentValue{ StableId{ 212 } }"),
                             ("++calls[index];", "++calls[0];"),
                             ("rows == donor->checkpoint.records", "true"),
                             ("rows.at(2).activation", "rows.at(1).activation"),
                             ("calls == Counts{ 1, 1 }", "true"),
                             ("clock.completed() == 1 && !clock.outstanding()", "true"),
                             ("marker(false) && levels.capture() == expected", "marker(false)"),
                             ("scheduler, valid) == Result::Changed", "scheduler, {}) == Result::Changed"),
                             ("Result::Stale && delivered();", "Result::Stale;"))

    def test_both_paths_run_independently_with_one_and_two_workers(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_player_action_schedule_cases()"), compact("""
                using egp::native_world_test::player_action_schedule_cases::schedule;
                const bool retry_one = schedule(1, false);
                const bool retry_two = schedule(2, false);
                const bool duplicate_one = schedule(1, true);
                const bool duplicate_two = schedule(2, true);
                return retry_one && retry_two && duplicate_one && duplicate_two;
            """))

        self.assert_controls(check,
                             ("retry_two = schedule(2, false)", "retry_two = retry_one"),
                             ("duplicate_two = schedule(2, true)", "duplicate_two = schedule(1, true)"),
                             ("&& duplicate_one && duplicate_two;", "&& duplicate_one;"))


if __name__ == "__main__":
    unittest.main()
