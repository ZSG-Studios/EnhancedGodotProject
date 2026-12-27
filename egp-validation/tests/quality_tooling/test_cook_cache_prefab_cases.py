"""Source checks for typed prefab cache ownership, masking and rollback."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"


def read(stem):
    return compact((FIXTURES / f"{stem}.h").read_text(encoding="utf-8"))


class CookCachePrefabCasesTests(unittest.TestCase):
    def rejects(self, source, verify, changes):
        verify(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                original = compact(before)
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_typed_setup_preserves_owner_binding_and_inheritance_masks(self):
        def check(source):
            require_order(source, "Vec3 retained{0,6,0};", "Vec3 discarded{0,8,0};")
            require_order(body(source, "author_local("),
                          "const auto seed = nested::author();",
                          "auto history = seed ? decode_authoring(*seed) : nullptr;",
                          "!history || !history->commit(1, {Property{nested::actor_local, {}, value}})",
                          "return history;")
            self.assertEqual(body(source, "select_local("), compact("""
                return {history, history.revision(), nested::entry, nested::instance, nested::root, 71,
                    {{nested::root,71}, {nested::actor,19}}};
            """))
            require_order(body(source, "matches_local("),
                          "const Snapshot expected{{19,83,value},{71,0,{2,0,0}},{83,71,{0,3,0}}};",
                          "data->scene != expected || data->nodes.size() != 2",
                          "m.owner == nested::instance && m.placed_root == 71 && m.cell == Cell{1} && m.order == 0",
                          "actor.id == 19 && root.id == 71 && member(actor.member) && member(root.member)",
                          "images::same_roles")
            require_order(body(source, "author_masked()"),
                          "auto scene = lamps::fixture_scene();",
                          'scene.roles = SceneRoles{{{anchor,"left",SceneNodeRole::scene_root,{}}},{},{}};',
                          "auto history = std::make_unique<History>(Draft(std::move(scene)));",
                          "Property{lamps::translation(lamps::left),{},lamps::promoted_local}",
                          "Property{lamps::translation(lamps::right),{},lamps::old_local}")
            self.assertEqual(body(source, "promote(History &history)"), compact("""
                return history.commit(history.revision(), {DefinitionLocal{6, lamps::translation(lamps::left),
                    lamps::lamp_pin, lamps::old_local, lamps::promoted_local}});
            """))
            self.assertEqual(body(source, "select_masked("), compact("""
                return {history, history.revision(), history.current().scene().entry, lamps::instance, anchor, 1, {{anchor,1}}};
            """))
            require_order(body(source, "matches_masked("),
                          "data->scene.size() != 12 || draft.activation_snapshot() != data->scene",
                          "images::same_roles({{root.binding},data->trees,data->sequences}, expected)",
                          "data->scene[5] == Record{6,5,lamps::promoted_local}",
                          "data->scene[8] == Record{9,8,promoted ? lamps::promoted_local : lamps::old_local}",
                          "data->scene[11] == Record{12,11,lamps::old_local}")

        self.rejects(read("cook_cache_prefab_setup"), check, (
            ("Vec3 discarded{0,8,0};", "Vec3 discarded{0,6,0};"),
            ("seed ? decode_authoring(*seed) : nullptr", "shared_history()"),
            ("{nested::actor,19}", "{nested::actor,83}"),
            ("data->scene != expected ||", ""),
            ("Property{lamps::translation(lamps::right),{},lamps::old_local}",
             "Property{lamps::translation(lamps::middle),{},lamps::old_local}"),
            ("DefinitionLocal{6,", "DefinitionLocal{9,"),
            ("history.current().scene().entry", "lamps::scene_pin"),
            ("draft.activation_snapshot() != data->scene", "false"),
            ("promoted ? lamps::promoted_local : lamps::old_local", "lamps::old_local"),
            ("data->scene[11] == Record{12,11,lamps::old_local}", "true"),
        ))

        def check_rows(source):
            require_order(source, """
                const Snapshot expected{
                    {1,0,{10,0,0}}, {2,0,{20,0,0}}, {3,0,{30,0,0}},
                    {4,1,{2,0,0}}, {5,4,{0,2,0}}, {6,5,promoted_local},
                    {7,2,{2,0,0}}, {8,7,{0,2,0}}, {9,8,applied ? promoted_local : old_local},
                    {10,3,{2,0,0}}, {11,10,{0,2,0}}, {12,11,old_local},
                };
            """, "draft.explicit_value(translation(left)) != promoted_local",
                          "draft.explicit_value(translation(middle)) || draft.explicit_value(translation(right)) != old_local",
                          "draft.activation_snapshot() != expected")

        self.rejects(body(read("prefab_definition_cases"), "inline bool committed_state("), check_rows, (
            ("{9,8,applied ? promoted_local : old_local}", "{9,8,old_local}"),
            ("{12,11,old_local}", "{12,11,promoted_local}"),
            ("draft.activation_snapshot() != expected", "false"),
        ))

    def test_real_hits_require_reissued_requests_shared_storage_and_unchanged_count(self):
        def check(source):
            self.assertIn('#include"cook_cache_prefab_setup.h"', source)
            self.assertIn('#include"core/egp_world/scene_cook_cache.h"', source)
            self.assertEqual(body(source, "inline bool refused("), compact("""
                const auto result = cache.cook(history, selection);
                return result.outcome == Outcome::Refused && !result.product && cache.producer_calls() == calls;
            """))
            self.assertEqual(body(source, "inline bool hits("), compact("""
                if (!held || !held->get()) { return false; }
                for (int attempt = 0; attempt < 2; ++attempt) {
                    const auto result = cache.cook(history, select(history));
                    if (result.outcome != Outcome::Hit || cache.producer_calls() != calls ||
                        !result.product || result.product->get() != held->get()) { return false; }
                }
                return true;
            """))
            self.assertEqual(body(source, "inline Product produce("), compact("""
                const auto result = cache.cook(history, select(history));
                if (result.outcome != Outcome::Produced || cache.producer_calls() != calls ||
                    !hits(cache, history, select, result.product, calls)) { return {}; }
                return result.product;
            """))

        self.rejects(read("cook_cache_prefab_cases"), check, (
            ("Outcome::Refused && !result.product", "Outcome::Refused"),
            ("&& cache.producer_calls() == calls", ""),
            ("if (!held || !held->get())", "if (false)"),
            ("attempt < 2", "attempt < 1"),
            ("Outcome::Hit || cache.producer_calls() != calls", "Outcome::Produced"),
            ("Outcome::Hit || cache.producer_calls() != calls", "Outcome::Hit"),
            ("result.product->get() != held->get()", "result.product->get()->scene != held->get()->scene"),
            ("const auto result = cache.cook(history, select(history)); if (result.outcome != Outcome::Hit",
             "const auto result = fake_hit(held); if (result.outcome != Outcome::Hit"),
            ("Outcome::Produced || cache.producer_calls() != calls", "Outcome::Hit"),
            ("|| !hits(cache, history, select, result.product, calls)", ""),
        ))

    def test_independent_owners_and_equal_rollback_values_do_not_hit(self):
        def check(source):
            require_order(source,
                          "auto a = setup::author_local(setup::retained); auto b = setup::author_local(setup::discarded);",
                          "a->revision() != 2 || b->revision() != 2",
                          "const auto left = encode_authoring(*a); const auto right = encode_authoring(*b);",
                          "left->overrides.size() != 1 || right->overrides.size() != 1",
                          "left->overrides.front().value != setup::retained || right->overrides.front().value != setup::discarded",
                          "!setup::images::same_ordered_key(left->overrides.front().target, nested::actor_local)",
                          "auto normalized = *left; normalized.overrides.front().value = setup::discarded;",
                          "!setup::images::same_image(normalized, *right)",
                          "const auto first = setup::select_local(*a); const auto second = setup::select_local(*b);",
                          "const auto six = produce(cache, *a, setup::select_local, 1);",
                          "!setup::matches_local(six, setup::retained) || !refused(cache, *b, first, 1) ||"
                          "!refused(cache, *a, second, 1) || !hits(cache, *a, setup::select_local, six, 1)",
                          "{ {nested::root,71}, {nested::actor,83} });",
                          "!refused(cache, *a, wrong, 2) || !hits(cache, *a, setup::select_local, six, 2)",
                          "const auto eight = produce(cache, *b, setup::select_local, 3);",
                          "!setup::matches_local(eight, setup::discarded) || six->get() == eight->get() ||"
                          "!b->undo(2) || b->revision() != 3 || b->current().explicit_value(nested::actor_local) ||"
                          "!refused(cache, *b, second, 3)",
                          "const auto undone = setup::select_local(*b);",
                          "const auto inherited = produce(cache, *b, setup::select_local, 4);",
                          "!setup::matches_local(inherited, nested::original_local) || !b->redo(3) || b->revision() != 4 ||"
                          "!refused(cache, *b, undone, 4) || !refused(cache, *b, second, 4)",
                          "const auto redone = produce(cache, *b, setup::select_local, 5);",
                          "!setup::matches_local(redone, setup::discarded) || eight->get() == redone->get() ||"
                          "!restored || !setup::images::same_image(*right, *restored)",
                          "auto reopened_b = decode_authoring(*right); auto reopened_a = decode_authoring(*left);",
                          "reopened_b->revision() != 1 || reopened_a->revision() != 1",
                          "const auto fresh_b = produce(cache, *reopened_b, setup::select_local, 6);",
                          "!refused(cache, *reopened_a, setup::select_local(*reopened_b), 6) ||"
                          "!hits(cache, *reopened_b, setup::select_local, fresh_b, 6)",
                          "const auto fresh_a = produce(cache, *reopened_a, setup::select_local, 7);",
                          "a.reset(); b.reset(); reopened_a.reset(); reopened_b.reset();",
                          "return setup::matches_local(fresh_a, setup::retained) && setup::matches_local(fresh_b, setup::discarded) &&"
                          "setup::matches_local(six, setup::retained) && setup::matches_local(eight, setup::discarded) &&"
                          "setup::matches_local(inherited, nested::original_local) && setup::matches_local(redone, setup::discarded);")
            self.assertEqual(source.count("produce("), 6)
            self.assertEqual(source.count("refused("), 7)
            self.assertEqual(source.count("hits("), 3)
            self.assertEqual(len(re.findall(r"(?:^|[;{}])return", source)), 11)

        self.rejects(body(read("cook_cache_prefab_cases"), "inline bool independent_owners()"), check, (
            ("right->overrides.front().value != setup::discarded", "false"),
            ("*left; normalized.overrides.front().value = setup::discarded;", "*right;"),
            ("!setup::images::same_image(normalized, *right)", "false"),
            ("!refused(cache, *b, first, 1) ||", ""),
            ("!refused(cache, *a, second, 1)", "!refused(cache, *a, first, 1)"),
            ("{nested::actor,83}", "{nested::actor,19}"),
            ("!refused(cache, *a, wrong, 2)", "!refused(cache, *a, wrong, 1)"),
            ("!hits(cache, *a, setup::select_local, six, 2)", "false"),
            ("!b->undo(2)", "false"),
            ("!refused(cache, *b, undone, 4)", "!refused(cache, *b, second, 4)"),
            ("eight->get() == redone->get()", "false"),
            ("produce(cache, *reopened_a, setup::select_local, 7)", "fresh_b"),
            ("reopened_a.reset();", ""),
            ("a.reset(); b.reset();", "return true; a.reset(); b.reset();"),
        ))

    def test_masked_inheritance_stays_distinct_through_undo_and_redo(self):
        def check(source):
            require_order(source,
                          "auto history = setup::author_masked();",
                          "lamps::committed_state(*history, 2, 1, 0, false)",
                          "const auto before = setup::select_masked(*history);",
                          "const auto original = produce(cache, *history, setup::select_masked, 1);",
                          "!setup::matches_masked(*history, original, false) || !setup::promote(*history) ||"
                          "!lamps::committed_state(*history, 3, 2, 0, true) || !refused(cache, *history, before, 1)",
                          "const auto after = setup::select_masked(*history);",
                          "const auto changed = produce(cache, *history, setup::select_masked, 2);",
                          "!setup::matches_masked(*history, changed, true) || !history->undo(3) ||"
                          "!lamps::committed_state(*history, 4, 1, 1, false) || !refused(cache, *history, after, 2) ||"
                          "!refused(cache, *history, before, 2) || !setup::matches_masked(*history, original, false)",
                          "const auto rollback = setup::select_masked(*history);",
                          "const auto restored = produce(cache, *history, setup::select_masked, 3);",
                          "!setup::matches_masked(*history, restored, false) || restored->get() == original->get() ||"
                          "!history->redo(4) || !lamps::committed_state(*history, 5, 2, 0, true) ||"
                          "!refused(cache, *history, rollback, 3) || !refused(cache, *history, after, 3)",
                          "const auto redone = produce(cache, *history, setup::select_masked, 4);",
                          "return setup::matches_masked(*history, redone, true) && setup::matches_masked(*history, changed, true) &&"
                          "redone->get() != changed->get() && original->get()->scene == restored->get()->scene &&"
                          "original->get()->scene[8] == Record{9,8,lamps::old_local} &&"
                          "original->get()->scene[11] == Record{12,11,lamps::old_local};")
            self.assertEqual(source.count("produce("), 4)
            self.assertEqual(source.count("refused("), 5)
            self.assertEqual(len(re.findall(r"(?:^|[;{}])return", source)), 5)

        source = read("cook_cache_prefab_cases")
        self.rejects(body(source, "inline bool masked_inheritance()"), check, (
            ("!setup::promote(*history) ||", ""),
            ("!lamps::committed_state(*history, 3, 2, 0, true) ||", ""),
            ("!history->undo(3) ||", ""),
            ("!refused(cache, *history, before, 2) ||", ""),
            ("produce(cache, *history, setup::select_masked, 3)", "original"),
            ("restored->get() == original->get() ||", ""),
            ("!history->redo(4) ||", ""),
            ("!refused(cache, *history, rollback, 3)", "!refused(cache, *history, after, 3)"),
            ("redone->get() != changed->get()", "redone->get() == changed->get()"),
            ("original->get()->scene == restored->get()->scene", "true"),
            ("original->get()->scene[11] == Record{12,11,lamps::old_local}", "true"),
        ))
        wrapper = body(source, "inline bool run_cook_cache_prefab_cases()")
        expected = compact("""
            namespace cases = egp::native_world_test::cook_cache_prefab_cases;
            const bool owners = cases::independent_owners();
            const bool masks = cases::masked_inheritance();
            return owners && masks;
        """)
        self.rejects(wrapper, lambda candidate: self.assertEqual(candidate, expected), (
            ("cases::independent_owners()", "true"),
            ("cases::masked_inheritance()", "run_cook_cache_prefab_setup()"),
            ("cases::masked_inheritance()", "owners && cases::masked_inheritance()"),
            ("return owners && masks;", "return owners;"),
        ))


if __name__ == "__main__":
    unittest.main()
