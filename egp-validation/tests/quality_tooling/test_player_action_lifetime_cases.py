"""Portable source controls for the three player action lifetime scenarios."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "player_action_lifetime_cases.h"


def exercise(source):
    return body(source, "inline bool exercise(Scenario scenario)")


def check_identity(source):
    case = exercise(source)
    require_order(
        case,
        "const auto ticket = predecessor->prepare(outward, target->nodes[1], { f::cell });",
        "if (!ticket || !predecessor->publish(ticket) || !levels.world() || !levels.components()) { return false; }",
        "std::shared_ptr<PlayerTravel> peer = predecessor->bind_next(ticket, *from);",
        "const auto actor = levels.world()->find(120);",
        """
        const auto resolves = [&](const PlayerTravel &owner) {
            const auto live = owner.resolve(ticket);
            return live && live->id == 120 && live->handle == actor && live->player.key == 501 &&
                    live->player.value == -37 && levels.world()->alive(actor);
        };
        """,
        "if (!peer || !resolves(*predecessor) || !resolves(*peer) ||",
        """
        const auto intact = [&] {
            return ready(clock, expected->tick) && levels.capture() == expected && resolves(*peer) &&
                    observed.size() == 2 * expected->tick;
        };
        """,
        """
        const auto delivered = [&] {
            ++expected->tick;
            expected->components[0].rows.front().activation = ComponentSwitch{ false };
            return clock.completed() == expected->tick && clock.begun() == expected->tick && !clock.outstanding() &&
                    levels.capture() == expected && resolves(*peer) && observed.size() == 2 * expected->tick &&
        """,
    )
    require_order(
        body(source, "inline bool ready("),
        """
        return clock.valid() && clock.duration() == 10 && !clock.paused() &&
                clock.begun() == completed && clock.completed() == completed &&
                clock.scheduled() == completed + 1 && clock.outstanding() == 1 && !clock.remainder();
        """,
    )


def check_copy(source):
    require_order(
        exercise(source),
        """
        const std::weak_ptr<PlayerTravel> prior = predecessor;
        if (scenario == Scenario::CopiedSuccessor) {
            std::shared_ptr<PlayerTravel> issuer = predecessor->bind_next(ticket, *from);
            const auto receipt = actions.queue_enabled(issuer, ticket, f::marker.id, false);
            if (!issuer || !receipt) {
                return false;
            }
            const auto copy = issuer;
            issuer.reset();
            predecessor.reset();
            FixedStep unrelated(10, 1);
            if (!prior.expired() || !resolves(*copy) || !clock.advance(10) || !unrelated.advance(10) ||
                    !ready(unrelated, 0) || !intact() || actions.queue_enabled(peer, ticket, f::marker.id, true) ||
                    actions.queue_enabled(peer, ticket, f::link.id, false) ||
                    actions.run(peer, *receipt, clock, scheduler, jobs) != Result::Stale ||
                    actions.run(copy, *receipt, unrelated, scheduler, jobs) != Result::Blocked ||
                    actions.run(copy, *receipt, clock, scheduler, {}) != Result::Blocked ||
                    !ready(unrelated, 0) || !intact()) {
                return false;
            }
            return actions.run(copy, *receipt, clock, scheduler, jobs) == Result::Changed &&
                    actions.run(copy, *receipt, clock, scheduler, jobs) == Result::Stale &&
                    ready(unrelated, 0) && delivered();
        }
        """,
    )


def check_elapsed_and_released(source):
    case = exercise(source)
    require_order(
        case,
        """
        const auto old = actions.queue_enabled(predecessor, ticket, f::marker.id, false);
        if (!old || actions.queue_enabled(peer, ticket, f::marker.id, false) || !clock.advance(10) || !intact()) {
            return false;
        }
        if (scenario == Scenario::ElapsedDue) {
            if (clock.begin_tick() != 1 || !scheduler.run(*levels.world(), jobs) || !clock.complete_tick(1) ||
                    observed != std::vector<Phase>{ Phase::Collect, Phase::Publish }) {
                return false;
            }
            expected->tick = 1;
            if (!clock.advance(10) || !resolves(*predecessor) || !intact() ||
                    actions.run(predecessor, *old, clock, scheduler, jobs) != Result::Stale || !intact()) {
                return false;
            }
        } else {
            predecessor.reset();
            if (!prior.expired() || !intact()) {
                return false;
            }
        }
        const auto fresh = actions.queue_enabled(peer, ticket, f::marker.id, false);
        return fresh && actions.run(predecessor ? predecessor : peer, *old, clock, scheduler, jobs) == Result::Stale &&
                !actions.queue_enabled(peer, ticket, f::link.id, false) && intact() &&
                actions.run(peer, *fresh, clock, scheduler, jobs) == Result::Changed &&
                actions.run(peer, *fresh, clock, scheduler, jobs) == Result::Stale && delivered();
        """,
    )


def check_dispatch(source):
    case = exercise(source)
    if "returntrue;" in case:
        raise AssertionError("lifetime fixture returns success before verifying delivery")
    expected = compact("""
        namespace cases = egp::native_world_test::player_action_lifetime_cases;
        const bool copied = cases::exercise(cases::Scenario::CopiedSuccessor);
        const bool released = cases::exercise(cases::Scenario::ReleasedPredecessor);
        const bool elapsed = cases::exercise(cases::Scenario::ElapsedDue);
        return copied && released && elapsed;
    """)
    if body(source, "inline bool run_player_action_lifetime_cases()") != expected:
        raise AssertionError("lifetime wrapper must exercise and require all three results")


class PlayerActionLifetimeCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def require_rejected(self, check, mutations):
        check(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                mutated = self.source.replace(needle, compact(replacement), 1)
                with self.assertRaises(AssertionError):
                    check(mutated)

    def test_checks_live_identity_and_state(self):
        self.require_rejected(check_identity, (
            (" && live->handle == actor", ""),
            (" && live->player.value == -37", ""),
            (" && levels.world()->alive(actor)", ""),
            ("!resolves(*predecessor) || !resolves(*peer) ||", "!resolves(*peer) ||"),
            ("ready(clock, expected->tick) && levels.capture() == expected && resolves(*peer)",
             "ready(clock, expected->tick) && resolves(*peer)"),
            ("expected->components[0].rows.front().activation = ComponentSwitch{ false };", ""),
            ("clock.scheduled() == completed + 1 && clock.outstanding() == 1",
             "clock.scheduled() == completed + 1"),
        ))

    def test_copied_issuer_blocks_and_then_delivers(self):
        self.require_rejected(check_copy, (
            ("const auto copy = issuer;", "const auto &copy = issuer;"),
            ("issuer.reset();", ""),
            ("issuer.reset(); predecessor.reset();", "issuer.reset();"),
            ("!prior.expired() || !resolves(*copy) ||", "!resolves(*copy) ||"),
            ("FixedStep unrelated(10, 1);", "FixedStep unrelated(20, 1);"),
            (" || !unrelated.advance(10)", ""),
            ("actions.run(peer, *receipt, clock, scheduler, jobs) != Result::Stale ||", ""),
            ("actions.run(copy, *receipt, unrelated, scheduler, jobs) != Result::Blocked ||", ""),
            ("actions.run(copy, *receipt, clock, scheduler, {}) != Result::Blocked ||", ""),
            ("!ready(unrelated, 0) || !intact())", "!intact())"),
            ("actions.run(copy, *receipt, clock, scheduler, jobs) == Result::Changed", "true"),
            ("actions.run(copy, *receipt, clock, scheduler, jobs) == Result::Stale &&", ""),
        ))

    def test_elapsed_and_released_receipts_refuse_then_peer_delivers(self):
        self.require_rejected(check_elapsed_and_released, (
            ("!clock.complete_tick(1) ||", ""),
            ("!clock.advance(10) || !resolves(*predecessor) || !intact()", "!clock.advance(10) || !intact()"),
            ("actions.run(predecessor, *old, clock, scheduler, jobs) != Result::Stale || !intact()",
             "!intact()"),
            ("} else { predecessor.reset();", "} else {"),
            ("if (!prior.expired() || !intact())", "if (!intact())"),
            ("actions.run(predecessor ? predecessor : peer, *old, clock, scheduler, jobs) == Result::Stale &&",
             ""),
            ("!actions.queue_enabled(peer, ticket, f::link.id, false) && intact() &&", ""),
            ("actions.run(peer, *fresh, clock, scheduler, jobs) == Result::Changed", "true"),
            ("actions.run(peer, *fresh, clock, scheduler, jobs) == Result::Stale &&", ""),
        ))

    def test_wrapper_requires_each_scenario_and_rejects_early_success(self):
        self.require_rejected(check_dispatch, (
            ("const std::weak_ptr<PlayerTravel> prior = predecessor;",
             "return true; const std::weak_ptr<PlayerTravel> prior = predecessor;"),
            ("return copied && released && elapsed;", "return copied && released;"),
            ("return copied && released && elapsed;", "return copied && elapsed;"),
            ("return copied && released && elapsed;", "return released && elapsed;"),
        ))


if __name__ == "__main__":
    unittest.main()
