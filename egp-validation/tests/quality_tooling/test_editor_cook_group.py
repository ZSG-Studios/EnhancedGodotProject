"""Portable source controls for the dedicated Editor Input cook group."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "egp-validation/tests/native_world"
DRIVER = FIXTURES / "editor_input.cpp"
MANIFEST = ROOT / "egp-tools/xmake/native_world_editor_input.lua"
CHILDREN = (
    ("uncached", "run_editor_cook_cases", "editor_cook_cases.h"),
    ("setup", "run_cook_cache_prefab_setup", "cook_cache_prefab_setup.h"),
    ("cache", "run_cook_cache_cases", "cook_cache_cases.h"),
    ("prefab", "run_cook_cache_prefab_cases", "cook_cache_prefab_cases.h"),
    ("order", "run_cook_cache_order_cases", "cook_cache_order_cases.h"),
)
LABELS = (
    "editor_session", "manipulation", "viewport_controller", "frame_delivery", "multi_edit",
    "scene_role_play", "editor_cook", "export_entry", "export_launch", "authored_player", "play_restart",
)
CALLBACKS = {"editor_cook": "run_editor_cook_group", "export_entry": "::run_scene_export_entry_cases"}
CACHE_CASES = tuple(header for _, _, header in CHILDREN[2:])


class EditorCookGroupTests(unittest.TestCase):
    def check(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_each_child_is_called_once_before_any_result_is_combined(self):
        declarations = [f"const bool {result} = ::{call}();" for result, call, _ in CHILDREN]
        results = [result for result, _, _ in CHILDREN]
        final = "return " + " && ".join(results) + ";"

        def verify(source):
            actual = body(source, "bool run_editor_cook_group()")
            self.assertEqual(actual, compact(" ".join((*declarations, final))))

        omit_results = [
            (final, "return " + " && ".join(other for other in results if other != result) + ";")
            for result in results
        ]
        self.check(compact(DRIVER.read_text(encoding="utf-8")), verify,
                   *((decl, "") for decl in declarations),
                   *omit_results,
                   (declarations[3], f"{declarations[3]} {declarations[3]}"),
                   (f"{declarations[1]} {declarations[2]}", f"{declarations[2]} {declarations[1]}"),
                   (declarations[1], "const bool setup = uncached && ::run_cook_cache_prefab_setup();"),
                   (declarations[-1], "const bool order = prefab && ::run_cook_cache_order_cases();"),
                   (declarations[0], f"{declarations[0]} if (!uncached) {{ return false; }}"),
                   (final, "return uncached && setup && cache && (prefab || order);"))

    def test_cook_remains_the_seventh_mandatory_marker(self):
        expected = [
            f'const bool {label}_passed = run_suite("{label}", {CALLBACKS.get(label, f"::run_{label}_cases")});'
            for label in LABELS
        ]
        exit_expr = "return " + " && ".join(f"{label}_passed" for label in LABELS) + " ? EXIT_SUCCESS : EXIT_FAILURE;"

        def verify(source):
            self.assertEqual(body(source, "int main()"), compact(" ".join((*expected, exit_expr))))
            self.assertEqual(body(source, "bool run_suite("), compact(r"""
                try {
                    const bool passed = run_cases();
                    (passed ? std::cout : std::cerr) << "native_world_editor_input: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
                    return passed;
                } catch (...) {
                    std::cerr << "native_world_editor_input: " << name << ": FAIL (unexpected exception)\n";
                    return false;
                }
            """))

        cook, export = expected[6:8]
        self.check(compact(DRIVER.read_text(encoding="utf-8")), verify,
                   (cook, ""),
                   (cook, cook.replace("run_editor_cook_group", "::run_editor_cook_cases")),
                   (f"{cook} {export}", f"{export} {cook}"),
                   ('run_suite("editor_cook",', 'run_suite("cook_cache",'),
                   ("&& editor_cook_passed", ""),
                   ("const bool passed = run_cases();", "const bool passed = true;"),
                   (r'<< ": FAIL (unexpected exception)\n"; return false;',
                    r'<< ": FAIL (unexpected exception)\n"; return true;'))

    def test_direct_includes_and_transitive_setup_declaration(self):
        before = [f"{label}_cases.h" for label in LABELS[:7]]
        after = ["scene_export_entry_cases.h", *(f"{label}_cases.h" for label in LABELS[8:])]
        includes = [f'#include "{header}"' for header in (before[-1], *CACHE_CASES)]

        def verify(source):
            self.assertEqual(re.findall(r'#include"([^"]+)"', source), [*before, *CACHE_CASES, *after])

        self.check(compact(DRIVER.read_text(encoding="utf-8")), verify,
                   *((entry, "") for entry in includes),
                   (f"{includes[1]} {includes[2]}", f"{includes[2]} {includes[1]}"),
                   (includes[2], f"{includes[2]} {includes[2]}"))
        prefab = compact((FIXTURES / "cook_cache_prefab_cases.h").read_text(encoding="utf-8"))
        self.assertEqual(re.findall(r'#include"cook_cache_prefab_setup.h"', prefab),
                         ['#include"cook_cache_prefab_setup.h"'])
        for _, name, header in CHILDREN:
            with self.subTest(callable=name):
                self.assertTrue(body(compact((FIXTURES / header).read_text(encoding="utf-8")), f"bool {name}()"))

    def test_manifest_places_cook_headers_in_release_order(self):
        entries = [
            'path.join(world, "scene_cook_cache.h"),',
            *(f'path.join(root, "egp-validation/tests/native_world/{header}"),'
              for header in (CHILDREN[1][2], *CACHE_CASES)),
        ]

        def verify(source):
            for entry in entries:
                self.assertEqual(source.count(compact(entry)), 1)
            require_order(source,
                          f'path.join(world, "cooked_scene.h"), {entries[0]}',
                          'path.join(root, "egp-validation/tests/native_world/cooked_scene_cases.h"), '
                          + " ".join(entries[1:]))

        manifest = re.sub(r"--[^\n]*", "", MANIFEST.read_text(encoding="utf-8"))
        self.check(compact(manifest), verify,
                   *((entry, "") for entry in entries),
                   (f"{entries[1]} {entries[2]}", f"{entries[2]} {entries[1]}"))


if __name__ == "__main__":
    unittest.main()
