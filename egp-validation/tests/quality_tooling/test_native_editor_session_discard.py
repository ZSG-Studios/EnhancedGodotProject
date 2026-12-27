"""Source-only checks for the discard case nested in editor input."""

import re
import unittest
from unittest.mock import patch

import test_native_world_graph as graph
import test_world_driver_contracts as contracts


TARGET = "egp-world-editor-input"
DRIVER = graph.FIXTURES / "editor_input.cpp"
SESSION = graph.FIXTURES / "editor_session_cases.h"
DISCARD = graph.FIXTURES / "authoring_session_discard_cases.h"
SUITES = (
    "editor_session manipulation viewport_controller frame_delivery multi_edit scene_role_play "
    "editor_cook export_entry export_launch authored_player play_restart"
)
ENGINE_STEMS = (
    "world documents document_history field_migration document_migration play_session inspector hierarchy "
    "manipulation query change_set transform presentation viewport_selection viewport_controller editor_session "
    "multi_edit standalone behavior_player world_runtime lifecycle type_registry component_store tag_snapshot sparse_tags "
    "system_graph fixed_step scheduler"
).split()
MIGRATIONS = ("field_migration", "document_migration")
SESSION_CALL = "egp::native_world_test::editor_session_cases::exercise_session()"
DISCARD_CALL = "::run_authoring_session_discard_cases()"
DISCARD_INCLUDE = '#include "authoring_session_discard_cases.h"'
COOK_DIRECT_HEADERS = ("cook_cache_cases.h", "cook_cache_prefab_cases.h", "cook_cache_order_cases.h")
COOK_DECLARATIONS = ("cook_cache_prefab_setup.h", *COOK_DIRECT_HEADERS)
COOK_CALL = 'const bool editor_cook_passed = run_suite("editor_cook", run_editor_cook_group);'


class NativeEditorSessionDiscardTests(unittest.TestCase):
    def setUp(self):
        self.graph = graph.NativeWorldGraphTests()

    def target_body(self):
        return self.graph.targets("editor_input", [TARGET])[TARGET]

    def assert_graph_inputs(self, body):
        units = [graph.WORLD / f"{stem}.cpp" for stem in ENGINE_STEMS]
        headers = [path.with_suffix(".h") for path in units]
        headers.extend(graph.WORLD / name for name in (
            "component_state.h", "cooked_scene.h", "scene_cook_cache.h", "editor_cook_selection.h", "scene_export_entry.h",
            "scene_player_launch.h", "physics_participant.h", "runtime_tag_policy.h",
        ))
        headers.extend(graph.FIXTURES / name for name in (
            "editor_cook_cases.h", "editor_reversed_cases.h", "editor_cook_fixture.h",
            "cooked_scene_cases.h", *COOK_DECLARATIONS, "scene_export_entry_cases.h", "export_launch_cases.h",
            "authored_player_cases.h", "play_restart_cases.h",
        ))
        self.assertNotRegex(body, r"\b(?:add_deps|add_links|add_syslinks|add_packages|includes|import)\s*\(")
        sources = [*units, DRIVER]
        self.assertEqual(self.graph.entries(body, "add_files", sources), sources)
        self.assertEqual(self.graph.entries(body, "add_headerfiles", headers), headers)
        return sources, headers

    def assert_session_wrapper(self, source):
        self.assertEqual(re.findall(graph.CPP_INCLUDE, source, re.M).count(DISCARD.name), 1)
        body = self.graph.function(source, "run_editor_session_cases")
        expected = (
            rf"\s*const bool (?P<session>\w+)\s*=\s*{re.escape(SESSION_CALL)};\s*"
            rf"const bool (?P<discard>\w+)\s*=\s*{re.escape(DISCARD_CALL)};\s*"
            r"return\s+(?P=session)\s*&&\s*(?P=discard);\s*"
        )
        match = re.fullmatch(expected, body)
        self.assertIsNotNone(match, "session and discard must run in order and both results must be required")
        self.assertNotEqual(match["session"], match["discard"])

    def test_exact_direct_inputs_reach_discard_migration_and_role_play_headers(self):
        files, declared = self.assert_graph_inputs(self.target_body())
        self.assertEqual((len(files), len(declared)), (29, 48))
        transitive = {graph.WORLD / name for name in (
            "authoring_image.h", "authoring_record.h", "scene_operations.h", "prefab_edits.h", "terrain_identity.h",
        )}
        transitive.update(graph.FIXTURES / name for name in (
            "authoring_image_cases.h", "authoring_image_conflict_cases.h", "authoring_session_discard_cases.h",
            "authoring_snapshot_cases.h", "document_migration_cases.h", "editor_session_cases.h",
            "frame_delivery_cases.h", "manipulation_cases.h", "multi_edit_cases.h", "scene_role_play_cases.h",
            "scene_role_record_cases.h", "viewport_controller_cases.h", "prefab_definition_cases.h",
        ))
        reachable = self.graph.headers(files)
        self.assertEqual(len(reachable), 66)
        self.assertEqual(reachable, set(declared) | transitive)
        conflict = graph.cpp(graph.FIXTURES / "authoring_image_conflict_cases.h")
        migration = graph.cpp(graph.WORLD / "document_migration.cpp")
        self.assertIn("apply_document_migration(", conflict)
        self.assertIn("migrate_fields(", migration)

    def test_cook_provider_and_api_declaration_are_required(self):
        body = self.target_body()
        for name in ("standalone.cpp", "behavior_player.cpp", "behavior_player.h", "editor_cook_selection.h",
                     "scene_export_entry.h", "scene_player_launch.h", "editor_reversed_cases.h",
                     "scene_export_entry_cases.h", "export_launch_cases.h", "authored_player_cases.h",
                     "play_restart_cases.h", "scene_cook_cache.h", *COOK_DECLARATIONS):
            with self.subTest(name=name):
                base = "root" if name.endswith("_cases.h") or name in COOK_DECLARATIONS else "world"
                path = (graph.FIXTURES / name).as_posix() if base == "root" else name
                entry = f'path.join({base}, "{path}")'
                self.assertEqual(body.count(entry), 1)
                modified = re.sub(rf"{re.escape(entry)},?\s*", "", body, count=1)
                with self.assertRaisesRegex(AssertionError, re.escape(name)):
                    self.assert_graph_inputs(modified)

    def test_cook_fixture_declarations_reject_swap_and_duplicate(self):
        target = self.target_body()
        first, second = (
            f'path.join(root, "{(graph.FIXTURES / name).as_posix()}"),'
            for name in COOK_DECLARATIONS[:2]
        )
        adjacent = f"{first}\n        {second}"
        self.assertEqual(target.count(adjacent), 1)
        for replacement in (f"{second}\n        {first}", f"{first}\n        {adjacent}"):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_graph_inputs(target.replace(adjacent, replacement, 1))

    def test_cook_group_occupies_the_existing_seventh_marker(self):
        def verify(source):
            driver = contracts.without_comments(source)
            includes = re.findall(graph.CPP_INCLUDE, driver, re.M)
            self.assertEqual(includes[6:10], ["editor_cook_cases.h", *COOK_DIRECT_HEADERS])
            for header in COOK_DIRECT_HEADERS:
                self.assertEqual(includes.count(header), 1)
            self.assertNotIn(COOK_DECLARATIONS[0], includes)
            main = self.graph.function(driver, "main")
            self.assertEqual(re.findall(r'run_suite\("(\w+)"', main), SUITES.split())
            self.assertEqual(main.count(COOK_CALL), 1)
            self.assertRegex(main, r"&&\s*editor_cook_passed\s*&&")

        source = graph.source(DRIVER)
        verify(source)
        edits = [(f'#include "{name}"', "") for name in COOK_DIRECT_HEADERS]
        edits.extend((
            (COOK_CALL, COOK_CALL.replace("run_editor_cook_group", "::run_editor_cook_cases")),
            ("&& editor_cook_passed", ""),
        ))
        for before, after in edits:
            with self.subTest(before=before):
                self.assertEqual(source.count(before), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_migration_sources_and_declarations_are_required(self):
        body = self.target_body()
        for stem in MIGRATIONS:
            for suffix in ("cpp", "h"):
                with self.subTest(stem=stem, suffix=suffix):
                    entry = f'path.join(world, "{stem}.{suffix}"),'
                    self.assertEqual(body.count(entry), 1)
                    with self.assertRaisesRegex(AssertionError, rf"{stem}\.{suffix}"):
                        self.assert_graph_inputs(body.replace(entry, "", 1))

    def test_discard_is_nested_under_the_existing_editor_session_suite(self):
        self.graph.driver(DRIVER, SUITES)
        wrapper = self.graph.function(graph.cpp(DRIVER), "run_suite")
        self.assertIn('<< "native_world_editor_input: " << name << ": " << (passed ? "PASS" : "FAIL")', wrapper)
        self.assert_session_wrapper(graph.cpp(SESSION))
        discard = graph.cpp(DISCARD)
        wrapper = self.graph.function(discard, "run_authoring_session_discard_cases")
        self.assertEqual(wrapper.strip(), "return egp::native_world_test::authoring_session_discard_cases::run();")
        self.graph.function(discard, "run")

    def test_editor_cook_and_export_entry_run_independently_and_are_required(self):
        source = graph.source(DRIVER)
        call = COOK_CALL
        prior = 'const bool scene_role_play_passed = run_suite("scene_role_play", ::run_scene_role_play_cases);'
        export = 'const bool export_entry_passed = run_suite("export_entry", ::run_scene_export_entry_cases);'
        ordered = f"{prior}\n\t{call}"
        contract = contracts.WorldDriverContractTests()
        with patch.dict(contracts.SUITES, editor_input=tuple(SUITES.split())):
            contract.assert_aggregate("editor_input", source)
            for before, after in (
                (ordered, f"{call}\n\t{prior}"),
                (call, call.replace('"editor_cook"', '"scene_role_play"')),
                (call, call.replace("= run_suite", "= scene_role_play_passed && run_suite")),
                (" && editor_cook_passed", ""),
                (f"{call}\n\t{export}", f"{export}\n\t{call}"),
                (export, ""),
                (export, export.replace("= run_suite", "= editor_cook_passed && run_suite")),
                ("&&\n\t\t\texport_entry_passed", ""),
            ):
                with self.subTest(replacement=after):
                    self.assertEqual(source.count(before), 1)
                    with self.assertRaises(AssertionError):
                        contract.assert_aggregate("editor_input", source.replace(before, after, 1))

    def test_launch_and_restart_are_independent_and_mandatory(self):
        source = graph.source(DRIVER)
        labels = SUITES.split()[-3:]
        calls = [f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);' for name in labels]
        entry = 'const bool export_entry_passed = run_suite("export_entry", ::run_scene_export_entry_cases);'
        replacements = [
            (f"{first}\n\t{second}", f"{second}\n\t{first}")
            for first, second in zip([entry, *calls], calls)
        ]
        for label, call in zip(labels, calls, strict=True):
            replacements.extend((
                (call, ""),
                (call, f"{call}\n\t{call}"),
                (call, call.replace("= run_suite", "= export_entry_passed && run_suite")),
                (f" && {label}_passed", ""),
            ))
        contract = contracts.WorldDriverContractTests()
        with patch.dict(contracts.SUITES, editor_input=tuple(SUITES.split())):
            contract.assert_aggregate("editor_input", source)
            for before, after in replacements:
                with self.subTest(before=before, after=after):
                    self.assertEqual(source.count(before), 1)
                    with self.assertRaises(AssertionError):
                        contract.assert_aggregate("editor_input", source.replace(before, after, 1))

    def test_rejects_wrapper_omission_reorder_and_ignored_results(self):
        source = graph.cpp(SESSION)
        self.assert_session_wrapper(source)
        session = f"const bool session_passed = {SESSION_CALL};"
        discard = f"const bool discard_passed = {DISCARD_CALL};"
        ordered = f"{session}\n\t{discard}"
        outcome = "return session_passed && discard_passed;"
        for original, replacement in (
            (DISCARD_INCLUDE, ""),
            (session, ""),
            (discard, ""),
            (ordered, f"{discard}\n\t{session}"),
            (outcome, "return session_passed;"),
            (outcome, "return discard_passed;"),
            (f"{ordered}\n\t{outcome}", f"return {SESSION_CALL} && {DISCARD_CALL};"),
        ):
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                with self.assertRaises(AssertionError):
                    self.assert_session_wrapper(source.replace(original, replacement, 1))


if __name__ == "__main__":
    unittest.main()
