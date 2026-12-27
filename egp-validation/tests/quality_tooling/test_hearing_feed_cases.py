"""Source controls for the cooked Standalone hearing feed fixture.

Native verification requires the matched opt-in Standalone adapter and target wiring.
"""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "hearing_feed_cases.h"
EXERCISE = "inline bool exercise(bool fail)"
WRAPPER = "inline bool run_hearing_feed_cases()"


class HearingFeedCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_real_cooked_start_and_attachment_boundaries(self):
        def verify(source):
            require_order(
                body(source, "inline bool launch(Standalone &session, bool fail)"),
                "const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);",
                "config.duration = 10; config.max_ticks_per_batch = 2; config.workers = 2;",
                """return product && session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1 } }) &&
                          session.world() && session.cooked_scene() == product->get();""",
            )
            require_order(
                body(source, "inline bool metadata_only()"),
                "const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);",
                """if (!product || !session.start_cooked(*product, RuntimeConfig{}) || !session.world() || !session.role(20)) {
                       return false;
                   }""",
                """return !session.sequence(20) && !session.attach_hearing(listeners, 1) && session.advance(1) &&
                          session.running() && !session.sequence(20);""",
            )
            require_order(
                body(source, "inline bool late()"),
                "if (!launch(session, false)) { return false; }",
                """return session.advance(1) && !session.attach_hearing(listeners, 1) && session.advance(9) &&
                          base::at(session, 20, actor, Status::Running, 1, base::Trace(base::slow.begin(), base::slow.begin() + 1));""",
            )
            require_order(
                body(source, EXERCISE),
                "if (!launch(session, fail)) { return false; }",
                """const std::vector<HearingListener> unbound{ { 40, root, 7, 2, 1 } };
                   const std::vector<HearingListener> listeners{ { 20, a, 7, 2, 1 }, { 70, b, 7, 2, 1 } };
                   if (!session.world()->alive(root) || session.sequence(40) || session.attach_hearing(unbound, 2)) {
                       return false;
                   }""",
                """const auto feed = session.attach_hearing(listeners, 2);
                   if (!feed || feed->completed() || session.attach_hearing(listeners, 2)) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1 } })",
             "session.start_cooked(*product, std::move(config))"),
            ("session.cooked_scene() == product->get()", "true"),
            ("|| !session.role(20)", ""),
            ("return !session.sequence(20) && !session.attach_hearing(listeners, 1) &&",
             "return !session.sequence(20) &&"),
            ("session.advance(1) && !session.attach_hearing(listeners, 1) && session.advance(9)",
             "!session.attach_hearing(listeners, 1) && session.advance(10)"),
            ("session.advance(9) &&", "true &&"),
            ("|| session.attach_hearing(unbound, 2)", ""),
            ("|| session.attach_hearing(listeners, 2)", ""),
        )

    def test_failed_second_actor_start_closes_only_failed_owner(self):
        def verify(source):
            failure_guard = "if (!failed_start()) { return false; }"
            self.assertTrue(body(source, "inline bool metadata_only()").startswith(compact(failure_guard)))
            require_order(
                body(source, "inline bool failed_start()"),
                """const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
                   const std::vector<SequenceLimit> valid{ { 70, 2 }, { 20, 1 } };
                   Standalone control;
                   if (!product || !control.start_cooked_with_sequences(*product, RuntimeConfig{}, valid) ||
                       !control.world()) { return false; }""",
                """const std::vector<HearingListener> request{ { 70, control.world()->find(70), 7, 2, 1 } };
                   const auto live = control.attach_hearing(request, 1);
                   if (!live || live->completed()) { return false; }""",
                """auto invalid = valid; invalid.back().budget = 0;
                   Standalone failed;
                   if (failed.start_cooked_with_sequences(*product, RuntimeConfig{}, invalid) ||
                       !base::closed(failed)) { return false; }""",
                """const auto refused = failed.attach_hearing(request, 1);
                   return !refused && !failed.advance(1) &&
                          !failed.start_cooked_with_sequences(*product, RuntimeConfig{}, valid) &&
                          !failed.attach_hearing(request, 1) && base::closed(failed) &&
                          control.advance(1) && live->completed().has_value();""",
            )

        self.check_mutations(
            verify,
            ("if (!failed_start()) { return false; }", ""),
            ("{ { 70, 2 }, { 20, 1 } };", "{ { 20, 1 }, { 70, 2 } };"),
            ("invalid.back().budget = 0;", "invalid.front().budget = 0;"),
            ("invalid.back().budget = 0;", "invalid.back().budget = 1;"),
            ("control.start_cooked_with_sequences(*product, RuntimeConfig{}, valid)",
             "control.start_cooked(*product, RuntimeConfig{})"),
            ("const auto live = control.attach_hearing(request, 1);", "const auto live = control.attach_hearing({}, 1);"),
            ("!live || live->completed()", "!live"),
            ("failed.start_cooked_with_sequences(*product, RuntimeConfig{}, invalid) || !base::closed(failed)",
             "failed.start_cooked_with_sequences(*product, RuntimeConfig{}, invalid)"),
            ("const auto refused = failed.attach_hearing(request, 1);", "const auto refused = live;"),
            ("return !refused && !failed.advance(1) &&", "return !refused &&"),
            ("!failed.start_cooked_with_sequences(*product, RuntimeConfig{}, valid) &&", ""),
            ("!failed.attach_hearing(request, 1) && base::closed(failed) &&", "base::closed(failed) &&"),
            ("base::closed(failed) && control.advance(1)", "control.advance(1)"),
            ("control.advance(1) && live->completed().has_value()", "control.advance(1)"),
        )

    def test_staging_copies_caller_input_and_fractional_time_completes_no_tick(self):
        def verify(source):
            require_order(
                body(source, "inline Rows expected(FixedStep::Count tick, Handle a, Handle b, std::size_t examined, "
                             "std::optional<HearingPulse> hit = {})"),
                "const auto status = hit ? HearingStatus::Hit : HearingStatus::Miss;",
                "return { { tick, 20, a, status, examined, hit }, { tick, 70, b, status, examined, hit } };",
            )
            require_order(
                body(source, EXERCISE),
                """const auto copy = *feed;
                   const HearingPulse first{ 1, 8, 40, root, 7 };
                   const std::vector<HearingPulse> future{ { 2, 1, 40, root, 7 } };
                   std::vector<HearingPulse> input{ first };
                   if (feed->stage(future) || !feed->stage(input)) { return false; }""",
                """input.front().category = 6;
                   if (copy.stage(input) || !session.advance(4) || copy.completed() || feed->stage(input) ||
                       !base::at(session, 20, a, Status::Ready, 0, {}) || !base::at(session, 70, b, Status::Ready, 0, {})) {
                       return false;
                   }""",
                """const auto partial = session.outcome();
                   if (!partial || partial->completed != 0 || partial->remainder != 4 || !session.advance(6) ||
                       !base::at(session, 20, a, Status::Running, 1, base::Trace(base::slow.begin(), base::slow.begin() + 1)) ||
                       !base::at(session, 70, b, Status::Running, 1, base::Trace(base::fast.begin(), base::fast.begin() + 2))) {
                       return false;
                   }""",
                """const auto retained = copy.completed();
                   const auto old = session.world()->find(103);
                   const std::vector<HearingPulse> retiring{ { 2, 9, 103, old, 7 } };
                   if (retained != expected(1, a, b, 1, first) || !session.world()->alive(old) || feed->stage(input) ||
                       !copy.stage(retiring) || feed->completed() != retained) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("feed->stage(future) ||", ""),
            ("input.front().category = 6;", ""),
            ("copy.stage(input) ||", ""),
            ("!session.advance(4) || copy.completed() ||", "!session.advance(4) ||"),
            ("!base::at(session, 70, b, Status::Ready, 0, {})", "false"),
            ("partial->completed != 0 ||", ""),
            ("partial->remainder != 4 ||", ""),
            ("!session.advance(6) ||", "!session.advance(10) ||"),
            ("retained != expected(1, a, b, 1, first)", "retained != expected(1, a, b, 1, input.front())"),
            ("!session.world()->alive(old) || feed->stage(input) ||", "!session.world()->alive(old) ||"),
            ("feed->completed() != retained", "false"),
        )

    def test_failed_scheduler_closes_feed_without_publishing_a_result(self):
        def verify(source):
            require_order(
                body(source, "inline bool launch("),
                """{ Phase::Simulate, 1, [fail](const Snapshot &rows) {""",
                """if (!has(103)) { return Commands{ Spawn{ { { 103, 40, {} } } } }; }
                   return fail ? Commands{ Destroy{ 999 } } : Commands{ Destroy{ 103 }, Spawn{ { { 104, 40, {} } } } };""",
            )
            self.assertEqual(body(body(source, EXERCISE), "if (fail)"), compact("""
                return !session.advance(10) && base::closed(session) && !feed->completed() && !copy.completed() &&
                       !copy.stage(future) && retained == expected(1, a, b, 1, first);
            """))

        self.check_mutations(
            verify,
            ("[fail](const Snapshot &rows)", "[](const Snapshot &rows)"),
            ("Commands{ Destroy{ 999 } }", "Commands{}"),
            ("return !session.advance(10) && base::closed(session)", "return base::closed(session)"),
            ("base::closed(session) && !feed->completed() && !copy.completed()", "base::closed(session) && !copy.completed()"),
            ("!copy.stage(future) &&", ""),
            ("!copy.stage(future) && retained == expected(1, a, b, 1, first);", "!copy.stage(future);"),
        )

    def test_stale_generation_batched_ticks_and_shutdown_preserve_owned_results(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """if (!session.advance(10) || feed->completed() != expected(2, a, b, 1) ||""",
                """const auto replacement = session.world()->find(104);
                   if (!session.world()->alive(replacement) || session.world()->alive(old) || old.epoch != replacement.epoch ||
                       old.slot != replacement.slot || old.generation == replacement.generation) { return false; }""",
                """const std::vector<HearingPulse> stale{ { 3, 1, 103, old, 7 } };
                   const std::vector<HearingPulse> next{ { 3, 1, 104, replacement, 7 } };
                   if (copy.stage(stale) || !feed->stage(next) || !session.advance(20) || copy.completed() != expected(4, a, b, 0) ||
                       !base::at(session, 70, b, Status::Succeeded, 3, base::fast) ||
                       !base::at(session, 20, a, Status::Running, 4, base::Trace(base::slow.begin(), base::slow.begin() + 6))) {
                       return false;
                   }""",
                """const std::vector<HearingPulse> last{ { 5, 12, 104, replacement, 7 } };
                   if (!copy.stage(last) || !session.advance(10) || !base::at(session, 20, a, Status::Succeeded, 5, base::slow) ||
                       !base::at(session, 70, b, Status::Succeeded, 3, base::fast)) { return false; }""",
                """const auto final_rows = feed->completed();
                   const std::vector<HearingPulse> pending{ { 6, 1, 104, replacement, 7 } };
                   if (!feed->stage(pending)) { return false; }
                   session.stop();
                   return base::closed(session) && !copy.stage(pending) && !feed->completed() && !copy.completed() &&
                          retained == expected(1, a, b, 1, first) && final_rows == expected(5, a, b, 1, last.front());""",
            )
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            self.assertEqual(body(source, WRAPPER), compact("""
                namespace cases = egp::native_world_test::hearing_feed_cases;
                return cases::metadata_only() && cases::late() && cases::exercise(false) && cases::exercise(true);
            """))

        self.check_mutations(
            verify,
            ("feed->completed() != expected(2, a, b, 1)", "feed->completed() != expected(2, a, b, 0)"),
            ("old.slot != replacement.slot ||", ""),
            ("old.generation == replacement.generation", "false"),
            ("copy.stage(stale) ||", ""),
            ("!session.advance(20) ||", "!session.advance(10) ||"),
            ("copy.completed() != expected(4, a, b, 0)", "copy.completed() != expected(3, a, b, 1)"),
            ("!base::at(session, 20, a, Status::Succeeded, 5, base::slow) ||", ""),
            ("if (!feed->stage(pending))", "if (false)"),
            ("session.stop();", ""),
            ("!copy.stage(pending) &&", ""),
            ("final_rows == expected(5, a, b, 1, last.front())", "true"),
            ("cases::exercise(false) && cases::exercise(true)", "cases::exercise(false)"),
        )


if __name__ == "__main__":
    unittest.main()
