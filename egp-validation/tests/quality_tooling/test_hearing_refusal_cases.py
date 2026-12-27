"""Portable source controls for the trusted Hearing refusal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "hearing_refusal_cases.h"


class HearingRefusalCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, signature, verify, *mutations):
        source = body(self.source, signature)
        verify(source)
        for old, new in mutations:
            original = compact(old)
            with self.subTest(changed=old):
                self.assertEqual(source.count(original), 1)
                altered = source.replace(original, compact(new), 1)
                self.assertNotEqual(altered, source)
                with self.assertRaises(AssertionError):
                    verify(altered)

    def test_registration_rejects_invalid_listeners_and_open_clock(self):
        def verify(source):
            require_order(
                source,
                """for (StableId id = 1; id <= 257; ++id) {
                    listeners.push_back({ id, world.create(id), 1, 1.0, 1 });
                }""",
                """if (foreign == Handle{} || Hearing::max_listeners != 256 || Hearing::bind(world, clock, {}, 1) ||
                    Hearing::bind(world, clock, listeners, 257)) { return false; }""",
                """listeners.pop_back();
                    if (!Hearing::bind(world, clock, listeners, 256) ||
                        Hearing::bind(world, clock, listeners, 0)) { return false; }""",
                "return !Hearing::bind(world, clock, std::array{ a, b }, 2);",
                """return rejects(second, first) && rejects(first, first) &&
                    rejects({ 1, foreign, 1, 1.0, 1 }, second) &&
                    rejects({ 1, second.owner, 1, 1.0, 1 }, second) &&
                    rejects(first, { 2, second.owner, 0, 1.0, 1 }) &&
                    rejects(first, { 2, second.owner, 1, -1.0, 1 }) &&
                    rejects(first, { 2, second.owner, 1, 1.0, 0 }) &&
                    rejects(first, { 2, second.owner, 1, std::numeric_limits<double>::quiet_NaN(), 1 }) &&
                    clock.advance(1) && clock.begin_tick() == 1 && rejects(first, second);""",
            )

        self.check_mutations(
            "inline bool registration()", verify,
            (" || Hearing::bind(world, clock, listeners, 257)", ""),
            ("listeners.pop_back();", ""),
            ("!Hearing::bind(world, clock, listeners, 256)", "Hearing::bind(world, clock, listeners, 256)"),
            ("rejects(second, first) && ", ""),
            ("rejects(first, first) && ", ""),
            ("rejects({ 1, second.owner, 1, 1.0, 1 }, second) && ", ""),
            ("clock.begin_tick() == 1 && ", ""),
        )

    def test_invalid_tail_leaves_no_partial_result_and_can_retry_the_same_tick(self):
        def verify(source):
            require_order(
                source,
                """if (!hearing || emitter == Handle{} || foreign == Handle{} || hearing->completed() ||
                    hearing->observe({}) || !clock.advance(1) || clock.begin_tick() != 1) { return false; }""",
                "const HearingPulse hit{ 1, 2, 2, emitter, 1 };",
                """return !hearing->observe(std::array{ hit, tail }) && !hearing->completed() &&
                    clock.begun() == 1 && clock.completed() == 0;""",
                """if (!rejects({ 2, 3, 2, emitter, 1 }) || !rejects({ 1, 3, 2, foreign, 1 }) ||
                    !rejects({ 1, 3, 1, emitter, 1 }) || !rejects({ 1, 3, 2, emitter, 0 }) ||
                    !rejects(hit) || !rejects({ 1, 1, 2, emitter, 1 }) ||
                    hearing->observe(std::array{ HearingPulse{ 1, 0, 2, emitter, 1 } })) { return false; }""",
                """if (!hearing->observe(std::array{ hit }) || hearing->observe({}) || hearing->completed() ||
                    !clock.complete_tick(1) || hearing->observe({})) { return false; }""",
            )

        self.check_mutations(
            "inline bool retry_and_retain()", verify,
            ("std::array{ hit, tail }", "std::array{ tail }"),
            ("!hearing->completed() && ", ""),
            (" && clock.completed() == 0", ""),
            ("!rejects({ 2, 3, 2, emitter, 1 }) || ", ""),
            ("!rejects({ 1, 3, 2, foreign, 1 }) || ", ""),
            ("!rejects({ 1, 3, 1, emitter, 1 }) || ", ""),
            ("!rejects({ 1, 3, 2, emitter, 0 }) || ", ""),
            ("!rejects(hit) || ", ""),
            ("!rejects({ 1, 1, 2, emitter, 1 }) || ", ""),
            ("HearingPulse{ 1, 0, 2, emitter, 1 }", "HearingPulse{ 1, 3, 2, emitter, 1 }"),
            ("!hearing->observe(std::array{ hit }) || hearing->observe({})",
             "!hearing->observe(std::array{ hit })"),
            ("!clock.complete_tick(1) || hearing->observe({})", "!clock.complete_tick(1)"),
        )

    def test_stale_second_tick_preserves_hit_and_empty_retry_publishes_exact_miss(self):
        def verify(source):
            require_order(
                source,
                "const auto retained = hearing->completed();",
                """if (!retained || retained->size() != 1 || !world.destroy(emitter) || !clock.advance(1) ||
                    clock.begin_tick() != 2 || hearing->observe(std::array{ hit }) ||
                    hearing->completed() != retained || !hearing->observe({}) ||
                    hearing->completed() || !clock.complete_tick(2)) { return false; }""",
                "const auto empty = hearing->completed(); hearing.reset(); const auto &old = retained->front();",
                """return empty && empty->size() == 1 && empty->front().tick == 2 &&
                    empty->front().status == HearingStatus::Miss && empty->front().examined == 0 &&
                    !empty->front().hit && old.tick == 1 && old.listener == 1 && old.owner == owner &&
                    old.status == HearingStatus::Hit && old.examined == 1 && old.hit &&
                    old.hit->tick == 1 && old.hit->ordinal == 2 && old.hit->source == 2 &&
                    old.hit->emitter == emitter && old.hit->category == 1 && !world.alive(old.hit->emitter);""",
            )

        self.check_mutations(
            "inline bool retry_and_retain()", verify,
            ("hearing->completed() != retained || ", ""),
            ("!hearing->observe({}) || hearing->completed() || !clock.complete_tick(2)",
             "!hearing->observe({})"),
            ("hearing.reset();", ""),
            ("empty->front().tick == 2", "empty->front().tick == 1"),
            ("HearingStatus::Miss", "HearingStatus::Truncated"),
            ("empty->front().examined == 0 && ", ""),
            ("!empty->front().hit && ", ""),
            ("old.hit->ordinal == 2 && ", ""),
        )

    def test_epoch_change_refuses_even_empty_input_after_identical_restore(self):
        def verify(source):
            require_order(
                source,
                "const auto rows = world.snapshot();",
                """return hearing && world.restore(rows) && world.snapshot() == rows && world.epoch() != owner.epoch &&
                    clock.advance(1) && clock.begin_tick() == 1 && !hearing->observe({}) && !hearing->completed();""",
            )

        self.check_mutations(
            "inline bool replaced_world()", verify,
            ("world.snapshot() == rows && ", ""),
            ("world.epoch() != owner.epoch", "world.epoch() == owner.epoch"),
            ("!hearing->observe({})", "hearing->observe({})"),
            (" && !hearing->completed()", ""),
        )

    def test_pulse_cap_is_separate_from_each_candidate_budget(self):
        def verify(source):
            require_order(
                source,
                "const std::array listeners{ HearingListener{ 1, owner, 1, 2.0, individual } };",
                "auto hearing = Hearing::bind(world, clock, listeners, shared);",
                "Hearing::max_pulses != 1024",
                """for (std::size_t i = 1; i <= 1025; ++i) {
                    pulses.push_back({ 1, i, 1, owner, 1 });
                }
                pulses[1023] = { 1, 1024, 2, emitter, 1 };
                if (hearing->observe(pulses) || hearing->completed()) { return false; }
                pulses.pop_back();
                if (!hearing->observe(pulses) || !clock.complete_tick(1)) { return false; }""",
                """if (individual == 1 || shared == 1) {
                    return row.status == HearingStatus::Truncated && row.examined == 1 && !row.hit;
                }
                return row.status == HearingStatus::Hit && row.examined == 1024 && row.hit &&
                    row.hit->ordinal == 1024 && row.hit->emitter == emitter;""",
            )

        self.check_mutations(
            "inline bool cutoff(std::size_t individual, std::size_t shared)", verify,
            ("i <= 1025", "i <= 1024"),
            ("pulses.pop_back();", ""),
            ("pulses[1023] = { 1, 1024, 2, emitter, 1 };", "pulses[0] = { 1, 1, 2, emitter, 1 };"),
            ("2.0, individual", "2.0, shared"),
            ("clock, listeners, shared", "clock, listeners, individual"),
            ("individual == 1 || shared == 1", "individual == 1 && shared == 1"),
            ("HearingStatus::Truncated && row.examined == 1 && !row.hit", "HearingStatus::Truncated"),
            ("row.examined == 1024 && ", ""),
            ("row.hit->ordinal == 1024 && ", ""),
        )

    def test_wrapper_requires_all_six_scenarios(self):
        def verify(source):
            self.assertEqual(source, compact("""
                namespace cases = egp::native_world_test::hearing_refusal_cases;
                const bool registration = cases::registration();
                const bool retry = cases::retry_and_retain();
                const bool replaced = cases::replaced_world();
                const bool individual = cases::cutoff(1, 1024);
                const bool shared = cases::cutoff(1024, 1);
                const bool full = cases::cutoff(1024, 1024);
                return registration && retry && replaced && individual && shared && full;
            """))

        self.check_mutations(
            "inline bool run_hearing_refusal_cases()", verify,
            ("cases::cutoff(1, 1024)", "cases::cutoff(1, 1)"),
            ("cases::cutoff(1024, 1)", "cases::cutoff(1, 1024)"),
            (" && full", ""),
        )


if __name__ == "__main__":
    unittest.main()
