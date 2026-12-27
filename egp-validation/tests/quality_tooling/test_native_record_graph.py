"""Source-only checks for the isolated World authoring record proof."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


ROOT = Path(__file__).resolve().parents[3]
GRAPH = ROOT / "egp-tools/xmake/native_world_record.lua"
WORLD = ROOT / "egp-engine/core/egp_world"
FIXTURES = ROOT / "egp-validation/tests/native_world"
GLAZE = "egp-gde/gde-glaze/glaze/include"
RECORD_FRAGMENT = "egp-tools/xmake/native_world_record.lua"
SCENE_ROLES_FRAGMENT = "egp-tools/xmake/native_world_scene_roles.lua"
RECORD_TAIL = (
    'includes("egp-tools/xmake/native_world_discard.lua")',
    f'includes("{RECORD_FRAGMENT}")',
)
SCENE_ROLES_INCLUDE = f'includes("{SCENE_ROLES_FRAGMENT}")'
TARGET = 'target("egp-world-record")'
PROVIDERS = (
    "documents", "document_history", "field_migration", "document_migration",
    "scene_operations", "inspector", "authoring_json_writer", "lifecycle",
)
SOURCES = tuple(("world", f"{name}.cpp") for name in PROVIDERS) + (("fixtures", "authoring_record.cpp"),)
ARCHIVE_SOURCES = (("world", "world.cpp"), ("world", "scheduler.cpp"))
SCENE_EXPORT_HEADERS = ("scene_export_cases.h", "scene_role_cases.h", "scene_role_observation.h")
SCENE_ROLE_HEADERS = ("scene_role_record_cases.h", "scene_role_versions_cases.h", "scene_role_writer_cases.h")
HEADERS = tuple(("world", f"{name}.h") for name in (*PROVIDERS, "authoring_image", "authoring_record", "utility_selection")) + tuple(
    ("fixtures", name) for name in (
        "authoring_record_cases.h", "authoring_json_writer_cases.h", "authoring_image_cases.h",
        "authoring_snapshot_cases.h", "document_migration_cases.h", *SCENE_EXPORT_HEADERS, *SCENE_ROLE_HEADERS,
        "utility_data_cases.h",
    )
)
RESULTS = ("authoring_record", "authoring_json_writer", "scene_export",
           "scene_role_record", "scene_role_versions", "scene_role_writer")
JOIN = r'path\.join\(\s*(\w+),\s*"([^"]+)"\s*\)'


def read(path):
    return path.read_text(encoding="utf-8-sig")


def lua_code(text):
    return re.sub(r"(?m)--[^\n]*", "", text)


class NativeRecordGraphTests(unittest.TestCase):
    def check_entries(self, body, command, expected):
        entry = r'path\.join\(\s*\w+,\s*"[^"]+"\s*\)'
        pattern = rf"\b{command}\s*\(\s*({entry}(?:\s*,\s*{entry})*)\s*\)"
        self.assertEqual(len(re.findall(rf"\b{command}\s*\(", body)), 1, f"{command} declaration count")
        block = re.search(pattern, body)
        self.assertIsNotNone(block, f"{command} must contain literal paths")
        self.assertEqual(tuple(re.findall(JOIN, block[1])), expected, f"{command} order and membership")

    def check_graph(self, text):
        code = lua_code(text)
        self.assertEqual(re.findall(r'\btarget\("([^"]+)"\)', code), ["egp-world-record"])
        before, _, tail = code.partition(TARGET)
        body, end, after = tail.partition("target_end()")
        self.assertTrue(end and not after.strip(), "expected one isolated target body")
        self.assertEqual(before.split(), (
            'local root = path.absolute(path.join(os.scriptdir(), "../..")) '
            'local engine = path.join(root, "egp-engine") '
            'local world = path.join(engine, "core/egp_world") '
            'local fixtures = path.join(root, "egp-validation/tests/native_world")'
        ).split(), "only path declarations may precede the target")
        self.assertEqual(len(re.findall(r"\badd_deps\s*\(", body)), 1, "World archive dependency count")
        self.assertEqual(re.findall(r"\badd_deps\(([^()]*)\)", body), ['"egp-world"'],
                         "expected only the World archive dependency")
        self.assertNotRegex(body, r"\b(?:includes|import|add_links|add_syslinks|add_linkdirs|add_packages|add_requires)\s*\(")
        for setting in ('set_kind("binary")', "set_default(false)", 'set_group("native/world")',
                        'set_languages("cxx23")', 'set_exceptions("cxx")'):
            self.assertIn(setting, body)
        self.assertEqual(len(re.findall(r"\badd_includedirs\s*\(", body)), 2, "target-private Glaze include count")
        includes = re.findall(r'(?m)^\s*add_includedirs\((.*)\)\s*$', body)
        self.assertEqual(includes, ["engine", f'path.join(root, "{GLAZE}")'],
                         "expected a target-private Glaze include")
        self.assertIn('"/Zc:lambda"', body)
        self.check_entries(body, "add_files", SOURCES)
        self.check_entries(body, "add_headerfiles", HEADERS)

    def assert_terrain_identity_edge(self, world, identity):
        includes = r'(?m)^\s*#\s*include\s*([<"][^>"\n]+[>"])'
        world_paths = re.findall(includes, world)
        self.assertEqual([path for path in world_paths if "terrain" in path.lower()], ['"terrain_identity.h"'])
        self.assertFalse(any(re.search(r"fastnoise|fastsimd|vendor", path, re.I) for path in world_paths))
        self.assertEqual(re.findall(includes, identity), ["<array>", "<cstdint>"])

    def test_exact_standalone_record_fragment(self):
        self.check_graph(read(GRAPH))
        archive = lua_code(read(ROOT / "egp-tools/xmake/native_world.lua"))
        archive_body = archive.split('target("egp-world")', 1)[1].split("target_end()", 1)[0]
        self.check_entries(archive_body, "add_files", ARCHIVE_SOURCES)
        self.assertNotIn(GLAZE, archive)

        roots = {"world": WORLD, "fixtures": FIXTURES}
        sources = {roots[group] / name for group, name in SOURCES + ARCHIVE_SOURCES}
        headers = {roots[group] / name for group, name in HEADERS}
        headers.update((WORLD / name).with_suffix(".h") for _, name in ARCHIVE_SOURCES)
        identity = WORLD / "terrain_identity.h"
        self.assert_terrain_identity_edge(read(WORLD / "world.h"), read(identity))
        headers.add(identity)
        seen = set(sources)
        pending = list(sources)
        while pending:
            path = pending.pop()
            for name in re.findall(r'(?m)^\s*#include\s*"([^"]+)"', read(path)):
                candidates = (path.parent / name, ROOT / "egp-engine" / name)
                header = next((candidate.resolve() for candidate in candidates if candidate.is_file()), None)
                self.assertIn(header, headers, f"unexpected project include {name} in {path.name}")
                if header not in seen:
                    seen.add(header)
                    pending.append(header)
        self.assertEqual(seen - sources, headers, "Record reachable project headers")
        self.assertEqual((len(SOURCES), len(ARCHIVE_SOURCES), len(HEADERS), len(headers)), (9, 2, 23, 26))

    def test_terrain_identity_is_only_reached_through_world(self):
        world = read(WORLD / "world.h")
        identity = read(WORLD / "terrain_identity.h")
        edge = '#include "terrain_identity.h"'
        self.assertEqual(world.count(edge), 1)
        self.assert_terrain_identity_edge(world, identity)
        graph = read(GRAPH)
        explicit = graph.replace('add_headerfiles(', 'add_headerfiles(path.join(world, "terrain_identity.h"), ', 1)
        self.assertNotEqual(graph, explicit)
        with self.assertRaisesRegex(AssertionError, "add_headerfiles"):
            self.check_graph(explicit)
        for replacement in ("", '#include "other/terrain_identity.h"',
                            "#include <FastNoise/FastNoise.h>\n" + edge):
            changed = world.replace(edge, replacement, 1)
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_terrain_identity_edge(changed, identity)
        for replacement in ("#include <FastNoise/FastNoise.h>", '#include "terrain_sampler.h"'):
            with self.subTest(replacement=replacement), self.assertRaises(AssertionError):
                self.assert_terrain_identity_edge(world, identity.replace("#include <array>", replacement, 1))

    def check_record_dispatch(self, driver):
        driver = compact(driver)
        calls = "".join(f'const bool {result}_passed = run_suite("{result}", ::run_{result}_cases);'
                        for result in RESULTS)
        outcomes = " && ".join(f"{result}_passed" for result in RESULTS)
        self.assertEqual(body(driver, "int main()"),
                         compact(f"{calls} return {outcomes} ? EXIT_SUCCESS : EXIT_FAILURE;"))
        self.assertEqual(body(driver, "bool run_suite("), compact(r"""
            try {
                const bool passed = run_cases();
                std::cout << "native_world_record: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
                return passed;
            } catch (...) {
                std::cout << "native_world_record: " << name << ": FAIL (unexpected exception)\n";
                return false;
            }
        """))

    def test_services_data_runs_inside_existing_writer_result(self):
        driver = read(FIXTURES / "authoring_record.cpp")
        self.check_record_dispatch(driver)
        code = compact(read(FIXTURES / "authoring_json_writer_cases.h"))
        self.assertEqual(code.count(compact('#include "utility_data_cases.h"')), 1)
        wrapper = body(code, "inline bool run_authoring_json_writer_cases()")
        self.assertTrue(wrapper.endswith(compact("""
            const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);
            const bool lifecycle = invoke(::run_utility_data_cases);
            if (first) { std::rethrow_exception(first); }
            return writer && lifecycle;
        """)))
        call = 'const bool authoring_json_writer_passed = run_suite("authoring_json_writer", ::run_authoring_json_writer_cases);'
        for before, after in (
            (call, ""),
            (call, call + '\n' + call.replace("authoring_json_writer", "utility_data")),
            (call, call.replace("::run_authoring_json_writer_cases", "::run_utility_data_cases")),
            ("&& authoring_json_writer_passed", ""),
        ):
            with self.subTest(after=after):
                self.assertEqual(driver.count(before), 1)
                with self.assertRaises(AssertionError):
                    self.check_record_dispatch(driver.replace(before, after, 1))


    def check_writer_escape_option(self, implementation):
        self.assertRegex(
            implementation,
            r"(?m)^[ \t]*struct AuthoringJsonOptions\s*:\s*glz::opts\s*\{\s*"
            r"bool escape_control_characters\s*=\s*true;\s*\};",
            "Glaze control-character escaping must be explicitly enabled",
        )
        self.assertRegex(
            implementation,
            r"(?m)^[ \t]*if\s*\(\s*glz::write<AuthoringJsonOptions\{\}>\(record, json\)\s*\)",
            "the writer must use the explicit Glaze escape options",
        )

    def test_writer_is_private_and_paired_with_its_typed_api(self):
        implementation = read(WORLD / "authoring_json_writer.cpp")
        public_header = read(WORLD / "authoring_json_writer.h")
        self.assertIn('#include "authoring_json_writer.h"', implementation)
        self.assertIn('#include "authoring_record.h"', implementation)
        self.assertEqual(re.findall(r"#include\s*<glaze/([^>]+)>", implementation), ["json/write.hpp"])
        self.check_writer_escape_option(implementation)
        signature = r"std::optional<std::string>\s+write_authoring_json\(const documents::AuthoringImage &image\)"
        self.assertRegex(implementation, signature)
        self.assertRegex(public_header, signature)
        self.assertNotRegex(public_header, r"glaze/|glz::")
        driver = read(FIXTURES / "authoring_record.cpp")
        self.assertIn('#include "authoring_record_cases.h"', driver)
        self.assertIn('#include "authoring_json_writer_cases.h"', driver)
        writer_fixture = read(FIXTURES / "authoring_json_writer_cases.h")
        self.assertIn('#include "core/egp_world/authoring_json_writer.h"', writer_fixture)
        self.assertRegex(writer_fixture, r"\bwrite_authoring_json\(")

    def test_dropped_or_disabled_writer_escaping_is_rejected(self):
        implementation = read(WORLD / "authoring_json_writer.cpp")
        setting = "bool escape_control_characters = true;"
        self.assertEqual(implementation.count(setting), 1)
        for replacement in ("", "bool escape_control_characters = false;"):
            with self.subTest(replacement=replacement):
                with self.assertRaisesRegex(AssertionError, "escaping must be explicitly enabled"):
                    self.check_writer_escape_option(implementation.replace(setting, replacement, 1))

    def check_root_registration(self, text):
        root = lua_code(text)
        world_gate = 'if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then'
        # The profiles-only branch contains a nested exclusivity check first.
        _, _, world_branch = root.partition("\n" + world_gate + "\n")
        world, end, ordinary = world_branch.partition("\n    return\nend")
        self.assertTrue(end and ordinary)
        for fragment in (RECORD_FRAGMENT, SCENE_ROLES_FRAGMENT):
            count = world.count(fragment)
            self.assertEqual(root.count(fragment), count, f"{fragment} must stay inside World-only")
            self.assertLessEqual(count, 1, f"duplicate World-only registration of {fragment}")
        if RECORD_FRAGMENT in world or SCENE_ROLES_FRAGMENT in world:
            expected_tail = RECORD_TAIL
            if SCENE_ROLES_FRAGMENT in world:
                expected_tail += (SCENE_ROLES_INCLUDE,)
            lines = tuple(line.strip() for line in world.splitlines() if line.strip())
            self.assertEqual(lines[-len(expected_tail):], expected_tail, "incorrect World-only record tail")
        self.assertNotIn(GLAZE, root)

    def test_ordinary_graph_does_not_expose_record_proof(self):
        self.check_root_registration(read(ROOT / "xmake.lua"))
        for name in ("graph.lua", "native_product_sources.lua"):
            product = lua_code(read(ROOT / "egp-engine/xmake" / name))
            self.assertIn('not relative:find("^core/egp_world/")' if name == "graph.lua"
                          else 'not rel:find("^core/egp_world/")', product)
            self.assertNotRegex(product, r"egp-world-record|native_world_record\.lua|gde-glaze/glaze/include")

    def test_only_scene_roles_can_follow_the_world_record(self):
        root = read(ROOT / "xmake.lua")
        discard, record = (f"    {entry}" for entry in RECORD_TAIL)
        scene_roles = f"    {SCENE_ROLES_INCLUDE}"
        record_only_tail = f"{discard}\n{record}\n    return"
        staged_tail = f"{discard}\n{record}\n{scene_roles}\n    return"
        record_only = root.replace(staged_tail, record_only_tail, 1)
        self.assertEqual(record_only.count(record_only_tail), 1)
        self.check_root_registration(record_only)
        self.check_root_registration(record_only.replace(record_only_tail, staged_tail, 1))

        for tail, diagnostic in (
            (f"{discard}\n{scene_roles}\n{record}\n    return", "incorrect World-only record tail"),
            (f"{discard}\n{scene_roles}\n    return", "incorrect World-only record tail"),
            (f'{discard}\n{record}\n    includes("other.lua")\n    return', "incorrect World-only record tail"),
            (f"{discard}\n{record}\n{scene_roles}\n{scene_roles}\n    return", "duplicate World-only"),
            (f"{discard}\n{record}\n{record}\n    return", "duplicate World-only"),
        ):
            with self.subTest(tail=tail), self.assertRaisesRegex(AssertionError, diagnostic):
                self.check_root_registration(record_only.replace(record_only_tail, tail, 1))

        for include in (record, scene_roles):
            with self.subTest(outside=include.strip()), self.assertRaisesRegex(AssertionError, "inside World-only"):
                self.check_root_registration(record_only + f"\n{include}\n")

    def test_scene_export_and_role_header_declaration_mutations_are_rejected(self):
        graph = read(GRAPH)
        # Mutate literal entries without depending on which entry closes add_headerfiles.
        paths = tuple(f'path.join(fixtures, "{name}")' for name in SCENE_EXPORT_HEADERS + SCENE_ROLE_HEADERS)
        for path in paths:
            self.assertEqual(graph.count(path), 1)
            without, count = re.subn(re.escape(path) + r",|,\s*" + re.escape(path), "", graph)
            self.assertEqual(count, 1)
            for changed in (without, graph.replace(path, f"{path},\n        {path}", 1)):
                with self.subTest(path=path), self.assertRaisesRegex(AssertionError, "add_headerfiles order and membership"):
                    self.check_graph(changed)
        for first, second in zip(paths, paths[1:]):
            with self.subTest(first=first, second=second), self.assertRaisesRegex(
                AssertionError, "add_headerfiles order and membership"
            ):
                swapped = graph.replace(first, "RECORD_HEADER", 1).replace(second, first, 1)
                self.check_graph(swapped.replace("RECORD_HEADER", second, 1))

    def test_data_lifecycle_graph_rejects_missing_extra_duplicate_and_reordered_entries(self):
        graph = read(GRAPH)
        self.check_graph(graph)
        for group, name, prior, command in (
            ("world", "lifecycle.cpp", "authoring_json_writer.cpp", "add_files"),
            ("world", "lifecycle.h", "authoring_json_writer.h", "add_headerfiles"),
            ("world", "utility_selection.h", "authoring_record.h", "add_headerfiles"),
            ("fixtures", "utility_data_cases.h", "scene_role_writer_cases.h", "add_headerfiles"),
        ):
            entry = f'path.join({group}, "{name}")'
            previous = f'path.join({group}, "{prior}")'
            self.assertEqual(graph.count(entry), 1)
            self.assertEqual(graph.count(previous), 1)
            omitted, count = re.subn(re.escape(entry) + r",|,\s*" + re.escape(entry), "", graph)
            self.assertEqual(count, 1)
            reordered = graph.replace(previous, "PRIOR_ENTRY", 1).replace(entry, previous, 1)
            extra_name = "timers.cpp" if command == "add_files" else "timers.h"
            for changed in (
                omitted,
                graph.replace(entry, f"{entry}, {entry}", 1),
                graph.replace(entry, f'{entry}, path.join(world, "{extra_name}")', 1),
                reordered.replace("PRIOR_ENTRY", entry, 1),
            ):
                with self.subTest(name=name), self.assertRaisesRegex(AssertionError, f"{command} order and membership"):
                    self.check_graph(changed)

    def test_incomplete_or_cross_target_fragments_are_rejected(self):
        graph = read(GRAPH)
        dependency = '    add_deps("egp-world")'
        for original, replacement, diagnostic in (
            ('        path.join(world, "authoring_json_writer.cpp"),\n', "", "add_files order and membership"),
            (f'    add_includedirs(path.join(root, "{GLAZE}"))\n', "", "target-private Glaze include"),
            (dependency, dependency + '\n    add_deps("egp-addon-glaze")', "World archive dependency"),
        ):
            with self.subTest(diagnostic=diagnostic):
                self.assertEqual(graph.count(original), 1)
                with self.assertRaisesRegex(AssertionError, diagnostic):
                    self.check_graph(graph.replace(original, replacement, 1))


if __name__ == "__main__":
    unittest.main()
