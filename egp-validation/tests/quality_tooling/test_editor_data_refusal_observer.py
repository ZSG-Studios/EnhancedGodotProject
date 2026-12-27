"""Portable controls for the isolated editor data refusal observer."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


VALIDATION = Path(__file__).resolve().parents[2]
PROJECT = VALIDATION / "editor-data-refusal"
OBSERVER = PROJECT / "observer.cpp"


class EditorDataRefusalObserverTests(unittest.TestCase):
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

    def check_body(self, signature, expected, *mutations):
        source = compact(OBSERVER.read_text(encoding="utf-8"))
        self.check(body(source, signature), lambda value: self.assertEqual(value, compact(expected)), *mutations)

    def test_hidden_requires_refused_zero_counters_and_all_512_bytes(self):
        self.check_body("bool hidden(", r"""
            static_assert(sizeof(view.bytes) == 512);
            return view.status == EditorDataStatus::Refused && view.acquisitions == 0 &&
                view.releases == 0 && view.size == 0 &&
                std::all_of(std::begin(view.bytes), std::end(view.bytes), [](char byte) { return byte == '\0'; });
        """,
            ("sizeof(view.bytes) == 512", "sizeof(view.bytes) >= 1"),
            ("view.status == EditorDataStatus::Refused && ", ""),
            ("view.acquisitions == 0 && ", ""),
            ("view.releases == 0 && ", ""),
            ("view.size == 0 && ", ""),
            ("std::end(view.bytes)", "std::begin(view.bytes) + 1"),
            (r"return byte == '\0';", "return true;"),
        )

    def test_closed_attempt_checks_retry_and_both_finish_decisions(self):
        self.check_body("bool remains_closed(", r"""
            if (owner.start() != EditorDataStatus::Refused || !hidden(owner.observe())) {
                std::fprintf(stderr, "editor_data_refusal: FAIL (%s, retry)\n", stage);
                return false;
            }
            if (owner.finish(EditorDataDecision::Publish) != EditorDataStatus::Refused || !hidden(owner.observe())) {
                std::fprintf(stderr, "editor_data_refusal: FAIL (%s, publish)\n", stage);
                return false;
            }
            if (owner.finish(EditorDataDecision::Abort) != EditorDataStatus::Refused || !hidden(owner.observe())) {
                std::fprintf(stderr, "editor_data_refusal: FAIL (%s, abort)\n", stage);
                return false;
            }
            return true;
        """,
            ("owner.start() != EditorDataStatus::Refused || ", ""),
            ("owner.start() != EditorDataStatus::Refused || !hidden(owner.observe())",
             "owner.start() != EditorDataStatus::Refused"),
            ("owner.finish(EditorDataDecision::Publish) != EditorDataStatus::Refused || !hidden(owner.observe())",
             "owner.finish(EditorDataDecision::Publish) != EditorDataStatus::Refused"),
            ("owner.finish(EditorDataDecision::Abort) != EditorDataStatus::Refused || !hidden(owner.observe())",
             "owner.finish(EditorDataDecision::Abort) != EditorDataStatus::Refused"),
            ("EditorDataDecision::Abort", "EditorDataDecision::Publish"),
            ("owner.finish(EditorDataDecision::Publish) != EditorDataStatus::Refused", "false"),
        )

    def test_initial_failure_is_observed_before_stop_and_both_stops_stay_hidden(self):
        first_stop = r"""
            owner.stop();
            if (!hidden(owner.observe())) {
                std::fprintf(stderr, "editor_data_refusal: FAIL (first stop)\n");
                return false;
            }
        """
        second_stop = r"""
            owner.stop();
            if (!hidden(owner.observe())) {
                std::fprintf(stderr, "editor_data_refusal: FAIL (second stop)\n");
                return false;
            }
        """
        before_stop = 'if (!remains_closed(owner, "before stop")) { return false; }'
        self.check_body("bool refusal_trial()", rf"""
            EditorDataOwner owner;
            if (!hidden(owner.observe())) {{
                std::fprintf(stderr, "editor_data_refusal: FAIL (cold observation)\n");
                return false;
            }}
            if (owner.start() != EditorDataStatus::Failed || !hidden(owner.observe())) {{
                std::fprintf(stderr, "editor_data_refusal: FAIL (initial acquisition)\n");
                return false;
            }}
            {before_stop}
            {first_stop}
            {second_stop}
            return remains_closed(owner, "after repeated stop");
        """,
            ("EditorDataOwner owner; if (!hidden(owner.observe()))", "EditorDataOwner owner; if (false)"),
            ("owner.start() != EditorDataStatus::Failed", "owner.start() != EditorDataStatus::Refused"),
            ("owner.start() != EditorDataStatus::Failed || !hidden(owner.observe())",
             "owner.start() != EditorDataStatus::Failed"),
            (f"{before_stop} {first_stop}", f"{first_stop} {before_stop}"),
            (first_stop, "owner.stop();"),
            (second_stop, ""),
            (second_stop, "owner.stop();"),
            ('return remains_closed(owner, "after repeated stop");', "return true;"),
        )

    def test_no_input_main_requires_trial_and_emits_one_pass_marker(self):
        def verify(source):
            self.assertEqual(re.findall(r'\#include"([^"]+)"', source), ["editor_data_owner.h"])
            self.assertEqual(source.count(compact('"editor_data_refusal: PASS"')), 1)
            self.assertEqual(body(source, "int main()"), compact("""
                if (!refusal_trial()) { return EXIT_FAILURE; }
                std::puts("editor_data_refusal: PASS");
                return EXIT_SUCCESS;
            """))

        self.check(compact(OBSERVER.read_text(encoding="utf-8")), verify,
                   ('#include "editor_data_owner.h"', '#include "editor_data_owner.h"\n#include "documents.h"'),
                   ("int main()", "int main(int argc, char **argv)"),
                   ("if (!refusal_trial()) { return EXIT_FAILURE; }", "refusal_trial();"),
                   ("return EXIT_FAILURE;", "return EXIT_SUCCESS;"),
                   ('std::puts("editor_data_refusal: PASS");', ""),
                   ('std::puts("editor_data_refusal: PASS");',
                    'std::puts("editor_data_refusal: PASS"); std::puts("editor_data_refusal: PASS");'))

    def test_isolated_cxx17_observer_uses_owner_only_variation(self):
        def verify(code):
            self.assertEqual(code.count("EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES"), 1)
            require_order(code, 'set_allowedplats("windows", "linux")', 'set_allowedmodes("debug")',
                          'local function common_abi() set_default(false)',
                          """
                target("egp-editor-data-refusal-object")
                    set_kind("object")
                    common_abi()
                    set_languages(is_plat("windows") and "cxx23" or "gnuxx23")
                    add_includedirs(engine, glaze)
                    add_files(path.join(world, "editor_data_owner.cpp"),
                        {defines = {"EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES"}})
                    add_files(path.join(world, "lifecycle.cpp"), path.join(world, "authoring_json_writer.cpp"))
            """, """
                target("egp-editor-data-refusal-observer")
                    set_kind("binary")
                    common_abi()
                    set_languages(is_plat("windows") and "cxx17" or "gnuxx17")
                    add_includedirs(world)
                    add_files(path.join(os.scriptdir(), "observer.cpp"))
                    add_deps("egp-editor-data-refusal-object")
            """)

        recipe = re.sub(r"--[^\n]*", "", (PROJECT / "xmake.lua").read_text(encoding="utf-8"))
        self.check(compact(recipe), verify,
                   ('"cxx17" or "gnuxx17"', '"cxx23" or "gnuxx23"'),
                   ("set_default(false)", "set_default(true)"),
                   ('add_deps("egp-editor-data-refusal-object")', ""),
                   ('add_files(path.join(os.scriptdir(), "observer.cpp"))',
                    'add_files(path.join(os.scriptdir(), "observer.cpp"), {defines = {"EGP_TEST_EDITOR_DATA_V2_WITHOUT_ROLES"}})'))
        root_recipe = (VALIDATION.parent / "xmake.lua").read_text(encoding="utf-8")
        self.assertNotIn("editor-data-refusal", root_recipe)


if __name__ == "__main__":
    unittest.main()
