"""Portable source controls for the native hearing timing witness."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "hearing_cases.h"
EXERCISE = "inline bool exercise("
BIND = "bool bind(const World &world, const FixedStep &clock) override"
COMMIT = "bool commit(World &world, Count tick) override"


class HearingCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                original, replacement = compact(old), compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_translated_boundary_and_listener_budgets_have_independent_oracles(self):
        def check(source):
            require_order(body(source, BIND), """
                const std::vector<HearingListener> listeners{
                    { 20, world.find(20), 7, 5.0, 1 },
                    { 70, world.find(70), 7, 5.0, 2 },
                };
                query = Hearing::bind(world, clock, listeners, route == Route::Shared ? 2 : 3);
                if (!query || query->completed()) { return false; }
                trace.live = query.get();
                const auto emitter = world.find(90);
                initial.push_back({ 1, 4, 90, emitter, 6 });
                if (route != Route::Miss) { initial.push_back({ 1, 9, 90, emitter, 7 }); }
            """)
            require_order(body(source, "inline RuntimeConfig settings("), """
                config.workers = 2;
                config.duration = 10;
                config.max_ticks_per_batch = 2;
                config.scene = {
                    { 20, 0, {} }, { 40, 0, { 12, 0, 0 } }, { 70, 0, {} },
                    { 89, 40, {} }, { 90, 40, { -9, 4, 0 } },
                };
            """)
            signature = """inline bool pair(const Result &rows, Count tick, Handle a, Handle b,
                Status first, Status second, std::size_t examined, std::optional<HearingPulse> hit = {})"""
            self.assertEqual(body(source, signature), compact("""
                return rows && *rows == std::vector<HearingObservation>{
                    { tick, 20, a, first, 1, std::nullopt },
                    { tick, 70, b, second, examined, hit },
                };
            """))
            require_order(body(source, EXERCISE), """
                const auto a = world.find(20), b = world.find(70), old = world.find(90);
                if (world.world_position(old) != Vec3{ 3, 4, 0 } || world.world_position(world.find(89)) != Vec3{ 12, 0, 0 }) {
                    return false;
                }
                Result first;
                const HearingPulse hit{ 1, 9, 90, old, 7 };
                if (!batched) {
                    if (!runtime.advance(10) || trace.calls != 1 || runtime.clock()->completed() != 1) { return false; }
                    first = trace.live->completed();
                    if (route == Route::Shared) {
                        return pair(first, 1, a, b, Status::Truncated, Status::Truncated, 1);
                    }
                    if (route == Route::Miss) {
                        return pair(first, 1, a, b, Status::Miss, Status::Miss, 1);
                    }
                    if (!pair(first, 1, a, b, Status::Truncated, Status::Hit, 2, hit)) { return false; }
                }
            """)

        self.assert_mutations(
            check,
            ("{ 20, world.find(20), 7, 5.0, 1 }", "{ 20, world.find(20), 7, 5.0, 2 }"),
            ("{ 70, world.find(70), 7, 5.0, 2 }", "{ 70, world.find(70), 7, 5.0, 1 }"),
            ("route == Route::Shared ? 2 : 3", "3"),
            ("{ 40, 0, { 12, 0, 0 } }", "{ 40, 0, {} }"),
            ("{ 90, 40, { -9, 4, 0 } }", "{ 90, 40, { -9, 3, 0 } }"),
            ("initial.push_back({ 1, 4, 90, emitter, 6 });", "initial.push_back({ 1, 4, 90, emitter, 7 });"),
            ("{ tick, 20, a, first, 1, std::nullopt }", "{ tick, 20, a, first, examined, std::nullopt }"),
            ("{ tick, 70, b, second, examined, hit }", "{ tick, 70, b, second, 1, hit }"),
            ("world.world_position(old) != Vec3{ 3, 4, 0 } ||", ""),
            ("!pair(first, 1, a, b, Status::Truncated, Status::Hit, 2, hit)", "false"),
            ("return pair(first, 1, a, b, Status::Truncated, Status::Truncated, 1);", "return true;"),
            ("return pair(first, 1, a, b, Status::Miss, Status::Miss, 1);", "return true;"),
        )

    def test_post_graph_witness_rejects_stale_emitter_after_real_slot_reuse(self):
        def check(source):
            require_order(source, "class Batch final : public PhysicsParticipant",
                          "~Batch() override { trace.live = nullptr; }")
            require_order(body(source, BIND), """
                const auto emitter = world.find(90);
                initial.push_back({ 1, 4, 90, emitter, 6 });
                if (route != Route::Miss) { initial.push_back({ 1, 9, 90, emitter, 7 }); }
                staged.push_back({ 2, 1, 90, emitter, 7 });
                return true;
            """)
            require_order(body(source, "inline RuntimeConfig settings("), """
                if (!present(103)) { return Commands{ Spawn{ { { 103, 0, {} } } } }; }
                return present(90) ? Commands{ Destroy{ 90 }, Spawn{ { { 91, 40, { -9, 4, 0 } } } } } : Commands{};
            """)
            self.assertEqual(body(source, COMMIT), compact("""
                if (++trace.calls != tick) { return false; }
                if (tick == 1) {
                    if (!world.alive(world.find(103)) || !query->observe(initial)) { return false; }
                } else if (tick == 2) {
                    const auto old = staged.front().emitter;
                    const auto next = world.find(91);
                    if (world.alive(old) || !world.alive(next) || next.slot != old.slot || next.epoch != old.epoch ||
                        next.generation == old.generation || !query->observe(staged)) { return false; }
                } else if (tick == 3) {
                    const std::vector<HearingPulse> pulses{
                        { tick, 2, 89, world.find(89), 7 },
                        { tick, 3, 91, world.find(91), 7 },
                    };
                    if (!query->observe(pulses)) { return false; }
                } else { return false; }
                return !query->completed();
            """))
            require_order(body(source, EXERCISE), """
                if (!runtime.advance(batched ? 20 : 10) || trace.calls != 2 || runtime.clock()->completed() != 2 ||
                    !pair(trace.live->completed(), 2, a, b, Status::Miss, Status::Miss, 1)) { return false; }
                const auto replacement = world.find(91);
                if (world.world_position(replacement) != Vec3{ 3, 4, 0 } || !runtime.advance(10) ||
                    trace.calls != 3 || runtime.clock()->completed() != 3) { return false; }
                const auto third = trace.live->completed();
                runtime.stop();
                return !trace.live && !runtime.world() && (batched || pair(first, 1, a, b, Status::Truncated, Status::Hit, 2, hit)) &&
                    pair(third, 3, a, b, Status::Truncated, Status::Hit, 2, HearingPulse{ 3, 3, 91, replacement, 7 });
            """)

        self.assert_mutations(
            check,
            ("staged.push_back({ 2, 1, 90, emitter, 7 });", ""),
            ("!world.alive(world.find(103)) ||", ""),
            ("Destroy{ 90 }, Spawn", "Destroy{ 89 }, Spawn"),
            ("const auto old = staged.front().emitter;", "const auto old = world.find(91);"),
            ("world.alive(old) ||", ""),
            ("next.slot != old.slot ||", ""),
            ("next.epoch != old.epoch ||", ""),
            ("next.generation == old.generation ||", ""),
            ("!query->observe(staged)", "false"),
            ("return !query->completed();", "return true;"),
            ("trace.calls != 2 ||", ""),
            ("runtime.clock()->completed() != 2 ||", ""),
            ("!pair(trace.live->completed(), 2, a, b, Status::Miss, Status::Miss, 1)", "false"),
            ("HearingPulse{ 3, 3, 91, replacement, 7 }", "HearingPulse{ 3, 3, 91, old, 7 }"),
            ("~Batch() override { trace.live = nullptr; }", "~Batch() override = default;"),
        )

    def test_failed_graph_exposes_no_completed_witness(self):
        def check(source):
            require_order(body(source, "inline RuntimeConfig settings("),
                          "if (route == Route::Failed) { return Commands{ Destroy{ 999 } }; }")
            require_order(body(source, EXERCISE), """
                Trace trace;
                WorldRuntime runtime;
                if (!runtime.start(settings(route)) || !runtime.attach_physics(std::make_unique<Batch>(trace, route)) ||
                    !trace.live || !runtime.world() || !runtime.clock()) { return false; }
                if (route == Route::Failed) {
                    return !runtime.advance(10) && trace.calls == 0 && !trace.live && !runtime.running() &&
                        !runtime.world() && !runtime.clock() && !runtime.advance(10);
                }
            """)
            self.assertEqual(body(source, "inline bool run_hearing_cases()"), compact("""
                namespace cases = egp::native_world_test::hearing_cases;
                return cases::exercise(cases::Route::Boundary) && cases::exercise(cases::Route::Shared) &&
                    cases::exercise(cases::Route::Miss) && cases::exercise(cases::Route::Boundary, true) &&
                    cases::exercise(cases::Route::Failed);
            """))

        self.assert_mutations(
            check,
            ("Destroy{ 999 }", "Destroy{ 90 }"),
            ("return !runtime.advance(10) && trace.calls == 0", "return runtime.advance(10) && trace.calls == 0"),
            ("trace.calls == 0 && !trace.live &&", "!trace.live &&"),
            ("trace.calls == 0 && !trace.live &&", "trace.calls == 0 &&"),
            ("!runtime.world() && !runtime.clock() && !runtime.advance(10)", "!runtime.world() && !runtime.clock()"),
            ("&& cases::exercise(cases::Route::Boundary, true)", ""),
            ("&& cases::exercise(cases::Route::Failed)", ""),
        )


if __name__ == "__main__":
    unittest.main()
