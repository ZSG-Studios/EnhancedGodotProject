"""Portable source controls for the deterministic terrain lifetime trial."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/utility_terrain_cases.h"
EXERCISE = "inline bool exercise(bool fail_late, Observation &result)"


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

    def test_public_simplex_samples_every_finite_pair_on_observed_dispatch(self):
        def verify(source):
            self.assertIn("#include<FastNoise/FastNoise.h>", source)
            self.assertEqual(body(source, "inline bool finite_sample("), compact("""
                return (std::bit_cast<std::uint32_t>(value) & 0x7f800000u) != 0x7f800000u;
            """))
            require_order(
                body(source, "struct Trial"),
                "FastNoise::SmartNode<FastNoise::Simplex> terrain;",
                "FastNoise::SmartNode<FastNoise::Simplex> sampler;",
            )
            require_order(
                body(source, EXERCISE),
                """auto node = FastNoise::New<FastNoise::Simplex>();
                if (!node || !node.unique()) { return false; }
                node->SetScale(100.0f);
                trial.terrain = std::move(node);""",
            )
            self.assertEqual(body(source, "bool sample(Observation &result)"), compact("""
                if (!sampler) { return false; }
                const auto features = sampler->GetActiveFeatureSet();
                const char *name = FastSIMD::GetFeatureSetString(features);
                if (!static_cast<std::uint32_t>(features) || !name || !*name) { return false; }
                result.features = static_cast<std::uint32_t>(features);
                result.dispatch = name;
                constexpr int side = 32;
                std::array<float, side * side> first{}, second{};
                second.fill(1.0f);
                const auto a = sampler->GenUniformGrid2D(first.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1337);
                const auto b = sampler->GenUniformGrid2D(second.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1337);
                if (!finite_sample(a.min) || !finite_sample(a.max) || !finite_sample(b.min) || !finite_sample(b.max) ||
                        !(a.min < a.max) || a.min != b.min || a.max != b.max) { return false; }
                FastNoise::OutputMinMax measured;
                for (std::size_t i = 0; i < first.size(); ++i) {
                    if (!finite_sample(first[i]) || !finite_sample(second[i]) || first[i] < a.min || first[i] > a.max) {
                        return false;
                    }
                    measured << first[i];
                    ++result.compared;
                    if (first[i] != second[i]) { ++result.mismatches; }
                }
                result.minimum = measured.min;
                result.maximum = measured.max;
                if (result.mismatches || measured.min != a.min || measured.max != a.max) { return false; }
                constexpr int edge = side - 1;
                constexpr int width = side + edge;
                std::array<float, side * side> neighbor;
                std::array<float, width * side> reference;
                constexpr float unwritten = std::bit_cast<float>(std::uint32_t{ 0x7fc00000u });
                neighbor.fill(unwritten);
                reference.fill(unwritten);
                const auto right = sampler->GenUniformGrid2D(
                    neighbor.data(), float(edge), 0.0f, side, side, 1.0f, 1.0f, 1337);
                const auto whole = sampler->GenUniformGrid2D(
                    reference.data(), 0.0f, 0.0f, width, side, 1.0f, 1.0f, 1337);
                if (!finite_sample(right.min) || !finite_sample(right.max) || !(right.min < right.max) ||
                        !finite_sample(whole.min) || !finite_sample(whole.max) || !(whole.min < whole.max)) {
                    return false;
                }
                FastNoise::OutputMinMax right_range, whole_range;
                bool varied_edge = false;
                bool distinct_offset = false;
                for (int y = 0; y < side; ++y) {
                    const int row = y * side;
                    const float seam = first[row + edge];
                    if (seam != neighbor[row]) { return false; }
                    varied_edge |= seam != first[edge];
                    distinct_offset |= seam != neighbor[row + 1];
                    for (int x = 0; x < side; ++x) {
                        const float value = neighbor[row + x];
                        if (!finite_sample(value) || first[row + x] != reference[y * width + x] ||
                                value != reference[y * width + edge + x]) { return false; }
                        right_range << value;
                    }
                }
                for (float value : reference) {
                    if (!finite_sample(value)) { return false; }
                    whole_range << value;
                }
                if (!varied_edge || !distinct_offset || right_range.min != right.min || right_range.max != right.max ||
                        whole_range.min != whole.min || whole_range.max != whole.max) { return false; }
                record(Event::Compared);
                return true;
            """))

        self.check_mutations(
            verify,
            ("FastNoise::New<FastNoise::Simplex>()", "FastNoise::New<FastNoise::Perlin>()"),
            ("node->SetScale(100.0f);", "node->SetScale(1.0f);"),
            ("const auto features = sampler->GetActiveFeatureSet();", "const auto features = FastSIMD::FeatureSet::Scalar;"),
            ("result.dispatch = name;", 'result.dispatch = "expected";'),
            ("|| !name || !*name", ""),
            ("constexpr int side = 32;", "constexpr int side = 16;"),
            ("second.fill(1.0f);", ""),
            ("first.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1337", "first.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1338"),
            ("second.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1337", "second.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1338"),
            ("const auto b = sampler->GenUniformGrid2D(second.data(), 0.0f, 0.0f, side, side, 1.0f, 1.0f, 1337);",
             "second = first; const auto b = a;"),
            ("!= 0x7f800000u", "== 0x7f800000u"),
            ("|| !finite_sample(b.max)", ""),
            ("!(a.min < a.max) ||", ""),
            ("i < first.size()", "i + 1 < first.size()"),
            ("|| !finite_sample(second[i])", ""),
            ("|| first[i] < a.min || first[i] > a.max", ""),
            ("first[i] != second[i]", "first[i] != first[i]"),
            ("measured << first[i];", ""),
            ("result.mismatches || measured.min != a.min || measured.max != a.max", "result.mismatches"),
            ("constexpr int edge = side - 1;", "constexpr int edge = side;"),
            ("neighbor.data(), float(edge)", "neighbor.data(), 0.0f"),
            ("neighbor.data(), float(edge), 0.0f", "neighbor.data(), float(edge), 1.0f"),
            ("reference.data(), 0.0f, 0.0f, width, side", "reference.data(), 1.0f, 0.0f, width, side"),
            ("constexpr int width = side + edge;", "constexpr int width = side * 2;"),
            ("float(edge), 0.0f, side, side, 1.0f, 1.0f, 1337",
             "float(edge), 0.0f, side, side, 1.0f, 1.0f, 1338"),
            ("0.0f, 0.0f, width, side, 1.0f, 1.0f, 1337",
             "0.0f, 0.0f, width, side, 0.5f, 1.0f, 1337"),
            ("0.0f, 0.0f, width, side, 1.0f, 1.0f, 1337",
             "0.0f, 0.0f, width, side, 1.0f, 1.0f, 1338"),
            ("0x7fc00000u", "0x00000000u"),
            ("neighbor.fill(unwritten);", ""),
            ("reference.fill(unwritten);", ""),
            ("int y = 0; y < side", "int y = 0; y < side - 1"),
            ("if (seam != neighbor[row]) { return false; }", ""),
            ("!varied_edge || !distinct_offset ||", "!distinct_offset ||"),
            ("distinct_offset |= seam != neighbor[row + 1];", "distinct_offset = true;"),
            ("int x = 0; x < side", "int x = 0; x < 1"),
            ("reference[y * width + x]", "reference[y * side + x]"),
            ("reference[y * width + edge + x]", "reference[y * width + side + x]"),
            ("first[row + x] != reference[y * width + x] ||", ""),
            ("|| value != reference[y * width + edge + x]", ""),
            ("!finite_sample(value) || first[row + x]", "first[row + x]"),
            ("if (!finite_sample(value)) { return false; }", ""),
            ("|| !(right.min < right.max)", ""),
            ("|| !(whole.min < whole.max)", ""),
            ("right_range << value;", ""),
            ("whole_range << value;", ""),
            ("|| right_range.min != right.min", ""),
            ("|| right_range.max != right.max", ""),
            ("whole_range.min != whole.min ||", ""),
            ("|| whole_range.max != whole.max", ""),
            ("record(Event::Compared); return true;", "return true;"),
            ("if (!varied_edge || !distinct_offset ||", "record(Event::Compared); if (!varied_edge || !distinct_offset ||"),
        )

    def test_registration_is_inert_and_sampling_uses_real_dependencies(self):
        def verify(source):
            case = body(source, EXERCISE)
            self.assertEqual(case.count("returntrue;"), 2)
            require_order(
                case,
                """Trial trial;
                result = {};
                const UtilitySelection selection{ UtilityPresence::Unresolved, UtilityPresence::Required, UtilityPresence::Unresolved };""",
                """Service sampler{ "grid_sampler", { "egp_terrain" }, [&]() {
                    if (!trial.terrain.unique()) { return false; }
                    trial.sampler = trial.terrain;
                    trial.record(Event::SamplerStart);
                    return true;
                }""",
                "std::vector<Service> services{ sampler };",
                "if (check_utilities(selection, services).terrain != UtilityStatus::Missing) { return false; }",
                "services.push_back(terrain); services.back().shutdown = {};",
                "if (check_utilities(selection, services).terrain != UtilityStatus::Invalid) { return false; }",
                "services.back() = terrain; services.push_back(terrain);",
                "if (check_utilities(selection, services).terrain != UtilityStatus::Duplicate) { return false; }",
                "{ Lifecycle duplicate(services); if (duplicate.start() || duplicate.state() != State::Failed) { return false; } }",
                "services.pop_back();",
                """const auto checked = check_utilities(selection, services);
                if (!checked.matches_selected() || checked.terrain != UtilityStatus::Present ||
                        trial.count || trial.sample(result)) { return false; }""",
                """else if (!lifecycle.start() || lifecycle.state() != State::Running || !trial.sample(result)) {
                    return false;
                }""",
            )

        self.check_mutations(
            verify,
            ('"grid_sampler", { "egp_terrain" },', '"grid_sampler", {},'),
            ("std::vector<Service> services{ sampler };", "std::vector<Service> services{ terrain };"),
            ("services.back().shutdown = {};", ""),
            ("UtilityStatus::Missing", "UtilityStatus::Present"),
            ("UtilityStatus::Invalid", "UtilityStatus::Present"),
            ("UtilityStatus::Duplicate", "UtilityStatus::Present"),
            ("duplicate.start() ||", ""),
            ("|| trial.count || trial.sample(result)", "|| trial.sample(result)"),
            ("|| trial.count || trial.sample(result)", "|| trial.count"),
            ("State::Running || !trial.sample(result)", "State::Running"),
        )

    def test_failed_start_unwinds_in_reverse_and_repeated_stop_cannot_release_twice(self):
        def verify(source):
            self.assertEqual(body(source, "void record(Event event)"), compact("""
                if (count == trace.size()) { valid = false; return; }
                trace[count++] = event;
            """))
            require_order(
                body(source, EXERCISE),
                """trial.record(Event::TerrainStart); return true;
                }, [&]() {
                    trial.valid &= !trial.sampler && trial.terrain.unique();
                    trial.terrain.reset(); trial.record(Event::TerrainStop);
                } };""",
                """trial.record(Event::SamplerStart); return true;
                }, [&]() {
                    trial.valid &= trial.sampler && trial.terrain.use_count() == 2;
                    trial.sampler.reset(); trial.record(Event::SamplerStop);
                } };""",
                """if (fail_late) {
                    services.push_back({ "comparison", { "grid_sampler" }, [&]() {
                        auto temporary = trial.sampler;
                        if (temporary.use_count() == 3 && trial.sample(result)) { trial.record(Event::Refused); }
                        return false;
                    }, [&]() { trial.valid = false; } });
                }""",
                """{ Lifecycle lifecycle(std::move(services));
                    if (fail_late) {
                        if (lifecycle.start() || lifecycle.state() != State::Failed || trial.count != 6 ||
                                trial.sampler || trial.terrain || trial.sample(result)) { return false; }
                    } else if (!lifecycle.start() || lifecycle.state() != State::Running || !trial.sample(result)) { return false; }
                    lifecycle.stop(); lifecycle.stop();
                    if (lifecycle.state() != (fail_late ? State::Failed : State::Stopped) ||
                            trial.sampler || trial.terrain || trial.sample(result) || lifecycle.start()) { return false; }
                }""",
                """const std::size_t stop = fail_late ? 4 : 3;
                return trial.valid && trial.count == stop + 2 && trial.trace[0] == Event::TerrainStart &&
                       trial.trace[1] == Event::SamplerStart && trial.trace[2] == Event::Compared &&
                       (!fail_late || trial.trace[3] == Event::Refused) && trial.trace[stop] == Event::SamplerStop &&
                       trial.trace[stop + 1] == Event::TerrainStop && result.compared == 1024 && !result.mismatches;""",
            )
            require_order(body(source, "inline bool run_utility_terrain_cases()"),
                          "cases::Observation normal, rollback;",
                          "const bool stopped = cases::exercise(false, normal);",
                          "const bool failed_cleanly = cases::exercise(true, rollback);",
                          "return stopped && failed_cleanly && normal.dispatch == rollback.dispatch && normal.features == rollback.features && "
                          "normal.minimum == rollback.minimum && normal.maximum == rollback.maximum;")

        self.check_mutations(
            verify,
            ("if (count == trace.size()) { valid = false; return; }", "if (count == trace.size()) { return; }"),
            ("trial.valid &= !trial.sampler && trial.terrain.unique();", "trial.valid &= bool(trial.terrain);"),
            ("trial.terrain.reset();", ""),
            ("trial.terrain.use_count() == 2", "trial.terrain.use_count() == 3"),
            ("trial.sampler.reset();", ""),
            ("auto temporary = trial.sampler;", "const auto &temporary = trial.sampler;"),
            ("temporary.use_count() == 3 && trial.sample(result)", "temporary.use_count() == 3"),
            ("return false; }, [&]() { trial.valid = false; }", "return true; }, [&]() { trial.valid = false; }"),
            ("[&]() { trial.valid = false; } });", "[&]() {} });"),
            ("|| trial.count != 6", ""),
            ("lifecycle.stop(); lifecycle.stop();", "lifecycle.stop();"),
            ("|| trial.sample(result) || lifecycle.start()", "|| trial.sample(result)"),
            ("trial.trace[stop] == Event::SamplerStop", "trial.trace[stop] == Event::TerrainStop"),
            ("trial.count == stop + 2", "trial.count >= stop + 2"),
            ("result.compared == 1024", "result.compared > 0"),
            ("&& !result.mismatches;", ";"),
            ("cases::exercise(true, rollback)", "cases::exercise(false, rollback)"),
            ("normal.dispatch == rollback.dispatch &&", ""),
        )


if __name__ == "__main__":
    unittest.main()
