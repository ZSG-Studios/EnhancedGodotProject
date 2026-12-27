"""Source-only checks for independent utility registration selection."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


HEADER = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world/utility_selection.h"


class UtilitySelectionTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(HEADER.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_each_utility_uses_its_exact_name_and_own_presence(self):
        def verify(source):
            self.assertEqual(body(source, "enum class UtilityPresence"), "Unresolved,Required,Excluded")
            self.assertEqual(body(source, "struct UtilitySelection"), compact("""
                UtilityPresence data = UtilityPresence::Unresolved;
                UtilityPresence terrain = UtilityPresence::Unresolved;
                UtilityPresence voice = UtilityPresence::Unresolved;
            """))
            self.assertEqual(body(source, "enum class UtilityStatus"),
                             "Unresolved,Present,Excluded,Missing,Unexpected,Duplicate,Invalid")
            signature = """UtilityCheck check_utilities(const UtilitySelection &selection,
                    std::span<const Lifecycle::Service> services)"""
            dispatch = body(source, signature)
            local_check = body(dispatch, "const auto check = [&]")
            self.assertEqual(dispatch.replace(local_check, "", 1), compact("""
                const auto check = [&](std::string_view name, UtilityPresence expected) {};
                return { check("egp_data", selection.data), check("egp_terrain", selection.terrain),
                    check("egp_voice", selection.voice) };
            """))

        self.check_mutations(
            verify,
            ("UtilityPresence data = UtilityPresence::Unresolved;", "UtilityPresence data = UtilityPresence::Required;"),
            ("UtilityPresence terrain = UtilityPresence::Unresolved;", "UtilityPresence terrain = UtilityPresence::Excluded;"),
            ("UtilityPresence voice = UtilityPresence::Unresolved;", "UtilityPresence voice = UtilityPresence::Required;"),
            ('check("egp_terrain", selection.terrain)', 'check("egp_terrain", selection.data)'),
            ('check("egp_voice", selection.voice)', 'check("egp_terrain", selection.voice)'),
            ('check("egp_data", selection.data), check("egp_terrain", selection.terrain)',
             'check("egp_terrain", selection.terrain), check("egp_data", selection.data)'),
            ("std::span<const Lifecycle::Service> services", "std::vector<Lifecycle::Service> services"),
            ('return { check("egp_data", selection.data)', 'services.front().initialize(); return { check("egp_data", selection.data)'),
        )

    def test_scan_ignores_unrelated_names_and_validates_rows_before_policy(self):
        def verify(source):
            self.assertEqual(body(source, "const auto check = [&]"), compact("""
                const Lifecycle::Service *found = nullptr;
                for (const auto &service : services) {
                    if (service.name == name) {
                        if (found) { return UtilityStatus::Duplicate; }
                        found = &service;
                    }
                }
                if (found && (!found->initialize || !found->shutdown)) { return UtilityStatus::Invalid; }
                switch (expected) {
                    case UtilityPresence::Required:
                        return found ? UtilityStatus::Present : UtilityStatus::Missing;
                    case UtilityPresence::Excluded:
                        return found ? UtilityStatus::Unexpected : UtilityStatus::Excluded;
                    case UtilityPresence::Unresolved:
                        return UtilityStatus::Unresolved;
                }
                return UtilityStatus::Invalid;
            """))

        self.check_mutations(
            verify,
            ("service.name == name", "service.name.starts_with(name)"),
            ("service.name == name", "service.name == name || contains(service.dependencies, name)"),
            ("service.name == name", "true"),
            ("const auto &service : services", "auto service : services"),
            ("found = &service;", "found = &service; break;"),
            ("if (found) { return UtilityStatus::Duplicate; }", ""),
            ("if (found) { return UtilityStatus::Duplicate; }",
             "if (found && expected != UtilityPresence::Unresolved) { return UtilityStatus::Duplicate; }"),
            ("!found->initialize || !found->shutdown", "!found->initialize && !found->shutdown"),
            ("!found->initialize || !found->shutdown", "!found->initialize"),
            ("!found->initialize || !found->shutdown", "!found->shutdown"),
            ("!found->initialize || !found->shutdown", "!found->initialize() || !found->shutdown"),
            ("if (found && (!found->initialize || !found->shutdown))",
             "if (found && expected != UtilityPresence::Unresolved && (!found->initialize || !found->shutdown))"),
            ("found ? UtilityStatus::Present : UtilityStatus::Missing", "UtilityStatus::Present"),
            ("found ? UtilityStatus::Unexpected : UtilityStatus::Excluded", "UtilityStatus::Excluded"),
            ("case UtilityPresence::Unresolved: return UtilityStatus::Unresolved;",
             "case UtilityPresence::Unresolved: return found ? UtilityStatus::Present : UtilityStatus::Missing;"),
            ("} return UtilityStatus::Invalid;", "} return UtilityStatus::Unresolved;"),
        )

    def test_selected_result_requires_all_three_independent_outcomes(self):
        def verify(source):
            self.assertTrue(body(source, "struct UtilityCheck").startswith(compact("""
                UtilityStatus data;
                UtilityStatus terrain;
                UtilityStatus voice;
            """)))
            self.assertEqual(body(source, "bool matches_selected() const"), compact("""
                const auto matches = [](UtilityStatus status) {
                    return status == UtilityStatus::Present || status == UtilityStatus::Excluded ||
                        status == UtilityStatus::Unresolved;
                };
                return matches(data) && matches(terrain) && matches(voice);
            """))

        self.check_mutations(
            verify,
            ("UtilityStatus data; UtilityStatus terrain;", "UtilityStatus terrain; UtilityStatus data;"),
            (" || status == UtilityStatus::Unresolved", ""),
            ("status == UtilityStatus::Excluded", "status == UtilityStatus::Unexpected"),
            ("status == UtilityStatus::Present", "status == UtilityStatus::Missing"),
            (" || status == UtilityStatus::Unresolved",
             " || status == UtilityStatus::Unresolved || status == UtilityStatus::Duplicate"),
            (" || status == UtilityStatus::Unresolved",
             " || status == UtilityStatus::Unresolved || status == UtilityStatus::Invalid"),
            ("matches(data) && matches(terrain) && matches(voice)", "matches(data) || matches(terrain) || matches(voice)"),
            (" && matches(voice)", ""),
        )


if __name__ == "__main__":
    unittest.main()
