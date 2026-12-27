"""Portable source controls for the positive native timer-switch fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "session_timer_switch_cases.h"
APPLY = "std::optional<TimerCheckpoint> apply("
EXERCISE = "inline bool exercise("


class SessionTimerSwitchCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original, replacement = compact(original), compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_exact_request_and_one_acknowledgement_across_aliases(self):
        def verify(source):
            apply = body(source, APPLY)
            require_order(
                apply,
                """const TimerSwitch request{ { 1, event }, world->find(event.owner), world->find(event.target),
                       marker, target_value, ComponentSwitch{ before }, enabled };
                   const auto alias = timers;
                   if (!world->alive(request.owner) || !world->alive(request.target) || !runtime.advance(duration) ||
                       timers.capture(runtime) || (bounded && alias.schedule(event.owner, event.target, 1, 8, 1))) {
                       return std::nullopt;
                   }""",
                """const auto result = before == enabled ? SwitchResult::Unchanged : SwitchResult::Changed;
                   if (alias.consume_switch(runtime, request) != result) { return std::nullopt; }""",
                """const auto saved = timers.capture(runtime);
                   if (!saved || saved->world() != expected || saved->timers() != TimerSnapshot{ 1, duration, event.id, {} } ||
                       runtime.world() != world || world->find(event.owner) != request.owner ||
                       world->find(event.target) != request.target ||
                       timers.consume_switch(runtime, request) != SwitchResult::Rejected) {
                       return std::nullopt;
                   }""",
                """const auto replay = alias.capture(runtime);
                   if (!replay || replay->world() != expected || replay->timers() != saved->timers()) {
                       return std::nullopt;
                   }""",
            )
            self.assertEqual(apply.count(".consume_switch("), 2)

        self.check_mutations(
            verify,
            ("{ 1, event }, world->find(event.owner)", "{ 2, event }, world->find(event.owner)"),
            ("world->find(event.owner), world->find(event.target)", "world->find(event.target), world->find(event.target)"),
            ("marker, target_value, ComponentSwitch{ before }, enabled", "marker, peer_value, ComponentSwitch{ before }, enabled"),
            ("marker, target_value, ComponentSwitch{ before }, enabled", "marker, target_value, ComponentSwitch{ enabled }, enabled"),
            ("!world->alive(request.target) ||", ""),
            ("timers.capture(runtime) || (bounded", "(bounded"),
            ("(bounded && alias.schedule(event.owner, event.target, 1, 8, 1))", "false"),
            ("before == enabled ? SwitchResult::Unchanged : SwitchResult::Changed", "SwitchResult::Changed"),
            ("if (alias.consume_switch(runtime, request) != result)", "if (timers.consume_switch(runtime, request) != result)"),
            ("const auto saved = timers.capture(runtime);", "alias.consume_switch(runtime, request); const auto saved = timers.capture(runtime);"),
            ("saved->timers() != TimerSnapshot{ 1, duration, event.id, {} }", "saved->timers().completed != 1"),
            ("world->find(event.target) != request.target ||", ""),
            ("timers.consume_switch(runtime, request) != SwitchResult::Rejected", "timers.consume_switch(runtime, request) != result"),
            ("const auto replay = alias.capture(runtime);", "const auto replay = saved;"),
            ("|| replay->timers() != saved->timers()", ""),
        )

    def test_bounded_slot_is_reusable_before_drain_and_never_redelivers(self):
        def verify(source):
            require_order(
                body(source, APPLY),
                "const auto replay = alias.capture(runtime);",
                """if (bounded && (timers.schedule(event.owner, event.target, 1, 8, 1) != event.id + 1 ||
                                   alias.schedule(event.owner, event.target, 1, 9, 1) || !alias.cancel(event.id + 1))) {
                       return std::nullopt;
                   }
                   if (!silent(timers) || !silent(alias)) { return std::nullopt; }
                   return saved;""",
            )
            apply = body(source, APPLY)
            self.assertEqual(apply.count("silent("), 2)
            self.assertNotIn("take_due(", apply)

        self.check_mutations(
            verify,
            ("if (bounded && (timers.schedule", "if ((timers.schedule"),
            ("!= event.id + 1 ||", "== 0 ||"),
            ("alias.schedule(event.owner, event.target, 1, 9, 1) ||", ""),
            ("|| !alias.cancel(event.id + 1)", ""),
            ("if (bounded && (timers.schedule", "silent(timers); if (bounded && (timers.schedule"),
            ("if (bounded && (timers.schedule", "timers.take_due(); if (bounded && (timers.schedule"),
            (" || !silent(alias)", ""),
            ("return saved;", "return alias.capture(runtime);"),
        )

    def test_donor_and_fresh_receiver_conserve_identity_and_peer(self):
        def verify(source):
            require_order(
                source,
                'inline const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };',
                "inline constexpr StableId peer_value = 101;",
                "inline constexpr StableId target_value = 212;",
            )
            require_order(
                body(source, EXERCISE),
                """config.components = {
                       { *owner, marker.id, peer_value, ComponentSwitch{ !before } },
                       { *target, marker.id, target_value, ComponentSwitch{ before } },
                   };
                   if (!donor.start(draft, standalone_cases::root_key, config) || !donor.world()) { return false; }
                   auto timers = bounded ? RuntimeTimers::attach_bounded(donor, 1) : RuntimeTimers::attach(donor);
                   const TimerEvent event{ 1, *owner, *target, 1, 7 };
                   if (!timers || timers->schedule(*owner, *target, event.version, event.cause, 1) != event.id) {
                       return false;
                   }""",
                """const auto pending = timers->capture(donor);
                   const ComponentSnapshot initial{ { marker, {
                       { *owner, peer_value, ComponentSwitch{ !before } },
                       { *target, target_value, ComponentSwitch{ before } },
                   } } };
                   if (!pending || pending->world().tick != 0 || pending->world().components != initial ||
                       pending->timers() != TimerSnapshot{ 0, duration, event.id, { { event, duration } } }) {
                       return false;
                   }""",
                """auto expected = pending->world();
                   expected.tick = 1;
                   expected.components.front().rows.back().activation = ComponentSwitch{ enabled };
                   const auto original = donor.world()->find(*target);
                   const auto live = apply(donor, *timers, event, expected, before, enabled, bounded);
                   donor.stop();
                   if (!live || !standalone_cases::closed(donor)) { return false; }""",
                """auto clock = FixedStep::from_completed(duration, 1, 0);
                   auto fork = bounded ? RuntimeTimers::restore_bounded(types, *pending, clock, workers, {}, 1) :
                                         RuntimeTimers::restore(types, *pending, clock, workers, {});
                   if (!fork || !fork->runtime || clock || !fork->runtime->world() ||
                       fork->runtime->world()->alive(original)) { return false; }""",
                """const auto fresh = fork->runtime->world()->find(*target);
                   const auto peer = fork->runtime->world()->find(*owner);
                   const auto *store = fork->runtime->components();
                   if (!store || fresh.epoch == original.epoch || store->activation(fresh, marker.id) != ComponentSwitch{ before }) {
                       return false;
                   }""",
                """const auto settled = apply(*fork->runtime, fork->timers, event, expected, before, enabled, bounded);
                   if (!settled || settled->world() != live->world() || settled->timers() != live->timers() ||
                       fork->runtime->components() != store || store->activation(fresh, marker.id) != ComponentSwitch{ enabled } ||
                       store->find(fresh, marker.id) != ComponentValue{ target_value } ||
                       store->activation(peer, marker.id) != ComponentSwitch{ !before } ||
                       store->find(peer, marker.id) != ComponentValue{ peer_value }) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("StableId target_value = 212;", "StableId target_value = peer_value;"),
            ("RuntimeTimers::attach_bounded(donor, 1)", "RuntimeTimers::attach(donor)"),
            (" : RuntimeTimers::attach(donor);", " : RuntimeTimers::attach_bounded(donor, 1);"),
            ("pending->world().components != initial ||", ""),
            ("TimerSnapshot{ 0, duration, event.id, { { event, duration } } }", "TimerSnapshot{ 0, duration, event.id, {} }"),
            ("expected.components.front().rows.back()", "expected.components.front().rows.front()"),
            ("donor.stop();", ""),
            ("RuntimeTimers::restore_bounded(types, *pending, clock, workers, {}, 1)", "RuntimeTimers::restore_bounded(types, *live, clock, workers, {}, 1)"),
            ("RuntimeTimers::restore(types, *pending, clock, workers, {})", "RuntimeTimers::restore(types, *live, clock, workers, {})"),
            ("|| fork->runtime->world()->alive(original)", ""),
            ("fresh.epoch == original.epoch ||", ""),
            ("store->activation(fresh, marker.id) != ComponentSwitch{ before }", "store->activation(fresh, marker.id) != ComponentSwitch{ enabled }"),
            ("settled->world() != live->world() ||", ""),
            ("store->find(fresh, marker.id) != ComponentValue{ target_value } ||", ""),
            ("store->activation(peer, marker.id) != ComponentSwitch{ !before } ||", ""),
            ("store->find(peer, marker.id) != ComponentValue{ peer_value }", "false"),
        )

    def test_settled_checkpoint_reopens_after_fork_release_and_stays_silent(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """fork.reset();
                   auto tail = session_timer_cases::restore(types, *settled, workers);
                   if (!tail || !tail->runtime->world() || tail->runtime->world()->alive(fresh) ||
                       !silent(tail->timers) || !tail->runtime->advance(duration) || !silent(tail->timers)) {
                       return false;
                   }
                   expected.tick = 2;
                   const auto final = tail->timers.capture(*tail->runtime);
                   return final && final->world() == expected && final->timers() == TimerSnapshot{ 2, duration, event.id, {} };""",
            )

        self.check_mutations(
            verify,
            ("fork.reset();", ""),
            ("restore(types, *settled, workers)", "restore(types, *pending, workers)"),
            ("tail->runtime->world()->alive(fresh) ||", ""),
            ("!silent(tail->timers) ||", ""),
            ("|| !silent(tail->timers))", ")"),
            ("!tail->runtime->advance(duration)", "!tail->runtime->advance(0)"),
            ("final->world() == expected &&", ""),
            ("TimerSnapshot{ 2, duration, event.id, {} }", "TimerSnapshot{ 2, duration, event.id + 1, {} }"),
        )

    def test_both_worker_counts_require_three_independent_branches(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool run(std::size_t workers)"),
                compact("""const bool disable = exercise(workers, true, false, true);
                           const bool enable = exercise(workers, false, true, false);
                           const bool unchanged = exercise(workers, false, false, true);
                           return disable && enable && unchanged;"""),
            )
            self.assertEqual(
                body(source, "inline bool run_session_timer_switch_cases()"),
                compact("""const bool serial = egp::native_world_test::session_timer_switch_cases::run(1);
                           const bool parallel = egp::native_world_test::session_timer_switch_cases::run(2);
                           return serial && parallel;"""),
            )

        self.check_mutations(
            verify,
            ("exercise(workers, true, false, true)", "exercise(workers, true, false, false)"),
            ("exercise(workers, false, true, false)", "exercise(workers, false, true, true)"),
            ("exercise(workers, false, false, true)", "exercise(workers, true, false, true)"),
            ("const bool enable = exercise", "const bool enable = disable && exercise"),
            ("return disable && enable && unchanged;", "return disable && enable;"),
            ("session_timer_switch_cases::run(2)", "session_timer_switch_cases::run(1)"),
            ("const bool parallel = egp::", "const bool parallel = serial && egp::"),
            ("return serial && parallel;", "return serial;"),
        )


if __name__ == "__main__":
    unittest.main()
