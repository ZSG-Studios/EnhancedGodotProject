"""Portable source controls for the trusted typed scene cook cache fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "cook_cache_cases.h"
TRACE = "inline std::optional<Retained> trace()"
EXERCISE = "inline bool exercise(std::size_t workers)"


class CookCacheCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations, path=FIXTURE):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original, replacement = compact(original), compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def assert_success_returns(self, code, failure, terminal, *local_returns):
        returns = re.findall(r"return([^;]*);", code)
        expected = [compact(expression) for expression in (*local_returns, terminal)]
        self.assertEqual([expression for expression in returns if expression != failure], expected)
        self.assertTrue(code.endswith(compact(f"return {terminal};")))

    def test_cold_and_independently_requested_warm_hit_survive_failed_producer(self):
        def verify(source):
            require_order(
                body(source, TRACE),
                """auto seed = nested::author();
                   if (!seed || !seed->overrides.empty()) { return {}; }
                   seed->overrides.push_back({ nested::actor_local, fixture::pose_a.local });
                   auto history = decode_authoring(*seed);
                   if (!history || history->current().activation_snapshot() != fixture::expected_rows(fixture::pose_a)) {
                       return {};
                   }""",
                """SceneCookCache cache;
                   const auto refused = [&](const CookSelection &selection, std::uint64_t calls) {
                       const auto result = cache.cook(*history, selection);
                       return result.outcome == Outcome::Refused && !result.product && cache.producer_calls() == calls;
                   };
                   const auto hit = [&](const CookedScene &expected, std::uint64_t calls) {
                       const auto result = cache.cook(*history, request(*history));
                       return result.outcome == Outcome::Hit && result.product && expected.get() &&
                           result.product->get() == expected.get() && cache.producer_calls() == calls;
                   };""",
                """const auto request_a = request(*history);
                   if (cache.producer_calls() != 0) { return {}; }
                   const auto a = cache.cook(*history, request_a);
                   if (a.outcome != Outcome::Produced || !a.product || cache.producer_calls() != 1 ||
                       !fixture::matches_product(*a.product, fixture::pose_a)) { return {}; }
                   const auto warm = cache.cook(*history, request(*history));
                   if (warm.outcome != Outcome::Hit || !warm.product || warm.product->get() != a.product->get() ||
                       cache.producer_calls() != 1) { return {}; }
                   if (!refused(request(*history, fixture::branch_id), 2) || !hit(*a.product, 2)) { return {}; }
                   if (!a.product->get() || !activation_trial(history->current(), a.product->get()->scene)) {
                       return {};
                   }""",
            )
            self.assertIn(compact("{ { nested::root, fixture::root_id }, { nested::actor, actor } }"), source)

        self.check_mutations(
            verify,
            ("{ nested::actor, actor }", "{ nested::actor, fixture::actor_id }"),
            ("fixture::pose_a.local });", "fixture::pose_b.local });"),
            ("result.outcome == Outcome::Refused && !result.product", "result.outcome == Outcome::Refused"),
            ("result.product->get() == expected.get() &&", ""),
            ("if (cache.producer_calls() != 0)", "if (false)"),
            ("a.outcome != Outcome::Produced", "a.outcome != Outcome::Hit"),
            ("const auto warm = cache.cook(*history, request(*history));", "const auto warm = a;"),
            ("warm.product->get() != a.product->get() ||", ""),
            ("refused(request(*history, fixture::branch_id), 2)", "refused(request(*history), 2)"),
            ("refused(request(*history, fixture::branch_id), 2)", "refused(request(*history, fixture::branch_id), 1)"),
            ("|| !hit(*a.product, 2)", ""),
            ("|| !activation_trial(history->current(), a.product->get()->scene)", ""),
        )

    def test_edit_undo_and_redo_refuse_stale_requests_and_keep_old_products(self):
        def verify(source):
            trace = body(source, TRACE)
            self.assert_success_returns(
                trace,
                "{}",
                "Retained{ *a.product, *warm.product, *b.product, std::move(*seed), *saved }",
                "result.outcome == Outcome::Refused && !result.product && cache.producer_calls() == calls",
                """result.outcome == Outcome::Hit && result.product && expected.get() &&
                   result.product->get() == expected.get() && cache.producer_calls() == calls""",
            )
            require_order(
                trace,
                """const auto revision_a = history->revision();
                   if (!history->commit(revision_a, { Property{ nested::actor_local, fixture::pose_a.local, fixture::pose_b.local } }) ||
                       history->revision() == revision_a || !refused(request_a, 2)) { return {}; }
                   const auto request_b = request(*history);
                   const auto b = cache.cook(*history, request_b);
                   if (b.outcome != Outcome::Produced || !b.product || cache.producer_calls() != 3 ||
                       b.product->get() == a.product->get() || !fixture::matches_product(*b.product, fixture::pose_b) ||
                       !hit(*b.product, 3)) { return {}; }""",
                """const auto saved = encode_authoring(*history);
                   const auto revision_b = history->revision();
                   if (!saved || !history->undo(revision_b) || history->revision() == revision_b ||
                       !refused(request_b, 3) || !refused(request_a, 3)) { return {}; }
                   const auto request_undo = request(*history);
                   const auto undo = cache.cook(*history, request_undo);
                   if (undo.outcome != Outcome::Produced || !undo.product || cache.producer_calls() != 4 ||
                       undo.product->get() == a.product->get() || !fixture::matches_product(*undo.product, fixture::pose_a) ||
                       !hit(*undo.product, 4)) { return {}; }""",
                """const auto revision_undo = history->revision();
                   if (!history->redo(revision_undo) || history->revision() == revision_undo ||
                       !refused(request_undo, 4) || !refused(request_b, 4)) { return {}; }
                   const auto redo = cache.cook(*history, request(*history));
                   if (redo.outcome != Outcome::Produced || !redo.product || cache.producer_calls() != 5 ||
                       redo.product->get() == b.product->get() || !fixture::matches_product(*redo.product, fixture::pose_b) ||
                       !hit(*redo.product, 5) || !fixture::matches_product(*a.product, fixture::pose_a) ||
                       !fixture::matches_product(*b.product, fixture::pose_b)) { return {}; }
                   return Retained{ *a.product, *warm.product, *b.product, std::move(*seed), *saved };""",
            )

        self.check_mutations(
            verify,
            ("|| !refused(request_a, 2)", ""),
            ("b.product->get() == a.product->get() ||", ""),
            ("|| !refused(request_a, 3)", ""),
            ("!refused(request_b, 3)", "!refused(request_b, 4)"),
            ("undo.outcome != Outcome::Produced", "undo.outcome != Outcome::Hit"),
            ("undo.product->get() == a.product->get() ||", ""),
            ("!refused(request_undo, 4)", "!refused(request_b, 4)"),
            ("cache.producer_calls() != 5", "cache.producer_calls() != 4"),
            ("redo.product->get() == b.product->get() ||", ""),
            ("!hit(*redo.product, 5) ||", ""),
            ("*a.product, *warm.product, *b.product", "*a.product, *a.product, *redo.product"),
            ("const auto saved = encode_authoring(*history);",
             """if (const auto premature = encode_authoring(*history)) {
                    return Retained{ *a.product, *warm.product, *b.product, std::move(*seed), *premature };
                }
                const auto saved = encode_authoring(*history);"""),
            ("const auto revision_b = history->revision();",
             """if (saved) { return Retained{ *a.product, *warm.product, *b.product, std::move(*seed), *saved }; }
                const auto revision_b = history->revision();"""),
        )

    def test_retained_products_launch_separate_worlds_with_independent_oracles(self):
        def verify(source):
            exercise = body(source, EXERCISE)
            self.assert_success_returns(
                exercise,
                "false",
                """!edited.world() && !edited.cooked_scene() && warm.world()->alive(second) &&
                   launch::at_tick_zero(warm) && launch::matches_launch(warm, fixture::pose_a)""",
            )
            require_order(
                exercise,
                """const auto products = trace();
                   if (!products || products->cold.get() != products->warm.get() || products->cold.get() == products->edited.get()) {
                       return false;
                   }
                   const auto original = decode_authoring(products->saved_original);
                   const auto reopened = decode_authoring(products->saved_edit);
                   const auto original_rows = fixture::expected_rows(fixture::pose_a);
                   const auto rows = fixture::expected_rows(fixture::pose_b);
                   if (!original || original->current().activation_snapshot() != original_rows ||
                       !reopened || reopened->current().activation_snapshot() != rows) { return false; }""",
                """RuntimeConfig config;
                   config.workers = workers;
                   Standalone cold, warm;
                   if (!cold.start_cooked(products->cold, config) || !warm.start_cooked(products->warm, config) ||
                       cold.cooked_scene() != products->cold.get() || warm.cooked_scene() != products->warm.get() ||
                       !launch::at_tick_zero(cold) || !launch::at_tick_zero(warm) ||
                       !launch::matches_reopened(cold, original->current(), original_rows) ||
                       !launch::matches_reopened(warm, original->current(), original_rows) ||
                       !launch::matches_launch(cold, fixture::pose_a) || !launch::matches_launch(warm, fixture::pose_a)) { return false; }""",
                """const auto first = cold.world()->find(fixture::actor_id);
                   const auto second = warm.world()->find(fixture::actor_id);
                   if (first.epoch == second.epoch || cold.world()->alive(second) || warm.world()->alive(first)) { return false; }
                   cold.stop();
                   Standalone edited;
                   if (cold.world() || cold.cooked_scene() || !warm.world()->alive(second) ||
                       !edited.start_cooked(products->edited, std::move(config)) || edited.cooked_scene() != products->edited.get() ||
                       !launch::at_tick_zero(edited) || !launch::matches_launch(edited, fixture::pose_b) ||
                       !launch::matches_reopened(edited, reopened->current(), rows) ||
                       launch::matches_reopened(warm, reopened->current(), rows)) { return false; }
                   const auto third = edited.world()->find(fixture::actor_id);
                   if (third.epoch == first.epoch || third.epoch == second.epoch || edited.world()->alive(first) ||
                       edited.world()->alive(second) || warm.world()->alive(third)) { return false; }
                   edited.stop();
                   return !edited.world() && !edited.cooked_scene() && warm.world()->alive(second) &&
                       launch::at_tick_zero(warm) && launch::matches_launch(warm, fixture::pose_a);""",
            )

        self.check_mutations(
            verify,
            ("decode_authoring(products->saved_edit)", "decode_authoring(products->saved_original)"),
            ("config.workers = workers;", "config.workers = 1;"),
            ("warm.start_cooked(products->warm, config)", "warm.start_cooked(products->cold, config)"),
            ("!launch::matches_reopened(warm, original->current(), original_rows) ||", ""),
            ("first.epoch == second.epoch ||", ""),
            ("cold.world()->alive(second) ||", ""),
            ("cold.stop();", ""),
            ("cold.stop();", "if (first.epoch != second.epoch) { return true; } cold.stop();"),
            ("edited.start_cooked(products->edited, std::move(config))", "edited.start_cooked(products->warm, std::move(config))"),
            ("!launch::matches_launch(edited, fixture::pose_b)", "!launch::matches_launch(edited, fixture::pose_a)"),
            ("|| launch::matches_reopened(warm, reopened->current(), rows)", ""),
            ("third.epoch == second.epoch ||", ""),
            ("&& warm.world()->alive(second) &&", "&&"),
        )

    def test_pose_oracles_keep_independent_literal_values_and_all_three_rows(self):
        def verify(source):
            require_order(
                source,
                "inline constexpr Pose pose_a{ { 0, 6, 0 }, { 2, 9, 0 } };",
                "inline constexpr Pose pose_b{ { 0, 9, 0 }, { 2, 12, 0 } };",
            )
            self.assertEqual(
                body(source, "inline Snapshot expected_rows(const Pose &pose)"),
                compact("""return { { actor_id, branch_id, pose.local }, { root_id, 0, { 2, 0, 0 } },
                           { branch_id, root_id, { 0, 3, 0 } } };"""),
            )

        self.check_mutations(
            verify,
            ("pose_a{ { 0, 6, 0 }, { 2, 9, 0 } }", "pose_a{ { 0, 9, 0 }, { 2, 12, 0 } }"),
            ("{ 2, 12, 0 } };", "{ 2, 9, 0 } };"),
            ("{ branch_id, root_id, { 0, 3, 0 } } };", "{ branch_id, 0, { 0, 3, 0 } } };"),
            path=NATIVE / "editor_cook_fixture.h",
        )

    def test_both_worker_counts_are_independent_and_required(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool run_cook_cache_cases()"),
                compact("""namespace cases = egp::native_world_test::cook_cache_cases;
                           const bool serial = cases::exercise(1);
                           const bool parallel = cases::exercise(2);
                           return serial && parallel;"""),
            )

        self.check_mutations(
            verify,
            ("cases::exercise(2)", "cases::exercise(1)"),
            ("const bool parallel = cases::exercise", "const bool parallel = serial && cases::exercise"),
            ("return serial && parallel;", "return serial;"),
        )


if __name__ == "__main__":
    unittest.main()
