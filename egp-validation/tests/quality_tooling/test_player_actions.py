"""Portable source controls for the local player action coordinator."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
HEADER = WORLD / "player_action.h"
PRODUCER = WORLD / "player_action.cpp"
QUEUE = "std::optional<PlayerActions::Receipt> PlayerActions::queue_enabled("
RUN = "PlayerActionResult PlayerActions::run("


class PlayerActionsTests(unittest.TestCase):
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

    def test_single_reservation_captures_live_identity_and_exact_due_tick(self):
        def check_header(source):
            owner = body(source, "class PlayerActions")
            self.assertEqual(owner.count(compact("std::shared_ptr<const Request> pending;")), 1)
            require_order(owner, "class Receipt {",
                          "explicit Receipt(const std::shared_ptr<const Request> &value) : request(value) {}",
                          "std::weak_ptr<const Request> request;",
                          "PlayerActions(TypeRegistry &registry, FixedStep &clock) : coordinator(registry, clock) {}",
                          "LevelTransition &levels() & { return coordinator; }",
                          "std::weak_ptr<const PlayerTravel> issuer;",
                          "LevelTransition coordinator; std::shared_ptr<const Request> pending; bool failed = false;")

        self.assert_mutations(
            HEADER, check_header,
            ("std::weak_ptr<const Request> request;", "std::shared_ptr<const Request> request;"),
            ("std::weak_ptr<const PlayerTravel> issuer;", "std::shared_ptr<const PlayerTravel> issuer;"),
            ("std::shared_ptr<const Request> pending;", "std::vector<std::shared_ptr<const Request>> pending;"),
        )

        def check_queue(source):
            self.assertEqual(body(source, QUEUE), compact("""
                const auto *clock = coordinator.action_clock();
                const auto *world = coordinator.world();
                if (failed || !issuer || !clock || !world || world->epoch() != ticket ||
                    clock->completed() == (std::numeric_limits<FixedStep::Count>::max)()) {
                    return {};
                }
                const auto due = clock->completed() + 1;
                if (pending && pending->ticket == ticket && pending->due == due && !pending->issuer.expired()) {
                    return {};
                }
                const auto actor = issuer->resolve(ticket);
                const auto *store = coordinator.components();
                if (!actor || !world->alive(actor->handle) || !store || !store->activation(actor->handle, type)) {
                    return {};
                }
                pending = std::make_shared<const Request>(Request{ issuer, ticket, due, actor->player.key,
                    actor->id, actor->handle, type, enabled });
                return Receipt(pending);
            """))

        self.assert_mutations(
            PRODUCER, check_queue,
            ("const auto *clock = coordinator.action_clock();", "const auto *clock = nullptr;"),
            ("!world || world->epoch() != ticket ||", "!world ||"),
            ("clock->completed() + 1", "clock->scheduled() + 1"),
            ("pending->due == due && !pending->issuer.expired()", "pending->due == due && pending->issuer.lock() == issuer"),
            ("pending->due == due && !pending->issuer.expired()", "pending->due == due && pending->type == type"),
            ("pending->due == due && !pending->issuer.expired()", "pending->due == due"),
            ("|| !store->activation(actor->handle, type)", ""),
            ("actor->id, actor->handle, type, enabled", "actor->id, {}, type, enabled"),
        )

    def test_stale_blocked_and_not_due_leave_valid_request_unconsumed(self):
        def check(source):
            run = body(source, RUN)
            preflight, reset, _ = run.partition(compact("pending.reset();"))
            self.assertTrue(reset)
            self.assertEqual(preflight, compact("""
                using Result = PlayerActionResult;
                if (failed) { return Result::Failed; }
                const auto request = receipt.request.lock();
                auto *world = coordinator.world();
                if (!issuer || !request || request != pending || request->issuer.lock() != issuer ||
                    request->issuer.owner_before(issuer) || issuer.owner_before(request->issuer) ||
                    !world || world->epoch() != request->ticket) {
                    return Result::Stale;
                }
                if (coordinator.action_clock() != &clock || jobs.empty()) { return Result::Blocked; }
                if (clock.completed() >= request->due) { return Result::Stale; }
                const auto tick = clock.begin_tick();
                if (!tick) { return Result::NotDue; }
            """))

        self.assert_mutations(
            PRODUCER, check,
            ("request != pending ||", ""),
            ("request->issuer.lock() != issuer ||", ""),
            ("request->issuer.owner_before(issuer) || issuer.owner_before(request->issuer) ||", ""),
            ("|| world->epoch() != request->ticket", ""),
            ("coordinator.action_clock() != &clock || jobs.empty()", "jobs.empty()"),
            ("coordinator.action_clock() != &clock || jobs.empty()", "coordinator.action_clock() != &clock"),
            ("clock.completed() >= request->due", "clock.completed() > request->due"),
            ("return Result::Blocked;", "pending.reset(); return Result::Blocked;"),
            ("return Result::NotDue;", "pending.reset(); return Result::NotDue;"),
            ("if (clock.completed() >= request->due) { return Result::Stale; } const auto tick = clock.begin_tick();",
             "const auto tick = clock.begin_tick(); if (clock.completed() >= request->due) { return Result::Stale; }"),
        )

    def test_join_guard_precedes_switch_and_target_loss_still_completes(self):
        def check(source):
            run = body(source, RUN)
            _, reset, dispatch = run.partition(compact("pending.reset();"))
            self.assertTrue(reset)
            self.assertEqual(dispatch, compact("""
                failed = true;
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                try {
                #endif
                    if (tick != request->due || !scheduler.run(*world, jobs)) { return Result::Failed; }
                    Result result = Result::Rejected;
                    const auto actor = issuer->resolve(request->ticket);
                    auto *store = coordinator.components();
                    if (actor && store && actor->player.key == request->player && actor->id == request->id &&
                        actor->handle == request->actor && world->alive(request->actor)) {
                        switch (store->set_enabled(request->actor, request->type, request->enabled)) {
                            case SwitchResult::Changed: result = Result::Changed; break;
                            case SwitchResult::Unchanged: result = Result::Unchanged; break;
                            case SwitchResult::Rejected: break;
                        }
                    }
                    if (!clock.complete_tick(tick)) { return Result::Failed; }
                    failed = false;
                    return result;
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                } catch (...) { return Result::Failed; }
                #endif
            """))

        self.assert_mutations(
            PRODUCER, check,
            ("failed = true;", "failed = false;"),
            ("tick != request->due || !scheduler.run(*world, jobs)",
             "tick != request->due || (static_cast<void>(scheduler.run(*world, jobs)), false)"),
            ("if (tick != request->due || !scheduler.run(*world, jobs)) { return Result::Failed; }",
             "if (tick != request->due) { return Result::Failed; }"),
            ("if (tick != request->due || !scheduler.run(*world, jobs)) { return Result::Failed; } "
             "Result result = Result::Rejected;",
             "Result result = Result::Rejected; if (tick != request->due) { return Result::Failed; }"),
            ("if (!clock.complete_tick(tick)) { return Result::Failed; }",
             "if (!scheduler.run(*world, jobs) || !clock.complete_tick(tick)) { return Result::Failed; }"),
            ("const auto actor = issuer->resolve(request->ticket);",
             "const auto actor = issuer->resolve(world->epoch());"),
            ("actor->player.key == request->player &&", ""),
            ("actor->id == request->id &&", ""),
            ("actor->handle == request->actor &&", ""),
            ("&& world->alive(request->actor)", ""),
            ("case SwitchResult::Unchanged: result = Result::Unchanged;",
             "case SwitchResult::Unchanged: result = Result::Changed;"),
            ("case SwitchResult::Changed: result = Result::Changed;",
             "case SwitchResult::Changed: result = Result::Rejected;"),
            ("case SwitchResult::Rejected: break;", "case SwitchResult::Rejected: return Result::Rejected;"),
            ("if (!clock.complete_tick(tick))", "if (result != Result::Rejected && !clock.complete_tick(tick))"),
            ("failed = false; return result;", "return result;"),
        )


        run = body(compact(PRODUCER.read_text(encoding="utf-8")), RUN)
        guard = compact("if (tick != request->due || !scheduler.run(*world, jobs)) { return Result::Failed; }")
        before_ack = compact("if (!clock.complete_tick(tick)) { return Result::Failed; }")
        self.assertEqual(run.count(guard), 1)
        self.assertEqual(run.count(before_ack), 1)
        late_dispatch = run.replace(guard, "", 1).replace(before_ack, guard + before_ack, 1)
        self.assert_mutations(PRODUCER, check, (run, late_dispatch))


if __name__ == "__main__":
    unittest.main()
