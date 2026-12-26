"""Portable controls for the opted-in Standalone sequence fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/standalone_sequence_cases.h"
WALK = (
    ("Entered", "start", 0), ("Entered", "zeta", 1),
    ("Entered", "leaf", 2), ("Succeeded", "leaf", 2), ("Succeeded", "zeta", 1),
    ("Entered", "alpha", 1), ("Entered", "leaf", 2), ("Succeeded", "leaf", 2),
    ("Succeeded", "alpha", 1), ("Succeeded", "start", 0),
)


def trace(ticks):
    return ", ".join(
        f'{{ {tick}, Event::{event}, "{task}", {depth} }}'
        for tick, (event, task, depth) in zip(ticks, WALK, strict=True)
    )


class StandaloneSequenceCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_twenty_events_are_compared_to_typed_observations(self):
        def verify(source):
            fast = trace((1, 1, 2, 2, 2, 2, 3, 3, 3, 3))
            slow = trace((1, 2, 3, 3, 3, 4, 5, 5, 5, 5))
            require_order(
                source, "using Trace = std::vector<SequenceObservationEvent>;",
                f"inline const Trace fast{{ {fast}, }};",
                f"inline const Trace slow{{ {slow}, }};",
            )
            self.assertEqual(body(source, "bool at("), compact("""
                const auto observation = session.sequence(id);
                return observation && observation->actor == original && observation->status == status &&
                    observation->last_tick == tick && observation->trace == expected && !session.player(id);
            """))
            self.assertEqual(body(source, "bool launch("), compact("""
                const auto product = fixture::cook(fixture::Shape::Ordered);
                const SequenceLimit second{ 20, 1, target ? std::optional<StableId>{ 70 } : std::nullopt };
                return product && session.start_cooked_with_sequences(*product, settings(workers, route), { { 70, 2 }, second }) &&
                    session.cooked_scene() == product->get() && committed(session, 0) && !session.sequence(40);
            """))

        self.reject_edits(
            self.source, verify,
            ('{ 2, Event::Succeeded, "zeta", 1 },', ""),
            ('{ 4, Event::Entered, "alpha", 1 }', '{ 3, Event::Entered, "alpha", 1 }'),
            ("observation->actor == original &&", ""),
            ("observation->trace == expected", "observation->trace.size() == expected.size()"),
            ("const SequenceLimit second{ 20, 1,", "const SequenceLimit second{ 20, 2,"),
            ("&& committed(session, 0) && !session.sequence(40)", "&& committed(session, 0)"),
        )

    def test_real_clock_and_joined_world_work_with_retained_trace_copies(self):
        def verify(source):
            require_order(source, "config.duration = 10;", "config.max_ticks_per_batch = 2;",
                          "const StableId id = rows.size() == 4 && route == Route::Fail ? 103 : 100 + rows.size();",
                          "return Commands{ Spawn{ { { id, 40, {} } } } };")
            require_order(body(source, "bool committed("),
                          "result->completed != tick || result->scheduled != tick + debt || "
                          "result->outstanding != debt || result->remainder != remainder || "
                          "world->size() != 3 + tick || result->state_hash != world->state_hash()",
                          "world->find(103 + i)", "world->parent(marker) != world->find(40)")
            traversal = body(source, "bool traversal(")
            require_order(
                traversal,
                "!session.advance(5) || !committed(session, 0, 0, 5) || !ready() || "
                "!session.advance(5) || !committed(session, 1)",
                "const auto saved = session.sequence(70);",
                "const bool batch = workers == 2; if (!session.advance(batch ? 30 : 10))",
                "at(session, 70, a, Status::Running, 2, Trace(fast.begin(), fast.begin() + 6))",
                "at(session, 20, b, Status::Running, 2, Trace(slow.begin(), slow.begin() + 2))",
                "!committed(session, 3, batch ? 1 : 0)",
                "!session.advance(batch ? 0 : 10) || !committed(session, 4)",
                "for (Count tick : { 5u, 6u })",
                "!at(session, 70, a, Status::Succeeded, 3, fast) || "
                "!at(session, 20, b, Status::Succeeded, 5, slow) || session.cancel_sequence(20)",
                "final_rows = session.world()->snapshot(); const auto terminal = session.sequence(20); session.stop(); session.stop();",
                "return closed(session) && !session.advance(10) && saved && saved->actor == a && saved->last_tick == 1 && "
                "saved->status == Status::Running && saved->trace == Trace(fast.begin(), fast.begin() + 2) && "
                "terminal && terminal->actor == b && terminal->trace == slow;",
            )
            self.assertEqual(traversal.count("return"), 8)

        self.reject_edits(
            self.source, verify,
            ("config.max_ticks_per_batch = 2;", "config.max_ticks_per_batch = 3;"),
            ("world->size() != 3 + tick ||", ""),
            ("!committed(session, 0, 0, 5)", "!committed(session, 0)"),
            ("batch ? 30 : 10", "batch ? 20 : 10"),
            ("!committed(session, 3, batch ? 1 : 0)", "!committed(session, 3)"),
            ("!session.advance(batch ? 0 : 10)", "!session.advance(10)"),
            ("const auto terminal = session.sequence(20); session.stop(); session.stop();",
             "session.stop(); const auto terminal = session.sequence(20);"),
            ("saved->status == Status::Running && saved->trace == Trace(fast.begin(), fast.begin() + 2) &&", ""),
            ("final_rows = session.world()->snapshot();", "return true; final_rows = session.world()->snapshot();"),
        )

    def test_actor_and_target_replacement_leave_exact_terminal_traces(self):
        def verify(source):
            require_order(
                source, "launch(session, 2, Route::Replace, targeted)",
                "!session.advance(20) || !committed(session, 2)",
                "const Handle next = session.world()->find(71);",
                'const Trace lost_actor{ fast[0], fast[1], { 2, Event::Cancelled, "zeta", 1 } };',
                'const Trace lost_target{ slow[0], { 2, Event::Cancelled, "start", 0 } };',
                "!session.world()->alive(a) && session.world()->alive(next) && session.world()->alive(b) && "
                "!session.role(70) && !session.sequence(71) && !session.cancel_sequence(70) && "
                "at(session, 70, a, Status::Cancelled, 2, lost_actor)",
                "next.epoch != a.epoch || next.slot != a.slot || next.generation == a.generation || !retired()",
                "!at(session, 20, b, Status::Cancelled, 2, lost_target) || session.cancel_sequence(20)",
                "!committed(session, 5) || !retired() || "
                "!(targeted ? at(session, 20, b, Status::Cancelled, 2, lost_target) : "
                "at(session, 20, b, Status::Succeeded, 5, slow))",
                "const auto saved = session.sequence(70); session.stop(); "
                "return closed(session) && saved && saved->trace == lost_actor;",
            )

        self.reject_edits(
            body(self.source, "bool replacement("), verify,
            ("Route::Replace, targeted", "Route::Replace, false"),
            ("next.generation == a.generation", "next.generation != a.generation"),
            ("!session.sequence(71) &&", ""),
            ('{ 2, Event::Cancelled, "start", 0 }', '{ 2, Event::Cancelled, "zeta", 1 }'),
            ("|| !retired() ||", "||"),
            ("saved && saved->trace == lost_actor", "true"),
        )

    def test_cancellation_failure_and_metadata_only_startup(self):
        def verify(source):
            require_order(
                body(source, "bool interruption("),
                "const auto saved = session.sequence(70);",
                "if (route != Route::Normal) { if (session.advance(10) || !closed(session) || session.advance(10))",
                "!session.cancel_sequence(70) || session.cancel_sequence(70) || !committed(session, 1)",
                "!at(session, 70, a, Status::Cancelled, 1, cancelled) || "
                "!at(session, 20, b, Status::Running, 2, Trace(slow.begin(), slow.begin() + 2))",
                "return closed(session) && saved && saved->status == Status::Running && "
                "saved->trace == Trace(fast.begin(), fast.begin() + 2);",
            )
            self.assertEqual(body(source, "bool closed("), compact("""
                return !session.running() && !session.world() && !session.cooked_scene() && !session.outcome() &&
                    !session.sequence(70) && !session.sequence(20) && !session.cancel_sequence(70);
            """))
            require_order(
                body(source, "bool policies()"),
                "legacy.start_cooked_with_players(*product, settings(1, Route::Normal)) || !closed(legacy) || "
                "!metadata.start_cooked(*product, settings(1, Route::Normal)) || !metadata.advance(10) || "
                "!committed(metadata, 1) || metadata.sequence(70) || metadata.sequence(20) || metadata.cancel_sequence(70)",
                "metadata.stop();",
                "return !session.start_cooked_with_sequences(scene, settings(1, Route::Normal), std::move(limits)) && closed(session);",
                "return closed(metadata) && refuses(*unsupported, { { 70, 2 }, { 20, 1 } }) && "
                "refuses(*product, { { 70, 2 } }) && refuses(*product, { { 70, 2 }, { 70, 1 } }) && "
                "refuses(*product, { { 70, 2 }, { 40, 1 } }) && refuses(*product, { { 70, 2 }, { 20, 0 } }) && "
                "refuses(*product, { { 70, 2 }, { 20, 1, 999 } });",
            )

        self.reject_edits(
            self.source, verify,
            ("session.advance(10) || !closed(session) || session.advance(10)", "session.advance(10)"),
            ("|| session.cancel_sequence(70) || !committed(session, 1)", "|| !committed(session, 1)"),
            ("!session.cooked_scene() && !session.outcome() &&", ""),
            ("!metadata.start_cooked(*product", "!metadata.start_cooked_with_players(*product"),
            ("|| metadata.sequence(20)", ""),
            ("&& refuses(*product, { { 70, 2 }, { 20, 1, 999 } })", ""),
        )

    def test_wrapper_requires_both_worker_runs_and_all_failure_paths(self):
        def verify(source):
            wrapper = body(source, "bool run_standalone_sequence_cases()")
            self.assertEqual(wrapper, compact("""
                namespace cases = egp::native_world_test::standalone_sequence_cases;
                egp::Snapshot serial, parallel;
                const bool one = cases::traversal(1, serial);
                const bool two = cases::traversal(2, parallel);
                const bool lost = cases::replacement(true);
                const bool survivor = cases::replacement(false);
                const bool cancelled = cases::interruption(cases::Route::Normal);
                bool failed = cases::interruption(cases::Route::Fail);
                #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                failed = cases::interruption(cases::Route::Throw) && failed;
                #endif
                const bool modes = cases::policies();
                return one && two && serial == parallel && lost && survivor && cancelled && failed && modes;
            """))

        self.reject_edits(
            self.source, verify,
            ("cases::traversal(2, parallel)", "cases::traversal(1, parallel)"),
            ("&& serial == parallel", ""),
            ("failed = cases::interruption(cases::Route::Throw) && failed;",
             "failed = failed && cases::interruption(cases::Route::Throw);"),
            ("&& lost && survivor", "&& survivor"),
            ("&& failed && modes;", "&& failed;"),
        )
