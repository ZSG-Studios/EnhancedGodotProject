"""Portable source controls for the native sequence capture refusal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "sequence_capture_refusal_cases.h"


class SequenceCaptureRefusalCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_live_refusal_preserves_clock_world_and_both_observations(self):
        def check(source):
            self.assertEqual(body(source, "inline bool refused("), compact("""
                const auto fast = session.sequence(70);
                const auto slow = session.sequence(20);
                const auto before = session.outcome();
                if (!fast || !slow || !before || fast->status != fast_status || slow->status != slow_status ||
                        !live::committed(session, tick, debt, fraction)) {
                    return false;
                }
                const auto rows = session.world()->snapshot();
                if (session.capture_sequences()) { return false; }
                const auto after = session.outcome();
                return after && after->state_hash == before->state_hash && live::committed(session, tick, debt, fraction) &&
                        session.world()->snapshot() == rows &&
                        live::at(session, 70, fast->actor, fast->status, fast->last_tick, fast->trace) &&
                        live::at(session, 20, slow->actor, slow->status, slow->last_tick, slow->trace);
            """))

        self.assert_controls(check,
                             ("if (session.capture_sequences())", "if (false)"),
                             ("after->state_hash == before->state_hash", "true"),
                             ("return after && after->state_hash == before->state_hash && live::committed(session, tick, debt, fraction)",
                              "return after && after->state_hash == before->state_hash"),
                             ("session.world()->snapshot() == rows", "true"),
                             ("live::at(session, 70, fast->actor, fast->status, fast->last_tick, fast->trace)", "true"),
                             ("live::at(session, 20, slow->actor, slow->status, slow->last_tick, slow->trace)", "true"))

    def test_fractional_clock_refuses_then_clean_clock_captures_before_stop(self):
        def check(source):
            require_order(body(source, "inline bool time_and_shutdown()"), """
                Standalone session;
                if (!live::launch(session, 1, live::Route::Normal, true) ||
                        !refused(session, 0, 0, 0, Status::Ready, Status::Ready) ||
                        !session.advance(15) || !refused(session, 1, 0, 5, Status::Running, Status::Running) ||
                        !session.advance(5) || !live::committed(session, 2)) {
                    return false;
                }
                const auto clean = session.capture_sequences();
                const auto fast = session.sequence(70);
                const auto slow = session.sequence(20);
                if (!clean || clean->checkpoint().tick != 2 || clean->rows().size() != 2 || !fast || !slow) {
                    return false;
                }
                session.stop();
                return live::closed(session) && !session.capture_sequences() && !session.advance(10) && live::closed(session) &&
                        fast->status == Status::Running && fast->last_tick == 2 &&
                        fast->trace == live::Trace(live::fast.begin(), live::fast.begin() + 6) &&
                        slow->status == Status::Running && slow->last_tick == 2 &&
                        slow->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2) &&
                        clean->rows()[0].state.tick() == 2 && clean->rows()[1].state.tick() == 2;
            """)

        self.assert_controls(check,
                             ("!refused(session, 0, 0, 0, Status::Ready, Status::Ready)", "false"),
                             ("!refused(session, 1, 0, 5, Status::Running, Status::Running)", "false"),
                             ("!session.advance(5) || !live::committed(session, 2)", "false"),
                             ("session.stop();", ""),
                             ("&& !session.capture_sequences() && !session.advance(10)", ""),
                             ("slow->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2)", "true"),
                             ("&& clean->rows()[1].state.tick() == 2", ""))

    def test_unpaid_debt_and_mixed_status_are_independent_refusals(self):
        def check(source):
            require_order(body(source, "inline bool capped_batch("), """
                if (!live::launch(session, 2, live::Route::Normal, true) || !session.advance(30 + fraction) ||
                        !refused(session, 2, 1, fraction, Status::Running, Status::Running) ||
                        !session.advance(0) || !live::committed(session, 3, 0, fraction)) {
                    return false;
                }
                if (fraction && !session.advance(10 - fraction)) { return false; }
                const Count tick = fraction ? 4 : 3;
                if (!refused(session, tick, 0, 0, Status::Succeeded, Status::Running) ||
                        !session.advance((5 - tick) * 10) || !live::committed(session, 5)) {
                    return false;
                }
                return live::at(session, 70, session.world()->find(70), Status::Succeeded, 3, live::fast) &&
                       live::at(session, 20, session.world()->find(20), Status::Succeeded, 5, live::slow);
            """)
            self.assertEqual(body(source, "inline bool run_sequence_capture_refusal_cases()"), compact("""
                namespace cases = egp::native_world_test::sequence_capture_refusal_cases;
                const bool timing = cases::time_and_shutdown();
                const bool debt = cases::capped_batch(0);
                const bool combined = cases::capped_batch(5);
                const bool receiver = cases::incomplete_or_wrong_target();
                return timing && debt && combined && receiver;
            """))

        self.assert_controls(check,
                             ("!refused(session, 2, 1, fraction, Status::Running, Status::Running)", "false"),
                             ("!session.advance(0) || !live::committed(session, 3, 0, fraction)", "false"),
                             ("!session.advance(10 - fraction)", "false"),
                             ("!refused(session, tick, 0, 0, Status::Succeeded, Status::Running)", "false"),
                             ("!live::committed(session, 5)", "false"),
                             ("const bool combined = cases::capped_batch(5);", "const bool combined = cases::capped_batch(0);"),
                             ("return timing && debt && combined && receiver;", "return timing && debt && combined;"))

    def test_invalid_forks_close_only_their_receiver_and_fresh_retry_matches_source(self):
        def check(source):
            require_order(body(source, "inline bool incomplete_or_wrong_target()"), """
                const auto saved = source.capture_sequences();
                if (!saved || saved->checkpoint().tick != 1 || saved->rows().size() != 2 ||
                        saved->rows()[0].actor != 20 || saved->rows()[0].target != 70 || saved->rows()[1].actor != 70) {
                    return false;
                }
                const auto receive = [&](const WorldCheckpoint &image) {
                    return RestoredRuntime::from_checkpoint(types, image, saved->duration(),
                            saved->max_ticks_per_batch(), 1, {}, saved->policy());
                };
                const auto rejects = [&](const WorldCheckpoint &image, const Rows &rows) {
                    auto runtime = receive(image);
                    if (!runtime || runtime->capture() != image || !runtime->world() ||
                            !runtime->world()->alive(runtime->world()->find(20)) ||
                            !runtime->world()->alive(runtime->world()->find(40)) ||
                            !runtime->world()->alive(runtime->world()->find(70))) {
                        return false;
                    }
                    return !RestoredSequence::attach(*runtime, saved->product(), rows) &&
                           !runtime->running() && !runtime->world() && !runtime->capture() && !runtime->advance(10);
                };
                auto wrong = saved->rows();
                wrong[0].target = 40;
                const auto &image = saved->checkpoint();
                if (!rejects(image, { saved->rows()[0] }) || !rejects(image, wrong)) { return false; }
            """, """
                Standalone other;
                RuntimeConfig idle;
                idle.duration = saved->duration();
                idle.max_ticks_per_batch = saved->max_ticks_per_batch();
                if (!other.start_cooked_with_sequences(saved->product(), idle, { { 70, 2 }, { 20, 1, 70 } }) ||
                        !other.advance(10)) {
                    return false;
                }
                const auto shorter = other.capture_sequences();
                if (!shorter || shorter->checkpoint().tick != image.tick ||
                        shorter->checkpoint().records.size() + 1 != image.records.size() ||
                        !rejects(shorter->checkpoint(), saved->rows())) {
                    return false;
                }
                auto runtime = receive(image);
                if (!runtime || runtime->capture() != image) { return false; }
                const auto view = RestoredSequence::attach(*runtime, saved->product(), saved->rows());
                if (!view || !live::committed(source, 1) || !source.advance(10) || !live::committed(source, 2) ||
                        !runtime->advance(10) || runtime->clock().completed() != 2) {
                    return false;
                }
                const auto equivalent = [&](StableId id) {
                    const auto original = source.sequence(id);
                    const auto restored = view->sequence(id);
                    return original && restored && original->actor != restored->actor &&
                           original->status == Status::Running && restored->status == Status::Running &&
                           original->last_tick == 2 && restored->last_tick == 2 && original->trace == restored->trace;
                };
                return equivalent(20) && equivalent(70);
            """)

        self.assert_controls(check,
                             ("!runtime->world()->alive(runtime->world()->find(40))", "false"),
                             ("wrong[0].target = 40;", "wrong[0].target = 70;"),
                             ("!rejects(image, { saved->rows()[0] }) || ", ""),
                             (" || !rejects(image, wrong)", ""),
                             ("!runtime->running() && !runtime->world() && !runtime->capture() && !runtime->advance(10)", "true"),
                             ("saved->product(), idle, { { 70, 2 }, { 20, 1, 70 } }",
                              "saved->product(), live::settings(1, live::Route::Normal), { { 70, 2 }, { 20, 1, 70 } }"),
                             ("shorter->checkpoint().records.size() + 1 != image.records.size()", "false"),
                             ("!rejects(shorter->checkpoint(), saved->rows())", "false"),
                             ("auto runtime = receive(image);\n\tif", "auto runtime = receive(shorter->checkpoint());\n\tif"),
                             ("!live::committed(source, 1) || !source.advance(10)", "false"),
                             ("&& original->trace == restored->trace", ""),
                             ("return equivalent(20) && equivalent(70);", "return equivalent(70);"))


if __name__ == "__main__":
    unittest.main()
