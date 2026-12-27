"""Portable source controls for a refused terrain sampler startup."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
REFUSAL = "terrain_service_refusal_cases.h"
LATE = "utility_terrain_cases.h"


class TerrainServiceRefusalCasesTests(unittest.TestCase):
    def check(self, name, verify, *mutations):
        source = compact((NATIVE / name).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=name, before=before, after=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_dependent_refuses_after_scoped_copy_without_publishing(self):
        def verify(source):
            require_order(body(source, "inline bool exercise()"), """
                terrain::TerrainService owner;
                terrain::Generator sampler;
                unsigned provider_starts = 0, provider_stops = 0;
                unsigned sampler_starts = 0, sampler_stops = 0;
                bool refused = false, released = false;
            """, """
                Lifecycle::Service dependent{"grid_sampler", {"egp_terrain"},
                    owner.dependent_initializer([&](const terrain::Generator &node) {
                        ++sampler_starts;
                        if (provider_starts != 1 || provider_stops || !node || !node.unique() || !hidden()) {
                            return false;
                        }
                        {
                            terrain::Generator staged = node;
                            if (staged.use_count() != 2 || node.use_count() != 2 || !hidden()) { return false; }
                        }
                        refused = node.unique() && hidden();
                        return false;
                    }), [&] { ++sampler_stops; }};
            """)

        self.check(REFUSAL, verify,
                   ("terrain::Generator staged = node;", "sampler = node;"),
                   ("{ terrain::Generator staged = node;", "terrain::Generator staged = node;"),
                   ("staged.use_count() != 2 || node.use_count() != 2", "staged.use_count() != 2"),
                   ("refused = node.unique() && hidden();", "refused = true;"),
                   ("++sampler_starts;", "++sampler_starts; return false;"),
                   ("refused = node.unique() && hidden(); return false;",
                    "refused = node.unique() && hidden(); return true;"))

    def test_actual_rows_select_the_provider_without_starting_either(self):
        def verify(source):
            require_order(body(source, "inline bool exercise()"), """
                }), [&] { ++sampler_stops; }};
                const UtilitySelection selected{
                    UtilityPresence::Unresolved, UtilityPresence::Required, UtilityPresence::Unresolved
                };
                std::vector<Lifecycle::Service> rows;
                rows.push_back(std::move(dependent));
                const auto missing = check_utilities(selected,rows);
                if (missing.terrain != UtilityStatus::Missing || missing.matches_selected()) { return false; }
                rows.push_back(std::move(provider));
                const auto present = check_utilities(selected,rows);
                if (present.terrain != UtilityStatus::Present || !present.matches_selected() ||
                    provider_starts || provider_stops || sampler_starts || sampler_stops || !hidden()) {
                    return false;
                }
            """)

        self.check(REFUSAL, verify,
                   ("rows.push_back(std::move(dependent));", ""),
                   ("rows.push_back(std::move(provider));", ""),
                   ("|| missing.matches_selected()", ""),
                   ("|| !present.matches_selected()", ""),
                   ("sampler_starts || sampler_stops || !hidden()", "!hidden()"),
                   ("provider_starts || provider_stops || sampler_starts || sampler_stops || !hidden()",
                    "provider_starts || provider_stops || sampler_starts || !hidden()"),
                   ("}), [&] { ++sampler_stops; }}; const UtilitySelection selected",
                    "}), [&] { ++sampler_stops; }}; dependent.shutdown(); const UtilitySelection selected"))

    def test_failed_start_releases_only_provider_and_sampling_stays_hidden(self):
        def verify(source):
            require_order(body(source, "inline bool exercise()"), """
                const auto hidden = [&] {
                    return !sampler && !owner.sample(terrain::Tile::Left) && !owner.sample(terrain::Tile::Right);
                };
                auto provider = owner.registration();
                provider.initialize = [&,start = std::move(provider.initialize)] {
                    ++provider_starts;
                    return start();
                };
                provider.shutdown = [&,stop = std::move(provider.shutdown)] {
                    ++provider_stops;
                    const bool unwinding = refused && hidden();
                    stop();
                    released = unwinding && hidden();
                };
            """, """
                const auto rolled_back = [&] {
                    return refused && released && provider_starts == 1 && provider_stops == 1 &&
                        sampler_starts == 1 && sampler_stops == 0 && hidden();
                };
                {
                    Lifecycle graph(std::move(rows));
                    if (graph.state() != State::Ready || owner.start(graph) ||
                        graph.state() != State::Failed || !rolled_back()) { return false; }
                    graph.stop();
                    graph.stop();
                    if (owner.start(graph) || graph.start() || graph.state() != State::Failed || !rolled_back()) {
                        return false;
                    }
                }
                return rolled_back();
            """)
            self.assertEqual(body(source, "inline bool run_terrain_service_refusal_cases()"), compact(
                "return egp::native_world_test::terrain_service_refusal_cases::exercise();"
            ))

        self.check(REFUSAL, verify,
                   ("&& !owner.sample(terrain::Tile::Right)", ""),
                   ("return start();", "return true;"),
                   ("const bool unwinding = refused && hidden();", "const bool unwinding = refused;"),
                   ("stop(); released = unwinding && hidden();", "released = unwinding && hidden();"),
                   ("released = unwinding && hidden();", "released = unwinding;"),
                   ("provider_stops == 1 &&", ""),
                   ("sampler_stops == 0 &&", ""),
                   ("graph.stop(); graph.stop();", "graph.stop();"),
                   ("owner.start(graph) || graph.start()", "owner.start(graph)"),
                   ("return rolled_back();", "return true;"),
                   ("return egp::native_world_test::terrain_service_refusal_cases::exercise();", "return true;"))

    def test_original_late_rollback_still_attempts_comparison_and_releases_in_order(self):
        def verify(source):
            self.assertIn(compact("std::optional<const terrain::Generator> sampler;"), body(source, "struct Trial"))
            self.assertEqual(body(source, "bool closed() const"), compact(
                "return !owner.sample(terrain::Tile::Left) && !owner.sample(terrain::Tile::Right);"
            ))
            require_order(body(source, "bool sample(Observation &result, Route route)"), """
                if (!sampler) { return false; }
                const auto &node = *sampler;
                static_assert(std::is_same_v<decltype(node.get()), const FastNoise::Simplex *>);
                const auto read = [&](terrain::Tile tile) {
                    return route == Route::Running ? owner.sample(tile) : terrain::sample_tile(node, tile);
                };
            """, "auto a = read(terrain::Tile::Left); auto b = read(terrain::Tile::Left);",
                "const auto right = read(terrain::Tile::Right);",
                "auto oracle = FastNoise::New<FastNoise::Simplex>();",
                "if (!oracle || !oracle.unique() || oracle == node || oracle->GetActiveFeatureSet() != features)",
                "oracle->GenUniformGrid2D(reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337)",
                "first[row + x] != reference[y * width + x] || value != reference[y * width + edge + x]",
                "record(Event::Compared); return true;")
            require_order(body(source, "inline bool exercise(bool fail_late"), """
                provider.shutdown = [&, stop = std::move(provider.shutdown)] {
                    trial.valid &= !trial.sampler && trial.closed();
                    stop();
                    trial.valid &= trial.closed();
                    trial.record(Event::TerrainStop);
                };
                Service sampler{ "grid_sampler", { "egp_terrain" },
                    trial.owner.dependent_initializer([&](const terrain::Generator &node) {
                        if (!node.unique() || trial.sampler || !trial.closed()) { return false; }
                        trial.sampler.emplace(node);
                        trial.valid &= *trial.sampler == node && node.use_count() == 2 && trial.closed();
                        trial.record(Event::SamplerStart);
                        return true;
                    }), [&]() {
                        trial.valid &= trial.sampler && trial.sampler->use_count() == 2 && trial.closed();
                        trial.sampler.reset();
                        trial.valid &= trial.closed();
                        trial.record(Event::SamplerStop);
                    } };
            """, """
                if (fail_late) {
                    services.push_back({"comparison", {"grid_sampler"}, [&]() {
                        if (!trial.sampler || !trial.closed()) { return false; }
                        const auto temporary = *trial.sampler;
                        if (temporary.use_count() == 3 && trial.sample(result, Trial::Route::Initializer) && trial.closed()) {
                            trial.record(Event::Refused);
                        }
                        return false;
                    }, [&]() { trial.valid = false; }});
                }
            """, """
                Lifecycle lifecycle(std::move(services));
                if (fail_late) {
                    if (trial.owner.start(lifecycle) || lifecycle.state() != State::Failed || trial.count != 6 ||
                        trial.sampler || !trial.closed()) { return false; }
                } else if (!trial.owner.start(lifecycle) || lifecycle.state() != State::Running ||
                        !trial.sample(result, Trial::Route::Running)) {
                    return false;
                }
                lifecycle.stop();
                lifecycle.stop();
                if (lifecycle.state() != (fail_late ? State::Failed : State::Stopped) ||
                        trial.sampler || !trial.closed() || trial.owner.start(lifecycle) || lifecycle.start()) {
                    return false;
                }
            """, """
                const std::size_t stop = fail_late ? 4 : 3;
                return !trial.sampler && trial.closed() && trial.valid && trial.count == stop + 2 &&
                    trial.trace[0] == Event::TerrainStart && trial.trace[1] == Event::SamplerStart &&
                    trial.trace[2] == Event::Compared &&
                    (!fail_late || trial.trace[3] == Event::Refused) && trial.trace[stop] == Event::SamplerStop &&
                    trial.trace[stop + 1] == Event::TerrainStop && result.compared == 1024 && !result.mismatches;
            """)
            require_order(body(source, "inline bool run_utility_terrain_cases()"), """
                const bool stopped = cases::exercise(false,normal);
                const bool failed_cleanly = cases::exercise(true,rollback);
                return stopped && failed_cleanly && normal.retained && normal.repeat &&
                    !rollback.retained && !rollback.repeat && normal.expected_left && !rollback.expected_left &&
            """)

        self.check(LATE, verify,
                   ("std::optional<const terrain::Generator>", "std::optional<terrain::Generator>"),
                   ("trial.sampler.emplace(node);", ""),
                   ("trial.sampler.reset();", ""),
                   ("trial.sampler->use_count() == 2", "true"),
                   ("const auto temporary = *trial.sampler;", "trial.sampler.reset();"),
                   ("temporary.use_count() == 3 &&", ""),
                   ("trial.sample(result, Trial::Route::Initializer) &&", ""),
                   ("Trial::Route::Initializer", "Trial::Route::Running"),
                   ("Trial::Route::Initializer) && trial.closed()", "Trial::Route::Initializer)"),
                   ("terrain::sample_tile(node, tile)", "owner.sample(tile)"),
                   ("oracle == node ||", ""),
                   ("first[row + x] != reference[y * width + x] ||", ""),
                   ("lifecycle.state() != State::Failed", "lifecycle.state() != State::Running"),
                   ("fail_late ? State::Failed : State::Stopped", "State::Stopped"),
                   ("lifecycle.stop(); lifecycle.stop();", "trial.sampler.reset(); lifecycle.stop();"),
                   ("|| trial.owner.start(lifecycle) || lifecycle.start()", ""),
                   ("trial.trace[2] == Event::Compared &&", ""),
                   ("trial.trace[3] == Event::Refused", "true"),
                   ("trial.record(Event::Refused);", "trial.sampler.reset(); trial.record(Event::Refused);"),
                   ("!rollback.expected_left &&", ""),
                   ("trial.trace[stop] == Event::SamplerStop", "trial.trace[stop] == Event::TerrainStop"),
                   ("cases::exercise(true,rollback)", "true"),
                   ("return stopped && failed_cleanly &&", "return stopped &&"))


if __name__ == "__main__":
    unittest.main()
