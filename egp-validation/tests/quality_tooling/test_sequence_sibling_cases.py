"""Portable controls for mixed live and cancelled Standalone sequences."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/sequence_sibling_cases.h"


class SequenceSiblingCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.exercise = body(cls.source, "bool exercise(Route route)")

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_scheduler_replaces_only_the_followers_target(self):
        def verify_launch(source):
            require_order(
                source, "const std::map<Key, StableId> assigned{ { root, 40 }, { follower, 20 }, { neighbor, 70 } };",
                "auto ids = assigned; ids.emplace(target, 90);",
                'return Commands{ Spawn{ { { 103, 40, {} } } } };',
                "if (rows.size() == 5 && rows[3].id == 90) { "
                "return Commands{ Destroy{ 90 }, Spawn{ { { 91, 40, { 3, 0, 0 } } } } }; }",
                "session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 90 } }) && "
                "session.world() && session.cooked_scene() == product->get() && !session.sequence(90)",
            )

        self.reject_edits(
            body(self.source, "bool launch("), verify_launch,
            ("{ 70, 2 }, { 20, 1, 90 }", "{ 70, 2, 90 }, { 20, 1, 90 }"),
            ("{ 20, 1, 90 }", "{ 20, 1 }"),
            ("Destroy{ 90 }", "Destroy{ 20 }"),
            ("rows[3].id == 90", "rows[3].id == 91"),
        )

        def verify_replacement(source):
            require_order(
                source,
                "follower = session.world()->find(20); neighbor = session.world()->find(70); "
                "const auto target = session.world()->find(90);",
                "!session.world()->alive(target) || !session.advance(10) || !session.world() || "
                "!session.world()->alive(target) || !session.world()->alive(session.world()->find(103)) || "
                "!session.advance(10) || !session.world()",
                "const auto replacement = session.world()->find(91);",
                "if (!mixed || calls != 2 || mixed->completed != 2 || mixed->outstanding || !intact() || "
                "!session.world()->alive(follower) || !session.world()->alive(neighbor) || "
                "session.world()->alive(target) || !session.world()->alive(replacement) || "
                "replacement.slot != target.slot || replacement.epoch != target.epoch || "
                "replacement.generation == target.generation || session.sequence(91) || session.cancel_sequence(20))",
            )

        self.reject_edits(
            self.exercise, verify_replacement,
            ("!session.world()->alive(follower) ||", ""),
            ("replacement.generation == target.generation", "replacement.generation != target.generation"),
            ("|| session.sequence(91)", ""),
            ("|| session.cancel_sequence(20)", ""),
            ("mixed->completed != 2", "mixed->completed != 1"),
        )

    def test_only_neighbor_progresses_on_tick_three(self):
        def verify(source):
            require_order(
                source,
                'const Trace cancelled{ { 1, Event::Entered, "start", 0 }, { 2, Event::Cancelled, "start", 0 } };',
                'const Trace running{ { 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 }, '
                '{ 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 }, '
                '{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 }, };',
                "if (route == Route::Continue) { if (!session.advance(10) || !session.world() || "
                "!session.world()->alive(session.world()->find(104))) { return false; }",
                "const auto first = session.sequence(20); const auto second = session.sequence(70);",
                'Trace complete = running; complete.insert(complete.end(), { { 3, Event::Entered, "leaf", 2 }, '
                '{ 3, Event::Succeeded, "leaf", 2 }, { 3, Event::Succeeded, "alpha", 1 }, '
                '{ 3, Event::Succeeded, "start", 0 }, });',
                "if (!outcome || calls != 3 || outcome->completed != 3 || outcome->outstanding || !first || !second || "
                "first->actor != follower || first->status != Status::Cancelled || first->last_tick != 2 || "
                "first->trace != cancelled || second->actor != neighbor || second->status != Status::Succeeded || "
                "second->last_tick != 3 || second->trace != complete) { return false; }",
            )
            self.assertEqual(source.count("return"), 10)

        self.reject_edits(
            self.exercise, verify,
            ('{ 2, Event::Cancelled, "start", 0 }', '{ 2, Event::Cancelled, "zeta", 1 }'),
            ('{ 3, Event::Succeeded, "alpha", 1 },', ""),
            ('{ 3, Event::Entered, "leaf", 2 }', '{ 2, Event::Entered, "leaf", 2 }'),
            ("first->trace != cancelled ||", ""),
            ("second->status != Status::Succeeded", "second->status != Status::Running"),
            ("second->trace != complete", "second->trace.size() != complete.size()"),
            ("if (route == Route::Continue)", "return true; if (route == Route::Continue)"),
        )

    def test_copies_survive_normal_failure_and_repeated_shutdown(self):
        def verify(source):
            require_order(
                source, "std::optional<SequenceObservation> stopped, active; Handle follower, neighbor;",
                "return stopped && stopped->actor == follower && stopped->status == Status::Cancelled && "
                "stopped->last_tick == 2 && stopped->trace == cancelled && active && active->actor == neighbor && "
                "active->status == Status::Running && active->last_tick == 2 && active->trace == running;",
                "{ unsigned calls = 0; Standalone session;",
                "stopped = session.sequence(20); active = session.sequence(70);",
            )
            self.assertTrue(source.endswith(compact("""
                } else if (route == Route::Fail) {
                    if (session.advance(10) || calls != 3 || !closed(session) || !intact()) {
                        return false;
                    }
                }
                const unsigned expected_calls = route == Route::StopMixed ? 2u : 3u;
                session.stop();
                if (!closed(session) || calls != expected_calls || !intact()) { return false; }
                session.stop();
                if (!closed(session) || calls != expected_calls || !intact()) { return false; }
                }
                return intact();
            """)))

        self.assertEqual(body(self.source, "bool closed("), compact("""
            return !session.running() && !session.world() && !session.outcome() && !session.cooked_scene() &&
                !session.sequence(20) && !session.sequence(70) && !session.cancel_sequence(20) &&
                !session.cancel_sequence(70) && !session.advance(10);
        """))
        self.assertIn(compact("route == Route::Fail ? 103 : 104"), body(self.source, "bool launch("))
        self.reject_edits(
            self.exercise, verify,
            ("std::optional<SequenceObservation> stopped, active;", "const SequenceObservation *stopped, *active;"),
            ("active->last_tick == 2 && active->trace == running", "active->last_tick == 3"),
            ("calls != 3 || !closed(session) || !intact()", "calls != 3"),
            ("route == Route::StopMixed ? 2u : 3u", "3u"),
            ("} return intact();", "} return true;"),
        )

    def test_all_three_routes_are_independent_and_mandatory(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_sequence_sibling_cases()"), compact("""
                namespace cases = egp::native_world_test::sequence_sibling_cases;
                const bool continued = cases::exercise(cases::Route::Continue);
                const bool mixed = cases::exercise(cases::Route::StopMixed);
                const bool failed = cases::exercise(cases::Route::Fail);
                return continued && mixed && failed;
            """))

        self.reject_edits(
            self.source, verify,
            ("mixed = cases::exercise(cases::Route::StopMixed)", "mixed = continued && cases::exercise(cases::Route::StopMixed)"),
            ("return continued && mixed && failed;", "return continued && failed;"),
            ("return continued && mixed && failed;", "return continued && mixed;"),
        )
