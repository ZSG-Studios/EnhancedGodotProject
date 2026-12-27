"""Portable source controls for the selected terrain and WorldRuntime bootstrap."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_bootstrap_cases.h"


class TerrainBootstrapCasesTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                changed = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_one_checked_runtime_depends_on_one_real_terrain_owner(self):
        def verify(source):
            trial = body(source, "inline bool trial(Batch &batch, bool invalid_clock)")
            for token in ("terrain::TerrainService", "WorldRuntime",
                          "owner.registration()", "Lifecycle graph(std::move(rows));",
                          "runtime.start_bound(", "owner.start(graph)", "return true;"):
                self.assertEqual(trial.count(compact(token)), 1)
            require_order(trial, """
                const auto recipe = terrain_identity_cases::reference_recipe();
                const auto binding = terrain::GeneratorBinding::make(recipe);
                if (!binding) { return false; }
                RuntimeConfig config;
                config.duration = invalid_clock ? 0 : 10;
                config.scene = { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } };
                config.systems = {
                    { { Phase::Simulate, 1, [](const Snapshot &) { return Commands{ Destroy{ 20 } }; } }, {}, {}, {} },
                };
                WorldCheckpoint expected;
                expected.generator = recipe;
                expected.records = config.scene;
                terrain::TerrainService owner;
                WorldRuntime runtime;
                int order = 0, acquired = 0, attempted = 0, stopped = 0, released = 0;
                bool refused = false, closed_at_release = false;
                auto provider = owner.registration();
                provider.initialize = [&, acquire = std::move(provider.initialize)] {
                    if (!acquire()) { return false; }
                    acquired = ++order;
                    return true;
                };
                provider.shutdown = [&, release = std::move(provider.shutdown)] {
                    closed_at_release = closed(runtime) && !owner.sample(Tile::Left);
                    release();
                    released = ++order;
                };
                std::vector<Lifecycle::Service> rows;
                rows.push_back({ "bound_world", { "egp_terrain" }, [&] {
                    attempted = ++order;
                    const bool started = runtime.start_bound(std::move(config), *binding);
                    refused = !started;
                    return started;
                }, [&] {
                    runtime.stop();
                    stopped = ++order;
                } });
                rows.push_back(std::move(provider));
                UtilitySelection selection;
                selection.terrain = UtilityPresence::Required;
                const auto checked = check_utilities(selection, rows);
                if (!checked.matches_selected() || checked.terrain != UtilityStatus::Present) {
                    return false;
                }
                Lifecycle graph(std::move(rows));
                const bool started = owner.start(graph);
                if (acquired != 1 || attempted != 2 || refused != invalid_clock || started == invalid_clock) {
                    return false;
                }
            """)

        self.check(verify,
                   ("terrain::TerrainService owner;", "terrain::TerrainService owner; terrain::TerrainService fallback;"),
                   ("auto provider = owner.registration();", "auto provider = owner.registration(); owner.registration();"),
                   ("if (!binding) { return false; }", ""),
                   ("config.duration = invalid_clock ? 0 : 10;", "config.duration = 10;"),
                   ("if (!acquire()) { return false; }", "(void)acquire();"),
                   ('"bound_world", { "egp_terrain" }', '"egp_terrain", { "bound_world" }'),
                   ('"bound_world", { "egp_terrain" }', '"bound_world", {}'),
                   ("runtime.start_bound(std::move(config), *binding)", "runtime.start(std::move(config))"),
                   ("refused = !started; return started;", "refused = !started; return true;"),
                   ("checked.terrain != UtilityStatus::Present", "false"),
                   ("owner.start(graph)", "graph.start()"),
                   ("acquired != 1 || attempted != 2", "acquired != 2 || attempted != 1"),
                   (" || refused != invalid_clock", ""),
                   (" || started == invalid_clock", ""))

    def test_running_runtime_ticks_once_and_regenerates_checked_grids(self):
        def verify(source):
            trial = body(source, "inline bool trial(Batch &batch, bool invalid_clock)")
            self.assertEqual(trial.count("runtime.advance("), 1)
            self.assertEqual(trial.count("terrain::regenerate("), 2)
            self.assertNotIn("terrain::sample_tile(", trial)
            self.assertNotIn("terrain::make_generator(", trial)
            require_order(trial, """
                } else {
                    if (graph.state() != Lifecycle::State::Running || order != 2 ||
                            capture_runtime_checkpoint(runtime) != expected) { return false; }
                    const auto *initial = runtime.world();
                    if (!initial || !initial->epoch() || initial->generator() != expected.generator) { return false; }
                    const auto epoch = initial->epoch();
                    batch.left = terrain::regenerate(*initial, owner, { epoch, recipe, Tile::Left });
                    if (!batch.left || !runtime.advance(10)) { return false; }
                    expected.tick = 1;
                    expected.records.pop_back();
                    expected.retired_ids = { 20 };
                    const auto *live = runtime.world();
                    if (!live || live->epoch() != epoch || live->generator() != expected.generator ||
                            !runtime.clock() || runtime.clock()->completed() != 1 ||
                            capture_runtime_checkpoint(runtime) != expected) { return false; }
                    batch.right = terrain::regenerate(*live, owner, { live->epoch(), recipe, Tile::Right });
                    if (!retained(batch)) { return false; }
                }
            """)
            self.assertEqual(body(source, "inline bool retained(const Batch &batch)"), compact("""
                if (!batch.left || !batch.right) { return false; }
                const bool left_matches = matches(batch, *batch.left, 0);
                const bool right_matches = matches(batch, *batch.right, 31);
                return left_matches && right_matches && batch.left->heights != batch.right->heights;
            """))

        self.check(verify,
                   ("Lifecycle::State::Running || order != 2", "Lifecycle::State::Starting || order != 2"),
                   ("!initial->epoch() || ", ""),
                   ("!runtime.advance(10)", "!runtime.advance(20)"),
                   ("if (!batch.left || !runtime.advance(10)) { return false; }", ""),
                   ("expected.records.pop_back();", ""),
                   ("expected.retired_ids = { 20 };", "expected.retired_ids = { 10 };"),
                   ("runtime.clock()->completed() != 1", "runtime.clock()->completed() != 2"),
                   ("terrain::regenerate(*live, owner, { live->epoch(), recipe, Tile::Right })",
                    "terrain::regenerate(*initial, owner, { epoch, recipe, Tile::Right })"),
                   ("terrain::regenerate(*live, owner, { live->epoch(), recipe, Tile::Right })",
                    "owner.sample(Tile::Right)"),
                   ("if (!retained(batch)) { return false; }", "return true;"),
                   ("matches(batch, *batch.right, 31)", "matches(batch, *batch.left, 0)"),
                   ("matches(batch, *batch.left, 0)", "true"),
                   ("matches(batch, *batch.right, 31)", "true"),
                   ("left_matches && right_matches &&", "left_matches &&"),
                   ("&& batch.left->heights != batch.right->heights", ""),
                   ("batch.left->heights != batch.right->heights", "batch.left->heights == batch.right->heights"),
                   ("batch.left->heights != batch.right->heights", "batch.left->origin_x != batch.right->origin_x"))

    def test_matching_seam_and_restamped_origin_do_not_prove_distinct_crops(self):
        # Model the retained predicate, with the real fixture shape pinned above.
        # Period 31 gives equal same-index crops despite a varying shared seam.
        def crop(wide, origin):
            return tuple(wide[63 * z + origin + x] for z in range(32) for x in range(32))

        def grid(wide, origin):
            heights = crop(wide, origin)
            return origin, heights, min(heights), max(heights)

        def matches(wide, tile, origin):
            return tile == grid(wide, origin) and tile[2] < tile[3]

        for periodic in (True, False):
            with self.subTest(periodic=periodic):
                wide = tuple(float(100 * z + x % 31 + int(not periodic and x > 31))
                             for z in range(32) for x in range(63))
                left, right = grid(wide, 0), grid(wide, 31)
                restamped = (31, *left[1:])
                seam = left[1][31::32]
                self.assertEqual(seam, right[1][::32])
                self.assertEqual(seam, restamped[1][::32])
                self.assertGreater(len(set(seam)), 1)

                for right_candidate, old_expected, new_expected in (
                    (right, True, not periodic),
                    (restamped, periodic, False),
                ):
                    old_accepts = matches(wide, left, 0) and matches(wide, right_candidate, 31)
                    new_accepts = old_accepts and left[1] != right_candidate[1]
                    self.assertEqual(old_accepts, old_expected)
                    self.assertEqual(new_accepts, new_expected)

    def test_failed_start_never_publishes_and_cleanup_is_once_in_reverse_order(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool closed(const WorldRuntime &runtime)"), compact("""
                return !runtime.running() && !runtime.world() && !runtime.clock() && !runtime.registry() &&
                        !runtime.components() && !runtime.tag_state() && !capture_runtime_checkpoint(runtime);
            """))
            trial = body(source, "inline bool trial(Batch &batch, bool invalid_clock)")
            self.assertEqual(trial.count("graph.stop();"), 2)
            require_order(trial,
                          "closed_at_release = closed(runtime) && !owner.sample(Tile::Left); release(); released = ++order;",
                          "runtime.stop(); stopped = ++order;", """
                if (invalid_clock) {
                    if (graph.state() != Lifecycle::State::Failed || stopped != 0 || released != 3 ||
                            !closed_at_release || !closed(runtime) || owner.sample(Tile::Right)) {
                        return false;
                    }
                } else {
            """, """
                graph.stop();
                graph.stop();
                return graph.state() == (invalid_clock ? Lifecycle::State::Failed : Lifecycle::State::Stopped) &&
                        stopped == (invalid_clock ? 0 : 3) && released == (invalid_clock ? 3 : 4) && order == released &&
                        closed_at_release && closed(runtime) && !owner.sample(Tile::Left) && !owner.sample(Tile::Right);
            """)

        self.check(verify,
                   ("closed_at_release = closed(runtime) && !owner.sample(Tile::Left); release();",
                    "release(); closed_at_release = closed(runtime) && !owner.sample(Tile::Left);"),
                   ("runtime.stop();", ""),
                   ("stopped != 0 || released != 3", "released != 3"),
                   ("|| !closed(runtime) || owner.sample(Tile::Right)", "|| !closed(runtime)"),
                   ("graph.stop(); graph.stop();", "graph.stop();"),
                   ("released == (invalid_clock ? 3 : 4)", "released >= (invalid_clock ? 3 : 4)"),
                   ("closed_at_release && closed(runtime) && !owner.sample(Tile::Left) && !owner.sample(Tile::Right)",
                    "closed_at_release && closed(runtime)"),
                   ("&& !capture_runtime_checkpoint(runtime)", ""))

    def test_wrapper_requires_both_trials_and_checks_retained_values_afterward(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_terrain_bootstrap_cases()"), compact("""
                namespace cases = egp::native_world_test::terrain_bootstrap_cases;
                cases::Batch grids{}, failed{};
                const bool success = egp::native_world_test::terrain_regeneration_cases::reference_batch(grids) &&
                        cases::trial(grids, false) && cases::retained(grids);
                const bool rollback = cases::trial(failed, true) && !failed.left && !failed.right;
                return success && rollback;
            """))

        self.check(verify,
                   ("terrain_regeneration_cases::reference_batch(grids) &&", ""),
                   ("cases::trial(grids, false) && cases::retained(grids)", "cases::trial(grids, false)"),
                   ("cases::trial(failed, true)", "cases::trial(failed, false)"),
                   ("&& !failed.left && !failed.right", ""),
                   ("return success && rollback;", "return success;"),
                   ("const bool rollback = cases::trial(failed, true)", "return success; const bool rollback = cases::trial(failed, true)"))


if __name__ == "__main__":
    unittest.main()
