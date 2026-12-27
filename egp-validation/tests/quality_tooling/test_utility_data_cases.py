"""Portable source controls for the trusted utility data lifecycle fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "utility_data_cases.h"
WRAPPER = NATIVE / "authoring_json_writer_cases.h"
DRIVER = NATIVE / "authoring_record.cpp"
EXERCISE = "inline bool exercise(Trial trial)"


class UtilityDataCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations, path=FIXTURE):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original = compact(original)
                replacement = compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_writer_first_rows_need_typed_document_without_early_acquisition(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """std::optional<documents::AuthoringImage> image;
                   std::optional<std::string> text;""",
                """Lifecycle::Service scene{ "scene_document", {}, [&] {
                       ++projected;
                       auto candidate = legacy ? fixture::project(std::nullopt) : fixture::project(fixture::graph());
                       if (!candidate || candidate->version != (legacy ? 1u : 2u) ||
                           candidate->scene.roles.has_value() != !legacy) { return false; }
                       image.emplace(std::move(*candidate));
                       return true;""",
                """Lifecycle::Service writer{ "egp_data", { "scene_document" }, [&] {
                       if (!image || text) { return false; }
                       ++written;""",
                """const UtilitySelection selection{ UtilityPresence::Required };
                   const auto missing = check_utilities(selection, std::vector<Lifecycle::Service>{ scene });
                   const auto duplicate = check_utilities(selection, std::vector<Lifecycle::Service>{ writer, scene, writer });
                   std::vector<Lifecycle::Service> rows{ writer, scene };
                   const auto selected = check_utilities(selection, rows);
                   if (missing.data != UtilityStatus::Missing || missing.matches_selected() ||
                       duplicate.data != UtilityStatus::Duplicate || duplicate.matches_selected() ||
                       selected.data != UtilityStatus::Present || !selected.matches_selected() ||
                       projected || written || released_text || released_image || image || text) { return false; }""",
                "Lifecycle graph(std::move(rows)); const bool started = graph.start();",
            )

        self.check_mutations(
            verify,
            ("std::optional<documents::AuthoringImage> image;", "std::optional<std::string> image;"),
            ("fixture::project(fixture::graph())", "fixture::project(std::nullopt)"),
            ("|| candidate->scene.roles.has_value() != !legacy", ""),
            ("image.emplace(std::move(*candidate));", ""),
            ('{ "egp_data", { "scene_document" },', '{ "egp_data", {},'),
            ('{ "egp_data", { "scene_document" },', '{ "egp_data", { "other_document" },'),
            ("if (!image || text)", "if (text)"),
            ("std::vector<Lifecycle::Service> rows{ writer, scene };", "std::vector<Lifecycle::Service> rows{ scene, writer };"),
            ("|| missing.matches_selected()", ""),
            ("|| duplicate.matches_selected()", ""),
            ("|| !selected.matches_selected()", ""),
            ("|| released_image || image || text", "|| released_image"),
            ("Lifecycle graph(std::move(rows));", "Lifecycle graph({ scene, writer });"),
        )

    def test_success_uses_writer_and_compares_full_published_bytes_through_shutdown(self):
        def verify(source):
            require_order(
                source,
                '#include "core/egp_world/authoring_json_writer.h"',
                '#include "scene_role_writer_cases.h"',
                "namespace fixture = scene_role_writer_cases;",
            )
            require_order(
                body(source, EXERCISE),
                "const bool legacy = trial == Trial::Legacy;",
                "const auto expected = legacy ? fixture::v1 : fixture::v2;",
                """}, [&]() noexcept {
                       ordered &= image.has_value() && !text;
                       image.reset();
                       ++released_image;
                   } };""",
                """} else {
                       text = data::write_authoring_json(*image);
                   }
                   return text.has_value();
                   }, [&]() noexcept {
                       ordered &= image.has_value() && text.has_value() && *text == expected;
                       text.reset();
                       ++released_text;
                   } };""",
                """} else if (!started || graph.state() != State::Running || !image || !text || *text != expected ||
                       projected != 1 || written != 1 || released_image || released_text) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("legacy ? fixture::v1 : fixture::v2", "fixture::v2"),
            ("text = data::write_authoring_json(*image);", "text = std::string(expected);"),
            ("return text.has_value();", "return true;"),
            ("|| *text != expected", "|| text->size() != expected.size()"),
            ("&& *text == expected", ""),
            ("ordered &= image.has_value() && text.has_value()", "ordered &= text.has_value()"),
            ("ordered &= image.has_value() && !text;", "ordered &= image.has_value();"),
            ("text.reset();", ""),
            ("image.reset();", ""),
        )

    def test_wrong_version_requires_writer_refusal_and_exact_rollback(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                "const bool fail = trial == Trial::WrongVersion;",
                """++written;
                   if (fail) {
                       auto wrong = *image;
                       wrong.version = 1;
                       text = data::write_authoring_json(wrong);
                       refused = !text;
                   } else {
                       text = data::write_authoring_json(*image);
                   }
                   return text.has_value();""",
                """const auto released = [&] {
                       return ordered && !image && !text && projected == 1 && written == 1 &&
                           released_image == 1 && released_text == (fail ? 0u : 1u) && refused == fail;
                   };
                   {
                       Lifecycle graph(std::move(rows));
                       const bool started = graph.start();
                       if (fail) {
                           if (started || graph.state() != State::Failed || !released()) { return false; }
                       }""",
            )

        self.check_mutations(
            verify,
            ("auto wrong = *image;", "auto &wrong = *image;"),
            ("wrong.version = 1;", "wrong.version = 2;"),
            ("text = data::write_authoring_json(wrong);", "text.reset();"),
            ("text = data::write_authoring_json(wrong);", "throw 1;"),
            ("refused = !text;", "refused = true;"),
            ("&& written == 1", ""),
            ("released_text == (fail ? 0u : 1u)", "released_text <= 1u"),
            ("&& refused == fail", ""),
            ("graph.state() != State::Failed || !released()", "graph.state() != State::Failed"),
        )

    def test_stop_restart_refusal_and_destruction_cannot_release_twice(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """const auto terminal = fail ? State::Failed : State::Stopped;
                   graph.stop();
                   if (graph.state() != terminal || !released()) { return false; }
                   graph.stop();
                   if (graph.start() || graph.state() != terminal || !released()) { return false; }
                   }
                   return released();""",
            )
            self.assertEqual(
                body(source, "inline bool run_utility_data_cases()"),
                compact("""namespace cases = egp::native_world_test::utility_data_cases;
                           const bool legacy = cases::exercise(cases::Trial::Legacy);
                           const bool roles = cases::exercise(cases::Trial::Roles);
                           const bool rollback = cases::exercise(cases::Trial::WrongVersion);
                           return legacy && roles && rollback;"""),
            )

        self.check_mutations(
            verify,
            ("const auto terminal = fail ? State::Failed : State::Stopped;", "const auto terminal = State::Stopped;"),
            ("graph.stop(); if (graph.start()", "if (graph.start()"),
            ("if (graph.start() || graph.state()", "if (graph.state()"),
            ("return released();", "return true;"),
            ("const bool rollback = cases::exercise", "const bool rollback = roles && cases::exercise"),
            ("return legacy && roles && rollback;", "return legacy && roles;"),
        )


    def test_writer_wrapper_attempts_both_suites_and_rethrows_first_exception(self):
        def verify(source):
            self.assertIn(compact('#include "utility_data_cases.h"'), source)
            self.assertEqual(
                body(source, "inline bool run_authoring_json_writer_cases()"),
                compact("""std::exception_ptr first;
                           const auto invoke = [&first](bool (*run)()) {
                               try {
                                   return run();
                               } catch (...) {
                                   if (!first) {
                                       first = std::current_exception();
                                   }
                                   return false;
                               }
                           };
                           const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);
                           const bool lifecycle = invoke(::run_utility_data_cases);
                           if (first) { std::rethrow_exception(first); }
                           return writer && lifecycle;"""),
            )

        self.check_mutations(
            verify,
            ('#include "utility_data_cases.h"', ""),
            ("return run();", "run(); return true;"),
            ("if (!first) { first = std::current_exception(); }", "first = std::current_exception();"),
            ("first = std::current_exception();", ""),
            ("const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);", "const bool writer = true;"),
            ("const bool lifecycle = invoke(::run_utility_data_cases);", "const bool lifecycle = true;"),
            ("const bool lifecycle = invoke(::run_utility_data_cases);", "const bool lifecycle = writer && invoke(::run_utility_data_cases);"),
            ("const bool lifecycle = invoke(::run_utility_data_cases);", "const bool lifecycle = ::run_utility_data_cases();"),
            ("const bool lifecycle = invoke(::run_utility_data_cases);", "invoke(::run_utility_data_cases); const bool lifecycle = invoke(::run_utility_data_cases);"),
            (
                """const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);
                   const bool lifecycle = invoke(::run_utility_data_cases);""",
                """const bool lifecycle = invoke(::run_utility_data_cases);
                   const bool writer = invoke(egp::native_world_test::authoring_json_writer_cases::run);""",
            ),
            (
                """const bool lifecycle = invoke(::run_utility_data_cases);
                   if (first) { std::rethrow_exception(first); }""",
                """if (first) { std::rethrow_exception(first); }
                   const bool lifecycle = invoke(::run_utility_data_cases);""",
            ),
            ("std::rethrow_exception(first);", ""),
            ("return writer && lifecycle;", "return writer || lifecycle;"),
            path=WRAPPER,
        )

    def test_record_reports_wrapper_exceptions_and_requires_all_six_outcomes(self):
        suites = (
            "authoring_record",
            "authoring_json_writer",
            "scene_export",
            "scene_role_record",
            "scene_role_versions",
            "scene_role_writer",
        )

        def verify(source):
            self.assertEqual(
                body(source, "bool run_suite(const char *name, bool (*run_cases)())"),
                compact(r"""try {
                               const bool passed = run_cases();
                               std::cout << "native_world_record: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
                               return passed;
                           } catch (...) {
                               std::cout << "native_world_record: " << name << ": FAIL (unexpected exception)\n";
                               return false;
                           }"""),
            )
            calls = "".join(
                f'const bool {suite}_passed = run_suite("{suite}", ::run_{suite}_cases);'
                for suite in suites
            )
            outcomes = " && ".join(f"{suite}_passed" for suite in suites)
            self.assertEqual(
                body(source, "int main()"),
                compact(f"{calls} return {outcomes} ? EXIT_SUCCESS : EXIT_FAILURE;"),
            )

        self.check_mutations(
            verify,
            ("return passed;", "return true;"),
            ("return false;", "throw;"),
            ('run_suite("authoring_json_writer", ::run_authoring_json_writer_cases)', 'run_suite("authoring_json_writer", ::run_utility_data_cases)'),
            ("const bool scene_export_passed = run_suite", "const bool scene_export_passed = authoring_json_writer_passed && run_suite"),
            ("&& authoring_json_writer_passed", ""),
            ("&& scene_role_writer_passed", ""),
            path=DRIVER,
        )


if __name__ == "__main__":
    unittest.main()
