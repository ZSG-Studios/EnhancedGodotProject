"""Local source contract for the separately opted-in Jolt solver smoke graph."""

from hashlib import sha256
import json
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from test_native_jolt_selector import BRANCH, CHOICE_BRANCH, END, START, routes, strip_optional_scalar_choice_prefix
import test_native_world_graph as world_graph


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
GRAPHS = ROOT / "egp-tools/xmake"
RECIPES = GRAPHS / "dependencies"
FRAGMENT = GRAPHS / "native_jolt_smoke.lua"
VENDOR = Path("thirdparty/jolt_physics")
ABI = ["JPH_CROSS_PLATFORM_DETERMINISTIC", "JPH_USE_SSE4_1", "JPH_USE_SSE4_2"]
ISA = {"linux": ["-msse4.2", "-mpopcnt"], "windows": ["/d2archSSE42"]}
BASE_WORLD_UNITS = ("world.cpp", "fixed_step.cpp", "physics_pose.cpp", "jolt_step.cpp")
RESTORED_WORLD_UNITS = (
    "jolt_participant.cpp", "runtime_restore.cpp", "scheduler.cpp", "system_graph.cpp",
    "checkpoint.cpp", "component_snapshot.cpp", "component_store.cpp", "type_registry.cpp",
    "tag_snapshot.cpp", "sparse_tags.cpp", "level_transition.cpp", "cell_lifecycle.cpp", "documents.cpp",
)
LIVE_WORLD_UNITS = ("world_runtime.cpp", "lifecycle.cpp")
WORLD_UNITS = BASE_WORLD_UNITS + RESTORED_WORLD_UNITS + LIVE_WORLD_UNITS
DRIVER = Path("egp-validation/tests/native_world/jolt_smoke.cpp")
WORLD = Path("egp-engine/core/egp_world")
DIRECT_SOURCES = (DRIVER, *(WORLD / name for name in WORLD_UNITS))
FIXTURE_HEADERS = (
    "jolt_step_cases.h", "jolt_lifetime_cases.h", "jolt_restored_cases.h", "jolt_live_cases.h",
    "restored_transfer_cases.h",
)
WORLD_HEADERS = (
    "jolt_step.h", "jolt_participant.h", "physics_participant.h", "world.h", "fixed_step.h",
    "physics_pose.h", "transform.h", "runtime_restore.h", "scheduler.h", "system_graph.h",
    "checkpoint.h", "component_snapshot.h", "component_state.h", "component_store.h",
    "type_registry.h", "tag_snapshot.h", "sparse_tags.h", "runtime_tag_policy.h",
    "level_transition.h", "cell_resume.h", "cell_link_values.h", "authoring_reference.h",
    "document_history.h", "cell_lifecycle.h", "documents.h", "field_migration.h",
    "tick_schedule.h", "world_runtime.h", "lifecycle.h",
)
HEADER_DECLARATIONS = (
    *(f'path.join(path.directory(fixture), "{name}")' for name in FIXTURE_HEADERS),
    *(f'path.join(world, "{name}")' for name in WORLD_HEADERS),
)
LOCAL_HEADERS = {
    *(DRIVER.with_name(name) for name in FIXTURE_HEADERS),
    *(WORLD / name for name in WORLD_HEADERS),
    WORLD / "terrain_identity.h",
}
JOLT_ONLY = (
    r"native_jolt_smoke|egp-jolt-smoke|EGP_NATIVE_JOLT_SMOKE_ONLY|EGP_ALLOW_HEAVY_JOLT_BUILD"
    r"|jolt_(?:step|participant)\.[ch]|jolt_(?:step|lifetime|restored|live)_cases\.h|thirdparty/jolt_physics"
)


def lua(path):
    return re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))


class NativeJoltGraphTests(unittest.TestCase):
    def setUp(self):
        self.code = lua(FRAGMENT)
        self.flat = " ".join(self.code.split())

    def test_configuration_and_heavy_build_require_explicit_opt_in(self):
        self.assertTrue(self.flat.startswith(
            'if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") ~= "1" then return end '
            'if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" or os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1" then '
            'raise("Jolt smoke requires a separate standalone graph") end'
        ))
        root = lua(ROOT / "xmake.lua")
        self.assert_leading_jolt(root)
        # Exercise both allowed layouts against the same remaining selector window.
        before, window = root.split(START)
        window, after = window.split(END)
        _, tail = strip_optional_scalar_choice_prefix(window)
        plain = before + START + "\n" + tail + "\n" + END + after
        self.assert_leading_jolt(plain)
        for name, replacement in (
            ("missing", ""),
            ("arbitrary prefix", 'includes("other.lua")\n' + BRANCH),
            ("duplicate", BRANCH + "\n" + BRANCH),
            ("reordered", BRANCH + "\n" + CHOICE_BRANCH),
            ("unguarded scalar", CHOICE_BRANCH.replace('~= "1"', '== "1"') + "\n" + BRANCH),
            ("combined", BRANCH.replace(' then', ' or os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then')),
            ("fallthrough", BRANCH.replace("    return\n", "")),
        ):
            with self.subTest(selector=name), self.assertRaises((AssertionError, ValueError)):
                self.assert_leading_jolt(plain.replace(BRANCH, replacement, 1))
        for file in [*GRAPHS.glob("native_world*.lua"), GRAPHS / "native_profiles.lua",
                     GRAPHS / "native_product_plan.lua"]:
            with self.subTest(graph=file.name):
                self.assert_ordinary_graph(lua(file))
        self.assertEqual(re.findall(r'\btarget\("([^"]+)"\)', self.flat), ["egp-jolt-smoke"])
        self.assertEqual(re.findall(r"\bset_default\(([^)]+)\)", self.flat), ["false"])
        self.assertIn('target("egp-jolt-smoke") set_kind("binary") set_default(false)', self.flat)
        self.assertRegex(self.flat, r'before_build\(function \(\) '
                         r'assert\(os\.getenv\("EGP_ALLOW_HEAVY_JOLT_BUILD"\) == "1", "[^"]+"\) end\) target_end\(\)$')
        self.assertNotRegex(self.flat,
                            r"\b(?:add_deps|add_links|add_syslinks|add_packages|add_requires|includes|os\.runv?)\s*\(")

    def assert_leading_jolt(self, root):
        routes(root)
        window = root.split(START, 1)[1].split(END, 1)[0]
        _, tail = strip_optional_scalar_choice_prefix(window)
        self.assertTrue(tail.startswith(BRANCH + "\n"), "expected the exclusive leading Jolt selector")

    def assert_ordinary_graph(self, code):
        self.assertNotRegex(code, JOLT_ONLY, "isolated Jolt input in ordinary graph")

    def test_ordinary_graph_rejects_isolated_sources_headers_and_route(self):
        for name in ("native_world.lua", "native_world_runtime_tags.lua", "native_product_plan.lua"):
            ordinary = lua(GRAPHS / name)
            self.assert_ordinary_graph(ordinary)
            for leakage in (
                'add_files(path.join(world, "jolt_participant.cpp"))',
                'add_headerfiles(path.join(root, "jolt_restored_cases.h"))',
                'add_headerfiles(path.join(root, "jolt_live_cases.h"))',
                'includes("native_jolt_smoke.lua")',
            ):
                with self.subTest(graph=name, leakage=leakage):
                    with self.assertRaisesRegex(AssertionError, "isolated Jolt input in ordinary graph"):
                        self.assert_ordinary_graph(ordinary + "\n" + leakage)

    def assert_direct_sources(self, flat):
        direct = re.search(r'for _, file in ipairs\(\{fixture, (.*?)\}\) do '
                           r'assert\(os\.isfile\(file\), "[^"]+" \.\. file\) target:add\("files", file\) end', flat)
        self.assertIsNotNone(direct, "expected guarded direct Jolt sources")
        expected = ", ".join(f'path.join(world, "{name}")' for name in WORLD_UNITS)
        self.assertEqual(direct[1], expected, "wrong direct Jolt providers")

    def test_missing_participant_provider_is_rejected(self):
        for name in RESTORED_WORLD_UNITS + LIVE_WORLD_UNITS:
            with self.subTest(provider=name):
                entry = f'path.join(world, "{name}")'
                self.assertEqual(self.flat.count(entry), 1)
                omitted = re.sub(r", " + re.escape(entry) + r"(?=[,}])", "", self.flat, count=1)
                with self.assertRaisesRegex(AssertionError, "wrong direct Jolt providers"):
                    self.assert_direct_sources(omitted)

    def test_direct_inputs_and_toolless_vendor_selection(self):
        self.assertIn(f'local fixture = path.join(root, "{DRIVER.as_posix()}")', self.flat)
        self.assert_direct_sources(self.flat)
        for file in DIRECT_SOURCES:
            self.assertTrue((ROOT / file).is_file(), file.as_posix())
        driver = (ROOT / DRIVER).read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"(?m)^int main\(", driver)), 1)
        self.assertEqual(driver.count("JPH::RegisterTypes();"), 1)
        self.assertEqual(driver.count("JPH::UnregisterTypes();"), 1)
        self.assertIn('import("engine_modules", {rootdir = recipes})', self.flat)
        self.assertIn('config.get("mode") == "release"', self.flat)
        self.assertIn('modules.source_groups(engine, plat, "x86_64", "release", '
                      '{workspace = root, editor = false, validate = true})', self.flat)
        self.assertIn('for _, group in ipairs(groups) do if group.name == "jolt-physics" then solver = group end end',
                      self.flat)
        self.assertIn("assert(solver and #solver.files == 125,", self.flat)
        self.assertIn('for _, file in ipairs(solver.files) do target:add("files", file) end', self.flat)
        self.assertEqual(re.findall(r'target:add\("files", ([^)]+)\)', self.flat), ["file", "file"])
        self.assertNotRegex(self.flat, r"\badd_files\s*\(")

    def assert_header_declarations(self, flat):
        loop = re.search(r'for _, header in ipairs\(\{(.*?)\}\) do '
                         r'assert\(os\.isfile\(header\), "Missing Jolt smoke header " \.\. header\) '
                         r'target:add\("headerfiles", header\) end', flat)
        self.assertIsNotNone(loop, "expected the exact guarded Jolt header inventory")
        self.assertEqual(loop[1], ", ".join(HEADER_DECLARATIONS),
                         "expected the exact guarded Jolt header inventory")
        self.assertEqual(re.findall(r'target:add\("headerfiles", ([^)]+)\)', flat), ["header"])
        self.assertNotRegex(flat, r"\badd_headerfiles\s*\(")
        self.assertLess(loop.start(), flat.index('import("engine_modules"'))

    def assert_local_header_closure(self):
        self.assertEqual(world_graph.NativeWorldGraphTests().headers(DIRECT_SOURCES), LOCAL_HEADERS)

    def test_guarded_headers_match_local_include_closure(self):
        self.assert_header_declarations(self.flat)
        self.assert_local_header_closure()

    def test_terrain_identity_is_required_through_world_header(self):
        world_header = WORLD / "world.h"
        read_source = world_graph.source
        source = read_source(world_header)
        include = '#include "terrain_identity.h"'
        self.assertEqual(source.count(include), 1)
        self.assert_local_header_closure()
        for replacement in ("", '#include "utility_selection.h"'):
            with self.subTest(replacement=replacement):
                changed = source.replace(include, replacement, 1)
                with patch.object(world_graph, "source", side_effect=lambda path: (
                    changed if path == world_header else read_source(path)
                )):
                    with self.assertRaisesRegex(AssertionError, "terrain_identity"):
                        self.assert_local_header_closure()

    def test_transitive_terrain_identity_is_not_a_guarded_declaration(self):
        anchor = 'path.join(world, "world.h")'
        self.assertEqual(self.flat.count(anchor), 1)
        explicit = self.flat.replace(anchor, anchor + ', path.join(world, "terrain_identity.h")', 1)
        with self.assertRaisesRegex(AssertionError, "exact guarded Jolt header inventory"):
            self.assert_header_declarations(explicit)

    def test_missing_guarded_header_declaration_is_rejected(self):
        for header in HEADER_DECLARATIONS:
            with self.subTest(header=header):
                self.assertEqual(self.flat.count(header), 1)
                omitted = re.sub(re.escape(header) + r", |, " + re.escape(header), "", self.flat, count=1)
                with self.assertRaisesRegex(AssertionError, "exact guarded Jolt header inventory"):
                    self.assert_header_declarations(omitted)

    def test_vendor_inventory_matches_portable_solver_tree(self):
        manifest = json.loads((RECIPES / "engine-modules.json").read_text(encoding="utf-8"))
        groups = [group for group in manifest["groups"] if group["name"] == "jolt-physics"]
        self.assertEqual(len(groups), 1)
        solver = groups[0]
        files = sorted(file.relative_to(ENGINE).as_posix() for file in (ENGINE / VENDOR / "Jolt").rglob("*.cpp"))
        self.assertEqual(len(files), 125)
        self.assertEqual(sorted(solver["files"]), files)
        self.assertEqual(solver["includedirs"], [VENDOR.as_posix()])
        self.assertEqual(solver["exports"]["includedirs"], solver["includedirs"])
        self.assertEqual(solver["defines"], ABI)
        self.assertEqual(solver["exports"]["defines"], ABI)
        self.assertEqual(manifest["baseline_x86_64"], ISA)
        mismatches = [name for name in files if
                      sha256((ENGINE / name).read_bytes()).hexdigest() != manifest["input_sha256"].get(name)]
        self.assertEqual(mismatches, [], "Jolt sources differ from the manifest hashes")
        adapter = " ".join(lua(RECIPES / "engine_modules.lua").split())
        self.assertIn("check_input_hashes(data, source_root) local editor = opt.editor ~= false", adapter)
        self.assertIn('elseif group.name == "jolt-physics" then if editor then '
                      'define(group, "JPH_DEBUG_RENDERER", true) end elseif', adapter)

    def test_standalone_abi_flags_and_no_reused_product_objects(self):
        self.assertEqual(re.findall(r'\bset_languages\("([^"]+)"\)', self.flat), ["cxx23"])
        self.assertEqual(re.findall(r'\bset_exceptions\("([^"]+)"\)', self.flat), ["cxx"])
        self.assertEqual(re.findall(r'\bset_runtimes\("([^"]+)"\)', self.flat), ["MD"])
        self.assertNotRegex(self.flat, r"JPH_DEBUG_RENDERER|-fno-exceptions|_HAS_EXCEPTIONS")
        self.assertIn('add_defines("NDEBUG")', self.flat)
        self.assertIn('if is_plat("linux") then set_toolchains("gcc") '
                      'add_cxxflags("-pthread", "-fPIE", "-fno-fast-math", "-ffp-contract=off", {force = true}) '
                      'add_ldflags("-pthread", "-pie", {force = true})', self.flat)
        self.assertIn('elseif is_plat("windows") then set_toolchains("msvc") set_runtimes("MD") '
                      'add_defines("NOMINMAX") add_cxxflags("/Zc:preprocessor", "/Zc:__cplusplus", '
                      '"/permissive-", "/utf-8", "/bigobj", "/fp:strict", {force = true})', self.flat)
        self.assertIn(f'local abi = "{" ".join(ABI)}"', self.flat)
        self.assertIn(f'local isa = plat == "windows" and "{" ".join(ISA["windows"])}" or "{" ".join(ISA["linux"])}"',
                      self.flat)
        self.assertIn('table.concat(solver.defines, " ") == abi and table.concat(solver.exports.defines, " ") == abi '
                      'and table.concat(solver.cxflags, " ") == isa and #solver.cxxflags == 0', self.flat)
        self.assertIn('target:add("defines", solver.defines) target:add("includedirs", solver.includedirs) '
                      'for _, flag in ipairs(solver.cxflags) do target:add("cxflags", flag, {force = true}) end', self.flat)
        ordinary = lua(ENGINE / "xmake/vendors.lua")
        self.assertIn('target:set("runtimes", "MT")', ordinary)
        self.assertIn('target:add("cxxflags", "-fno-exceptions"', ordinary)


if __name__ == "__main__":
    unittest.main()
