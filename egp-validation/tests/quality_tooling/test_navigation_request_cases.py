"""Portable source mutations for the native navigation cell-loss and restore case."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "navigation_request_cases.h"
CASE = "inline bool disconnect_and_restore()"


class NavigationRequestCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                original, replacement = compact(old), compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_real_two_cell_publication_and_completed_tick_fork(self):
        def check(source):
            self.assertEqual(body(source, "inline bool query_is("), compact("""
                const auto query = ticket.query();
                return query && query->actor == actor && query->target == target && actor != target &&
                    query->tick == 1 && query->start == Vec3{ 2, 3, 0 } && query->goal == Vec3{ 2, 3, 0 };
            """))
            require_order(body(source, CASE), """
                const Key root{ cells::instance, { Placement{ 1 } }, Object{ 1 } };
                const Key agent{ cells::instance, { Placement{ 1 } }, Object{ 2 } };
            """, """
                const History history(Draft(std::move(scene), cells::west_root));
                const auto product = cook_entry(history, CookSelection(history, history.revision(), pin, cells::instance,
                    root, cells::west_root, { { root, cells::west_root }, { agent, cells::west_child } }));
                TypeRegistry types;
                FixedStep clock(10, 1);
                LevelTransition levels(types, clock);
                if (!product || !types.freeze()) { return false; }
                const auto launch = levels.prepare(history.current(), { cells::west, cells::east });
                if (!launch || !levels.publish(launch) || !levels.world() || !levels.cells()) { return false; }
                auto &world = *levels.world();
                auto &controller = *levels.cells();
                const auto actor = world.find(cells::west_child);
                const auto target = world.find(cells::east_child);
                auto player = BehaviorSequence::bind(world, clock, *product, actor, agent, 1, target);
                NavigationRequest requests(levels);
                const SequenceTrace entered{ 1, Event::Entered, "start", 0 };
                if (!player || !clock.advance(10) || clock.begin_tick() != 1 || player->tick() != Status::Running ||
                    !clock.complete_tick(1) || !trace_is(*player, { entered })) { return false; }
                const auto state = BehaviorSequenceState::capture(*player);
                const auto saved = levels.capture_resume();
                const auto q1 = requests.issue(actor, target);
                if (!state || !saved || state->tick() != 1 || saved->tick() != 1 || !q1 || !query_is(*q1, actor, target) ||
                    !requests.pending() || requests.issue(actor, target) || !clock.advance(10) || clock.begin_tick() != 2 ||
                    requests.finish(*q1) != Finish::Blocked || !requests.pending()) { return false; }
            """)

        self.assert_mutations(
            check,
            ("{ cells::west, cells::east }", "{ cells::west }"),
            ("!levels.publish(launch) ||", ""),
            ("const auto target = world.find(cells::east_child);", "const auto target = world.find(cells::west_child);"),
            ("query->actor == actor && query->target == target &&", ""),
            ("actor != target &&", ""),
            ("!clock.complete_tick(1) ||", ""),
            ("saved->tick() != 1 ||", ""),
            ("!requests.pending() || requests.issue(actor, target) ||", "!requests.pending() ||"),
            ("requests.finish(*q1) != Finish::Blocked", "requests.finish(*q1) != Finish::Stale"),
        )

    def test_original_slot_reconciles_only_once_and_reload_cannot_revive_it(self):
        def check(source):
            require_order(body(source, CASE), """
                const SequenceTrace cancelled{ 2, Event::Cancelled, "start", 0 };
                if (!controller.deactivate(cells::east) || controller.member(cells::east_child) || world.alive(target) ||
                    !world.alive(actor) || !requests.reconcile() || requests.reconcile() || requests.pending() ||
                    requests.finish(*q1) != Finish::Stale || player->tick() != Status::Cancelled ||
                    !clock.complete_tick(2) || player->cancel() || BehaviorSequenceState::capture(*player) ||
                    !trace_is(*player, { entered, cancelled })) { return false; }
                const auto reload = controller.prepare(cells::east);
                if (!reload || !controller.activate(reload)) { return false; }
                const auto replacement = world.find(cells::east_child);
                auto restored_clock = FixedStep::from_completed(10, 1, saved->tick());
                if (!restored_clock || !world.alive(replacement) || replacement.epoch != target.epoch ||
                    world.alive(target) || world.find(cells::west_child) != actor || requests.issue(actor, target) ||
                    requests.finish(*q1) != Finish::Stale || requests.pending() || !query_is(*q1, actor, target) ||
                    state->resume(world, *restored_clock, *product, actor, agent, replacement) ||
                    !clock.advance(10) || clock.begin_tick() != 3 || player->tick() != Status::Rejected ||
                    !clock.complete_tick(3) || player->status() != Status::Cancelled || !trace_is(*player, { entered, cancelled })) {
                    return false;
                }
            """)

        self.assert_mutations(
            check,
            ("!controller.deactivate(cells::east) ||", ""),
            ("!requests.reconcile() ||", ""),
            ("|| requests.reconcile() ||", "||"),
            ("requests.pending() || requests.finish(*q1) != Finish::Stale || player->tick()", "player->tick()"),
            ("player->tick() != Status::Cancelled", "player->tick() != Status::Succeeded"),
            ("BehaviorSequenceState::capture(*player) || !trace_is", "!trace_is"),
            ("!controller.activate(reload)", "false"),
            ("replacement.epoch != target.epoch ||", ""),
            ("requests.finish(*q1) != Finish::Stale || requests.pending() || !query_is(*q1, actor, target)",
             "!query_is(*q1, actor, target)"),
            ("state->resume(world, *restored_clock, *product, actor, agent, replacement) ||", ""),
        )

    def test_fresh_restore_reacquires_both_handles_and_stale_q1_preserves_q2(self):
        def check(source):
            require_order(body(source, CASE), """
                LevelTransition restored(types, *restored_clock);
                const auto ticket = restored.prepare_resume(*saved);
                if (!ticket || !restored.publish(ticket) || !restored.world() || !restored.cells()) { return false; }
                const auto &fresh = *restored.world();
                const auto next_actor = fresh.find(cells::west_child);
                const auto next_target = fresh.find(cells::east_child);
                NavigationRequest next(restored);
                if (fresh.epoch() <= world.epoch() || fresh.alive(actor) || fresh.alive(target) || fresh.alive(replacement) ||
                    !restored.cells()->active(cells::west) || !restored.cells()->active(cells::east) ||
                    next.pending() || next.issue(actor, next_target) || next.issue(next_actor, target) ||
                    state->resume(fresh, *restored_clock, *product, next_actor, agent, target)) { return false; }
                auto resumed = state->resume(fresh, *restored_clock, *product, next_actor, agent, next_target);
                if (!resumed || resumed->status() != Status::Running || resumed->actor() != next_actor) { return false; }
                const auto q2 = next.issue(next_actor, next_target);
                if (!q2 || !query_is(*q2, next_actor, next_target) || next.finish(*q1) != Finish::Stale ||
                    next.cancel(*q1) || next.finish(*q1) != Finish::Stale || !next.pending() ||
                    !trace_is(*resumed, { entered }) || !restored_clock->advance(10) || restored_clock->begin_tick() != 2 ||
                    next.reconcile() || resumed->tick() != Status::Succeeded || !restored_clock->complete_tick(2)) {
                    return false;
                }
                return next.cancel(*q2) && !next.pending() && next.finish(*q2) == Finish::Stale &&
                    !next.cancel(*q2) && !resumed->cancel() && resumed->tick() == Status::Rejected &&
                    trace_is(*resumed, { entered, { 2, Event::Entered, "leaf", 1 },
                        { 2, Event::Succeeded, "leaf", 1 }, { 2, Event::Succeeded, "start", 0 } });
            """)

        self.assert_mutations(
            check,
            ("restored.prepare_resume(*saved)", "restored.prepare(history.current(), { cells::west, cells::east })"),
            ("fresh.epoch() <= world.epoch() ||", ""),
            ("fresh.alive(actor) ||", ""),
            ("fresh.alive(target) ||", ""),
            ("fresh.alive(replacement) ||", ""),
            ("!restored.cells()->active(cells::east) ||", ""),
            ("next.issue(actor, next_target) ||", ""),
            ("next.issue(next_actor, target) ||", ""),
            ("resumed->actor() != next_actor", "false"),
            ("next.issue(next_actor, next_target);", "next.issue(next_actor, target);"),
            ("!query_is(*q2, next_actor, next_target) || next.finish(*q1) != Finish::Stale ||",
             "!query_is(*q2, next_actor, next_target) ||"),
            ("next.cancel(*q1) ||", ""),
            ("next.finish(*q1) != Finish::Stale || !next.pending() ||", "!next.pending() ||"),
            ("|| !next.pending() || !trace_is(*resumed, { entered })", "|| !trace_is(*resumed, { entered })"),
            ("!restored_clock->complete_tick(2)", "false"),
            ("return next.cancel(*q2) &&", "return"),
            ("next.finish(*q2) == Finish::Stale &&", ""),
            ('{ 2, Event::Succeeded, "leaf", 1 },', ""),
        )

    def test_same_slot_reserves_three_identical_queries_and_cancels_only_matching_loss(self):
        def check(source):
            signature = "inline bool same_slot(TypeRegistry &types, FixedStep &clock, const LevelResume &saved)"
            self.assertEqual(body(source, signature), compact("""
                LevelTransition fork(types, clock);
                const auto launch = fork.prepare_resume(saved);
                if (!launch || !fork.publish(launch) || !fork.world() || !fork.cells()) { return false; }
                const auto &world = *fork.world();
                const auto actor = world.find(cells::west_child);
                const auto east_target = world.find(cells::east_child);
                NavigationRequest slot(fork);
                const auto first = slot.issue(actor, east_target);
                if (!first || !query_is(*first, actor, east_target) || !slot.pending() ||
                    slot.finish(*first) != Finish::Completed || slot.pending()) { return false; }
                const auto second = slot.issue(actor, east_target);
                if (!second || !query_is(*second, actor, east_target) || !query_is(*first, actor, east_target) ||
                    slot.finish(*first) != Finish::Stale || !slot.pending() || slot.cancel(*first) || !slot.pending() ||
                    slot.finish(*second) != Finish::Completed || slot.pending() || slot.finish(*second) != Finish::Stale) {
                    return false;
                }
                const auto lost = slot.issue(actor, east_target);
                return lost && query_is(*lost, actor, east_target) && slot.pending() && fork.cells()->deactivate(cells::east) &&
                    !world.alive(east_target) && !fork.cells()->member(cells::east_child) && world.alive(actor) &&
                    slot.finish(*second) == Finish::Stale && slot.pending() && !slot.cancel(*second) && slot.pending() &&
                    slot.finish(*lost) == Finish::Cancelled && !slot.pending() && !slot.reconcile() &&
                    slot.finish(*lost) == Finish::Stale && !slot.cancel(*lost) &&
                    clock.begun() == 1 && clock.completed() == 1 && !clock.outstanding();
            """))
            require_order(body(source, CASE),
                          'player->status() != Status::Cancelled || !trace_is(*player, { entered, cancelled })) { return false; }',
                          "if (!same_slot(types, *restored_clock, *saved)) { return false; }",
                          "LevelTransition restored(types, *restored_clock);")

        self.assert_mutations(
            check,
            ("!fork.publish(launch) ||", ""),
            ("const auto second = slot.issue(actor, east_target);", "const auto second = first;"),
            ("const auto lost = slot.issue(actor, east_target);", "const auto lost = slot.issue(actor, actor);"),
            ("!query_is(*first, actor, east_target) || !slot.pending()", "!slot.pending()"),
            ("!query_is(*second, actor, east_target) ||", ""),
            ("slot.finish(*first) != Finish::Completed ||", ""),
            ("slot.finish(*first) != Finish::Completed || slot.pending()", "slot.finish(*first) != Finish::Completed"),
            ("slot.finish(*first) != Finish::Stale ||", ""),
            ("slot.finish(*first) != Finish::Stale || !slot.pending() ||", "slot.finish(*first) != Finish::Stale ||"),
            ("slot.cancel(*first) || !slot.pending() ||", "slot.cancel(*first) ||"),
            ("slot.cancel(*first) ||", ""),
            ("slot.finish(*second) != Finish::Completed", "slot.finish(*second) != Finish::Stale"),
            ("slot.finish(*second) != Finish::Completed || slot.pending() ||", "slot.finish(*second) != Finish::Completed ||"),
            ("|| slot.finish(*second) != Finish::Stale", ""),
            ("fork.cells()->deactivate(cells::east) &&", ""),
            ("slot.finish(*second) == Finish::Stale && slot.pending() &&", "slot.finish(*second) == Finish::Stale &&"),
            ("slot.finish(*second) == Finish::Stale &&", ""),
            ("!slot.cancel(*second) && slot.pending() &&", "!slot.cancel(*second) &&"),
            ("!slot.cancel(*second) &&", ""),
            ("slot.finish(*lost) == Finish::Cancelled", "slot.finish(*lost) == Finish::Stale"),
            ("slot.finish(*lost) == Finish::Cancelled && !slot.pending()", "slot.finish(*lost) == Finish::Cancelled"),
            ("slot.finish(*lost) == Finish::Stale && !slot.cancel(*lost) &&", ""),
            ("clock.begun() == 1 && clock.completed() == 1", "clock.completed() == 1"),
            ("if (!same_slot(types, *restored_clock, *saved)) { return false; }",
             "same_slot(types, *restored_clock, *saved);"),
            ("if (!same_slot(types, *restored_clock, *saved)) { return false; }",
             "if (!same_slot(types, *restored_clock, *saved)) { return true; }"),
        )

    def test_wrapper_cannot_ignore_lifecycle_case_failure(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_navigation_request_cases()"), compact(r"""
                if (!egp::native_world_test::navigation_request_cases::disconnect_and_restore()) {
                    std::cerr << "native_world navigation request: cell loss, cancellation or restored ticket mismatch\n";
                    return false;
                }
                return true;
            """))

        self.assert_mutations(
            check,
            ("!egp::native_world_test::navigation_request_cases::disconnect_and_restore()", "false"),
            ('mismatch\\n"; return false;', 'mismatch\\n"; return true;'),
        )


if __name__ == "__main__":
    unittest.main()
