"""Source controls for the standalone editor-data acquisition-refusal graph."""

import unittest

from test_editor_data_graph import GRAPH as POSITIVE_GRAPH, ROOT, compact_lua


REFUSAL_GRAPH = ROOT / "egp-validation/editor-data-refusal/xmake.lua"
ENTRYPOINT = ROOT / "xmake.lua"
DEFINE = "EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES"
OBJECT = "egp-editor-data-refusal-object"
OBSERVER = "egp-editor-data-refusal-observer"

OWNER_FILE = 'path.join(world, "editor_data_owner.cpp")'
SUPPORT_FILES = 'path.join(world, "lifecycle.cpp"), path.join(world, "authoring_json_writer.cpp")'
OWNER_WITH_DEFINE = f'{OWNER_FILE}, {{defines = {{"{DEFINE}"}}}}'


class EditorDataRefusalGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.positive = compact_lua(POSITIVE_GRAPH.read_text(encoding="utf-8"))
        cls.refusal = compact_lua(REFUSAL_GRAPH.read_text(encoding="utf-8"))
        cls.entrypoint = compact_lua(ENTRYPOINT.read_text(encoding="utf-8"))

    def reject_mutations(self, source, verify, *changes):
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact_lua(original)
                self.assertEqual(source.count(anchor), 1)
                mutant = source.replace(anchor, compact_lua(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def assert_pair(self, positive, refusal):
        self.assertNotIn(DEFINE, positive)
        self.assertNotIn("editor-data-refusal", positive)
        self.assertEqual(refusal.count(DEFINE), 1)
        expected = positive
        for original, replacement in (
            ('set_project("egp-editor-data-owner")', 'set_project("egp-editor-data-refusal")'),
            ('".egp-data/build/editor-data-owner"', '".egp-data/build/editor-data-refusal"'),
            ('rule("egp.editor-data-native")', 'rule("egp.editor-data-refusal-native")'),
            ('add_rules("egp.editor-data-native")', 'add_rules("egp.editor-data-refusal-native")'),
            ('"Editor data ABI trial requires native Windows x64 or Linux x86_64"',
             '"Editor data refusal trial requires native Windows x64 or Linux x86_64"'),
            ('"Editor data ABI trial requires debug mode"', '"Editor data refusal trial requires debug mode"'),
            ('target("egp-editor-data-owner-object")', f'target("{OBJECT}")'),
            ('target("egp-editor-data-observer")', f'target("{OBSERVER}")'),
            ('add_deps("egp-editor-data-owner-object")', f'add_deps("{OBJECT}")'),
            (f'add_files({OWNER_FILE}, {SUPPORT_FILES})',
             f'add_files({OWNER_WITH_DEFINE}) add_files({SUPPORT_FILES})'),
        ):
            anchor = compact_lua(original)
            self.assertEqual(expected.count(anchor), 1)
            expected = expected.replace(anchor, compact_lua(replacement), 1)
        self.assertEqual(refusal, expected)

    def test_only_the_refusal_owner_translation_unit_receives_the_define(self):
        self.reject_mutations(
            self.refusal, lambda refusal: self.assert_pair(self.positive, refusal),
            (f'add_files({OWNER_WITH_DEFINE})', f'add_files({OWNER_FILE})'),
            (f'add_files({OWNER_WITH_DEFINE})',
             f'add_files({OWNER_FILE}) add_defines("{DEFINE}")'),
            (f'add_files({OWNER_WITH_DEFINE}) add_files({SUPPORT_FILES})',
             f'add_files({OWNER_FILE}, {SUPPORT_FILES}) add_defines("{DEFINE}")'),
            (f'add_files({OWNER_WITH_DEFINE}) add_files({SUPPORT_FILES})',
             f'add_files({OWNER_FILE}) add_files({SUPPORT_FILES}, {{defines = {{"{DEFINE}"}}}})'),
            (f'add_files({OWNER_WITH_DEFINE})', f'add_files({OWNER_WITH_DEFINE.replace(DEFINE, DEFINE + "_OTHER")})'),
            ('add_defines("NDEBUG")', f'add_defines("NDEBUG", "{DEFINE}")'),
            ('add_files(path.join(os.scriptdir(), "observer.cpp"))',
             f'add_files(path.join(os.scriptdir(), "observer.cpp"), {{defines = {{"{DEFINE}"}}}})'),
        )
        self.reject_mutations(
            self.positive, lambda positive: self.assert_pair(positive, self.refusal),
            (f'add_files({OWNER_FILE}, {SUPPORT_FILES})',
             f'add_files({OWNER_WITH_DEFINE}) add_files({SUPPORT_FILES})'),
            ('add_defines("NDEBUG")', f'add_defines("NDEBUG", "{DEFINE}")'),
            ('set_project("egp-editor-data-owner")',
             'set_project("egp-editor-data-owner") includes("../editor-data-refusal")'),
        )

    def test_refusal_keeps_positive_native_abi_and_separate_outputs(self):
        self.reject_mutations(
            self.refusal, lambda refusal: self.assert_pair(self.positive, refusal),
            ('set_default(false)', 'set_default(true)'),
            ('add_rules("egp.editor-data-refusal-native")', ''),
            ('"cxx23" or "gnuxx23"', '"cxx17" or "gnuxx17"'),
            ('"cxx17" or "gnuxx17"', '"cxx23" or "gnuxx23"'),
            ('set_runtimes("MT")', 'set_runtimes("MD")'),
            ('add_defines("_HAS_EXCEPTIONS=0")', ''),
            ('"/EHs-c-",', ''),
            ('"-fno-exceptions",', ''),
            ('add_ldflags("-pie", {force = true})', ''),
            ('".egp-data/build/editor-data-refusal"', '".egp-data/build/editor-data-owner"'),
            ('/objects/$(target)', '/objects'),
            ('/dependencies/$(target)', '/dependencies'),
            ('"$(plat)/$(arch)/$(mode)/bin"', '"$(plat)/$(arch)/bin"'),
            ('set_allowedmodes("debug")', 'set_allowedmodes("debug", "release")'),
        )

    def test_observer_only_links_its_nondefault_refusal_object(self):
        self.reject_mutations(
            self.refusal, lambda refusal: self.assert_pair(self.positive, refusal),
            (f'target("{OBJECT}")', 'target("egp-editor-data-owner-object")'),
            (f'target("{OBSERVER}")', f'target("{OBJECT}")'),
            (f'add_deps("{OBJECT}")', 'add_deps("egp-editor-data-owner-object")'),
            (f'add_deps("{OBJECT}")', ''),
            ('set_kind("object")', 'set_kind("static")'),
            ('set_kind("binary") common_abi()', 'set_kind("binary")'),
            ('add_files(path.join(os.scriptdir(), "observer.cpp"))',
             f'add_files(path.join(os.scriptdir(), "observer.cpp"), {OWNER_FILE})'),
            (f'target("{OBSERVER}")', f'target("extra") target_end() target("{OBSERVER}")'),
        )

    def test_root_does_not_enroll_refusal_project(self):
        def verify(code):
            for name in ("editor-data-refusal", DEFINE):
                self.assertNotIn(name, code)

        self.reject_mutations(
            self.entrypoint, verify,
            ('set_xmakever(', 'includes("egp-validation/editor-data-refusal") set_xmakever('),
            ('set_xmakever(', f'target("{OBSERVER}") target_end() set_xmakever('),
            ('set_xmakever(', f'add_defines("{DEFINE}") set_xmakever('),
        )


if __name__ == "__main__":
    unittest.main()
