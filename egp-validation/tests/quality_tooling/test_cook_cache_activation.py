"""Portable source controls for the cook-cache activation comparison fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASES = NATIVE / "cook_cache_cases.h"


class CookCacheActivationTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_unassigned_and_ordered_rows_are_compared_independently(self):
        fixture = compact((NATIVE / "editor_cook_fixture.h").read_text(encoding="utf-8"))
        self.assertIn(compact("actor_id = 19, root_id = 71, branch_id = 83;"), fixture)
        self.assertEqual(body(fixture, "Snapshot expected_rows("), compact("""
            return { { actor_id, branch_id, pose.local }, { root_id, 0, { 2, 0, 0 } },
                { branch_id, root_id, { 0, 3, 0 } } };
        """))

        edits = (
            "auto changed = rows; changed.pop_back();",
            "changed = rows; changed.back().parent = 0;",
            "changed = rows; changed.back().local.y = 4;",
            "changed = rows; changed.back().id = 84;",
            "changed = rows; std::swap(changed[0], changed[1]);",
        )
        reject = "if (live.matches_activation(changed)) { return false; }"

        def verify(source):
            expected = """
                if (rows != fixture::expected_rows(fixture::pose_a) || live.activation_snapshot() != rows ||
                    !live.matches_activation(rows) || live.id(nested::unassigned) != fixture::branch_id) { return false; }
            """ + " ".join(f"{edit} {reject}" for edit in edits) + "Draft trial = live;"
            self.assertTrue(body(source, "bool activation_trial(").startswith(compact(expected)))

        self.check(verify,
                   ("|| live.id(nested::unassigned) != fixture::branch_id", ""),
                   ("!live.matches_activation(rows) || ", ""),
                   *((f"{edit} {reject}", "") for edit in edits),
                   ("changed.back().parent = 0;", "changed.back().parent = fixture::root_id;"),
                   ("std::swap(changed[0], changed[1]);", "std::swap(changed[0], changed[0]);"),
                   ("auto changed = rows;", "return true; auto changed = rows;"))

    def test_invalid_and_conflicted_drafts_refuse_then_inverse_recovers(self):
        def verify(source):
            expected = """
                Draft trial = live;
                const Target missing{ { nested::instance, {}, Object{ 999 } }, Component::transform, Field::local, std::nullopt };
                if (!trial.matches_activation(rows) || trial.id(missing.key) || !trial.conflicts().empty()) { return false; }
                const auto inverse = trial.apply({ trial.revision(), missing, std::nullopt, Vec3{ 1, 2, 3 } });
                if (!inverse || trial.conflicts().size() != 1 ||
                    trial.conflicts().front().reason != ConflictReason::MissingObject ||
                    trial.activation_snapshot() || trial.matches_activation(rows)) { return false; }
                const Draft invalid(live.scene(), 0);
                return !invalid.activation_snapshot() && !invalid.matches_activation(Snapshot{}) &&
                    trial.apply(*inverse) && trial.conflicts().empty() &&
                    trial.activation_snapshot() == rows && trial.matches_activation(rows) &&
                    live.matches_activation(rows);
            """
            self.assertTrue(body(source, "bool activation_trial(").endswith(compact(expected)))

        self.check(verify,
                   ("trial.id(missing.key) || ", ""),
                   ("trial.conflicts().size() != 1 || ", ""),
                   ("ConflictReason::MissingObject", "ConflictReason::MissingPlacement"),
                   ("trial.activation_snapshot() || trial.matches_activation(rows)", "trial.matches_activation(rows)"),
                   ("trial.activation_snapshot() || trial.matches_activation(rows)", "trial.activation_snapshot()"),
                   ("!invalid.matches_activation(Snapshot{}) && ", ""),
                   ("!invalid.activation_snapshot() && ", ""),
                   ("trial.apply(*inverse) && ", ""),
                   ("trial.activation_snapshot() == rows && trial.matches_activation(rows)",
                    "trial.matches_activation(rows)"),
                   ("&& live.matches_activation(rows);", ";"))

    def test_trace_requires_live_comparison_and_adoption_before_undo(self):
        refusal = "if (!refused(request(*history, fixture::branch_id), 2) || !hit(*a.product, 2)) { return {}; }"
        activation = "if (!a.product->get() || !activation_trial(history->current(), a.product->get()->scene)) { return {}; }"

        def verify(source):
            trace = body(source, "std::optional<Retained> trace()")
            self.assertEqual(trace.count("activation_trial("), 1)
            self.assertEqual(trace.count("returnRetained{"), 1)
            require_order(trace, """
                const auto a = cache.cook(*history, request_a);
                if (a.outcome != Outcome::Produced || !a.product || cache.producer_calls() != 1 ||
                    !fixture::matches_product(*a.product, fixture::pose_a)) { return {}; }
                const auto warm = cache.cook(*history, request(*history));
                if (warm.outcome != Outcome::Hit || !warm.product || warm.product->get() != a.product->get() ||
                    cache.producer_calls() != 1) { return {}; }
            """, f"""
                {refusal}
                {activation}
                const auto revision_a = history->revision();
                if (!history->commit(revision_a, {{ Property{{ nested::actor_local, fixture::pose_a.local, fixture::pose_b.local }} }}) ||
                    history->revision() == revision_a || !refused(request_a, 2)) {{ return {{}}; }}
                const auto request_b = request(*history);
                const auto b = cache.cook(*history, request_b);
                if (b.outcome != Outcome::Produced || !b.product || cache.producer_calls() != 3 ||
                    b.product->get() == a.product->get() || !fixture::matches_product(*b.product, fixture::pose_b) ||
                    !hit(*b.product, 3)) {{ return {{}}; }}
                const auto saved = encode_authoring(*history);
                const auto revision_b = history->revision();
                if (!saved || !history->undo(revision_b) || history->revision() == revision_b ||
                    !refused(request_b, 3) || !refused(request_a, 3)) {{ return {{}}; }}
            """)
            self.assertTrue(trace.endswith(compact("return Retained{ *a.product, *warm.product, *b.product, std::move(*seed), *saved };")))

        self.check(verify,
                   (activation, ""),
                   (activation, "activation_trial(history->current(), a.product->get()->scene);"),
                   (f"{refusal} {activation}", f"{activation} {refusal}"),
                   ("activation_trial(history->current(), a.product->get()->scene)",
                    "activation_trial(history->current(), fixture::expected_rows(fixture::pose_a))"),
                   ("!fixture::matches_product(*b.product, fixture::pose_b) || ", ""),
                   ("const auto saved = encode_authoring(*history);",
                    "history->undo(history->revision()); const auto saved = encode_authoring(*history);"),
                   (f"{refusal} {activation}", f"{refusal} return Retained{{}}; {activation}"))

    def test_both_worker_exercises_require_the_trace_and_adopt_its_products(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_cook_cache_cases()"), compact("""
                namespace cases = egp::native_world_test::cook_cache_cases;
                const bool serial = cases::exercise(1);
                const bool parallel = cases::exercise(2);
                return serial && parallel;
            """))
            exercise = body(source, "bool exercise(")
            self.assertTrue(exercise.startswith(compact("""
                const auto products = trace();
                if (!products || products->cold.get() != products->warm.get() || products->cold.get() == products->edited.get()) {
                    return false;
                }
            """)))
            self.assertNotIn("returntrue;", exercise)
            require_order(exercise, """
                RuntimeConfig config;
                config.workers = workers;
                Standalone cold, warm;
                if (!cold.start_cooked(products->cold, config) || !warm.start_cooked(products->warm, config) ||
                    cold.cooked_scene() != products->cold.get() || warm.cooked_scene() != products->warm.get() ||
                    !launch::at_tick_zero(cold) || !launch::at_tick_zero(warm) ||
                    !launch::matches_reopened(cold, original->current(), original_rows) ||
                    !launch::matches_reopened(warm, original->current(), original_rows) ||
                    !launch::matches_launch(cold, fixture::pose_a) || !launch::matches_launch(warm, fixture::pose_a)) {
                    return false;
                }
            """, "!edited.start_cooked(products->edited, std::move(config)) || edited.cooked_scene() != products->edited.get()")

        self.check(verify,
                   ("const auto products = trace();", "return true; const auto products = trace();"),
                   ("const auto products = trace();", "const auto products = std::optional<Retained>{};"),
                   ("const bool serial = cases::exercise(1);", "const bool serial = true;"),
                   ("const bool parallel = cases::exercise(2);", "const bool parallel = serial && cases::exercise(2);"),
                   ("const bool parallel = cases::exercise(2);", "const bool parallel = true;"),
                   ("return serial && parallel;", "return parallel;"),
                   ("cold.cooked_scene() != products->cold.get() || ", ""),
                   ("edited.cooked_scene() != products->edited.get() || ", ""))


if __name__ == "__main__":
    unittest.main()
