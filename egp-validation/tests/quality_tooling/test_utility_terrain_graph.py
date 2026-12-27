"""Portable source contract for the explicitly selected terrain utility target."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import compact, require_order


ROOT = Path(__file__).resolve().parents[3]
XMAKE = ROOT / "egp-tools/xmake"
VALIDATION = XMAKE / "validation"
REGISTRY = VALIDATION / "xmake.lua"
FRAGMENT = VALIDATION / "utility_terrain.lua"
PRODUCER = XMAKE / "dependencies/xmake.lua"
WORLD = ROOT / "egp-engine/core/egp_world"
FIXTURES = ROOT / "egp-validation/tests/native_world"
OWNER_HEADERS = (
    ("world", "terrain_service.h"),
    ("fixtures", "terrain_service_selection_cases.h"),
    ("fixtures", "terrain_service_refusal_cases.h"),
)
TARGET = "egp-test-utility-terrain"
VENDOR = "egp-vendor-fastnoise2"
INCLUDE = 'includes("utility_terrain.lua")'
COMPONENT = '"egp-tools/xmake/validation/xmake.lua"'


def lua(path):
    return re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))


class UtilityTerrainGraphTests(unittest.TestCase):
    def check(self, path, verify, *mutations):
        code = lua(path) if path.suffix == ".lua" else compact(path.read_text(encoding="utf-8"))
        verify(code)
        for old, new in mutations:
            if path.suffix != ".lua":
                old, new = compact(old), compact(new)
            with self.subTest(file=path.name, mutation=old):
                self.assertEqual(code.count(old), 1)
                changed = code.replace(old, new, 1)
                self.assertNotEqual(code, changed)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_explicit_binary_has_exact_provider_and_direct_inputs(self):
        def verify(code):
            self.assertEqual(re.findall(r'\btarget\("([^"]+)"\)', code), [TARGET])
            self.assertEqual(re.findall(r'\bset_default\(([^()]+)\)', code), ["false"])
            self.assertEqual(re.findall(r'\badd_deps\("([^"]+)"\)', code), [VENDOR])
            self.assertEqual(len(re.findall(r"\badd_deps\s*\(", code)), 1)
            self.assertEqual(len(re.findall(r"\badd_files\s*\(", code)), 1)
            self.assertEqual(len(re.findall(r"\badd_headerfiles\s*\(", code)), 1)
            self.assertNotRegex(code, r"\b(?:option|includes|on_build|on_run|add_rules|add_packages|add_links|add_linkdirs)\s*\(")
            self.assertNotIn("adapter.build", code)
            require_order(compact(code),
                'local generated = get_config("egp_generated_root") or path.join(root, ".egp-data")',
                'local output = path.join(generated, "build/xmake/$(plat)/$(arch)/$(mode)/validation")',
                f'target("{TARGET}")', 'set_kind("binary")', 'set_default(false)',
                'set_languages("cxx23")', 'set_exceptions("cxx")', "set_targetdir(output)",
                f'set_objectdir(path.join(output, ".objs/{TARGET}"))',
                f'set_dependir(path.join(output, ".deps/{TARGET}"))', "add_includedirs(engine)",
                'add_files(path.join(world, "lifecycle.cpp"), path.join(fixtures, "utility_terrain.cpp"))',
                """add_headerfiles(path.join(world, "lifecycle.h"), path.join(world, "utility_selection.h"),
                    path.join(world, "terrain_sampler.h"), path.join(world, "terrain_service.h"),
                    path.join(fixtures, "utility_terrain_cases.h"), path.join(fixtures, "terrain_service_selection_cases.h"),
                    path.join(fixtures, "terrain_service_refusal_cases.h"))""", """
                if is_plat("windows") then
                    set_runtimes("MT")
                    add_cxxflags("/Zc:preprocessor", "/permissive-", "/utf-8", {tools = "cl"})
                end
            """, f'add_deps("{VENDOR}")', f"""
                before_build(function (target)
                    local vendor = target:dep("{VENDOR}")
                    local prefix = vendor:data("egp.vendor.prefix")
                    assert(prefix, "FastNoise2 producer did not complete")
                    local adapter = import("adapter", {{rootdir = path.join(root, "egp-tools/xmake/dependencies")}})
                    local layout = adapter.attach(target, "fastnoise2", adapter.options(vendor))
                    assert(layout.prefix == prefix and os.isfile(layout.receipt),
                        "Terrain trial requires the matching FastNoise2 producer receipt")
                end)
                target_end()
            """)

        enrollment_mutations = []
        for scope, name in (*OWNER_HEADERS, ("fixtures", "utility_terrain_cases.h")):
            entry = f'path.join({scope}, "{name}")'
            other_scope = "fixtures" if scope == "world" else "world"
            enrollment_mutations.extend((
                (entry, ""),
                (entry, f"{entry}, {entry}"),
                (entry, f'path.join({other_scope}, "{name}")'),
            ))

        self.check(FRAGMENT, verify,
                   ("set_default(false)", "set_default(true)"),
                   (f'target("{TARGET}")', f'target("{TARGET}")\ntarget("{TARGET}")'),
                   (f'add_deps("{VENDOR}")', 'add_deps("egp-vendor-opus")'),
                   ('path.join(world, "lifecycle.cpp"), ', ""),
                   ('path.join(fixtures, "utility_terrain.cpp")', 'path.join(fixtures, "utility_selection.cpp")'),
                   ('path.join(world, "terrain_sampler.h")', ""),
                   ('path.join(world, "terrain_sampler.h")',
                    'path.join(world, "terrain_sampler.h"), path.join(world, "terrain_sampler.h")'),
                   ('path.join(world, "terrain_sampler.h")', 'path.join(world, "utility_selection.h")'),
                   ('if is_plat("windows") then', 'if is_plat("linux") then'),
                   ('set_runtimes("MT")', 'set_runtimes("MD")'),
                   ("adapter.options(vendor)", "adapter.options(target)"),
                   ('adapter.attach(target, "fastnoise2",', 'adapter.build("fastnoise2",'),
                   ("layout.prefix == prefix and os.isfile(layout.receipt)", "os.isfile(layout.receipt)"),
                   (" and os.isfile(layout.receipt)", ""),
                   *enrollment_mutations)

    def test_owner_fixtures_resolve_the_actual_private_service(self):
        owner = WORLD / "terrain_service.h"

        def verify_owner(code):
            require_order(code, '#include "lifecycle.h"', '#include "terrain_sampler.h"',
                          "namespace egp::terrain", "class TerrainService final")

        self.check(owner, verify_owner,
                   ('#include "terrain_sampler.h"', '#include "utility_selection.h"'))

        for role in ("selection", "refusal"):
            fixture = FIXTURES / f"terrain_service_{role}_cases.h"
            required_include = '#include "core/egp_world/terrain_service.h"'
            wrapper = f"inline bool run_terrain_service_{role}_cases()"

            def verify_fixture(code):
                require_order(code, required_include,
                              '#include "core/egp_world/utility_selection.h"',
                              "terrain::TerrainService owner;", wrapper)

            self.check(fixture, verify_fixture,
                       (required_include, ""),
                       (required_include, '#include "core/egp_world/terrain_sampler.h"'),
                       (wrapper, "inline bool run_unrelated_cases()"))

    def test_numerical_input_retains_its_independent_wide_reference(self):
        def verify(code):
            require_order(code, "std::optional<const terrain::Generator> sampler;",
                          "const auto &node = *sampler;",
                          "static_assert(std::is_same_v<decltype(node.get()), const FastNoise::Simplex *>);",
                          "const auto features = node->GetActiveFeatureSet();",
                          "auto oracle = FastNoise::New<FastNoise::Simplex>();",
                          """if (!oracle || !oracle.unique() || oracle == node ||
                                 oracle->GetActiveFeatureSet() != features) { return false; }""",
                          "oracle->SetScale(100.0f);", "constexpr int edge = 31;",
                          "constexpr int width = 63;", "std::array<float, 63 * 32> reference;",
                          "oracle->GenUniformGrid2D(reference.data(), 0.0f, 0.0f, 63, 32, 1.0f, 1.0f, 1337);",
                          "first[row + x] != reference[y * width + x]",
                          "value != reference[y * width + edge + x]",
                          "auto &expected = result.expected_left.emplace();",
                          "const float height = reference[y * width + x];",
                          "expected.heights[y * side + x] = height;",
                          "result.retained = std::move(a);", "result.repeat = std::move(b);",
                          "const bool stopped = cases::exercise(false, normal);",
                          "const bool failed_cleanly = cases::exercise(true, rollback);",
                          "normal.retained->heights == normal.expected_left->heights &&",
                          "normal.repeat->heights == normal.expected_left->heights &&")

        self.check(FIXTURES / "utility_terrain_cases.h", verify,
                   ("auto oracle = FastNoise::New<FastNoise::Simplex>();", ""),
                   ("auto oracle = FastNoise::New<FastNoise::Simplex>();", "auto oracle = node;"),
                   ("const auto &node = *sampler;", "const auto &node = oracle;"),
                   ("std::optional<const terrain::Generator> sampler;",
                    "std::optional<FastNoise::SmartNode<FastNoise::Simplex>> sampler;"),
                   ("decltype(node.get()), const FastNoise::Simplex *", "decltype(node.get()), FastNoise::Simplex *"),
                   ("oracle == node || ", ""),
                   ("oracle == node", "oracle == sampler"),
                   ("oracle->GenUniformGrid2D(", "node->GenUniformGrid2D("),
                   ("63, 32, 1.0f, 1.0f, 1337", "32, 63, 1.0f, 1.0f, 1337"),
                   ("value != reference[y * width + edge + x]", "value != first[row + x]"),
                   ("const float height = reference[y * width + x];", "const float height = first[y * side + x];"),
                   ("normal.retained->heights == normal.expected_left->heights &&",
                    "normal.retained->heights == normal.repeat->heights &&"),
                   ("normal.repeat->heights == normal.expected_left->heights &&", ""))

    def test_provider_is_fenced_and_exports_its_own_prefix(self):
        def verify(code):
            require_order(compact(code),
                          'for _, name in ipairs({"opus", "glaze", "fastnoise2"}) do',
                          'target("egp-vendor-" .. name)', 'set_default(false)',
                          'set_policy("build.fence", true)', 'set_values("egp.vendor.id", name)',
                          "on_build(function (target)", "local opt = adapter.options(target)",
                          "local prefix = adapter.build(name, opt)",
                          'target:data_set("egp.vendor.prefix", prefix)')
        self.check(PRODUCER, verify,
                   (', "fastnoise2"', ""),
                   ('set_policy("build.fence", true)', 'set_policy("build.fence", false)'),
                   ('target:data_set("egp.vendor.prefix", prefix)', ""))

    def test_registry_keeps_native_and_optional_selectors_independent(self):
        def verify(code):
            self.assertEqual(code.count(INCLUDE), 1)
            self.assertTrue(code.rstrip().endswith(INCLUDE))
            self.assertNotIn(TARGET, code)
            self.assertNotIn('"utility-terrain"', code)
            require_order(compact(code),
                          'option("egp_native_profile") set_default("all") set_values("all", "glaze")',
                          'target("egp-native-tests") set_kind("phony") set_default(false) add_deps(table.unpack(fixture_names))',
                          'option("egp_validation_optional") set_default("none") set_values("none", "fastnoise2")',
                          'local checks = {fastnoise2="egp-fastnoise2-check"}',
                          'add_deps("egp-test-" .. optional_fixture)', INCLUDE)

        self.check(REGISTRY, verify,
                   (INCLUDE, ""),
                   (INCLUDE, f"{INCLUDE}\n{INCLUDE}"),
                   ("add_deps(table.unpack(fixture_names))", f'add_deps("{TARGET}")'),
                   ('set_values("none", "fastnoise2")', 'set_values("none", "fastnoise2", "utility-terrain")'))
        self.assertNotIn(TARGET, (ROOT / "egp-validation/tests/quality_registry.json").read_text(encoding="utf-8"))

    def test_root_keeps_terrain_out_of_isolated_graphs(self):
        def verify(code):
            self.assertEqual(code.count(COMPONENT), 1)
            self.assertNotIn(TARGET, code)
            self.assertNotIn('utility_terrain.lua', code)
            isolated, separator, ordinary = code.partition("local components = {")
            self.assertTrue(separator)
            self.assertNotIn(COMPONENT, isolated)
            self.assertNotIn('"egp-tools/xmake/dependencies/xmake.lua"', isolated)
            require_order(compact(isolated), 'set_allowedplats("linux", "windows")', 'set_allowedmodes("debug", "release")',
                          """if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") == "1" then
                              includes("egp-tools/xmake/native_jolt_smoke.lua") return end""",
                          """includes("egp-tools/xmake/native_profiles.lua")
                              includes("egp-tools/xmake/native_product_plan.lua") return end""",
                          'if os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then',
                          'includes("egp-tools/xmake/native_world_scene_roles.lua") return end')
            require_order(compact(ordinary), '"egp-tools/xmake/dependencies/xmake.lua"', COMPONENT,
                          "if os.isfile(path.join(workspace, component)) then includes(component) end")

        self.check(ROOT / "xmake.lua", verify,
                   ('set_allowedplats("linux", "windows")', 'set_allowedplats("windows")'),
                   (COMPONENT, '"egp-tools/xmake/validation/quality.lua"'),
                   ('includes("egp-tools/xmake/native_jolt_smoke.lua")',
                    f'includes("egp-tools/xmake/native_jolt_smoke.lua")\n    includes({COMPONENT})'))
        for name in ("native_jolt_smoke.lua", "native_profiles.lua", "native_product_plan.lua"):
            with self.subTest(isolated=name):
                isolated = lua(XMAKE / name)
                for token in (TARGET, VENDOR, COMPONENT, "utility_terrain.lua"):
                    self.assertNotIn(token, isolated)


if __name__ == "__main__":
    unittest.main()
