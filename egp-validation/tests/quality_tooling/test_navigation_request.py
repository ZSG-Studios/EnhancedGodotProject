"""Source controls for the coordinator-owned navigation request slot."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
HEADER = WORLD / "navigation_request.h"
PRODUCER = WORLD / "navigation_request.cpp"


class NavigationRequestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = compact(HEADER.read_text(encoding="utf-8"))
        cls.producer = compact(PRODUCER.read_text(encoding="utf-8"))

    def assert_lifecycle(self, signature, expected, *mutations):
        def check(source):
            self.assertEqual(body(source, signature), compact(expected))

        check(self.producer)
        actual = body(self.producer, signature)
        self.assertEqual(self.producer.count(actual), 1)
        for before, after in mutations:
            with self.subTest(function=signature, changed=before):
                needle = compact(before)
                self.assertEqual(actual.count(needle), 1)
                changed = actual.replace(needle, compact(after), 1)
                self.assertNotEqual(actual, changed)
                with self.assertRaises(AssertionError):
                    check(self.producer.replace(actual, changed, 1))

    def test_ticket_owns_immutable_query_and_request_has_one_slot(self):
        def check(header):
            require_order(
                body(header, "class Ticket"),
                "friend class NavigationRequest;",
                "std::shared_ptr<const Query> identity;",
                "explicit Ticket(const std::shared_ptr<const Query> &value) : identity(value) {}",
                "public:",
                "std::optional<Query> query() const;",
            )
            declaration = body(header, "class NavigationRequest")
            require_order(
                declaration,
                "NavigationRequest(const NavigationRequest &) = delete;",
                "NavigationRequest &operator=(const NavigationRequest &) = delete;",
                "bool pending() const { return current != nullptr; }",
                "private:",
                "LevelTransition &coordinator;",
                "std::shared_ptr<const Query> current;",
            )
            self.assertEqual(declaration.count(compact("std::shared_ptr<const Query> current;")), 1)

        check(self.header)
        for before, after in (
            ("std::shared_ptr<const Query> identity;", "const Query *identity;"),
            ("NavigationRequest(const NavigationRequest &) = delete;", "NavigationRequest(const NavigationRequest &) = default;"),
            ("std::shared_ptr<const Query> current;", "std::vector<Query> current;"),
            ("return current != nullptr;", "return true;"),
        ):
            with self.subTest(changed=before):
                self.assertEqual(self.header.count(compact(before)), 1)
                with self.assertRaises(AssertionError):
                    check(self.header.replace(compact(before), compact(after), 1))

        self.assert_lifecycle(
            "NavigationRequest::Ticket::query() const",
            "if (!identity) { return std::nullopt; } return *identity;",
            ("if (!identity) { return std::nullopt; }", ""),
        )

    def test_issue_requires_empty_slot_barrier_and_two_live_cell_endpoints(self):
        self.assert_lifecycle(
            "NavigationRequest::endpoint(Handle handle) const",
            """
            const auto *world = coordinator.world();
            const auto *cells = coordinator.cells();
            if (!world || !cells || !world->alive(handle) || !cells->member(world->id(handle))) {
                return std::nullopt;
            }
            return world->world_position(handle);
            """,
            ("|| !world->alive(handle)", ""),
            ("|| !cells->member(world->id(handle))", ""),
            ("return world->world_position(handle);", "return Vec3{};"),
        )
        self.assert_lifecycle(
            "NavigationRequest::issue(Handle actor, Handle target)",
            """
            const auto *clock = coordinator.action_clock();
            if (current || !clock) { return std::nullopt; }
            const auto start = endpoint(actor);
            const auto goal = endpoint(target);
            if (!start || !goal) { return std::nullopt; }
            current = std::make_shared<const Query>(Query{ actor, target, *start, *goal, clock->completed() });
            return Ticket(current);
            """,
            ("current || !clock", "!clock"),
            ("current || !clock", "current"),
            ("endpoint(target)", "endpoint(actor)"),
            ("!start || !goal", "!start"),
            ("std::make_shared<const Query>", "std::make_shared<Query>"),
            ("clock->completed()", "clock->begun()"),
        )

    def test_stale_finish_cannot_reconcile_or_consume_a_newer_request(self):
        self.assert_lifecycle(
            "NavigationRequest::finish(const Ticket &ticket)",
            """
            if (!current || ticket.identity != current) { return NavigationFinish::Stale; }
            if (reconcile()) { return NavigationFinish::Cancelled; }
            if (!coordinator.action_clock()) { return NavigationFinish::Blocked; }
            current.reset();
            return NavigationFinish::Completed;
            """,
            ("|| ticket.identity != current", ""),
            ("ticket.identity != current", "ticket.query()->tick != current->tick"),
            ("return NavigationFinish::Stale;", "current.reset(); return NavigationFinish::Stale;"),
            (
                "if (reconcile()) { return NavigationFinish::Cancelled; } "
                "if (!coordinator.action_clock()) { return NavigationFinish::Blocked; }",
                "if (!coordinator.action_clock()) { return NavigationFinish::Blocked; } "
                "if (reconcile()) { return NavigationFinish::Cancelled; }",
            ),
            ("return NavigationFinish::Blocked;", "current.reset(); return NavigationFinish::Blocked;"),
            ("current.reset();", ""),
        )

    def test_reconciliation_and_cancellation_retire_without_resurrection(self):
        self.assert_lifecycle(
            "NavigationRequest::reconcile()",
            """
            if (!current || (endpoint(current->actor) == current->start && endpoint(current->target) == current->goal)) {
                return false;
            }
            current.reset();
            return true;
            """,
            ("&& endpoint(current->target) == current->goal", ""),
            ("endpoint(current->actor) == current->start &&", ""),
            ("current.reset();", ""),
        )
        self.assert_lifecycle(
            "NavigationRequest::cancel(const Ticket &ticket)",
            """
            if (!current || ticket.identity != current) { return false; }
            current.reset();
            return true;
            """,
            ("|| ticket.identity != current", ""),
            ("current.reset();", ""),
        )


if __name__ == "__main__":
    unittest.main()
