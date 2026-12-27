"""Source controls for the scheduled player-action consumer fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/player_action_cases.h"


class PlayerActionCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.handoff = body(cls.source, "bool handoff()")
        cls.retired = body(cls.source, "bool retired_target()")

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_three_live_bindings_cannot_consume_the_same_reservation(self):
        def verify(source):
            require_order(
                source, "const auto old = actions.queue_enabled(player, a, f::marker.id, false);",
                "!player->publish(b) || player->resolve(a) || !levels.world() || "
                "levels.world()->alive(donor->handles[1]) || actions.queue_enabled(player, a, f::marker.id, false)",
                "std::shared_ptr<PlayerTravel> back = player->bind_next(b, *from); "
                "std::shared_ptr<PlayerTravel> peer = player->bind_next(b, *from);",
                "const auto actor = player->resolve(b);",
                "actor->handle != levels.world()->find(120)",
                "const auto sibling = peer->resolve(b); const auto successor = back->resolve(b);",
                "sibling->handle != actor->handle || successor->handle != actor->handle",
                "const auto receipt = actions.queue_enabled(player, b, f::marker.id, false);",
                "if (!receipt || actions.queue_enabled(back, b, f::marker.id, true) || "
                "actions.queue_enabled(peer, b, f::marker.id, false) || !clock.advance(5)",
                "actions.run(player, *receipt, clock, scheduler, jobs) != Result::NotDue || "
                "clock.remainder() != 5 || calls || levels.capture() != expected || !clock.advance(5)",
                "const auto staged = back->prepare(reverse, source->nodes[1], { f::cell });",
                "if (!staged || actions.run(player, *receipt, clock, scheduler, jobs) != Result::Blocked || "
                "!back->cancel(staged) || actions.run(player, *old, clock, scheduler, jobs) != Result::Stale || "
                "actions.run(peer, *receipt, clock, scheduler, jobs) != Result::Stale || "
                "actions.queue_enabled(peer, b, f::marker.id, false) || calls || clock.begun() || clock.completed() || "
                "clock.outstanding() != 1 || levels.capture() != expected",
            )

        self.reject_edits(
            self.handoff, verify,
            ("peer = player->bind_next(b, *from);", "peer = back;"),
            ("successor->handle != actor->handle", "successor->handle == actor->handle"),
            ("actions.queue_enabled(back, b, f::marker.id, true) ||", ""),
            ("Result::NotDue", "Result::Blocked"),
            ("Result::Blocked", "Result::Stale"),
            ("!back->cancel(staged) ||", ""),
            ("actions.run(player, *old, clock, scheduler, jobs) != Result::Stale ||", ""),
            ("actions.run(peer, *receipt, clock, scheduler, jobs) != Result::Stale ||", ""),
            ("clock.outstanding() != 1 || levels.capture() != expected", "clock.outstanding() != 1"),
        )

    def test_changed_and_unchanged_each_run_one_real_job(self):
        def verify(source):
            require_order(
                source, "unsigned calls = 0; Scheduler scheduler(2);",
                "const std::vector<Job> jobs{ { Phase::Simulate, 1, [&calls, rows = expected.records](const Snapshot &view) { "
                "++calls; return view == rows ? Commands{} : Commands{ Destroy{ 999 } }; } }, };",
                "expected.tick = 1; expected.components.front().rows.front().activation = ComponentSwitch{ false };",
                "actions.run(player, *receipt, clock, scheduler, jobs) != Result::Changed || calls != 1 || "
                "clock.completed() != 1 || clock.outstanding() || levels.capture() != expected || "
                "actions.run(player, *receipt, clock, scheduler, jobs) != Result::Stale",
                "const auto abandoned = actions.queue_enabled(peer, b, f::marker.id, true);",
                "if (!abandoned || actions.queue_enabled(back, b, f::marker.id, false))",
                "peer.reset(); const auto again = actions.queue_enabled(back, b, f::marker.id, false);",
                "if (!again || !clock.advance(10) || actions.run(back, *abandoned, clock, scheduler, jobs) != Result::Stale || "
                "calls != 1 || levels.capture() != expected || "
                "actions.run(back, *again, clock, scheduler, jobs) != Result::Unchanged",
                "expected.tick = 2;",
                "calls != 2 || clock.completed() != 2 || levels.capture() != expected || !levels.world()->alive(actor->handle)",
            )

        self.reject_edits(
            self.handoff, verify,
            ("return view == rows ? Commands{} : Commands{ Destroy{ 999 } };", "return Commands{};"),
            ("Result::Changed", "Result::Unchanged"),
            ("calls != 1 || clock.completed() != 1", "clock.completed() != 1"),
            ("actions.run(player, *receipt, clock, scheduler, jobs) != Result::Stale", "false"),
            ("peer.reset();", ""),
            ("actions.run(back, *abandoned, clock, scheduler, jobs) != Result::Stale ||", ""),
            ("Result::Unchanged", "Result::Changed"),
            ("calls != 2 || clock.completed() != 2", "clock.completed() != 2"),
        )

    def test_stale_receipt_and_scheduler_failure_do_not_mutate_replacement(self):
        def verify(source):
            require_order(
                source,
                "const auto c = back->prepare(reverse, source->nodes[1], { f::cell });",
                "if (!c || c == a || c == b || !back->publish(c))",
                "const auto home = back->resolve(c);",
                "const auto enable = actions.queue_enabled(back, c, f::marker.id, true);",
                "return store && store->activation(home->handle, f::marker.id) == ComponentSwitch{ false } && "
                "store->find(home->handle, f::marker.id) == ComponentValue{ StableId{ 212 } };",
                "const std::vector<Job> invalid{ { Phase::Simulate, 1, [&calls](const Snapshot &) { "
                "++calls; return Commands{ Destroy{ 999 } }; } }, };",
            )
            self.assertTrue(source.endswith(compact("""
                return home && home->id == 70 && home->handle != donor->handles[1] && home->handle.epoch == c &&
                    home->player.key == 501 && home->player.value == -37 && enable && disabled() && clock.advance(10) &&
                    actions.run(back, *old, clock, scheduler, invalid) == Result::Stale && calls == 2 &&
                    actions.run(back, *enable, clock, scheduler, invalid) == Result::Failed && calls == 3 && disabled() &&
                    clock.begun() == 3 && clock.completed() == 2 && clock.outstanding() == 1 && !levels.capture() &&
                    actions.run(back, *enable, clock, scheduler, invalid) == Result::Failed && calls == 3 &&
                    !actions.queue_enabled(back, c, f::marker.id, true) && disabled() && clock.completed() == 2;
            """)))

        self.reject_edits(
            self.handoff, verify,
            ("home->handle != donor->handles[1] &&", ""),
            ("store->activation(home->handle, f::marker.id) == ComponentSwitch{ false }", "true"),
            ("ComponentValue{ StableId{ 212 } }", "ComponentValue{ StableId{ 202 } }"),
            ("actions.run(back, *old, clock, scheduler, invalid) == Result::Stale && calls == 2 &&", ""),
            ("Result::Failed && calls == 3 && disabled()", "Result::Changed && calls == 3"),
            ("clock.begun() == 3 && clock.completed() == 2", "clock.completed() == 3"),
            ("actions.run(back, *enable, clock, scheduler, invalid) == Result::Failed && calls == 3 && "
             "!actions.queue_enabled", "!actions.queue_enabled"),
        )

    def test_retired_recipient_completes_tick_without_retargeting(self):
        def verify(source):
            require_order(
                source, "const auto receipt = actions.queue_enabled(player, donor->ticket, f::marker.id, true);",
                "const auto sibling = levels.world()->find(20);",
                "const std::vector<Job> remove{ { Phase::Simulate, 1, [](const Snapshot &) { "
                "return Commands{ Destroy{ 70 } }; } }, };",
            )
            self.assertTrue(source.endswith(compact("""
                return player && receipt && clock.advance(10) &&
                    actions.run(player, *receipt, clock, scheduler, remove) == Result::Rejected &&
                    clock.completed() == 1 && !clock.outstanding() && !levels.world()->alive(donor->handles[1]) &&
                    !player->resolve(donor->ticket) && levels.world()->alive(sibling) &&
                    levels.components()->activation(sibling, f::marker.id) == ComponentSwitch{ false } &&
                    actions.run(player, *receipt, clock, scheduler, remove) == Result::Stale;
            """)))

        self.reject_edits(
            self.retired, verify,
            ("Destroy{ 70 }", "Destroy{ 20 }"),
            ("Result::Rejected", "Result::Failed"),
            ("clock.completed() == 1 && !clock.outstanding() &&", ""),
            ("levels.components()->activation(sibling, f::marker.id) == ComponentSwitch{ false } &&", ""),
            ("== Result::Stale;", "== Result::Rejected;"),
        )

    def test_all_five_cases_are_exception_isolated_and_mandatory(self):
        cases = (
            ("handoff", "cases::handoff"),
            ("retired", "cases::retired_target"),
            ("lifetime", "::run_player_action_lifetime_cases"),
            ("schedule", "::run_player_action_schedule_cases"),
            ("replacement", "::run_player_action_replacement_cases"),
        )
        headers = (
            '#include "player_action_lifetime_cases.h"',
            '#include "player_action_schedule_cases.h"',
            '#include "player_action_replacement_cases.h"',
        )
        names = [name for name, _ in cases]
        result = f"return {' && '.join(names)};"
        calls = [f"const bool {name} = run({function});" for name, function in cases]
        catcher = "catch (...) { return false; }"

        def verify(source):
            for header in headers:
                self.assertEqual(source.count(compact(header)), 1)
            require_order(source, *headers)
            self.assertEqual(body(source, "bool run_player_action_cases()"), compact(
                "namespace cases = egp::native_world_test::player_action_cases; "
                f"const auto run = [](bool (*check)()) {{ try {{ return check(); }} {catcher} }}; "
                + " ".join(calls) + result
            ))

        mutations = [(header, "") for header in headers]
        mutations.extend((
            (catcher, "catch (...) { return true; }"),
            (catcher, "catch (...) { throw; }"),
            (calls[2], "const bool lifetime = run(::run_player_action_schedule_cases);"),
            (headers[-1], f"{headers[-1]}\n{headers[-1]}"),
            (" ".join(calls[-2:]), " ".join(reversed(calls[-2:]))),
        ))
        for index, ((name, function), call) in enumerate(zip(cases, calls, strict=True)):
            mutations.extend((
                (call, f"const bool {name} = true;"),
                (call, ""),
                (call, f"{call} {call}"),
                (call, f"const bool {name} = {function}();"),
                (result, f"return {' && '.join(other for other in names if other != name)};"),
            ))
            if index:
                mutations.append((call, f"const bool {name} = {names[index - 1]} && run({function});"))
        self.reject_edits(self.source, verify, *mutations)
