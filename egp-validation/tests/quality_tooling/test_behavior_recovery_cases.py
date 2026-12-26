"""Portable mutation controls for the direct BehaviorPlayer recovery cases."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "behavior_recovery_cases.h"
WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"


class BehaviorRecoveryCasesTests(unittest.TestCase):
    def assert_mutations(self, path, check, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(path=path.name, old=old, new=new):
                original, replacement = compact(old), compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_live_missed_actor_cannot_catch_up_on_later_open_ticks(self):
        def check(source):
            require_order(body(source, "inline bool missed_completion()"), """
                World world;
                FixedStep clock(10, 2);
                Scheduler scheduler(1);
                const auto product = fixture::cook(false);
                if (!product || !product->get() || !world.spawn_batch(product->get()->scene) || scheduler.started() != 1) {
                    return false;
                }
                const auto actor = world.find(70);
                auto missed = BehaviorPlayer::bind(world, clock, *product, actor, fixture::left);
                auto control = BehaviorPlayer::bind(world, clock, *product, world.find(20), fixture::right);
                if (!missed || !control) { return false; }
                clock.pause();
                if (!clock.advance(10) || clock.begin_tick() || clock.scheduled() ||
                    missed->tick() != Tick::Rejected || missed->last_tick()) { return false; }
                clock.resume();
                const auto open = [&](FixedStep::Count expected) {
                    return clock.begin_tick() == expected && scheduler.run(world, {
                        { Phase::Simulate, 1, [](const Snapshot &rows) {
                            return rows.size() == 3 ? Commands{} : Commands{ Destroy{ 999 } };
                        } },
                    });
                };
                if (!clock.advance(20) || !open(1) || missed->tick() != Tick::Succeeded ||
                    missed->tick() != Tick::Rejected || missed->last_tick() != 1 ||
                    control->tick() != Tick::Succeeded || !clock.complete_tick(1) || clock.complete_tick(1)) {
                    return false;
                }
                if (!open(2) || control->tick() != Tick::Succeeded || !clock.complete_tick(2) ||
                    missed->tick() != Tick::Rejected || missed->last_tick() != 1 || control->last_tick() != 2 ||
                    BehaviorPlayer::bind(world, clock, *product, actor, fixture::left)) { return false; }
                if (!clock.advance(20)) { return false; }
                for (FixedStep::Count tick = 3; tick <= 4; ++tick) {
                    if (!open(tick) || missed->retired() || missed->tick() != Tick::Rejected ||
                        missed->last_tick() != 1 || control->tick() != Tick::Succeeded ||
                        control->last_tick() != tick || !clock.complete_tick(tick)) { return false; }
                }
                return clock.completed() == 4 && !clock.outstanding() && world.find(70) == actor && world.alive(actor);
            """)

        self.assert_mutations(
            FIXTURE, check,
            ("clock.pause();", ""),
            ("clock.begin_tick() == expected && scheduler.run(world,", "clock.begin_tick() == expected || scheduler.run(world,"),
            ("rows.size() == 3 ? Commands{} : Commands{ Destroy{ 999 } }", "Commands{ Destroy{ 70 } }"),
            ("missed->tick() != Tick::Succeeded ||", ""),
            ("|| clock.complete_tick(1)", ""),
            ("control->tick() != Tick::Succeeded || !clock.complete_tick(2)",
             "control->tick() != Tick::Succeeded || missed->tick() != Tick::Succeeded || !clock.complete_tick(2)"),
            ("|| !clock.complete_tick(2)", ""),
            ("|| control->last_tick() != 2", ""),
            ("BehaviorPlayer::bind(world, clock, *product, actor, fixture::left))", "false)"),
            ("!open(tick) || missed->retired() ||", "!open(tick) ||"),
            ("missed->retired() || missed->tick() != Tick::Rejected", "missed->retired() || missed->tick() != Tick::Retired"),
            ("missed->last_tick() != 1 || control->tick() != Tick::Succeeded || control->last_tick() != tick",
             "control->tick() != Tick::Succeeded || control->last_tick() != tick"),
            ("control->last_tick() != tick ||", ""),
            ("world.find(70) == actor && world.alive(actor)", "true"),
        )

    def test_real_tick_guard_rejects_missed_completion_before_advancing(self):
        def check(source):
            self.assertEqual(body(source, "BehaviorTick BehaviorPlayer::tick()"), compact("""
                if (retired()) { return BehaviorTick::Retired; }
                const auto current = clock.begun();
                if (clock.completed() != last || current <= last || current > clock.scheduled()) {
                    return BehaviorTick::Rejected;
                }
                last = current;
                return BehaviorTick::Succeeded;
            """))

        self.assert_mutations(
            WORLD / "behavior_player.cpp", check,
            ("clock.completed() != last", "clock.completed() == last"),
            ("clock.completed() != last ||", ""),
            ("if (retired())", "if (false)"),
            ("return BehaviorTick::Retired;", "return BehaviorTick::Rejected;"),
            ("return BehaviorTick::Rejected;", "return BehaviorTick::Succeeded;"),
            ("const auto current = clock.begun();", "const auto current = clock.begun(); last = current;"),
        )

    def test_graph_failure_is_terminal_but_fresh_empty_session_recovers_from_time_refusal(self):
        def check(source):
            require_order(body(source, "inline bool refusal_and_fresh_session()"), """
                const auto product = fixture::cook(false);
                RuntimeConfig empty;
                empty.duration = 1;
                empty.workers = 2;
                auto invalid = empty;
                invalid.systems = {
                    { { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ 999 } }; } }, {}, {}, {} },
                };
                Standalone failed;
                if (!product || !failed.start_cooked_with_players(*product, std::move(invalid))) { return false; }
                const auto old = failed.player(70);
                if (!old || old->last_tick || failed.advance(1) || failed.running() || failed.player(70) ||
                    failed.world() || failed.outcome() || failed.advance(0) ||
                    failed.start_cooked_with_players(*product, empty) || failed.running()) { return false; }
                Standalone fresh;
                if (!fresh.start_cooked_with_players(*product, empty) || !fresh.world() || fresh.world()->alive(old->actor)) {
                    return false;
                }
                const auto actor = fresh.world()->find(70);
                const auto at = [&](FixedStep::Count tick) {
                    const auto state = fresh.outcome();
                    const auto player = fresh.player(70);
                    return state && state->scheduled == tick && state->completed == tick &&
                        !state->outstanding && !state->remainder && player && player->actor == actor &&
                        player->last_tick == tick && fresh.world()->alive(actor);
                };
                return at(0) && fresh.advance(0) && at(0) && fresh.advance(1) && at(1) &&
                    !fresh.advance((std::numeric_limits<FixedStep::Count>::max)()) && at(1) &&
                    fresh.advance(0) && at(1) && fresh.advance(1) && at(2);
            """)

        self.assert_mutations(
            FIXTURE, check,
            ("empty.duration = 1;", "empty.duration = 10;"),
            ("std::move(invalid)", "empty"),
            ("failed.advance(1) ||", "!failed.advance(1) ||"),
            ("failed.running() || failed.player(70)", "failed.running()"),
            ("failed.world() || failed.outcome() ||", ""),
            ("failed.start_cooked_with_players(*product, empty) ||", ""),
            ("fresh.start_cooked_with_players(*product, empty)", "fresh.start_cooked(*product, empty)"),
            ("|| fresh.world()->alive(old->actor)", ""),
            ("state->completed == tick &&", ""),
            ("player->actor == actor &&", ""),
            ("at(0) && fresh.advance(0) && at(0)", "at(0) && fresh.advance(0)"),
            ("!fresh.advance((std::numeric_limits<FixedStep::Count>::max)())", "!fresh.start_cooked_with_players(*product, empty)"),
            ("&& at(1) && fresh.advance(0) &&", "&& fresh.advance(0) &&"),
            ("fresh.advance(1) && at(2)", "true"),
        )

    def test_recovery_wrapper_requires_both_independently_executed_results(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_behavior_recovery_cases()"), compact("""
                namespace cases = egp::native_world_test::behavior_recovery_cases;
                const bool missed = cases::missed_completion();
                const bool recovery = cases::refusal_and_fresh_session();
                return missed && recovery;
            """))

        self.assert_mutations(
            FIXTURE, check,
            ("const bool missed = cases::missed_completion();", "const bool missed = true;"),
            ("const bool recovery = cases::refusal_and_fresh_session();", "const bool recovery = missed && cases::refusal_and_fresh_session();"),
            ("return missed && recovery;", "return missed || recovery;"),
        )


if __name__ == "__main__":
    unittest.main()
