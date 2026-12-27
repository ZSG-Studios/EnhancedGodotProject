"""Source controls for the standalone World terrain bootstrap manifest."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import compact, require_order


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
WORLD = ENGINE / "core/egp_world"
FIXTURES = ROOT / "egp-validation/tests/native_world"
XMAKE = ROOT / "egp-tools/xmake"
MANIFEST = XMAKE / "validation/native_world_terrain_bootstrap.lua"
TARGET = "egp-world-terrain-bootstrap"

WORLD_SOURCES = (
    "world.cpp", "type_registry.cpp", "component_store.cpp", "component_snapshot.cpp",
    "sparse_tags.cpp", "tag_snapshot.cpp", "checkpoint.cpp", "lifecycle.cpp",
    "fixed_step.cpp", "scheduler.cpp", "system_graph.cpp", "world_runtime.cpp",
)
WORLD_HEADERS = (
    "world.h", "type_registry.h", "component_store.h", "component_state.h",
    "component_snapshot.h", "sparse_tags.h", "runtime_tag_policy.h", "tag_snapshot.h",
    "checkpoint.h", "world_runtime.h", "fixed_step.h", "system_graph.h", "scheduler.h",
    "lifecycle.h", "terrain_identity.h", "terrain_sampler.h", "terrain_service.h",
    "terrain_regeneration.h", "physics_participant.h", "utility_selection.h",
)
DRIVER = "terrain_bootstrap.cpp"
FIXTURE_HEADERS = (
    "terrain_identity_cases.h", "terrain_regeneration_cases.h", "terrain_bootstrap_cases.h",
)
QUOTED = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.MULTILINE)
EXTERNAL = re.compile(r'^\s*#\s*include\s*<([^>]*[/\\][^>]*)>', re.MULTILINE)


def entries(world_names, fixture_names):
    return ", ".join(
        [f'path.join(world, "{name}")' for name in world_names]
        + [f'path.join(fixtures, "{name}")' for name in fixture_names]
    )


class TerrainBootstrapManifestTests(unittest.TestCase):
    def verify_manifest(self, source):
        self.assertEqual(compact(source), compact(f"""
            local root = path.absolute(path.join(os.scriptdir(), "../../.."))
            local engine = path.join(root, "egp-engine")
            local world = path.join(engine, "core/egp_world")
            local fixtures = path.join(root, "egp-validation/tests/native_world")
            local generated = get_config("egp_generated_root") or path.join(root, ".egp-data")
            local output = path.join(generated, "build/xmake/$(plat)/$(arch)/$(mode)/validation/terrain-bootstrap")

            target("{TARGET}")
                set_kind("binary")
                set_default(false)
                set_languages("cxx23")
                set_exceptions("cxx")
                set_targetdir(output)
                set_objectdir(path.join(output, ".objs"))
                set_dependir(path.join(output, ".deps"))
                add_includedirs(engine)
                add_files({entries(WORLD_SOURCES, (DRIVER,))})
                add_headerfiles({entries(WORLD_HEADERS, FIXTURE_HEADERS)})
                if is_plat("linux") then
                    add_cxxflags("-pthread")
                    add_ldflags("-pthread")
                elseif is_plat("windows") then
                    set_runtimes("MT")
                    add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {{tools = "cl"}})
                end
                add_deps("egp-vendor-fastnoise2")
                on_load(function (target)
                    local plat, arch = target:plat(), target:arch()
                    assert(os.host() == plat and ((plat == "windows" and arch == "x64")
                        or (plat == "linux" and arch == "x86_64")),
                        "Terrain bootstrap requires native Windows x64 or Linux x86_64")
                end)
                before_build(function (target)
                    local vendor = target:dep("egp-vendor-fastnoise2")
                    local prefix = vendor:data("egp.vendor.prefix")
                    assert(prefix, "FastNoise2 producer did not complete")
                    local adapter = import("adapter", {{rootdir = path.join(root, "egp-tools/xmake/dependencies")}})
                    local layout = adapter.attach(target, "fastnoise2", adapter.options(vendor))
                    assert(layout.prefix == prefix and os.isfile(layout.receipt),
                           "Terrain bootstrap trial requires the matching FastNoise2 producer receipt")
                end)
            target_end()
        """))

    def test_standalone_manifest_has_exact_order_flags_and_dependency(self):
        source = compact(re.sub(r"--[^\n]*", "", MANIFEST.read_text(encoding="utf-8")))
        self.verify_manifest(source)
        mutations = [
            ("set_default(false)", "set_default(true)"),
            ('set_languages("cxx23")', 'set_languages("cxx20")'),
            ('set_exceptions("cxx")', ""),
            ('add_cxxflags("-pthread")', ""),
            ('add_ldflags("-pthread")', ""),
            ('set_runtimes("MT")', 'set_runtimes("MD")'),
            ('"/Zc:preprocessor", "/permissive-", "/utf-8"', '"/Zc:preprocessor", "/utf-8"'),
            ("os.host() == plat and", ""),
            ('arch == "x86_64"', 'arch == "arm64"'),
            ("/validation/terrain-bootstrap", "/validation"),
            ('set_objectdir(path.join(output, ".objs"))', 'set_objectdir(output)'),
            ('set_dependir(path.join(output, ".deps"))', 'set_dependir(output)'),
            ('add_deps("egp-vendor-fastnoise2")', 'add_deps("egp-vendor-fastnoise2", "egp-world")'),
            ('add_deps("egp-vendor-fastnoise2")', 'add_deps("egp-vendor-opus")'),
            ('adapter.options(vendor)', 'adapter.options(target)'),
            ('adapter.attach(target, "fastnoise2",', 'adapter.build("fastnoise2",'),
            ('layout.prefix == prefix and os.isfile(layout.receipt)', 'os.isfile(layout.receipt)'),
            ('layout.prefix == prefix and os.isfile(layout.receipt)', 'layout.prefix == prefix'),
            ('add_includedirs(engine)', 'add_includedirs(engine, "vendor/FastNoise2")'),
            ("target_end()", 'target_end() option("terrain-bootstrap")'),
        ]
        for scope, names in (("world", WORLD_SOURCES + WORLD_HEADERS),
                             ("fixtures", (DRIVER, *FIXTURE_HEADERS))):
            wrong_scope = "fixtures" if scope == "world" else "world"
            for name in names:
                entry = f'path.join({scope}, "{name}")'
                mutations.extend((
                    (entry, ""),
                    (entry, f"{entry}, {entry}"),
                    (entry, f'path.join({wrong_scope}, "{name}")'),
                ))
        for first, second in (("scheduler.cpp", "system_graph.cpp"), ("world.h", "type_registry.h")):
            pair = f'path.join(world, "{first}"), path.join(world, "{second}")'
            swapped = f'path.join(world, "{second}"), path.join(world, "{first}")'
            mutations.append((pair, swapped))
        mutations.extend((
            ('path.join(world, "world_runtime.cpp")', 'path.join(world, "runtime_restore.cpp")'),
            ('path.join(world, "physics_participant.h")', 'path.join(world, "physics_world.h")'),
        ))
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    self.verify_manifest(mutant)

    def test_direct_inputs_reach_the_declared_headers_and_only_expected_vendor_edges(self):
        declared = {WORLD / name for name in WORLD_HEADERS} | {FIXTURES / name for name in FIXTURE_HEADERS}
        pending = {WORLD / name for name in WORLD_SOURCES} | {FIXTURES / DRIVER}
        reached = set()
        quoted_edges = set()
        vendor_edges = set()
        while pending:
            path = pending.pop()
            source = path.read_text(encoding="utf-8")
            vendor_edges.update((path, name) for name in EXTERNAL.findall(source))
            for name in QUOTED.findall(source):
                include = ENGINE / name if name.startswith("core/") else path.parent / name
                self.assertIn(include, declared)
                quoted_edges.add((path, include))
                if include not in reached:
                    reached.add(include)
                    pending.add(include)
        self.assertEqual(reached, declared)
        self.assertEqual(len(quoted_edges), 52)
        self.assertEqual(vendor_edges, {
            (WORLD / "terrain_sampler.h", "FastNoise/FastNoise.h"),
            (FIXTURES / "terrain_regeneration_cases.h", "FastNoise/FastNoise.h"),
        })

    def test_existing_vendor_fence_and_absence_of_implicit_enrollment(self):
        require_order(compact((XMAKE / "dependencies/xmake.lua").read_text(encoding="utf-8")),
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
                source = path.read_text(encoding="utf-8")
                for token in (TARGET, "terrain-bootstrap", MANIFEST.name):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
