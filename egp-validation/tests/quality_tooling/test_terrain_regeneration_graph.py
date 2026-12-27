"""Portable source checks for the isolated terrain regeneration graph."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import compact, require_order


ROOT = Path(__file__).resolve().parents[3]
XMAKE = ROOT / "egp-tools/xmake"
ENGINE = ROOT / "egp-engine"
WORLD = ENGINE / "core/egp_world"
FIXTURES = ROOT / "egp-validation/tests/native_world"
MANIFEST = XMAKE / "validation/terrain_regeneration.lua"
TARGET = "egp-test-terrain-regeneration"

WORLD_SOURCES = (
    "world.cpp", "type_registry.cpp", "component_store.cpp", "component_snapshot.cpp",
    "sparse_tags.cpp", "tag_snapshot.cpp", "checkpoint.cpp", "lifecycle.cpp",
)
WORLD_HEADERS = (
    "world.h", "type_registry.h", "component_store.h", "component_state.h",
    "component_snapshot.h", "sparse_tags.h", "runtime_tag_policy.h", "tag_snapshot.h",
    "checkpoint.h", "world_runtime.h", "fixed_step.h", "system_graph.h", "scheduler.h",
    "lifecycle.h", "terrain_identity.h", "terrain_sampler.h", "terrain_service.h",
    "terrain_regeneration.h",
)
DRIVER = "terrain_regeneration.cpp"
CASE = "terrain_regeneration_cases.h"
VENDOR_HEADER = "FastNoise/FastNoise.h"
QUOTED_INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.MULTILINE)

EXTERNAL_INCLUDE = re.compile(r'^\s*#\s*include\s*<([^>]*[/\\][^>]*)>', re.MULTILINE)


def entries(world_names, fixture_name):
    return ", ".join(
        [f'path.join(world, "{name}")' for name in world_names]
        + [f'path.join(fixtures, "{fixture_name}")']
    )


class TerrainRegenerationGraphTests(unittest.TestCase):
    def read(self, path):
        return path.read_text(encoding="utf-8")

    def verify_manifest(self, source):
        self.assertEqual(compact(source), compact(f"""
            local root = path.absolute(path.join(os.scriptdir(), "../../.."))
            local engine = path.join(root, "egp-engine")
            local world = path.join(engine, "core/egp_world")
            local fixtures = path.join(root, "egp-validation/tests/native_world")
            local generated = get_config("egp_generated_root") or path.join(root, ".egp-data")
            local output = path.join(generated, "build/xmake/$(plat)/$(arch)/$(mode)/validation/terrain-regeneration")

            target("{TARGET}")
                set_kind("binary")
                set_default(false)
                set_languages("cxx23")
                set_exceptions("cxx")
                set_targetdir(output)
                set_objectdir(path.join(output, ".objs"))
                set_dependir(path.join(output, ".deps"))
                add_includedirs(engine)
                add_files({entries(WORLD_SOURCES, DRIVER)})
                add_headerfiles({entries(WORLD_HEADERS, CASE)})
                if is_plat("windows") then
                    set_runtimes("MT")
                    add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {{tools = "cl"}})
                end
                add_deps("egp-vendor-fastnoise2")
                before_build(function (target)
                    local vendor = target:dep("egp-vendor-fastnoise2")
                    local prefix = vendor:data("egp.vendor.prefix")
                    assert(prefix, "FastNoise2 producer did not complete")
                    local adapter = import("adapter", {{rootdir = path.join(root, "egp-tools/xmake/dependencies")}})
                    local layout = adapter.attach(target, "fastnoise2", adapter.options(vendor))
                    assert(layout.prefix == prefix and os.isfile(layout.receipt),
                           "Terrain regeneration trial requires the matching FastNoise2 producer receipt")
                end)
            target_end()
        """))

    def test_exact_isolated_manifest(self):
        source = re.sub(r"--[^\n]*", "", self.read(MANIFEST))
        self.verify_manifest(source)
        mutations = [
            ('set_default(false)', 'set_default(true)'),
            ("/validation/terrain-regeneration", "/validation"),
            ('set_objectdir(path.join(output, ".objs"))', 'set_objectdir(output)'),
            ('set_dependir(path.join(output, ".deps"))', 'set_dependir(output)'),
            ('set_runtimes("MT")', 'set_runtimes("MD")'),
            ('add_deps("egp-vendor-fastnoise2")', 'add_deps("egp-vendor-fastnoise2", "egp-world")'),
            ('add_deps("egp-vendor-fastnoise2")', 'add_deps("egp-vendor-opus")'),
            ('adapter.options(vendor)', 'adapter.options(target)'),
            ('adapter.attach(target, "fastnoise2",', 'adapter.build("fastnoise2",'),
            ('layout.prefix == prefix and os.isfile(layout.receipt)', 'os.isfile(layout.receipt)'),
            ('layout.prefix == prefix and os.isfile(layout.receipt)', 'layout.prefix == prefix'),
            ('add_includedirs(engine)', 'add_includedirs(engine, "vendor/FastNoise2")'),
            ("target_end()", 'target_end()\noption("terrain-regeneration")'),
        ]
        for scope, names in (("world", WORLD_SOURCES + WORLD_HEADERS),
                             ("fixtures", (DRIVER, CASE))):
            other_scope = "fixtures" if scope == "world" else "world"
            for name in names:
                entry = f'path.join({scope}, "{name}")'
                mutations.extend((
                    (entry, ""),
                    (entry, f"{entry}, {entry}"),
                    (entry, f'path.join({other_scope}, "{name}")'),
                ))
        for first, second in (("checkpoint.cpp", "lifecycle.cpp"), ("world.h", "type_registry.h")):
            pair = re.compile(rf'(path\.join\(world, "{first}"\))(,\s*)(path\.join\(world, "{second}"\))')
            match = pair.search(source)
            self.assertIsNotNone(match)
            mutations.append((match[0], match[3] + match[2] + match[1]))
        mutations.extend((
            ('path.join(world, "checkpoint.cpp")', 'path.join(world, "world_runtime.cpp")'),
            ('path.join(world, "terrain_regeneration.h")', 'path.join(world, "utility_selection.h")'),
        ))
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                self.assertEqual(source.count(original), 1)
                with self.assertRaises(AssertionError):
                    self.verify_manifest(source.replace(original, replacement, 1))

    def test_quoted_include_closure_and_vendor_edges(self):
        declared = {WORLD / name for name in WORLD_HEADERS} | {FIXTURES / CASE}
        pending = set(WORLD / name for name in WORLD_SOURCES) | {FIXTURES / DRIVER}
        reached = set()
        quoted_edges = set()
        vendor_edges = set()
        while pending:
            path = pending.pop()
            source = self.read(path)
            vendor_edges.update((path, name) for name in EXTERNAL_INCLUDE.findall(source))
            for name in QUOTED_INCLUDE.findall(source):
                included = ENGINE / name if name.startswith("core/") else path.parent / name
                self.assertIn(included, declared)
                quoted_edges.add((path, included))
                if included not in reached:
                    reached.add(included)
                    pending.add(included)
        self.assertEqual(reached, declared)
        self.assertEqual(len(quoted_edges), 38)
        self.assertEqual(vendor_edges, {
            (WORLD / "terrain_sampler.h", VENDOR_HEADER),
            (FIXTURES / CASE, VENDOR_HEADER),
        })

    def test_vendor_fence_exists_and_target_remains_unenrolled(self):
        producer = compact(self.read(XMAKE / "dependencies/xmake.lua"))
        require_order(producer,
                      'for _, name in ipairs({"opus", "glaze", "fastnoise2"}) do',
                      'target("egp-vendor-" .. name)', 'set_default(false)',
                      'set_policy("build.fence", true)', 'set_values("egp.vendor.id", name)',
                      'target:data_set("egp.vendor.prefix", prefix)')
        for path in (
            ROOT / "xmake.lua", XMAKE / "validation/xmake.lua",
            ROOT / "egp-validation/tests/quality_registry.json",
            XMAKE / "native_profiles.lua", XMAKE / "native_product_plan.lua",
            XMAKE / "native_world_runtime.lua",
        ):
            with self.subTest(path=path.relative_to(ROOT)):
                code = self.read(path)
                for token in (TARGET, "terrain-regeneration", "terrain_regeneration.lua"):
                    self.assertNotIn(token, code)


if __name__ == "__main__":
    unittest.main()
