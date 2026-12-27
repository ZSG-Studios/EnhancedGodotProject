"""Source contract for the standalone native references executable."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as world_graph


TARGET = "egp-world-references"
PLAYER_SERIES = ("player_binding", "player_return", "player_chain", "player_action")
SUITES = (
    "authoring_reference authoring_selection authoring_availability prefab_reselection "
    "authoring_ancestry authoring_publication resume_publication edited_resume "
    "replacement_sibling persistent_transfer player_travel transition_owner "
    + " ".join((*PLAYER_SERIES, "cell_link_authoring"))
)
DIRECT_UNITS = (
    "documents document_history scene_operations inspector prefab_edits prefab_inspector "
    "authoring_reference authoring_availability authoring_selection authoring_publication "
    "cell_lifecycle level_transition "
    "fixed_step type_registry component_store component_snapshot sparse_tags tag_snapshot checkpoint"
)
SUPPORT_HEADERS = (
    "field_migration component_state world_runtime runtime_tag_policy lifecycle system_graph cell_resume "
    "authoring_image authoring_record document_migration"
)
EPOCH_HEADER = "authoring_epoch_cases.h"
CELL_LINK_HEADER = "cell_link_authoring_cases.h"
TRANSFER_UNIT = world_graph.WORLD / "persistent_transfer.cpp"
PLAYER_UNIT = world_graph.WORLD / "player_travel.cpp"
ACTION_UNIT = world_graph.WORLD / "player_action.cpp"
TRANSFER_HELPER = world_graph.FIXTURES / "persistent_transfer_fixture.h"
LINK_HELPER_HEADER = "persistent_link_cases.h"
ABANDON_HELPER_HEADER = "transfer_abandon_cases.h"
ACTION_HELPER_HEADERS = (
    "player_action_lifetime_cases.h", "player_action_schedule_cases.h", "player_action_replacement_cases.h",
)
TRAILING_HEADERS = (
    EPOCH_HEADER, "prefab_inspector_cases.h", "prefab_definition_cases.h",
    "scene_role_record_cases.h", "authoring_image_cases.h", "authoring_snapshot_cases.h",
    "document_migration_cases.h",
)
PUBLICATION_FIXTURE = world_graph.FIXTURES / "authoring_publication_cases.h"
ARCHIVE_UNITS = ("world.cpp", "scheduler.cpp")
DRIVER = world_graph.FIXTURES / "references.cpp"


class NativeReferencesGraphTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()

    def assert_driver_contract(self, code):
        self.assertEqual(
            re.findall(world_graph.CPP_INCLUDE, code, re.M),
            [f"{name}_cases.h" for name in SUITES.split()],
        )
        read_cpp = world_graph.cpp
        with patch.object(world_graph, "cpp", side_effect=lambda path: code if path == DRIVER else read_cpp(path)):
            self.graph.driver(DRIVER, SUITES)

    def test_driver_requires_seventeen_suites_in_order(self):
        driver = world_graph.cpp(DRIVER)
        self.assert_driver_contract(driver)
        wrapper = self.graph.function(driver, "run_suite")
        self.assertIn("catch (...)", wrapper)
        self.assertIn('"native_world_references: "', wrapper)

    def assert_epoch_dispatch(self, publication_code):
        self.assertEqual(re.findall(world_graph.CPP_INCLUDE, publication_code, re.M).count(EPOCH_HEADER), 1)
        wrapper = self.graph.function(publication_code, "run_authoring_publication_cases")
        self.assertEqual(len(re.findall(r"\brun_authoring_epoch_cases\s*\(", wrapper)), 1)
        self.assertRegex(wrapper, r"\bconst bool epoch_passed = ::run_authoring_epoch_cases\(\);")
        self.assertRegex(wrapper, r"\breturn publication_passed && epoch_passed;")
        self.graph.function(world_graph.cpp(world_graph.FIXTURES / EPOCH_HEADER), "run_authoring_epoch_cases")

    def test_epoch_runs_within_publication(self):
        publication = world_graph.cpp(PUBLICATION_FIXTURE)
        self.assert_epoch_dispatch(publication)
        for old, new in (
            (f'#include "{EPOCH_HEADER}"', ""),
            ("run_authoring_epoch_cases", "run_missing_epoch_cases"),
            ("publication_passed && epoch_passed", "publication_passed"),
        ):
            with self.subTest(omitted=old):
                self.assertIn(old, publication)
                with self.assertRaises(AssertionError):
                    self.assert_epoch_dispatch(publication.replace(old, new, 1))

    def assert_fragment_contract(self, body):
        self.assertRegex(body, r'\bset_kind\("binary"\)')
        self.assertEqual(re.findall(r"\bset_default\s*\(\s*(\w+)\s*\)", body), ["false"])
        self.assertEqual(re.findall(r'\badd_deps\s*\(\s*"([^"]+)"\s*\)', body), ["egp-world"])
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1)
        self.assertNotRegex(
            body, r"\b(?:add_links|add_syslinks|add_linkdirs|add_packages|add_requires|includes|import)\s*\("
        )

        units = [world_graph.WORLD / f"{unit}.cpp" for unit in DIRECT_UNITS.split()]
        providers = [*units, TRANSFER_UNIT, PLAYER_UNIT, ACTION_UNIT]
        sources = [*providers, DRIVER]
        headers = [unit.with_suffix(".h") for unit in providers]
        headers.extend(world_graph.WORLD / f"{name}.h" for name in SUPPORT_HEADERS.split())
        fixture_names = [f"{name}_cases.h" for name in SUITES.split()]
        fixture_names.insert(3, "cell_cases.h")
        fixture_names.insert(fixture_names.index("persistent_transfer_cases.h"), TRANSFER_HELPER.name)
        transfer_end = fixture_names.index("persistent_transfer_cases.h") + 1
        fixture_names[transfer_end:transfer_end] = [LINK_HELPER_HEADER, ABANDON_HELPER_HEADER]
        cell_link_index = fixture_names.index(CELL_LINK_HEADER)
        fixture_names[cell_link_index:cell_link_index] = ACTION_HELPER_HEADERS
        fixture_names.extend(TRAILING_HEADERS)
        fixtures = [world_graph.FIXTURES / name for name in fixture_names]
        headers.extend(fixtures)
        self.assertEqual(self.graph.entries(body, "add_files", sources), sources)
        declared = self.graph.entries(body, "add_headerfiles", headers)
        transfer_index = declared.index(TRANSFER_UNIT.with_suffix(".h"))
        self.assertEqual(
            declared[transfer_index:transfer_index + 3],
            [unit.with_suffix(".h") for unit in (TRANSFER_UNIT, PLAYER_UNIT, ACTION_UNIT)],
        )
        self.assertEqual([path for path in declared if path.is_relative_to(world_graph.FIXTURES)], fixtures)

        base = self.graph.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        self.assertRegex(base, r'\bset_kind\("static"\)')
        archive = [world_graph.WORLD / name for name in ARCHIVE_UNITS]
        self.assertEqual(self.graph.entries(base, "add_files", archive), archive)
        self.assertTrue(set(sources).isdisjoint(archive))
        self.assertEqual((len(sources), len(archive), len(declared)), (23, 2, 63))
        reachable = self.graph.headers(sources + archive)
        self.assertEqual(len(reachable), 65)
        self.assertEqual(
            reachable,
            set(headers) | {unit.with_suffix(".h") for unit in archive},
        )

    def test_isolated_fragment_and_archive(self):
        fragment = world_graph.graph("references")
        self.assertNotRegex(world_graph.lua(fragment), r"\b(?:includes|import)\s*\(")
        body = self.graph.targets("references", [TARGET])[TARGET]
        self.assert_fragment_contract(body)

    def test_historical_drivers_and_old_graph_rejected(self):
        driver = world_graph.cpp(DRIVER)
        body = self.graph.targets("references", [TARGET])[TARGET]
        for kept in (4, 6, 8, 9, 10, 11, 12, 13, 14, 15):
            old_driver = driver
            for suite in SUITES.split()[kept:]:
                header = f'#include "{suite}_cases.h"\n'
                self.assertEqual(old_driver.count(header), 1)
                old_driver = old_driver.replace(header, "", 1)
                dispatch = re.search(
                    rf'^([ \t]*const bool (\w+) = run_suite\("{suite}", ::run_{suite}_cases\);\n)',
                    old_driver, re.M,
                )
                self.assertIsNotNone(dispatch)
                old_driver = old_driver.replace(dispatch[1], "", 1)
                old_driver, count = re.subn(rf"\s*&&\s*{dispatch[2]}\b", "", old_driver)
                self.assertEqual(count, 1)
            with self.subTest(historical_suite_count=kept), self.assertRaises(AssertionError):
                self.assert_driver_contract(old_driver)

        old_body = body
        for declaration in (
            'path.join(world, "authoring_publication.cpp"),',
            'path.join(world, "authoring_publication.h"),',
            'path.join(fixtures, "authoring_ancestry_cases.h"),',
            'path.join(fixtures, "authoring_publication_cases.h"),',
        ):
            self.assertEqual(old_body.count(declaration), 1)
            old_body = old_body.replace(declaration, "", 1)
        with self.assertRaises(AssertionError):
            self.assert_fragment_contract(old_body)

    def test_resume_dispatches_and_independent_results_are_required(self):
        driver = world_graph.cpp(DRIVER)
        resume, edited = (
            next(line for line in driver.splitlines() if f'run_suite("{suite}",' in line)
            for suite in ("resume_publication", "edited_resume")
        )
        adjacent = f"{resume}\n{edited}"
        self.assertIn(adjacent, driver)
        for line in (resume, edited):
            result = line.split()[2]
            with self.subTest(result=result), self.assertRaises(AssertionError):
                self.assert_driver_contract(driver.replace(f"&& {result}", "", 1))
        with self.assertRaises(AssertionError):
            self.assert_driver_contract(driver.replace(adjacent, f"{edited}\n{resume}", 1))

    def test_transfer_and_travel_dispatches_are_independently_required(self):
        driver = world_graph.cpp(DRIVER)
        for suites in (
            ("replacement_sibling", "persistent_transfer"),
            ("player_travel", "transition_owner", "player_binding"),
            PLAYER_SERIES,
            ("player_action", "cell_link_authoring"),
        ):
            bindings = [
                next(line for line in driver.splitlines() if f'run_suite("{suite}",' in line)
                for suite in suites
            ]
            self.assertIn("\n".join(bindings), driver)
            for line in bindings:
                result = line.split()[2]
                for old, new in ((line, ""), (line, f"{line}\n{line}"), (f"&& {result}", "")):
                    with self.subTest(result=result, original=old, replacement=new), self.assertRaises(AssertionError):
                        self.assert_driver_contract(driver.replace(old, new, 1))
            for first, second in zip(bindings, bindings[1:]):
                with self.subTest(order=(second, first)), self.assertRaises(AssertionError):
                    self.assert_driver_contract(driver.replace(f"{first}\n{second}", f"{second}\n{first}", 1))

    def test_player_series_manifest_rejects_missing_duplicate_and_reordered_paths(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        player_headers = [f"{name}_cases.h" for name in PLAYER_SERIES]
        groups = (
            ("world", ("player_travel.cpp", "player_action.cpp")),
            ("world", ("player_travel.h", "player_action.h")),
            ("fixtures", (*player_headers, *ACTION_HELPER_HEADERS)),
            ("fixtures", (ACTION_HELPER_HEADERS[-1], CELL_LINK_HEADER, EPOCH_HEADER)),
        )
        for directory, names in groups:
            entries = [f'path.join({directory}, "{name}"),' for name in names]
            for entry in entries[1:]:
                self.assertEqual(body.count(entry), 1)
                for replacement in ("", f"{entry}\n        {entry}"):
                    with self.subTest(entry=entry, replacement=replacement), self.assertRaises(AssertionError):
                        self.assert_fragment_contract(body.replace(entry, replacement, 1))
            for first, second in zip(entries, entries[1:]):
                adjacent = f"{first}\n        {second}"
                self.assertIn(adjacent, body)
                with self.subTest(order=(second, first)), self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(adjacent, f"{second}\n        {first}", 1))

    def test_missing_resolver_cross_target_and_duplicate_provider_rejected(self):
        body = self.graph.targets("references", [TARGET])[TARGET]
        resolver = 'path.join(world, "authoring_reference.cpp"),'
        provider = 'path.join(world, "authoring_availability.cpp"),'
        dependency = 'add_deps("egp-world")'
        transfer = 'path.join(world, "persistent_transfer.cpp"),'
        sibling_header = 'path.join(fixtures, "replacement_sibling_cases.h"),'
        transfer_header = 'path.join(fixtures, "persistent_transfer_cases.h"),'
        for name, original, replacement in (
            ("omitted resolver", resolver, ""),
            ("omitted publisher", 'path.join(world, "authoring_publication.cpp"),', ""),
            ("omitted epoch header", f'path.join(fixtures, "{EPOCH_HEADER}"),', ""),
            ("omitted resume header", 'path.join(fixtures, "resume_publication_cases.h"),', ""),
            ("omitted edited header", 'path.join(fixtures, "edited_resume_cases.h"),', ""),
            ("omitted transfer provider", transfer, ""),
            ("omitted transfer header", 'path.join(world, "persistent_transfer.h"),', ""),
            ("omitted sibling wrapper", sibling_header, ""),
            ("omitted transfer wrapper", transfer_header, ""),
            ("omitted transfer helper", f'path.join(fixtures, "{TRANSFER_HELPER.name}"),', ""),
            ("omitted persistent link helper", f'path.join(fixtures, "{LINK_HELPER_HEADER}"),', ""),
            ("omitted abandon helper", f'path.join(fixtures, "{ABANDON_HELPER_HEADER}"),', ""),
            ("omitted travel wrapper", 'path.join(fixtures, "player_travel_cases.h"),', ""),
            ("omitted transition owner wrapper", 'path.join(fixtures, "transition_owner_cases.h"),', ""),
            ("omitted player provider", f'path.join(world, "{PLAYER_UNIT.name}"),', ""),
            ("omitted player header", f'path.join(world, "{PLAYER_UNIT.with_suffix(".h").name}"),', ""),
            ("omitted player binding wrapper", 'path.join(fixtures, "player_binding_cases.h"),', ""),
            ("duplicated transfer provider", transfer, f"{transfer}\n        {transfer}"),
            ("cross-target dependency", dependency, dependency + '\n    add_deps("egp-world-authoring-edits")'),
            ("duplicated provider", provider, f"{provider}\n        {provider}"),
            ("direct archive recompile", provider, f'{provider}\n        path.join(world, "world.cpp"),'),
        ):
            with self.subTest(name=name):
                self.assertEqual(body.count(original), 1)
                with self.assertRaises(AssertionError):
                    self.assert_fragment_contract(body.replace(original, replacement, 1))
        swapped = body.replace(sibling_header, "SWAP", 1).replace(transfer_header, sibling_header, 1)
        swapped = swapped.replace("SWAP", transfer_header, 1)
        self.assertNotEqual(swapped, body)
        with self.assertRaises(AssertionError):
            self.assert_fragment_contract(swapped)


if __name__ == "__main__":
    unittest.main()
