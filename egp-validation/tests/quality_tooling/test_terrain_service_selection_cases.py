"""Portable source contracts for the terrain service selection fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/terrain_service_selection_cases.h"


class TerrainServiceSelectionCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for old, new in mutations:
            with self.subTest(mutation=old):
                before, after = compact(old), compact(new)
                self.assertNotEqual(before, after)
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_metadata_checks_each_choice_without_inferring_presence(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool metadata("), compact("""
                const auto exact = [&](Presence presence, Status expected, bool matches) {
                    const UtilitySelection selection{ Presence::Unresolved, presence, Presence::Unresolved };
                    const auto result = check_utilities(selection, rows);
                    return result.data == Status::Unresolved && result.terrain == expected &&
                            result.voice == Status::Unresolved && result.matches_selected() == matches;
                };
                return exact(Presence::Required, required, required == Status::Present) &&
                        exact(Presence::Excluded, excluded, excluded == Status::Excluded) &&
                        exact(Presence::Unresolved, unresolved, unresolved == Status::Unresolved);
            """))

        self.check_mutations(
            verify,
            ("const UtilitySelection selection{ Presence::Unresolved, presence, Presence::Unresolved };",
             "const UtilitySelection selection{ Presence::Unresolved, Presence::Required, Presence::Unresolved };"),
            ("result.terrain == expected", "result.terrain == Status::Present"),
            ("result.data == Status::Unresolved &&", ""),
            ("result.voice == Status::Unresolved &&", ""),
            ("result.matches_selected() == matches", "true"),
            ("exact(Presence::Excluded, excluded, excluded == Status::Excluded) &&", ""),
            ("exact(Presence::Unresolved, unresolved, unresolved == Status::Unresolved)",
             "exact(Presence::Unresolved, unresolved, unresolved == Status::Present)"),
        )

    def test_selected_rows_require_the_real_provider_and_dependent(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool selected_rows("), compact("""
                if (rows.empty()) {
                    return presence == Presence::Excluded || presence == Presence::Unresolved;
                }
                if (presence == Presence::Excluded || rows.size() != 2) {
                    return false;
                }
                const bool provider_first = rows.front().name == "egp_terrain";
                const auto &provider = provider_first ? rows.front() : rows.back();
                const auto &dependent = provider_first ? rows.back() : rows.front();
                return provider.name == "egp_terrain" && provider.dependencies.empty() &&
                        provider.initialize && provider.shutdown && dependent.name == "grid_sampler" &&
                        dependent.dependencies == std::vector<std::string>{ "egp_terrain" } &&
                        dependent.initialize && dependent.shutdown;
            """))

        self.check_mutations(
            verify,
            ("return presence == Presence::Excluded || presence == Presence::Unresolved;", "return true;"),
            ("presence == Presence::Excluded || rows.size() != 2", "rows.size() > 2"),
            ('provider.name == "egp_terrain" && provider.dependencies.empty() &&', ""),
            ("provider.initialize && provider.shutdown &&", "provider.initialize &&"),
            ('dependent.name == "grid_sampler" &&', ""),
            ('dependent.dependencies == std::vector<std::string>{ "egp_terrain" } &&', ""),
            ("dependent.initialize && dependent.shutdown;", "dependent.shutdown;"),
            ("dependent.initialize && dependent.shutdown;", "dependent.initialize;"),
        )

    def test_trial_checks_real_subsets_and_malformed_rows_without_startup(self):
        def verify(source):
            self.assertIn(compact("using Rows = std::vector<Lifecycle::Service>;"), source)
            self.assertEqual(body(source, "inline bool run_terrain_service_selection_cases()"), compact("""
                return egp::native_world_test::terrain_service_selection_cases::exercise();
            """))
            self.assertEqual(body(source, "inline bool exercise()"), compact("""
                terrain::TerrainService owner;
                terrain::Generator retained;
                bool invoked = false;
                const auto provider = owner.registration();
                const Lifecycle::Service dependent{ "grid_sampler", { "egp_terrain" },
                    owner.dependent_initializer([&](const terrain::Generator &node) {
                        invoked = true;
                        if (!node || !node.unique()) {
                            return false;
                        }
                        retained = node;
                        return true;
                    }), [&]() {
                        invoked = true;
                        retained.reset();
                    } };

                const Rows selected{ dependent, provider };
                const Rows omitted;
                const Rows orphan{ dependent };
                const Rows provider_only{ provider };
                if (!metadata(selected, Status::Present, Status::Unexpected, Status::Unresolved) ||
                        !metadata(omitted, Status::Missing, Status::Excluded, Status::Unresolved) ||
                        !metadata(orphan, Status::Missing, Status::Excluded, Status::Unresolved) ||
                        !metadata(provider_only, Status::Present, Status::Unexpected, Status::Unresolved) ||
                        !selected_rows(Presence::Required, selected) || selected_rows(Presence::Required, provider_only) ||
                        selected_rows(Presence::Required, omitted) || !selected_rows(Presence::Excluded, omitted) ||
                        selected_rows(Presence::Excluded, selected) || selected_rows(Presence::Excluded, orphan) ||
                        !selected_rows(Presence::Unresolved, selected) || !selected_rows(Presence::Unresolved, omitted)) {
                    return false;
                }

                auto invalid = provider;
                invalid.initialize = {};
                if (!metadata({ dependent, invalid }, Status::Invalid, Status::Invalid, Status::Invalid)) {
                    return false;
                }
                invalid = provider;
                invalid.shutdown = {};
                if (!metadata({ dependent, invalid }, Status::Invalid, Status::Invalid, Status::Invalid) ||
                        !metadata({ dependent, provider, provider }, Status::Duplicate, Status::Duplicate, Status::Duplicate) ||
                        !metadata({ dependent, invalid, provider }, Status::Duplicate, Status::Duplicate, Status::Duplicate)) {
                    return false;
                }

                const auto rejected_pair = [&](const Lifecycle::Service &row) {
                    const Rows pair{ provider, row };
                    return metadata(pair, Status::Present, Status::Unexpected, Status::Unresolved) &&
                            !selected_rows(Presence::Required, pair);
                };
                auto broken = dependent;
                broken.name = "other";
                if (!rejected_pair(broken)) {
                    return false;
                }
                broken = dependent;
                broken.dependencies.clear();
                if (!rejected_pair(broken)) {
                    return false;
                }
                broken = dependent;
                broken.initialize = owner.dependent_initializer({});
                return !broken.initialize && rejected_pair(broken) && !invoked && !retained;
            """))

        self.check_mutations(
            verify,
            ("return egp::native_world_test::terrain_service_selection_cases::exercise();", "return true;"),
            ("terrain::TerrainService owner;", "return true; terrain::TerrainService owner;"),
            ("const auto provider = owner.registration();", 'const Lifecycle::Service provider{ "egp_terrain" };'),
            ("const Rows selected{ dependent, provider };", "const Rows selected{ provider };"),
            ("const Rows orphan{ dependent };", "const Rows orphan;"),
            ("selected_rows(Presence::Required, provider_only) ||", ""),
            ("selected_rows(Presence::Excluded, orphan) ||", ""),
            ("!selected_rows(Presence::Unresolved, omitted)", "false"),
            ("invalid.shutdown = {};", "invalid.initialize = {};"),
            ("{ dependent, invalid, provider }", "{ dependent, provider, provider }"),
            ("broken.name = \"other\";", ""),
            ("broken.dependencies.clear();", ""),
            ("!selected_rows(Presence::Required, pair);", "true;"),
            ("!broken.initialize && rejected_pair(broken) && !invoked && !retained", "rejected_pair(broken)"),
            ("const Rows selected{ dependent, provider };",
             "const Rows selected{ dependent, provider }; Lifecycle graph(selected); owner.start(graph);"),
        )


if __name__ == "__main__":
    unittest.main()
