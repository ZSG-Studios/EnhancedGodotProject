"""Portable mutation controls for the nested prefab Inspector-to-cooked chain."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "prefab_play_cook_cases.h"


class PrefabPlayCookCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        check(compact(source))
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                self.assertEqual(source.count(old), 1)
                changed = compact(source.replace(old, new, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_same_nested_leaf_preserves_first_override_through_undo_and_save(self):
        def check(source):
            require_order(source, "inline constexpr Vec3 retained{ 0, 6, 0 };",
                          "inline constexpr Vec3 discarded{ 0, 8, 0 };")
            self.assertEqual(body(source, "inline Snapshot expected()"), compact("""
                return { { 19, 83, retained }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } } };
            """))
            require_order(body(source, "inline std::optional<AuthoringImage> edit_and_save()"),
                          "const auto seed = nested::author();", "const auto history = decode_authoring(*seed);", """
                Inspector panel(*history);
                if (!panel.select(history->revision(), 19)) { return {}; }
                const auto leaf = panel.inspect();
                if (!leaf || leaf->row.depth != 2 || leaf->row.parent != 83 ||
                    !images::same_ordered_key(leaf->target, nested::actor_local) ||
                    leaf->explicit_value || leaf->inherited != nested::original_local ||
                    !panel.set_local(leaf->token, retained)) { return {}; }
                const auto first = panel.inspect();
                if (!first || first->explicit_value != retained || !panel.set_local(first->token, discarded)) { return {}; }
                const auto changed = panel.inspect();
                if (!changed || changed->effective != discarded || !panel.undo(history->revision()) ||
                    panel.set_local(changed->token, discarded)) { return {}; }
            """, """
                const auto restored = panel.inspect();
                if (!restored || restored->explicit_value != retained || restored->inherited != nested::original_local ||
                    history->undo_count() != 1 || history->redo_count() != 1 ||
                    history->current().activation_snapshot() != expected()) { return {}; }
                auto saved = encode_authoring(*history);
                if (!saved || saved->version != 2 || saved->overrides.size() != 1 ||
                    !images::same_ordered_key(saved->overrides.front().target, nested::actor_local) ||
                    saved->overrides.front().value != retained) { return {}; }
                return saved;
            """)

        self.assert_mutations(
            check,
            ("panel.select(history->revision(), 19)", "panel.select(history->revision(), 83)"),
            ("leaf->row.depth != 2 ||", ""),
            ("leaf->row.parent != 83 ||", ""),
            ("!images::same_ordered_key(leaf->target, nested::actor_local) ||", ""),
            ("!panel.set_local(leaf->token, retained)", "false"),
            ("!panel.set_local(first->token, discarded)", "false"),
            ("!panel.undo(history->revision()) ||", ""),
            ("panel.set_local(changed->token, discarded))", "false)"),
            ("restored->explicit_value != retained ||", ""),
            ("history->redo_count() != 1 ||", ""),
            ("saved->version != 2 ||", ""),
            ("!images::same_ordered_key(saved->overrides.front().target, nested::actor_local) ||", ""),
            ("saved->overrides.front().value != retained", "false"),
        )

    def test_reopened_history_cooks_while_independent_play_lacks_leaf(self):
        def check(source):
            require_order(body(source, "inline std::optional<CookedScene> play_and_export()"), """
                const auto saved = edit_and_save();
                if (!saved) { return {}; }
                const auto history = decode_authoring(*saved);
                if (!history || history->undo_count() || history->redo_count() ||
                    history->current().explicit_value(nested::actor_local) != retained) { return {}; }
                const auto revision = history->revision();
                PlaySession play;
                auto &runtime = play.runtime();
                if (!play.start(*history) || play.source_revision() != revision || runtime.snapshot() != expected()) {
                    return {};
                }
                const auto actor = runtime.find(19);
                if (!runtime.alive(actor) || !runtime.destroy(actor) || runtime.alive(actor) || runtime.snapshot().size() != 2) {
                    return {};
                }
                const CookSelection selection(*history, revision, nested::entry, nested::instance, nested::root, 71,
                    { { nested::root, 71 }, { nested::actor, 19 } });
                auto product = cook_entry(*history, selection);
                if (!product || !product->get() || product->get()->scene != expected() ||
                    !play.cancel(runtime.epoch()) || play.active() || runtime.alive(actor)) { return {}; }
                const auto after = encode_authoring(*history);
                if (!after || !images::same_image(*saved, *after) || history->revision() != revision) { return {}; }
                return product;
            """)

        self.assert_mutations(
            check,
            ("const auto history = decode_authoring(*saved);", "const auto history = decode_authoring(*nested::author());"),
            ("history->undo_count() || history->redo_count() ||", ""),
            ("play.source_revision() != revision ||", ""),
            ("runtime.snapshot() != expected()", "false"),
            ("!runtime.destroy(actor) ||", ""),
            ("|| runtime.alive(actor) || runtime.snapshot().size() != 2", "|| runtime.snapshot().size() != 2"),
            ("{ nested::actor, 19 }", "{ nested::unassigned, 19 }"),
            ("cook_entry(*history, selection)", "cook_entry(*history, CookSelection(*history, revision + 1, nested::entry, nested::instance, nested::root, 71, {}))"),
            ("product->get()->scene != expected() ||", ""),
            ("!play.cancel(runtime.epoch()) ||", ""),
            ("!images::same_image(*saved, *after) ||", ""),
            ("|| history->revision() != revision", ""),
        )

    def test_cooked_launch_owns_typed_graph_and_undone_rows_across_tick(self):
        def check(source):
            require_order(body(source, "inline bool matches_launch(const Standalone &session)"), """
                const auto *world = session.world();
                const auto *scene = session.cooked_scene();
                const auto *actor = session.role(19);
                const auto *root = session.role(71);
                if (!world || !scene || !actor || !root || session.role(83) || !world->alive(world->find(83)) ||
                    scene->root != 71 || scene->scene != expected() || world->snapshot() != expected()) { return false; }
                const SceneRoles graph{ { actor->binding, root->binding }, scene->trees, scene->sequences };
                return actor->id == 19 && root->id == 71 && images::same_roles(graph, nested::authored_roles());
            """)
            require_order(body(source, "inline bool run()"), """
                Standalone session;
                {
                    auto product = play_and_export();
            """, """
                    config.duration = 10;
                    config.max_ticks_per_batch = 1;
                    if (!session.start_cooked(*product, std::move(config))) {
            """, """
                        return false;
                    }
                }
                if (!matches_launch(session) || !session.advance(10) || !matches_launch(session)) { return false; }
                const auto result = session.outcome();
                session.stop();
                return result && result->scheduled == 1 && result->completed == 1 && !result->outstanding && !result->remainder &&
                    !session.running() && !session.world() && !session.cooked_scene() && !session.role(19) && !session.outcome();
            """)

        self.assert_mutations(
            check,
            ("Standalone session;\n\t{\n\t\tauto product = play_and_export();",
             "Standalone session;\n\tauto product = play_and_export();\n\t{"),
            ("session.start_cooked(*product, std::move(config))", "true"),
            ("session.role(83) ||", ""),
            ("!world->alive(world->find(83)) ||", ""),
            ("scene->scene != expected() ||", ""),
            ("world->snapshot() != expected()", "false"),
            ("images::same_roles(graph, nested::authored_roles())", "true"),
            ("!matches_launch(session) || !session.advance(10)", "!session.advance(10)"),
            ("!session.advance(10) || !matches_launch(session)", "!session.advance(10)"),
            ("!result->outstanding && !result->remainder &&", ""),
            ("session.stop();", ""),
            ("!session.cooked_scene() &&", ""),
        )

    def test_wrapper_returns_only_prefab_play_cook_result(self):
        def check(source):
            self.assertEqual(
                body(source, "inline bool run_prefab_play_cook_cases()"),
                compact("return egp::native_world_test::prefab_play_cook_cases::run();"),
            )

        self.assert_mutations(
            check,
            ("return egp::native_world_test::prefab_play_cook_cases::run();", "return ::run_cooked_scene_cases();"),
        )


if __name__ == "__main__":
    unittest.main()
