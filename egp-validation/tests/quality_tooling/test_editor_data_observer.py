"""Source controls for the standalone editor data lifecycle observer."""

from hashlib import sha256
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import QUOTED, body, compact


OBSERVER = Path(__file__).resolve().parents[2] / "editor-data-owner/observer.cpp"
ORACLE_SIZE = 432
# Independent compact v1 image from N1-data-oracle.md.
ORACLE_SHA256 = "93331f69b086369188e63fc716c6cd6f357d222cb48ec59f1cc6667f0c628623"
RAW_FRAGMENT = r'R"\((.*?)\)"'
ORACLE_DECLARATION = rf'(?ms)^\s*constexpr std::string_view expected\s*=\s*((?:(?:{RAW_FRAGMENT})\s*)+);'


class EditorDataObserverTests(unittest.TestCase):
    def setUp(self):
        self.source = OBSERVER.read_text(encoding="utf-8")
        self.code = compact(self.source)

    def rejects(self, source, check, changes):
        check(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    check(source.replace(before, after, 1))

    def check_body(self, signature, expected, changes):
        actual = body(self.code, signature)
        wanted = compact(expected)
        self.rejects(actual, lambda source: self.assertEqual(source, wanted),
                     ((compact(before), compact(after)) for before, after in changes))

    def check_trial(self, signature, expected, changes):
        # Diagnostic labels can change without changing the observations.
        actual = re.sub(QUOTED, lambda match: '""' if match[0].startswith('"') else match[0],
                        body(self.code, signature))
        wanted = compact(expected)
        self.rejects(actual, lambda source: self.assertEqual(source, wanted),
                     ((compact(before), compact(after)) for before, after in changes))

    def test_expected_is_the_exact_independent_432_byte_literal(self):
        def check(source):
            tokens = rf'{RAW_FRAGMENT}|{QUOTED}|//[^\n]*|/\*[\s\S]*?\*/'
            code = re.sub(tokens, lambda match: "" if match[0].startswith(("//", "/*")) else match[0],
                          source, flags=re.S)
            definitions = list(re.finditer(ORACLE_DECLARATION, code))
            self.assertEqual(len(definitions), 1)
            fragments = re.findall(RAW_FRAGMENT, definitions[0][1], re.S)
            actual = "".join(fragments).encode("utf-8")
            self.assertEqual(len(actual), ORACLE_SIZE)
            self.assertEqual(sha256(actual).hexdigest(), ORACLE_SHA256)
            self.assertIn(f"static_assert(expected.size()=={ORACLE_SIZE},", compact(source))

        match = re.search(ORACLE_DECLARATION, self.source)
        self.assertIsNotNone(match)
        declaration = match[0]
        self.rejects(self.source, check, (
            ('"label":"Game"', '"label":"Gamy"'),
            ('"object":7},"id":19', '"object":7},"id":71'),
            ('"retained":[]}', '"retained":[]} '),
            ("expected.size() == 432", "expected.size() > 0"),
            (declaration, f"\n/*\n{declaration}\n*/\n"),
        ))

    def test_observations_include_status_counters_and_all_bytes(self):
        self.check_body("bool hidden(", r"""
            return view.status == EditorDataStatus::Refused && view.acquisitions == acquired &&
                view.releases == released && view.size == 0 &&
                std::all_of(std::begin(view.bytes), std::end(view.bytes), [](char byte) { return byte == '\0'; });
        """, (
            ("view.status == EditorDataStatus::Refused &&", ""),
            ("view.acquisitions == acquired &&", ""),
            ("view.releases == released &&", ""),
            ("view.size == 0 &&", ""),
            ("return byte == '\\0';", "return true;"),
        ))
        self.check_body("bool published(", """
            return view.status == EditorDataStatus::Ready && view.acquisitions == 1 &&
                view.releases == 0 && view.size == expected.size() &&
                std::string_view(view.bytes, view.size) == expected;
        """, (
            ("view.status == EditorDataStatus::Ready &&", ""),
            ("view.acquisitions == 1 &&", ""),
            ("view.releases == 0 &&", ""),
            ("view.size == expected.size() &&", ""),
            ("std::string_view(view.bytes, view.size) == expected", "view.bytes[0] == expected[0]"),
        ))

    def test_cold_acquired_and_ready_trials_preserve_owned_copies(self):
        self.check_trial("bool publication_trial()", """
            EditorDataObservation retained;
            {
                EditorDataOwner owner;
                if (!check(hidden(owner.observe(), 0, 0), "") ||
                    !check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Refused &&
                        hidden(owner.observe(), 0, 0), "") ||
                    !check(owner.start() == EditorDataStatus::Acquired && hidden(owner.observe(), 1, 0), "") ||
                    !check(owner.start() == EditorDataStatus::Refused && hidden(owner.observe(), 1, 0), "") ||
                    !check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Ready, "")) {
                    return false;
                }
                auto first = owner.observe();
                if (!check(published(first), "")) { return false; }
                first.bytes[0] = '!';
                retained = owner.observe();
                if (!check(published(retained), "") ||
                    !check(owner.start() == EditorDataStatus::Refused && published(owner.observe()), "") ||
                    !check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Refused &&
                        published(owner.observe()), "") ||
                    !check(owner.finish(EditorDataDecision::Abort) == EditorDataStatus::Refused &&
                        published(owner.observe()), "") ||
                    !closed(owner, 1) || !check(published(retained), "")) {
                    return false;
                }
            }
            return check(published(retained), "");
        """, (
            ('!check(hidden(owner.observe(), 0, 0), "") ||', ""),
            ("owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Refused && hidden(owner.observe(), 0, 0)", "true"),
            ("owner.start() == EditorDataStatus::Acquired && hidden(owner.observe(), 1, 0)", "owner.start() == EditorDataStatus::Acquired"),
            ('!check(owner.start() == EditorDataStatus::Refused && hidden(owner.observe(), 1, 0), "") ||', ""),
            ('!check(owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Ready, "")', "false"),
            ("published(first)", "true"),
            ("first.bytes[0] = '!';", ""),
            ("retained = owner.observe();", "retained = first;"),
            ("owner.start() == EditorDataStatus::Refused && published(owner.observe())", "true"),
            ("owner.finish(EditorDataDecision::Publish) == EditorDataStatus::Refused && published(owner.observe())", "true"),
            ("owner.finish(EditorDataDecision::Abort) == EditorDataStatus::Refused && published(owner.observe())", "true"),
            ("!closed(owner, 1) ||", ""),
            ('|| !check(published(retained), ""))', ")"),
            ('return check(published(retained), "");', "return true;"),
        ))

    def test_abort_and_repeated_stop_check_cleanup_and_terminal_refusals(self):
        self.check_trial("bool closed(", """
            owner.stop();
            if (!check(hidden(owner.observe(), count, count), "")) { return false; }
            owner.stop();
            if (!check(hidden(owner.observe(), count, count), "")) { return false; }
            const auto start = owner.start();
            const auto publish = owner.finish(EditorDataDecision::Publish);
            const auto abort = owner.finish(EditorDataDecision::Abort);
            return check(start == EditorDataStatus::Refused && publish == EditorDataStatus::Refused &&
                abort == EditorDataStatus::Refused && hidden(owner.observe(), count, count), "");
        """, (
            ('owner.stop(); if (!check(hidden(owner.observe(), count, count), "")) { return false; } const auto start',
             "const auto start"),
            ("start == EditorDataStatus::Refused &&", ""),
            ("publish == EditorDataStatus::Refused &&", ""),
            ("abort == EditorDataStatus::Refused &&", ""),
        ))
        self.check_trial("bool abort_trial()", """
            EditorDataOwner owner;
            if (!check(hidden(owner.observe(), 0, 0), "") ||
                !check(owner.start() == EditorDataStatus::Acquired && hidden(owner.observe(), 1, 0), "") ||
                !check(owner.finish(EditorDataDecision::Abort) == EditorDataStatus::Failed &&
                    hidden(owner.observe(), 1, 1), "")) { return false; }
            return closed(owner, 1);
        """, (
            ("owner.finish(EditorDataDecision::Abort) == EditorDataStatus::Failed &&", ""),
            ("hidden(owner.observe(), 1, 1)", "hidden(owner.observe(), 1, 0)"),
            ("return closed(owner, 1);", "return true;"),
        ))

    def test_scope_exit_and_all_trial_results_gate_success(self):
        self.check_trial("bool fresh_owner_trial()", """
            EditorDataOwner cold;
            if (!closed(cold, 0)) { return false; }
            EditorDataObservation copy;
            {
                EditorDataOwner fresh;
                if (!check(hidden(fresh.observe(), 0, 0), "") ||
                    !check(fresh.start() == EditorDataStatus::Acquired && hidden(fresh.observe(), 1, 0), "") ||
                    !check(fresh.finish(EditorDataDecision::Publish) == EditorDataStatus::Ready, "")) { return false; }
                {
                    EditorDataOwner acquired;
                    if (!check(acquired.start() == EditorDataStatus::Acquired && hidden(acquired.observe(), 1, 0), "")) {
                        return false;
                    }
                }
                copy = fresh.observe();
                if (!check(published(copy) && hidden(cold.observe(), 0, 0), "")) { return false; }
            }
            return check(published(copy), "");
        """, (
            ("!closed(cold, 0)", "false"),
            ('{ EditorDataOwner acquired; if (!check(acquired.start() == EditorDataStatus::Acquired && '
             'hidden(acquired.observe(), 1, 0), "")) { return false; } }', ""),
            ("} copy = fresh.observe();", "copy = fresh.observe(); }"),
            ("published(copy) && hidden(cold.observe(), 0, 0)", "published(copy)"),
            ('return check(published(copy), "");', "return true;"),
        ))
        self.check_body("bool check(", r"""
            if (!passed) { std::fprintf(stderr, "editor_data_owner: FAIL (%s)\n", stage); }
            return passed;
        """, (("return passed;", "return true;"),))
        self.check_body("int main()", """
            const bool publication = publication_trial();
            const bool abort = abort_trial();
            const bool fresh = fresh_owner_trial();
            if (!publication || !abort || !fresh) { return EXIT_FAILURE; }
            std::puts("editor_data_owner: PASS");
            return EXIT_SUCCESS;
        """, (
            ("publication_trial()", "true"),
            ("abort_trial()", "true"),
            ("fresh_owner_trial()", "true"),
            ("|| !fresh", ""),
            ("return EXIT_FAILURE;", "return EXIT_SUCCESS;"),
        ))


if __name__ == "__main__":
    unittest.main()
