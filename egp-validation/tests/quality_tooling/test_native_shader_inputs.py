"""Compare the native shader header plan with the reviewed S0 source inventory."""

from collections import Counter, defaultdict
import csv
import importlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
LEDGER = ROOT / "egp-validation/tests/continuity/shader-producers.tsv"
INVENTORY = ROOT / "egp-tools/xmake/dependencies/inventory.json"
VIRTUAL_OUTPUT = Path("virtual-native-shader-output")
RENDERER = "servers/rendering/renderer_rd/"
SHADERS = RENDERER + "shaders/"
TOOL_PREFIXES = ("modules/betsy/", "modules/lightmapper_rd/")
CORE_PROBE = SHADERS + "cluster_render.glsl"
INCLUDE_PROBE = "modules/lightmapper_rd/lm_common_inc.glsl"
CAMERA = {
    "windows": ["register_types.cpp", "camera_win.cpp"],
    "linux": ["register_types.cpp", "camera_linux.cpp", "camera_feed_linux.cpp", "buffer_decoder.cpp"],
}
PROFILES = (
    ("native_editor", "debug"), ("native_editor", "release"),
    ("native_template_debug", "debug"), ("native_template_release", "release"),
)


def ledger_inventory():
    sources = set()
    includes = defaultdict(set)
    with LEDGER.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if row["kind"] == "source" and row["repository"] == "engine":
                sources.add(row["path"])
            if row["kind"] == "include":
                parent, child = row["id"].split(" -> ")
                includes[parent.removeprefix("engine:")].add(child.removeprefix("engine:"))
    return sources, includes


def closure(source, edges):
    visited = set()
    pending = [source]
    while pending:
        path = pending.pop()
        if path not in visited:
            visited.add(path)
            pending.extend(edges.get(path, ()))
    return visited


class NativeShaderInputsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.enterContext(patch.dict(sys.modules))
        self.module_rules = importlib.import_module("native_generate")
        self.planner = importlib.import_module("native_core_inputs")
        self.sources, self.edges = ledger_inventory()

    def plan(self, profile="native_editor", mode="debug", platform="linux"):
        # The real validator admits this minimal local registration inventory.
        tools = profile == "native_editor"
        omitted = set() if tools else self.module_rules._EDITOR_ONLY
        if profile == "native_template_release":
            omitted = omitted | {"objectdb_profiler"}
        modules = [m for m in self.module_rules._EDITOR_ORDER if m not in omitted]
        sources = [
            f"modules/{m}/register_types.cpp"
            for m in modules if m not in {"freetype", "msdfgen", "camera"}
        ]
        sources.extend(f"modules/camera/{file}" for file in CAMERA[platform])
        sources.append("modules/openxr/extensions/platform/openxr_vulkan_extension.cpp")
        services = dict.fromkeys((
            "enabled", "product_enabled", "startup_verified", "full_vendor_closure_known",
            "platform_link_closure_verified", "mono", "gde", "engine_tests",
        ), False)
        services.update(
            name=profile, mode=None if tools else mode, tools=tools,
            debug_features=profile != "native_template_release", camera_sources=CAMERA,
            modules=sorted(modules), reserved_modules=sorted(self.module_rules._RESERVED),
        )
        selection = dict(
            name=profile, mode=mode, platform=platform, enabled=False, product_enabled=False,
            module_inputs_ready=True, modules=modules, sources=sorted(sources), service_profile=services,
        )
        jobs, _, receipt = self.planner.plan(
            ENGINE, VIRTUAL_OUTPUT, selection, {"git_hash": "a" * 40, "git_timestamp": 0}, INVENTORY,
        )
        return [job for job in jobs if job["helper"] == "glsl_builders.py"], receipt

    def assert_shader_plan(self, jobs, receipt, tools):
        expected = {
            path for path in self.sources if path.endswith(".glsl")
            and (path.startswith(SHADERS) or (tools and path.startswith(TOOL_PREFIXES)))
        }
        counts = Counter(Path(job["inputs"][0]).relative_to(ENGINE).as_posix() for job in jobs)
        self.assertEqual(counts, Counter(expected), "shader source inventory differs from S0")
        expected_headers = {path + ".gen.h" for path in expected}
        self.assertEqual({p for p in receipt["outputs"] if p.endswith(".glsl.gen.h")}, expected_headers)
        self.assertTrue(expected_headers.isdisjoint(receipt["generated_sources"]))
        self.assertIs(receipt["product_enabled"], False)

        builders = Counter()
        dependencies = set()
        for job in jobs:
            path = Path(job["inputs"][0]).relative_to(ENGINE).as_posix()
            with self.subTest(shader=path):
                self.assertTrue((ENGINE / path).is_file())
                self.assertEqual(job["name"], "shader_" + path)
                self.assertEqual(job["outputs"], [str(VIRTUAL_OUTPUT / (path + ".gen.h"))])
                raw = path.endswith("_inc.glsl") or path.startswith(TOOL_PREFIXES)
                builder = "build_raw_header" if raw else "build_rd_header"
                self.assertEqual(job["function"], builder)
                builders[builder] += 1
                actual = {Path(p).relative_to(ENGINE).as_posix() for p in job["extra"]}
                self.assertEqual(actual, closure(path, self.edges), f"shader include closure: {path}")
                for dependency in actual:
                    self.assertTrue((ENGINE / dependency).is_file(), dependency)
                dependencies.update(actual)
        return builders, dependencies

    def test_all_native_graphical_profiles(self):
        for profile, mode in PROFILES:
            for platform in CAMERA:
                with self.subTest(profile=profile, mode=mode, platform=platform):
                    tools = profile == "native_editor"
                    jobs, receipt = self.plan(profile, mode, platform)
                    builders, dependencies = self.assert_shader_plan(jobs, receipt, tools)
                    self.assertEqual(builders, {"build_raw_header": 31 if tools else 21, "build_rd_header": 81})
                    self.assertTrue(any(p.startswith("thirdparty/") for p in dependencies))
                    self.assertFalse(any(p.startswith("platform/") for p in dependencies))

    def test_missing_authored_shader_is_reported_against_inventory(self):
        real_is_file = Path.is_file

        def absent(path):
            return path != ENGINE / CORE_PROBE and real_is_file(path)

        with patch.object(Path, "is_file", absent):
            jobs, receipt = self.plan()
        self.assertNotIn(CORE_PROBE + ".gen.h", receipt["outputs"])
        with self.assertRaisesRegex(AssertionError, "shader source inventory differs from S0"):
            self.assert_shader_plan(jobs, receipt, tools=True)

    def test_missing_include_is_reported_against_dependency_closure(self):
        real_is_file = Path.is_file

        def absent(path):
            return path != ENGINE / INCLUDE_PROBE and real_is_file(path)

        with patch.object(Path, "is_file", absent):
            jobs, _ = self.plan()
        job = next(j for j in jobs if j["name"] == "shader_modules/lightmapper_rd/lm_compute.glsl")
        actual = {Path(p).relative_to(ENGINE).as_posix() for p in job["extra"]}
        self.assertIn(INCLUDE_PROBE, closure("modules/lightmapper_rd/lm_compute.glsl", self.edges) - actual)

    def test_duplicate_shader_producer_is_rejected_by_planner(self):
        real_glob = Path.glob

        def duplicate(path, pattern):
            yield from real_glob(path, pattern)
            if path == ENGINE and pattern == SHADERS + "**/*.glsl":
                yield ENGINE / CORE_PROBE

        with patch.object(Path, "glob", duplicate):
            with self.assertRaisesRegex(ValueError, "duplicate native core output"):
                self.plan()


if __name__ == "__main__":
    unittest.main()
