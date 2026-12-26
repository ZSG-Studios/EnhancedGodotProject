"""Source controls for the native Signal Recovery tick progress fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
PROGRESS = NATIVE / "signal_progress_cases.h"


class SignalProgressCasesTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(path=path.name, mutation=before, replacement=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_real_tick_debt_and_serial_parallel_routes(self):
        def verify(source):
            require_order(
                body(source, "inline bool trace("),
                "Standalone session; RuntimeConfig config;",
                "config.workers = workers; config.duration = 10; config.max_ticks_per_batch = 1;",
                "if (!product || !session.start_cooked(*product, std::move(config))) { return false; }",
                """if (!session.advance(4) || !matches(0, 0, 4) ||
                       !session.advance(catch_up ? 16 : 6) || !matches(catch_up ? 2 : 1, 1, 0) ||
                       !session.advance(catch_up ? 0 : 10) || !matches(2, 2, 0) ||
                       !session.advance(0) || !matches(2, 2, 0)) { return false; }""",
            )
            self.assertEqual(body(source, "inline bool run_signal_progress_cases()"), compact("""
                using egp::native_world_test::signal_progress_cases::trace;
                return trace(1, false) && trace(1, true) && trace(2, false) && trace(2, true);
            """))

        self.check_mutations(
            PROGRESS, verify,
            ("config.workers = workers;", "config.workers = 1;"),
            ("config.duration = 10;", "config.duration = 4;"),
            ("config.max_ticks_per_batch = 1;", "config.max_ticks_per_batch = 2;"),
            ("|| !matches(0, 0, 4)", ""),
            ("!session.advance(catch_up ? 16 : 6)", "!session.advance(6)"),
            ("!matches(catch_up ? 2 : 1, 1, 0)", "!matches(1, 1, 0)"),
            ("!session.advance(catch_up ? 0 : 10)", "!session.advance(10)"),
            ("|| !session.advance(0) || !matches(2, 2, 0)", ""),
            ("&& trace(1, true)", ""),
            ("&& trace(2, false)", "&& trace(1, false)"),
            ("&& trace(2, true)", ""),
        )

    def test_reverse_declaration_requires_authoritative_phase_order(self):
        def verify(source):
            require_order(
                body(source, "inline bool trace("),
                "const auto rows = scene::expected_rows();",
                "std::vector<std::pair<Phase, bool>> phases; Standalone session;",
                """for (Phase phase : { Phase::Publish, Phase::Collect }) {
                    config.systems.push_back({ { phase, phase == Phase::Publish ? 1u : 2u,
                        [phase, &rows, &phases](const Snapshot &view) {
                            phases.emplace_back(phase, view == rows);
                            return Commands{};
                        } }, {}, {}, {} });
                }""",
                "if (!product || !session.start_cooked(*product, std::move(config))) { return false; }",
                "if (!handles || !initial || !phases.empty()) { return false; }",
                "phases.size() != 2 * completed",
                """for (std::size_t i = 0; i < phases.size(); i += 2) {
                    if (phases[i] != std::pair{ Phase::Collect, true } ||
                        phases[i + 1] != std::pair{ Phase::Publish, true }) { return false; }
                }""",
            )

        self.check_mutations(
            PROGRESS, verify,
            ("{ Phase::Publish, Phase::Collect }", "{ Phase::Collect, Phase::Publish }"),
            ("phase == Phase::Publish ? 1u : 2u", "phase == Phase::Publish ? 2u : 1u"),
            ("[phase, &rows, &phases]", "[phase, rows, &phases]"),
            ("phases.emplace_back(phase, view == rows);", "phases.emplace_back(phase, true);"),
            ("return Commands{};", "return Commands{Destroy{}};"),
            ("|| !phases.empty()", ""),
            ("phases.size() != 2 * completed", "phases.size() < completed"),
            ("i += 2", "++i"),
            ("std::pair{ Phase::Collect, true }", "std::pair{ Phase::Publish, true }"),
            ("|| phases[i + 1] != std::pair{ Phase::Publish, true }", ""),
        )

        def verify_graph(source):
            require_order(
                body(source, "GraphStatus SystemGraph::build("),
                """std::sort(systems.begin(), systems.end(), [](const SystemDeclaration &a, const SystemDeclaration &b) {
                    return std::tie(a.job.phase, a.job.producer) < std::tie(b.job.phase, b.job.producer);
                });""",
                """for (std::size_t first = 0; first < systems.size();) {
                    const Phase phase = systems[first].job.phase;""",
                "while (end < systems.size() && systems[end].job.phase == phase)",
                "auto &stage = schedule.emplace_back();",
                "stage.push_back(std::move(system.job));",
            )

        self.check_mutations(
            WORLD / "system_graph.cpp", verify_graph,
            ("std::tie(a.job.phase, a.job.producer) < std::tie(b.job.phase, b.job.producer)",
             "std::tie(a.job.producer, a.job.phase) < std::tie(b.job.producer, b.job.phase)"),
            ("end < systems.size() && systems[end].job.phase == phase", "end < systems.size()"),
        )

    def test_observations_keep_live_handle_identity_and_exact_retained_product(self):
        def verify(source):
            require_order(
                body(source, "inline bool trace("),
                "const auto rows = scene::expected_rows(); const auto product = startup::cook_signal(rows);",
                "const auto handles = startup::live_handles(session, rows); const auto initial = session.outcome();",
                "if (!handles || !initial || !phases.empty()) { return false; }",
                """auto matches = [&](Count scheduled, Count completed, Count remainder) {
                    const auto outcome = session.outcome();
                    const auto *world = session.world();
                    if (!outcome || !world || session.cooked_scene() != product->get() ||
                        outcome->scheduled != scheduled || outcome->completed != completed ||
                        outcome->outstanding != scheduled - completed || outcome->remainder != remainder ||
                        outcome->state_hash != initial->state_hash || world->snapshot() != rows ||
                        phases.size() != 2 * completed) { return false; }""",
                """for (std::size_t i = 0; i < rows.size(); ++i) {
                    if (world->find(rows[i].id) != (*handles)[i] || !world->alive((*handles)[i])) { return false; }
                }""",
                """const auto rover = world->world_position(world->find(scene::rover_id));
                const auto pad = world->world_position(world->find(scene::pad_id));
                const auto west = world->world_position(world->find(scene::relay_ids.front()));
                if (!rover || !west || rover != pad) { return false; }
                const double dx = west->x - rover->x;
                const double dz = west->z - rover->z;
                return dx * dx + dz * dz == 400.0;""",
            )

        self.check_mutations(
            PROGRESS, verify,
            ("session.cooked_scene() != product->get()", "!session.cooked_scene()"),
            ("|| outcome->scheduled != scheduled", ""),
            ("|| outcome->completed != completed", ""),
            ("outcome->outstanding != scheduled - completed", "outcome->outstanding > scheduled"),
            ("|| outcome->remainder != remainder", ""),
            ("outcome->state_hash != initial->state_hash", "outcome->state_hash != world->state_hash()"),
            ("|| world->snapshot() != rows", ""),
            ("world->find(rows[i].id) != (*handles)[i]", "world->find(rows[i].id).slot != (*handles)[i].slot"),
            ("|| !world->alive((*handles)[i])", ""),
            ("|| rover != pad", ""),
            ("scene::relay_ids.front()", "scene::relay_ids.back()"),
            ("return dx * dx + dz * dz == 400.0;", "return true;"),
        )

        def verify_start(source):
            require_order(
                body(source, "inline std::optional<SceneHandles> live_handles("),
                "!world || !world->epoch()",
                "const auto handle = world->find(row.id);",
                "!world->alive(handle) || handle.epoch != world->epoch()",
                "handles[i] = handle;",
                "return handles;",
            )

        self.check_mutations(
            NATIVE / "signal_start_cases.h", verify_start,
            ("|| !world->epoch()", ""),
            ("|| handle.epoch != world->epoch()", ""),
        )

    def test_shutdown_hides_views_and_refuses_further_ticks(self):
        def verify(source):
            require_order(
                body(source, "inline bool trace("),
                """session.stop(); session.stop();
                return !session.running() && !session.world() && !session.cooked_scene() &&
                       !session.outcome() && !session.advance(10) && phases.size() == 4;""",
            )

        self.check_mutations(
            PROGRESS, verify,
            ("session.stop(); session.stop();", "session.stop();"),
            ("&& !session.world()", ""),
            ("&& !session.cooked_scene()", ""),
            ("&& !session.outcome()", ""),
            ("&& !session.advance(10)", ""),
            ("&& phases.size() == 4", ""),
        )


if __name__ == "__main__":
    unittest.main()
