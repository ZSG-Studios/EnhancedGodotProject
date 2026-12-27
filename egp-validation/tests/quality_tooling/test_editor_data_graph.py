"""Portable source controls for the standalone editor-data ABI graph."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
GRAPH = ROOT / "egp-validation/editor-data-owner/xmake.lua"
OWNER = "egp-editor-data-owner-object"
OBSERVER = "egp-editor-data-observer"
LUA_PARTS = re.compile(r"""--\[(=*)\[.*?\]\1\]|--[^\r\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\s+|.""", re.S)


def compact_lua(source):
    return "".join(part[0] for part in LUA_PARTS.finditer(source)
                   if not part[0].isspace() and not part[0].startswith("--"))


class EditorDataGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = GRAPH.read_text(encoding="utf-8")

    def reject_mutations(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                self.assertEqual(source.count(before), 1)
                changed = source.replace(before, after, 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def sections(self, source):
        code = compact_lua(source)
        match = re.fullmatch(
            r'(.*?)(rule\("egp\.editor-data-native"\).*?rule_end\(\))'
            r'(localfunctioncommon_abi\(\).*?)'
            r'target\("egp-editor-data-owner-object"\)(.*?)target_end\(\)'
            r'target\("egp-editor-data-observer"\)(.*?)target_end\(\)', code,
        )
        self.assertIsNotNone(match, "expected one shared rule and exactly two ordered targets")
        return match.groups()

    def assert_layout(self, source):
        setup, rule, _, _, _ = self.sections(source)
        self.assertEqual(setup, compact_lua("""
            set_project("egp-editor-data-owner")
            set_xmakever("3.0.0")
            set_allowedplats("windows", "linux")
            set_allowedmodes("debug")
            local root = path.absolute(path.join(os.scriptdir(), "../.."))
            local engine = path.join(root, "egp-engine")
            local world = path.join(engine, "core/egp_world")
            local glaze = path.join(root, "egp-gde/gde-glaze/glaze/include")
            local output = path.join(root, ".egp-data/build/editor-data-owner")
            set_config("builddir", output)
            set_objectdir(path.join(output, "$(plat)/$(arch)/$(mode)/objects/$(target)"))
            set_dependir(path.join(output, "$(plat)/$(arch)/$(mode)/dependencies/$(target)"))
            set_targetdir(path.join(output, "$(plat)/$(arch)/$(mode)/bin"))
        """))
        self.assertEqual(rule, compact_lua("""
            rule("egp.editor-data-native")
                on_load(function (target)
                    local plat, arch = target:plat(), target:arch()
                    assert(os.host() == plat and ((plat == "windows" and arch == "x64")
                        or (plat == "linux" and arch == "x86_64")),
                        "Editor data ABI trial requires native Windows x64 or Linux x86_64")
                    assert(is_mode("debug"), "Editor data ABI trial requires debug mode")
                end)
            rule_end()
        """))

    def assert_abi(self, source):
        _, _, abi, _, _ = self.sections(source)
        self.assertEqual(abi, compact_lua("""
            local function common_abi()
                set_default(false)
                set_policy("build.ccache", false)
                add_rules("egp.editor-data-native")
                add_defines("NDEBUG")
                if is_plat("windows") then
                    set_toolchains("msvc")
                    set_runtimes("MT")
                    add_defines("_HAS_EXCEPTIONS=0")
                    add_cxxflags("/EHs-c-", "/permissive-", "/fp:strict", "/Zc:__cplusplus", {force = true})
                else
                    set_toolchains("gcc")
                    add_cxxflags("-fno-exceptions", "-fPIE", "-fvisibility=hidden", "-msse4.2",
                        "-ffp-contract=off", {force = true})
                end
            end
        """))

    def assert_targets(self, source):
        _, _, _, owner, observer = self.sections(source)
        self.assertEqual(owner, compact_lua("""
            set_kind("object")
            common_abi()
            set_languages(is_plat("windows") and "cxx23" or "gnuxx23")
            add_includedirs(engine, glaze)
            add_files(path.join(world, "editor_data_owner.cpp"),
                path.join(world, "lifecycle.cpp"),
                path.join(world, "authoring_json_writer.cpp"))
            if is_plat("windows") then
                add_cxxflags("/Zc:preprocessor", "/Zc:lambda", "/utf-8", {force = true})
            end
        """))
        self.assertEqual(observer, compact_lua("""
            set_kind("binary")
            common_abi()
            set_languages(is_plat("windows") and "cxx17" or "gnuxx17")
            add_includedirs(world)
            add_files(path.join(os.scriptdir(), "observer.cpp"))
            add_deps("egp-editor-data-owner-object")
            if is_plat("linux") then
                add_ldflags("-pie", {force = true})
            end
        """))

    def test_native_debug_layout_is_folder_agnostic_and_isolated(self):
        self.reject_mutations(
            self.graph, self.assert_layout,
            ('path.join(os.scriptdir(), "../..")', 'path.join(os.curdir(), "../..")'),
            ('path.join(root, ".egp-data/build/editor-data-owner")', 'path.join(root, ".egp-data/build/xmake")'),
            ('/objects/$(target)', '/objects'),
            ('/dependencies/$(target)', '/dependencies'),
            ('"$(plat)/$(arch)/$(mode)/bin"', '"bin"'),
            ('os.host() == plat and', ''),
            ('arch == "x86_64"', 'arch == "arm64"'),
            ('assert(is_mode("debug"), "Editor data ABI trial requires debug mode")', ''),
        )

    def test_shared_abi_keeps_both_targets_nondefault(self):
        self.reject_mutations(
            self.graph, self.assert_abi,
            ("set_default(false)", "set_default(true)"),
            ('add_rules("egp.editor-data-native")', ''),
            ('set_runtimes("MT")', 'set_runtimes("MD")'),
            ('add_defines("_HAS_EXCEPTIONS=0")', ''),
            ('"/EHs-c-", ', ''),
            ('"-fno-exceptions", ', ''),
            ('set_toolchains("gcc")', 'set_toolchains("clang")'),
        )

    def test_only_owner_uses_cpp23_and_private_glaze(self):
        self.reject_mutations(
            self.graph, self.assert_targets,
            ('set_kind("object")', 'set_kind("static")'),
            ('"cxx23" or "gnuxx23"', '"cxx17" or "gnuxx17"'),
            ('"cxx17" or "gnuxx17"', '"cxx23" or "gnuxx23"'),
            ('common_abi()\n    set_languages(is_plat("windows") and "cxx17"',
             'set_languages(is_plat("windows") and "cxx17"'),
            ('add_includedirs(engine, glaze)', 'add_includedirs(engine)'),
            ('add_includedirs(engine, glaze)', 'add_includedirs(engine, glaze, {public = true})'),
            ('add_includedirs(world)', 'add_includedirs(world, glaze)'),
            ('path.join(world, "lifecycle.cpp"),', ''),
            ('path.join(world, "authoring_json_writer.cpp")', 'path.join(world, "editor_data_owner.cpp")'),
            ('add_files(path.join(os.scriptdir(), "observer.cpp"))',
             'add_files(path.join(os.scriptdir(), "observer.cpp"), path.join(world, "editor_data_owner.cpp"))'),
            (f'add_deps("{OWNER}")', ''),
            ('add_ldflags("-pie", {force = true})', ''),
            (f'target("{OBSERVER}")', f'target("extra")\ntarget_end()\ntarget("{OBSERVER}")'),
        )

    def test_product_entrypoint_does_not_register_the_standalone_graph(self):
        def verify(source):
            code = compact_lua(source)
            for name in ("editor-data-owner", OWNER, OBSERVER):
                self.assertNotIn(name, code)

        root_entry = (ROOT / "xmake.lua").read_text(encoding="utf-8")
        verify(root_entry)
        for registration in ('includes("egp-validation/editor-data-owner")', f'target("{OBSERVER}")'):
            with self.subTest(registration=registration), self.assertRaises(AssertionError):
                verify(f"{root_entry}\n{registration}\n")


if __name__ == "__main__":
    unittest.main()
