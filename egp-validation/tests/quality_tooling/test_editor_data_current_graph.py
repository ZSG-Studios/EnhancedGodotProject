"""Source controls for the isolated typed editor-data current trial."""

import unittest

from test_editor_data_graph import ROOT, compact_lua
from test_forward_shadow_writes import compact


PROJECT = "egp-editor-data-current"
GRAPH = ROOT / "egp-validation/editor-data-current/xmake.lua"
ENTRY = "egp-validation/tests/native_world/editor_data_consumer.cpp"
PROVIDERS = (
    "editor_data_owner", "lifecycle", "authoring_json_writer", "world", "documents",
    "document_history", "play_session", "inspector", "hierarchy", "manipulation",
    "query", "change_set", "transform", "presentation", "viewport_selection",
    "viewport_controller", "editor_session",
)
GLAZE = "egp-gde/gde-glaze/glaze/include"


class EditorDataCurrentGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = compact_lua(GRAPH.read_text(encoding="utf-8"))

    def check_mutations(self, source, normalize, verify, *changes):
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = normalize(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, normalize(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def assert_graph(self, source):
        files = ", ".join(f'path.join(world, "{provider}.cpp")' for provider in PROVIDERS)
        files += f', path.join(root, "{ENTRY}")'
        self.assertEqual(source, compact_lua(f"""
            set_project("{PROJECT}")
            set_xmakever("3.0.0")
            set_allowedplats("windows", "linux")
            set_allowedmodes("debug")
            local root = path.absolute(path.join(os.scriptdir(), "../.."))
            local engine = path.join(root, "egp-engine")
            local world = path.join(engine, "core/egp_world")
            local glaze = path.join(root, "{GLAZE}")
            local output = path.join(root, ".egp-data/build/editor-data-current")
            set_config("builddir", output)
            set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
            set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
            set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))

            target("{PROJECT}")
                set_kind("binary")
                set_default(false)
                set_policy("build.ccache", false)
                set_languages(is_plat("windows") and "cxx23" or "gnuxx23")
                set_exceptions("cxx")
                add_defines("NDEBUG")
                add_includedirs(engine, glaze)
                add_files({files})
                if is_plat("windows") then
                    set_toolchains("msvc")
                    set_runtimes("MT")
                    add_cxxflags("/permissive-", "/fp:strict", "/Zc:__cplusplus", "/Zc:preprocessor",
                                 "/Zc:lambda", "/utf-8", {{force = true}})
                else
                    set_toolchains("gcc")
                    add_cxxflags("-fPIE", "-fvisibility=hidden", "-msse4.2", "-ffp-contract=off", {{force = true}})
                    add_ldflags("-pie", {{force = true}})
                end
                on_load(function (target)
                    local plat, arch = target:plat(), target:arch()
                    assert(os.host() == plat and ((plat == "windows" and arch == "x64")
                        or (plat == "linux" and arch == "x86_64")),
                        "Typed editor data validation requires native Windows x64 or Linux x86_64")
                    assert(is_mode("debug"), "Typed editor data validation requires debug mode")
                end)
            target_end()
        """))

    def test_exact_direct_sources_use_private_pinned_glaze(self):
        direct = [ROOT / "egp-engine/core/egp_world" / f"{provider}.cpp" for provider in PROVIDERS]
        direct.append(ROOT / ENTRY)
        self.assertEqual(len(set(direct)), 18)
        for path in [*direct, ROOT / GLAZE / "glaze/glaze.hpp"]:
            self.assertTrue(path.is_file(), str(path))

        self.check_mutations(
            self.graph, compact_lua, self.assert_graph,
            (f'path.join(root, "{ENTRY}")', 'path.join(root, "egp-validation/editor-data-owner/observer.cpp")'),
            ('path.join(world, "editor_data_owner.cpp"),', ""),
            ('path.join(world, "authoring_json_writer.cpp"),', ""),
            ('path.join(world, "viewport_controller.cpp"),', ""),
            ('path.join(world, "change_set.cpp"),', 'path.join(world, "world.cpp"),'),
            ('path.join(world, "documents.cpp"), path.join(world, "document_history.cpp"),',
             'path.join(world, "document_history.cpp"), path.join(world, "documents.cpp"),'),
            (f'path.join(root, "{GLAZE}")', 'path.join(root, ".egp-data/generated/glaze/include")'),
            ('add_includedirs(engine, glaze)', 'add_includedirs(engine, glaze, {public = true})'),
        )

    def test_runtime_flags_and_nondefault_native_debug_enrollment(self):
        self.check_mutations(
            self.graph, compact_lua, self.assert_graph,
            ('set_default(false)', 'set_default(true)'),
            ('set_exceptions("cxx")', ""),
            ('set_exceptions("cxx")', 'add_cxxflags("-fno-exceptions", {force = true})'),
            ('add_defines("NDEBUG")', 'add_defines("NDEBUG", "_HAS_EXCEPTIONS=0")'),
            ('"cxx23" or "gnuxx23"', '"cxx17" or "gnuxx17"'),
            ('set_runtimes("MT")', ""),
            ('set_runtimes("MT")', 'set_runtimes("MD")'),
            ('set_toolchains("gcc")', 'set_toolchains("clang")'),
            ('"-fPIE",', ""),
            ('add_ldflags("-pie", {force = true})', ""),
            ('os.host() == plat and', ""),
            ('arch == "x86_64"', 'arch == "arm64"'),
            ('on_load(function (target)', 'on_load(function (target) if true then return end'),
            ('assert(is_mode("debug"), "Typed editor data validation requires debug mode")', ""),
        )

    def test_trial_stays_separate_from_root_and_existing_abi_projects(self):
        def no_enrollment(source):
            self.assertNotIn("editor-data-current", source)
            self.assertNotIn(ENTRY, source)

        for path in ("xmake.lua", "egp-validation/editor-data-owner/xmake.lua",
                     "egp-validation/editor-data-refusal/xmake.lua"):
            with self.subTest(path=path):
                source = compact_lua((ROOT / path).read_text(encoding="utf-8"))
                self.check_mutations(
                    source, compact_lua, no_enrollment,
                    ('set_xmakever(', 'includes("egp-validation/editor-data-current") set_xmakever('),
                    ('set_xmakever(', f'target("{PROJECT}") target_end() set_xmakever('),
                )
        self.check_mutations(
            self.graph, compact_lua, self.assert_graph,
            ('".egp-data/build/editor-data-current"', '".egp-data/build/editor-data-owner"'),
            ('".egp-data/build/editor-data-current"', '".egp-data/build/editor-data-refusal"'),
            (f'target("{PROJECT}")', f'target("{PROJECT}") add_deps("egp-editor-data-owner-object")'),
            (f'target("{PROJECT}")', f'target("{PROJECT}") add_deps("egp-editor-data-refusal-object")'),
            ('/objects/$(target)', '/objects'),
            ('/dependencies/$(target)', '/dependencies'),
        )

    def test_typed_entry_calls_once_before_reporting_success(self):
        def verify(source):
            self.assertEqual(source, compact("""
                #include "editor_data_consumer_cases.h"
                #include <cstdio>
                int main() {
                    try {
                        if (!::run_editor_data_consumer_cases()) { return 1; }
                    } catch (...) { return 2; }
                    if (std::puts("editor_data_current: PASS") == EOF || std::fflush(stdout) != 0) { return 3; }
                    return 0;
                }
            """))

        self.check_mutations(
            compact((ROOT / ENTRY).read_text(encoding="utf-8")), compact, verify,
            ("int main() { try", "int main() { return 0; try"),
            ("!::run_editor_data_consumer_cases()", "false"),
            ("if (!::run_editor_data_consumer_cases())", "::run_editor_data_consumer_cases(); if (!::run_editor_data_consumer_cases())"),
            ("return 1;", "return 0;"),
            ("return 2;", "return 0;"),
            ('"editor_data_current: PASS"', '"editor_data_owner: PASS"'),
        )


if __name__ == "__main__":
    unittest.main()
