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
SUITES = "editor_session manipulation viewport_controller frame_delivery multi_edit scene_role_play editor_cook export_entry"
ENGINE_STEMS = (
    "world documents document_history field_migration document_migration play_session inspector hierarchy "
    "manipulation query change_set transform presentation viewport_selection viewport_controller editor_session "
    "multi_edit standalone world_runtime lifecycle type_registry component_store tag_snapshot sparse_tags "
    "system_graph fixed_step scheduler"
).split()
MIGRATIONS = ("field_migration", "document_migration")
SESSION_CALL = "egp::native_world_test::editor_session_cases::exercise_session()"
DISCARD_CALL = "::run_authoring_session_discard_cases()"
DISCARD_INCLUDE = '#include "authoring_session_discard_cases.h"'


class NativeEditorSessionDiscardTests(unittest.TestCase):
    def setUp(self):
        self.graph = graph.NativeWorldGraphTests()

    def target_body(self):
        return self.graph.targets("editor_input", [TARGET])[TARGET]

    def assert_graph_inputs(self, body):
        units = [graph.WORLD / f"{stem}.cpp" for stem in ENGINE_STEMS]
        headers = [path.with_suffix(".h") for path in units]
        headers.extend(graph.WORLD / name for name in (
            "component_state.h", "cooked_scene.h", "editor_cook_selection.h", "scene_export_entry.h",
            "physics_participant.h", "runtime_tag_policy.h", "behavior_player.h",
        ))
        headers.extend(graph.FIXTURES / name for name in (
            "editor_cook_cases.h", "editor_cook_fixture.h", "cooked_scene_cases.h",
            "editor_reversed_cases.h", "scene_export_entry_cases.h",
        ))
        self.assertNotRegex(body, r"\badd_deps\s*\(")
        self.graph.entries(body, "add_headerfiles", headers)
        return self.graph.entries(body, "add_files", [*units, DRIVER])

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
        files = self.assert_graph_inputs(self.target_body())
        self.assertEqual(len(files), 28)
        headers = self.graph.headers(files)
        required = {graph.FIXTURES / name for name in (
            "editor_session_cases.h", "authoring_session_discard_cases.h", "authoring_image_conflict_cases.h",
            "authoring_snapshot_cases.h", "document_migration_cases.h",
            "authoring_image_cases.h", "scene_role_play_cases.h", "scene_role_record_cases.h",
            "editor_cook_cases.h", "editor_cook_fixture.h", "cooked_scene_cases.h",
            "editor_reversed_cases.h", "scene_export_entry_cases.h",
        )}
        required.update(graph.WORLD / name for name in ("authoring_image.h", "field_migration.h",
                                                        "document_migration.h", "authoring_record.h"))
        self.assertEqual(required - headers, set())
        self.assertIn(graph.WORLD / "editor_cook_selection.h", headers)
        self.assertIn(graph.WORLD / "scene_export_entry.h", headers)
        self.assertIn(graph.WORLD / "behavior_player.h", headers)
        self.assertEqual(len(headers), 54)
        conflict = graph.cpp(graph.FIXTURES / "authoring_image_conflict_cases.h")
        migration = graph.cpp(graph.WORLD / "document_migration.cpp")
        self.assertIn("apply_document_migration(", conflict)
        self.assertIn("migrate_fields(", migration)

    def test_cook_provider_and_api_declaration_are_required(self):
        body = self.target_body()
        for name in ("standalone.cpp", "behavior_player.h", "editor_cook_selection.h", "scene_export_entry.h",
                     "editor_reversed_cases.h", "scene_export_entry_cases.h"):
            with self.subTest(name=name):
                base = "root" if name.endswith("_cases.h") else "world"
                path = (graph.FIXTURES / name).as_posix() if base == "root" else name
                entry = f'path.join({base}, "{path}")'
                self.assertEqual(body.count(entry), 1)
                modified = re.sub(rf"{re.escape(entry)},?\s*", "", body, count=1)
                with self.assertRaisesRegex(AssertionError, re.escape(name)):
                    self.assert_graph_inputs(modified)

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
        call = 'const bool editor_cook_passed = run_suite("editor_cook", ::run_editor_cook_cases);'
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
                (" && export_entry_passed", ""),
            ):
                with self.subTest(replacement=after):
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
