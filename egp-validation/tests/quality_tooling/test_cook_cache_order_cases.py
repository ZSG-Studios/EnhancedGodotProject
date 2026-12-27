"""Portable source controls for the same-revision cook-cache order fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world/cook_cache_order_cases.h"


class CookCacheOrderCasesTests(unittest.TestCase):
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

    def test_same_history_and_rows_with_only_live_children_swapped(self):
        def verify(source):
            require_order(body(source, "bool exercise()"), """
                auto input = nested::author();
                if (!input || !input->scene.roles || input->scene.roles->trees.size() != 1) { return false; }
                auto *tree = std::addressof(input->scene.roles->trees.front());
                auto draft = Draft::rehydrate(std::move(input->scene),
                    { { nested::root, 71 }, { nested::unassigned, 83 }, { nested::actor, 19 } }, {}, 100);
                if (!draft) { return false; }
                History history(std::move(*draft));
                const auto &roles = history.current().scene().roles;
                const std::vector<std::string> original{ "right", "left" }, reversed{ "left", "right" };
                if (!roles || roles->trees.size() != 1 || std::addressof(roles->trees.front()) != tree ||
                    tree->child_ids != original) { return false; }
                const auto revision = history.revision();
                const auto select = [&] {
                    return CookSelection(history, revision, nested::entry, nested::instance, nested::root, 71,
                        { { nested::root, 71 }, { nested::actor, 19 } });
                };
            """, "std::swap(tree->child_ids[0], tree->child_ids[1]);", """
                const auto request = select();
                const auto oracle = cook_entry(history, request);
                if (history.revision() != revision || history.current().activation_snapshot() != before.scene ||
                    !oracle || !oracle->get() || oracle->get()->scene != before.scene ||
                    oracle->get()->trees.size() != 1 || oracle->get()->trees.front().child_ids != reversed) {
                    return false;
                }
            """)

        self.check(verify,
                   ("std::addressof(roles->trees.front()) != tree || ", ""),
                   ("CookSelection(history, revision,", "CookSelection(history, history.revision(),"),
                   ("{ { nested::root, 71 }, { nested::actor, 19 } }", "{ { nested::root, 71 }, { nested::unassigned, 83 } }"),
                   ("std::swap(tree->child_ids[0], tree->child_ids[1]);", ""),
                   ("std::swap(tree->child_ids[0], tree->child_ids[1]);",
                    "std::swap(tree->child_ids[0], tree->child_ids[0]);"),
                   ("history.revision() != revision || ", ""),
                   ("history.current().activation_snapshot() != before.scene || ", ""),
                   ("oracle->get()->scene != before.scene || ", ""),
                   ("oracle->get()->trees.front().child_ids != reversed", "oracle->get()->trees.front().child_ids != original"))

    def test_fresh_oracle_compares_product_values_and_placement(self):
        def verify(source):
            self.assertEqual(body(source, "bool same_product("), compact("""
                if (!images::same_pin(a.entry, b.entry) || a.instance != b.instance || a.root != b.root ||
                    a.scene != b.scene || a.nodes.size() != b.nodes.size()) { return false; }
                SceneRoles left{ {}, a.trees, a.sequences }, right{ {}, b.trees, b.sequences };
                for (std::size_t i = 0; i < a.nodes.size(); ++i) {
                    const auto &x = a.nodes[i];
                    const auto &y = b.nodes[i];
                    if (x.id != y.id || x.member.owner != y.member.owner || x.member.placed_root != y.member.placed_root ||
                        x.member.cell != y.member.cell || x.member.order != y.member.order) { return false; }
                    left.nodes.push_back(x.binding);
                    right.nodes.push_back(y.binding);
                }
                return images::same_roles(left, right);
            """))
            require_order(body(source, "bool exercise()"),
                          "const auto request = select();",
                          "const auto oracle = cook_entry(history, request);",
                          "const auto refreshed = cache.cook(history, request);",
                          "!same_product(*refreshed.product->get(), *oracle->get())")

        self.check(verify,
                   ("!images::same_pin(a.entry, b.entry) || ", ""),
                   ("|| a.root != b.root", ""),
                   ("a.scene != b.scene || ", ""),
                   ("|| x.member.order != y.member.order", ""),
                   ("right.nodes.push_back(y.binding);", "right.nodes.push_back(x.binding);"),
                   ("right{ {}, b.trees, b.sequences }", "right{ {}, a.trees, a.sequences }"),
                   ("const auto oracle = cook_entry(history, request);", "const auto oracle = first.product;"),
                   ("!same_product(*refreshed.product->get(), *oracle->get())",
                    "!same_product(*refreshed.product->get(), *refreshed.product->get())"))

    def test_cache_warm_hits_refresh_storage_and_immutable_first_product(self):
        def verify(source):
            exercise = body(source, "bool exercise()")
            self.assertEqual(exercise.count("cache.cook("), 4)
            self.assertEqual(exercise.count("cook_entry("), 1)
            require_order(exercise, """
                SceneCookCache cache;
                const auto first = cache.cook(history, select());
                if (first.outcome != Outcome::Produced || cache.producer_calls() != 1 || !first.product || !first.product->get()) {
                    return false;
                }
                const auto &before = *first.product->get();
                const auto warm = cache.cook(history, select());
                if (before.trees.size() != 1 || before.trees.front().child_ids != original ||
                    warm.outcome != Outcome::Hit || !warm.product || warm.product->get() != &before || cache.producer_calls() != 1) {
                    return false;
                }
                std::swap(tree->child_ids[0], tree->child_ids[1]);
            """, """
                const auto refreshed = cache.cook(history, request);
                if (refreshed.outcome != Outcome::Produced || cache.producer_calls() != 2 ||
                    !refreshed.product || !refreshed.product->get() || refreshed.product->get() == &before ||
                    !same_product(*refreshed.product->get(), *oracle->get())) { return false; }
                const auto repeat = cache.cook(history, select());
                return repeat.outcome == Outcome::Hit && repeat.product && repeat.product->get() == refreshed.product->get() &&
                    cache.producer_calls() == 2 && before.trees.front().child_ids == original &&
                    refreshed.product->get()->trees.front().child_ids == reversed;
            """)
            self.assertEqual(body(source, "bool run_cook_cache_order_cases()"),
                             compact("return egp::native_world_test::cook_cache_order_cases::exercise();"))

        self.check(verify,
                   ("first.outcome != Outcome::Produced", "first.outcome != Outcome::Hit"),
                   ("warm.product->get() != &before || ", ""),
                   ("refreshed.outcome != Outcome::Produced", "refreshed.outcome != Outcome::Hit"),
                   ("refreshed.product->get() == &before || ", ""),
                   ("repeat.outcome == Outcome::Hit", "repeat.outcome == Outcome::Produced"),
                   ("repeat.product->get() == refreshed.product->get()", "repeat.product->get() == &before"),
                   ("cache.producer_calls() == 2 && ", ""),
                   ("before.trees.front().child_ids == original && ", ""),
                   ("refreshed.product->get()->trees.front().child_ids == reversed",
                    "refreshed.product->get()->trees.front().child_ids == original"))


if __name__ == "__main__":
    unittest.main()
