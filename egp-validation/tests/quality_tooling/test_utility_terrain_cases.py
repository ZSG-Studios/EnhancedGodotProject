"""Portable source controls for the deterministic terrain lifetime trial."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/utility_terrain_cases.h"
EXERCISE = "inline bool exercise(bool fail_late, Observation &result)"
SAMPLE = "bool sample(Observation &result, Route route)"
ENTRY = "inline bool run_utility_terrain_cases()"


class UtilityTerrainCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, verify, *mutations):
        verify(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                mutant = self.source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, self.source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_three_sampler_grids_and_independent_literal_oracle(self):
        def verify(source):
            self.assertIn('#include"core/egp_world/terrain_sampler.h"', source)
            self.assertIn("#include<FastNoise/FastNoise.h>", source)
            self.assertEqual(body(source, "inline bool finite_sample("), compact("""
                return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
            """))
            self.assertIn('#include"core/egp_world/terrain_service.h"', source)
            self.assertEqual(body(source, SAMPLE), compact("""
                if (!sampler) {
                    return false;
                }
                const auto &node = *sampler;
                static_assert(std::is_same_v<decltype(node.get()), const FastNoise::Simplex *>);
                const auto read = [&](terrain::Tile tile) {
                    return route == Route::Running ? owner.sample(tile) : terrain::sample_tile(node, tile);
                };
                const auto features = node->GetActiveFeatureSet();
                const char *name = FastSIMD::GetFeatureSetString(features);
                if (!static_cast<std::uint32_t>(features) || !name || !*name) {
                    return false;
                }
                result.features = static_cast<std::uint32_t>(features);
                result.dispatch = name;
                constexpr int side = 32;
                auto a = read(terrain::Tile::Left);
                auto b = read(terrain::Tile::Left);
                if (!a || !b || a->origin_x != 0 || b->origin_x != 0 ||
                        !finite_sample(a->minimum) || !finite_sample(a->maximum) ||
                        !finite_sample(b->minimum) || !finite_sample(b->maximum) ||
                        !(a->minimum < a->maximum) || a->minimum != b->minimum || a->maximum != b->maximum) {
                    return false;
                }
                const auto &first = a->heights;
                const auto &second = b->heights;
                FastNoise::OutputMinMax measured;
                for (std::size_t i = 0; i < first.size(); ++i) {
                    if (!finite_sample(first[i]) || !finite_sample(second[i]) || first[i] < a->minimum || first[i] > a->maximum) {
                        return false;
                    }
                    measured << first[i];
                    ++result.compared;
                    if (first[i] != second[i]) {
                        ++result.mismatches;
                    }
                }
                result.minimum = measured.min;
                result.maximum = measured.max;
                if (result.mismatches || measured.min != a->minimum || measured.max != a->maximum) {
                    return false;
                }

                const auto right = read(terrain::Tile::Right);
                if (!right || right->origin_x != 31 || !finite_sample(right->minimum) ||
                        !finite_sample(right->maximum) || !(right->minimum < right->maximum)) {
                    return false;
                }
                const auto &neighbor = right->heights;

                auto oracle = FastNoise::New<FastNoise::Simplex>();
                if (!oracle || !oracle.unique() || oracle == node || oracle->GetActiveFeatureSet() != features) {
                    return false;
                }
                oracle->SetScale(100.0f);
                constexpr int edge = 31;
                constexpr int width = 63;
                std::array<float, 63 * 32> reference;
                constexpr float unwritten = std::bit_cast<float>(std::uint32_t{ 0x7fc00000u });
                reference.fill(unwritten);
                const auto whole = oracle->GenUniformGrid2D(reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337);
                if (!finite_sample(whole.min) || !finite_sample(whole.max) || !(whole.min < whole.max)) {
                    return false;
                }
                FastNoise::OutputMinMax right_range, whole_range;
                bool varied_edge = false;
                bool distinct_offset = false;
                for (int y = 0; y < side; ++y) {
                    const int row = y * side;
                    const float seam = first[row + edge];
                    if (seam != neighbor[row]) {
                        return false;
                    }
                    varied_edge |= seam != first[edge];
                    distinct_offset |= seam != neighbor[row + 1];
                    for (int x = 0; x < side; ++x) {
                        const float value = neighbor[row + x];
                        if (!finite_sample(value) || first[row + x] != reference[y * width + x] ||
                                value != reference[y * width + edge + x]) {
                            return false;
                        }
                        right_range << value;
                    }
                }
                for (float value : reference) {
                    if (!finite_sample(value)) {
                        return false;
                    }
                    whole_range << value;
                }
                if (!varied_edge || !distinct_offset || right_range.min != right->minimum || right_range.max != right->maximum ||
                        whole_range.min != whole.min || whole_range.max != whole.max) {
                    return false;
                }
                if (route == Route::Running) {
                    auto &expected = result.expected_left.emplace();
                    expected.origin_x = 0;
                    expected.minimum = expected.maximum = reference.front();
                    for (int y = 0; y < side; ++y) {
                        for (int x = 0; x < side; ++x) {
                            const float height = reference[y * width + x];
                            expected.heights[y * side + x] = height;
                            if (height < expected.minimum) {
                                expected.minimum = height;
                            }
                            if (height > expected.maximum) {
                                expected.maximum = height;
                            }
                        }
                    }
                    result.retained = std::move(a);
                    result.repeat = std::move(b);
                }
                record(Event::Compared);
                return true;
            """))

        left = "read(terrain::Tile::Left)"
        right = "read(terrain::Tile::Right)"
        oracle = "oracle->GenUniformGrid2D(reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337)"
        self.check_mutations(
            verify,
            ("const auto &node = *sampler;", "const auto node = *sampler;"),
            ("static_assert(std::is_same_v<decltype(node.get()), const FastNoise::Simplex *>);", ""),
            ("route == Route::Running ? owner.sample(tile) : terrain::sample_tile(node, tile)",
             "terrain::sample_tile(node, tile)"),
            ("route == Route::Running ? owner.sample(tile) : terrain::sample_tile(node, tile)",
             "route == Route::Initializer ? owner.sample(tile) : terrain::sample_tile(node, tile)"),
            ("result.retained = std::move(a);", ""),
            ("auto &expected = result.expected_left.emplace();", "auto expected = result.expected_left.emplace();"),
            ("const float height = reference[y * width + x];", "const float height = first[y * side + x];"),
            ("const float height = reference[y * width + x];", "const float height = second[y * side + x];"),
            ("const float height = reference[y * width + x];", "const float height = reference[y * width + edge + x];"),
            ("expected.heights[y * side + x] = height;", ""),
            ("expected.minimum = expected.maximum = reference.front();",
             "expected.minimum = a->minimum; expected.maximum = a->maximum;"),
            ("expected.minimum = height;", ""),
            ("expected.maximum = height;", ""),
            ("result.repeat = std::move(b);", "result.repeat = result.retained;"),
            ("if (!sampler) { return false; }", ""),
            ("const auto features = node->GetActiveFeatureSet();", "const auto features = FastSIMD::FeatureSet::Scalar;"),
            ("result.dispatch = name;", 'result.dispatch = "expected";'),
            ("result.features = static_cast<std::uint32_t>(features);", "result.features = 0;"),
            ("|| !name || !*name", ""),
            ("constexpr int side = 32;", "constexpr int side = 16;"),
            (f"auto a = {left};", f"auto a = {right};"),
            (f"auto b = {left};", "const auto b = a;"),
            (f"auto b = {left};", f"auto b = {right};"),
            (f"const auto right = {right};", f"const auto right = {left};"),
            (f"const auto right = {right};", "const auto right = a;"),
            ("!a || !b || ", ""),
            ("a->origin_x != 0 || b->origin_x != 0 || ", ""),
            ("right->origin_x != 31", "right->origin_x != 32"),
            ("const auto &second = b->heights;", "const auto &second = a->heights;"),
            ("const auto &neighbor = right->heights;", "const auto &neighbor = a->heights;"),
            ("!= 0x7f800000u", "== 0x7f800000u"),
            ("|| !finite_sample(b->maximum)", ""),
            ("!(a->minimum < a->maximum) || ", ""),
            ("|| a->minimum != b->minimum || a->maximum != b->maximum", ""),
            ("i < first.size()", "i + 1 < first.size()"),
            ("|| !finite_sample(second[i])", ""),
            ("|| first[i] < a->minimum || first[i] > a->maximum", ""),
            ("first[i] != second[i]", "first[i] != first[i]"),
            ("measured << first[i];", ""),
            ("++result.compared;", ""),
            ("result.mismatches || measured.min != a->minimum || measured.max != a->maximum", "result.mismatches"),
            ("FastNoise::New<FastNoise::Simplex>()", "FastNoise::New<FastNoise::Perlin>()"),
            ("auto oracle = FastNoise::New<FastNoise::Simplex>();", "auto oracle = sampler;"),
            ("|| !oracle.unique() || oracle == node", ""),
            ("|| oracle->GetActiveFeatureSet() != features", ""),
            ("oracle->SetScale(100.0f);", "oracle->SetScale(1.0f);"),
            ("constexpr int edge = 31;", "constexpr int edge = 32;"),
            ("constexpr int width = 63;", "constexpr int width = 64;"),
            (oracle, oracle.replace("oracle->", "sampler->")),
            (oracle, "egp::terrain::sample_tile(sampler, egp::terrain::Tile::Left)"),
            (oracle, oracle.replace("0.0f, 0.0f", "1.0f, 0.0f")),
            (oracle, oracle.replace("0.0f, 0.0f", "0.0f, 1.0f")),
            (oracle, oracle.replace("63, 32", "width, side")),
            (oracle, oracle.replace("1.0f, 1.0f", "0.5f, 1.0f")),
            (oracle, oracle.replace("1337", "1338")),
            ("std::array<float, 63 * 32> reference;", "auto reference = first;"),
            ("0x7fc00000u", "0x00000000u"),
            ("reference.fill(unwritten);", ""),
            ("for (int y = 0; y < side; ++y) { const int row",
             "for (int y = 0; y < side - 1; ++y) { const int row"),
            ("if (seam != neighbor[row]) { return false; }", ""),
            ("!varied_edge || !distinct_offset ||", "!distinct_offset ||"),
            ("distinct_offset |= seam != neighbor[row + 1];", "distinct_offset = true;"),
            ("for (int x = 0; x < side; ++x) { const float value",
             "for (int x = 0; x < 1; ++x) { const float value"),
            ("first[row + x] != reference[y * width + x]", "first[row + x] != reference[y * side + x]"),
            ("reference[y * width + edge + x]", "reference[y * width + side + x]"),
            ("first[row + x] != reference[y * width + x] ||", ""),
            ("|| value != reference[y * width + edge + x]", ""),
            ("!finite_sample(value) || first[row + x]", "first[row + x]"),
            ("if (!finite_sample(value)) { return false; }", ""),
            ("|| !(right->minimum < right->maximum)", ""),
            ("|| !(whole.min < whole.max)", ""),
            ("right_range << value;", ""),
            ("whole_range << value;", ""),
            ("|| right_range.min != right->minimum", ""),
            ("|| right_range.max != right->maximum", ""),
            ("whole_range.min != whole.min ||", ""),
            ("|| whole_range.max != whole.max", ""),
            ("record(Event::Compared); return true;", "return true;"),
            ("if (!varied_edge || !distinct_offset ||", "record(Event::Compared); if (!varied_edge || !distinct_offset ||"),
        )

    def test_owner_binding_keeps_sampling_closed_and_unwinds_in_reverse(self):
        def verify(source):
            self.assertIn(compact("""
                struct Trial {
                    terrain::TerrainService owner;
                    std::optional<const terrain::Generator> sampler;
            """), source)
            self.assertEqual(body(source, "void record(Event event)"), compact("""
                if (count == trace.size()) { valid = false; return; }
                trace[count++] = event;
            """))
            self.assertEqual(body(source, "bool closed() const"), compact("""
                return !owner.sample(terrain::Tile::Left) && !owner.sample(terrain::Tile::Right);
            """))
            self.assertEqual(body(source, EXERCISE), compact("""
                using Service = Lifecycle::Service;
                using State = Lifecycle::State;
                Trial trial;
                result = {};
                const UtilitySelection selection{ UtilityPresence::Unresolved, UtilityPresence::Required, UtilityPresence::Unresolved };
                auto provider = trial.owner.registration();
                provider.initialize = [&, start = std::move(provider.initialize)] {
                    if (!start()) {
                        return false;
                    }
                    trial.valid &= trial.closed();
                    trial.record(Event::TerrainStart);
                    return true;
                };
                provider.shutdown = [&, stop = std::move(provider.shutdown)] {
                    trial.valid &= !trial.sampler && trial.closed();
                    stop();
                    trial.valid &= trial.closed();
                    trial.record(Event::TerrainStop);
                };
                Service sampler{ "grid_sampler", { "egp_terrain" },
                    trial.owner.dependent_initializer([&](const terrain::Generator &node) {
                        if (!node.unique() || trial.sampler || !trial.closed()) {
                            return false;
                        }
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

                std::vector<Service> services{ sampler };
                if (check_utilities(selection, services).terrain != UtilityStatus::Missing) {
                    return false;
                }
                services.push_back(provider);
                services.back().shutdown = {};
                if (check_utilities(selection, services).terrain != UtilityStatus::Invalid) {
                    return false;
                }
                services.back() = provider;
                services.push_back(provider);
                if (check_utilities(selection, services).terrain != UtilityStatus::Duplicate) {
                    return false;
                }
                {
                    Lifecycle duplicate(services);
                    if (duplicate.start() || duplicate.state() != State::Failed) {
                        return false;
                    }
                }
                services.pop_back();
                if (fail_late) {
                    services.push_back({ "comparison", { "grid_sampler" }, [&]() {
                        if (!trial.sampler || !trial.closed()) {
                            return false;
                        }
                        const auto temporary = *trial.sampler;
                        if (temporary.use_count() == 3 && trial.sample(result, Trial::Route::Initializer) && trial.closed()) {
                            trial.record(Event::Refused);
                        }
                        return false;
                    }, [&]() { trial.valid = false; } });
                }
                const auto checked = check_utilities(selection, services);
                if (!checked.matches_selected() || checked.terrain != UtilityStatus::Present || trial.count ||
                        trial.sampler || !trial.closed()) {
                    return false;
                }
                {
                    Lifecycle lifecycle(std::move(services));
                    if (fail_late) {
                        if (trial.owner.start(lifecycle) || lifecycle.state() != State::Failed || trial.count != 6 ||
                                trial.sampler || !trial.closed()) {
                            return false;
                        }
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
                }
                const std::size_t stop = fail_late ? 4 : 3;
                return !trial.sampler && trial.closed() && trial.valid && trial.count == stop + 2 &&
                        trial.trace[0] == Event::TerrainStart &&
                        trial.trace[1] == Event::SamplerStart && trial.trace[2] == Event::Compared &&
                        (!fail_late || trial.trace[3] == Event::Refused) && trial.trace[stop] == Event::SamplerStop &&
                        trial.trace[stop + 1] == Event::TerrainStop && result.compared == 1024 && !result.mismatches;
            """))

        self.check_mutations(
            verify,
            ("terrain::TerrainService owner;", ""),
            ("std::optional<const terrain::Generator> sampler;", "std::optional<terrain::Generator> sampler;"),
            ("if (count == trace.size()) { valid = false; return; }", "if (count == trace.size()) { return; }"),
            ("&& !owner.sample(terrain::Tile::Right)", ""),
            ("trial.owner.registration()", "other.registration()"),
            ("if (!start()) { return false; }", ""),
            ("trial.valid &= trial.closed(); trial.record(Event::TerrainStart);", "trial.record(Event::TerrainStart);"),
            ("trial.valid &= !trial.sampler && trial.closed();", ""),
            ("stop(); trial.valid &= trial.closed(); trial.record(Event::TerrainStop);", "trial.record(Event::TerrainStop);"),
            ("stop(); trial.valid &= trial.closed(); trial.record(Event::TerrainStop);", "stop(); trial.record(Event::TerrainStop);"),
            ('"grid_sampler", { "egp_terrain" },', '"grid_sampler", {},'),
            ("trial.owner.dependent_initializer(", "other.dependent_initializer("),
            ("!node.unique() || trial.sampler || !trial.closed()", "trial.sampler || !trial.closed()"),
            ("trial.sampler.emplace(node);", "trial.sampler.emplace(terrain::make_generator());"),
            ("*trial.sampler == node && node.use_count() == 2 && trial.closed()", "node.use_count() == 2"),
            ("node.use_count() == 2", "node.use_count() == 3"),
            ("trial.sampler->use_count() == 2", "trial.sampler->use_count() == 3"),
            ("trial.sampler.reset();", ""),
            ("trial.sampler.reset(); trial.valid &= trial.closed();", "trial.sampler.reset();"),
            ("std::vector<Service> services{ sampler };", "std::vector<Service> services{ provider };"),
            ("services.back().shutdown = {};", ""),
            ("UtilityStatus::Missing", "UtilityStatus::Present"),
            ("UtilityStatus::Invalid", "UtilityStatus::Present"),
            ("UtilityStatus::Duplicate", "UtilityStatus::Present"),
            ("duplicate.start() ||", ""),
            ("|| trial.count || trial.sampler || !trial.closed()", "|| trial.sampler || !trial.closed()"),
            ("|| trial.count || trial.sampler || !trial.closed()", "|| trial.count || trial.sampler"),
            ("if (!trial.sampler || !trial.closed()) { return false; }", ""),
            ("const auto temporary = *trial.sampler;", "const auto &temporary = *trial.sampler;"),
            ("temporary.use_count() == 3 && trial.sample(result, Trial::Route::Initializer) && trial.closed()",
             "temporary.use_count() == 3"),
            ("Trial::Route::Initializer) && trial.closed()", "Trial::Route::Initializer)"),
            ("return false; }, [&]() { trial.valid = false; }", "return true; }, [&]() { trial.valid = false; }"),
            ("[&]() { trial.valid = false; } });", "[&]() {} });"),
            ("if (trial.owner.start(lifecycle) ||", "if (lifecycle.start() ||"),
            ("else if (!trial.owner.start(lifecycle) ||", "else if (!lifecycle.start() ||"),
            ("|| trial.count != 6", ""),
            ("|| !trial.sample(result, Trial::Route::Running)", ""),
            ("lifecycle.stop(); lifecycle.stop();", "lifecycle.stop();"),
            ("|| !trial.closed() || trial.owner.start(lifecycle) || lifecycle.start()", ""),
            ("return !trial.sampler && trial.closed() && trial.valid", "return trial.valid"),
            ("trial.trace[stop] == Event::SamplerStop", "trial.trace[stop] == Event::TerrainStop"),
            ("trial.count == stop + 2", "trial.count >= stop + 2"),
            ("result.compared == 1024", "result.compared > 0"),
            ("&& !result.mismatches;", ";"),
        )

    def test_running_grids_survive_both_trials_with_exact_observations(self):
        def verify(source):
            observation = body(source, "struct Observation")
            self.assertIn(compact("std::optional<terrain::Grid> retained, repeat;"), observation)
            self.assertIn(compact("std::optional<terrain::Grid> expected_left;"), observation)
            self.assertEqual(body(source, ENTRY), compact("""
                namespace cases = egp::native_world_test::utility_terrain_cases;
                cases::Observation normal, rollback;
                const bool stopped = cases::exercise(false, normal);
                const bool failed_cleanly = cases::exercise(true, rollback);
                return stopped && failed_cleanly && normal.retained && normal.repeat && !rollback.retained && !rollback.repeat &&
                        normal.expected_left && !rollback.expected_left &&
                        normal.retained->origin_x == normal.expected_left->origin_x &&
                        normal.repeat->origin_x == normal.expected_left->origin_x &&
                        normal.retained->heights == normal.expected_left->heights &&
                        normal.repeat->heights == normal.expected_left->heights &&
                        normal.retained->minimum == normal.expected_left->minimum && normal.retained->maximum == normal.expected_left->maximum &&
                        normal.repeat->minimum == normal.expected_left->minimum && normal.repeat->maximum == normal.expected_left->maximum &&
                        normal.retained->origin_x == 0 && normal.retained->origin_x == normal.repeat->origin_x &&
                        normal.retained->heights == normal.repeat->heights &&
                        normal.retained->minimum == normal.minimum && normal.retained->maximum == normal.maximum &&
                        normal.retained->minimum == normal.repeat->minimum && normal.retained->maximum == normal.repeat->maximum &&
                        normal.dispatch == rollback.dispatch && normal.features == rollback.features &&
                        normal.minimum == rollback.minimum && normal.maximum == rollback.maximum;
            """))

        self.check_mutations(
            verify,
            ("cases::exercise(true, rollback)", "cases::exercise(false, rollback)"),
            ("&& !rollback.retained && !rollback.repeat", ""),
            ("normal.retained->origin_x == 0 &&", ""),
            ("normal.retained->origin_x == normal.repeat->origin_x &&", ""),
            ("normal.retained->heights == normal.repeat->heights &&", ""),
            ("normal.retained->heights == normal.repeat->heights",
             "normal.retained->heights == normal.retained->heights"),
            ("std::optional<terrain::Grid> expected_left;", "const terrain::Grid *expected_left;"),
            ("normal.expected_left && !rollback.expected_left &&", ""),
            ("normal.retained->heights == normal.expected_left->heights &&", ""),
            ("normal.repeat->heights == normal.expected_left->heights &&", ""),
            ("normal.retained->heights == normal.expected_left->heights && "
             "normal.repeat->heights == normal.expected_left->heights &&", ""),
            ("normal.repeat->heights == normal.expected_left->heights",
             "normal.repeat->heights == normal.retained->heights"),
            ("normal.retained->origin_x == normal.expected_left->origin_x &&", ""),
            ("normal.repeat->origin_x == normal.expected_left->origin_x &&", ""),
            ("normal.retained->minimum == normal.expected_left->minimum &&", ""),
            ("normal.retained->maximum == normal.expected_left->maximum &&", ""),
            ("normal.repeat->minimum == normal.expected_left->minimum &&", ""),
            ("normal.repeat->maximum == normal.expected_left->maximum &&", ""),
            ("normal.retained->minimum == normal.minimum &&", ""),
            ("normal.retained->maximum == normal.maximum &&", ""),
            ("normal.retained->minimum == normal.repeat->minimum &&", ""),
            ("normal.retained->maximum == normal.repeat->maximum &&", ""),
            ("normal.dispatch == rollback.dispatch &&", ""),
            ("normal.features == rollback.features &&", ""),
            ("normal.minimum == rollback.minimum &&", ""),
            ("normal.maximum == rollback.maximum", "true"),
        )


if __name__ == "__main__":
    unittest.main()
