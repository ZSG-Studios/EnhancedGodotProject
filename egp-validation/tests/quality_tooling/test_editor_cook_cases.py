"""Portable mutation controls for the native Editor A/B cook-to-launch fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
CASES = NATIVE / "editor_cook_cases.h"
FIXTURE = NATIVE / "editor_cook_fixture.h"
CAPTURE = "inline std::optional<Exports> capture_exports()"


class EditorCookCasesTests(unittest.TestCase):
    def assert_mutations(self, path, check, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(path=path.name, old=old, new=new):
                original = compact(old)
                changed = compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, changed)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, changed, 1))

    def test_real_pick_rejects_stale_and_swapped_frames_and_requests(self):
        def check(source):
            require_order(body(source, "inline CookSelection request("), """
                return CookSelection(editor.history(), frame.bounds.revision, nested::entry, nested::instance,
                    nested::root, fixture::root_id, { { nested::root, fixture::root_id }, { nested::actor, fixture::actor_id } });
            """)
            require_order(body(source, CAPTURE), """
                const auto frame_a = fixture::capture_actor(*editor, fixture::pose_a);
                if (!frame_a) { return {}; }
                const auto entry_a = request(*editor, *frame_a);
                const auto ray_a = fixture::actor_ray(fixture::pose_a);
                const auto ray_b = fixture::actor_ray(fixture::pose_b);
            """, """
                auto a = pick_and_cook_entry(*editor, frame_a, ray_a, entry_a);
                const auto actor = fixture::selected_actor(*editor, fixture::pose_a);
                if (!a || !fixture::matches_product(*a, fixture::pose_a) || !actor ||
                    actor->root.row.id == fixture::root_id || !editor->set_local(actor->token, fixture::pose_b.local)) {
                    return {};
                }
            """, """
                const auto replaced = fixture::capture_actor(*editor, fixture::pose_b);
                const auto frame_b = fixture::capture_actor(*editor, fixture::pose_b);
                if (!replaced || !frame_b || replaced == frame_b || replaced->bounds.epoch != frame_b->bounds.epoch ||
                    replaced->bounds.revision != frame_b->bounds.revision || frame_b->bounds.epoch == frame_a->bounds.epoch ||
                    frame_b->bounds.revision != frame_a->bounds.revision + 1) { return {}; }
                const auto entry_b = request(*editor, *frame_b);
                if (pick_and_cook_entry(*editor, frame_a, ray_a, entry_b) ||
                    pick_and_cook_entry(*editor, replaced, ray_b, entry_b) ||
                    pick_and_cook_entry(*editor, frame_b, ray_b, entry_a)) { return {}; }
            """, """
                const ViewportRay root_ray{ { 2, 0, 2 }, { 0, 0, -1 } };
                const ViewportRay branch_ray{ { 2, 3, 2 }, { 0, 0, -1 } };
                const auto refused_hit = [&](ViewportRay ray, StableId expected) {
                    const auto product = pick_and_cook_entry(*editor, frame_b, ray, entry_b);
                    const auto selected = editor->selection();
                    return !product && selected && selected->root.row.id == expected;
                };
                if (!refused_hit(root_ray, fixture::root_id) || !refused_hit(branch_ray, fixture::branch_id)) {
                    return {};
                }
            """, """
                auto b = pick_and_cook_entry(*editor, frame_b, ray_b, entry_b);
                if (!b || !fixture::selected_actor(*editor, fixture::pose_b) || editor->history().revision() != frame_b->bounds.revision ||
                    !fixture::matches_product(*b, fixture::pose_b) || fixture::matches_product(*b, fixture::pose_a) ||
                    !fixture::matches_product(*a, fixture::pose_a) || fixture::matches_product(*a, fixture::pose_b)) {
                    return {};
                }
            """, """
                return Exports{ std::move(*a), std::move(*b), std::move(*saved), editor->history().retained_field_limit() };
            """)

        self.assert_mutations(
            CASES, check,
            ("frame.bounds.revision, nested::entry", "editor.history().revision(), nested::entry"),
            ("!editor->set_local(actor->token, fixture::pose_b.local)", "false"),
            ("replaced == frame_b ||", ""),
            ("replaced->bounds.revision != frame_b->bounds.revision ||", ""),
            ("frame_b->bounds.epoch == frame_a->bounds.epoch ||", ""),
            ("frame_b->bounds.revision != frame_a->bounds.revision + 1", "false"),
            ("pick_and_cook_entry(*editor, frame_a, ray_a, entry_b) ||", ""),
            ("pick_and_cook_entry(*editor, replaced, ray_b, entry_b) ||", ""),
            ("pick_and_cook_entry(*editor, frame_b, ray_b, entry_a)", "false"),
            ("return !product && selected && selected->root.row.id == expected;", "return !product;"),
            ("!refused_hit(branch_ray, fixture::branch_id)", "false"),
            ("!fixture::selected_actor(*editor, fixture::pose_b) || editor->history().revision()",
             "editor->history().revision()"),
            ("fixture::matches_product(*b, fixture::pose_a) ||", ""),
            ("|| fixture::matches_product(*a, fixture::pose_b)", ""),
            ("return Exports{ std::move(*a), std::move(*b), std::move(*saved), editor->history().retained_field_limit() };", "return Exports{ std::move(*b), std::move(*a), std::move(*saved), editor->history().retained_field_limit() };"),
        )

    def test_independent_pose_oracle_and_full_nested_hit(self):
        def check(source):
            require_order(source, "inline constexpr StableId actor_id = 19, root_id = 71, branch_id = 83;",
                          "inline constexpr Pose pose_a{ { 0, 6, 0 }, { 2, 9, 0 } };",
                          "inline constexpr Pose pose_b{ { 0, 9, 0 }, { 2, 12, 0 } };")
            self.assertEqual(body(source, "inline ViewportRay actor_ray("), compact("""
                return { { pose.projected.x, pose.projected.y, pose.projected.z + 2 }, { 0, 0, -1 } };
            """))
            require_order(body(source, "inline Snapshot expected_rows("), """
                return { { actor_id, branch_id, pose.local }, { root_id, 0, { 2, 0, 0 } },
                    { branch_id, root_id, { 0, 3, 0 } } };
            """)
            require_order(body(source, "inline std::shared_ptr<const EditorFrame> capture_actor("),
                          "editor.capture({ { actor_id, box }, { root_id, box }, { branch_id, box } })",
                          "actor->second.origin != expected.projected || root->second.origin != Vec3{ 2, 0, 0 } || "
                          "branch->second.origin != Vec3{ 2, 3, 0 }")
            require_order(body(source, "inline std::optional<HierarchySelection> selected_actor("), """
                if (!selection || selection->ids != std::vector<StableId>{ actor_id } ||
                    selection->root.row.id != actor_id || selection->root.row.parent != branch_id ||
                    selection->root.row.depth != 2 ||
                    !images::same_ordered_key(selection->root.row.key, nested::actor) ||
                    !images::same_ordered_key(selection->root.target, nested::actor_local) ||
                    selection->root.explicit_value != expected.local || selection->root.effective != expected.local) {
                    return {};
                }
            """)
            require_order(body(source, "inline bool matches_product("),
                          "data->scene != expected_rows(expected) || data->nodes.size() != 2", """
                const SceneRoles roles{ { actor.binding, root.binding }, data->trees, data->sequences };
                return actor.id == actor_id && root.id == root_id && images::same_roles(roles, nested::authored_roles());
            """)

        self.assert_mutations(
            FIXTURE, check,
            ("pose_b{ { 0, 9, 0 }, { 2, 12, 0 } }", "pose_b{ { 0, 6, 0 }, { 2, 9, 0 } }"),
            ("pose.projected.y, pose.projected.z + 2", "pose.local.y, pose.projected.z + 2"),
            ("{ actor_id, branch_id, pose.local }", "{ actor_id, root_id, pose.local }"),
            ("actor->second.origin != expected.projected ||", ""),
            ("selection->root.row.parent != branch_id ||", ""),
            ("!images::same_ordered_key(selection->root.row.key, nested::actor) ||", ""),
            ("!images::same_ordered_key(selection->root.target, nested::actor_local) ||", ""),
            ("data->scene != expected_rows(expected) ||", ""),
            ("{ actor.binding, root.binding }", "{ root.binding, actor.binding }"),
            ("images::same_roles(roles, nested::authored_roles())", "true"),
        )

    def test_independent_launches_outlive_caller_products_and_reject_foreign_handles(self):
        def check(source):
            require_order(body(source, "inline bool matches_launch("), """
                if (!world || !data || !actor || !root || session.role(fixture::branch_id) ||
                    data->root != fixture::root_id || data->nodes.size() != 2 ||
                    data->scene != fixture::expected_rows(pose) || world->snapshot() != fixture::expected_rows(pose)) {
                    return false;
                }
                const auto leaf = world->find(fixture::actor_id);
                const SceneRoles graph{ { actor->binding, root->binding }, data->trees, data->sequences };
                return leaf.generation && world->alive(leaf) && world->world_position(leaf) == pose.projected &&
                    world->alive(world->find(fixture::branch_id)) && actor->id == fixture::actor_id &&
                    root->id == fixture::root_id && authoring_image_cases::same_roles(graph, nested::authored_roles());
            """)
            require_order(body(source, "inline bool run()"), """
                Standalone fresh;
                Standalone previous;
                {
                    const auto exports = capture_exports();
                    if (!exports || fresh.outcome() || previous.outcome() ||
                        !fresh.start_cooked(exports->edited, RuntimeConfig{}) ||
                        !at_tick_zero(fresh) || fresh.cooked_scene() != exports->edited.get() ||
                        !previous.start_cooked(exports->retained, RuntimeConfig{}) ||
                        !at_tick_zero(previous) || previous.cooked_scene() != exports->retained.get() ||
                    !check_saved_edit(*exports, fresh, previous)) { return false; }
                }
                if (!matches_launch(fresh, fixture::pose_b) || !matches_launch(previous, fixture::pose_a) ||
                    matches_launch(previous, fixture::pose_b) || matches_launch(fresh, fixture::pose_a)) { return false; }
                const auto live = fresh.world()->find(fixture::actor_id);
                const auto old = previous.world()->find(fixture::actor_id);
                if (live.epoch == old.epoch || fresh.world()->alive(old) || previous.world()->alive(live)) {
                    return false;
                }
                previous.stop();
                const bool retained = !previous.world() && !previous.cooked_scene() && fresh.world()->alive(live) &&
                    matches_launch(fresh, fixture::pose_b);
                fresh.stop();
                return retained && !fresh.world() && !fresh.cooked_scene() && !fresh.role(fixture::actor_id);
            """)

        self.assert_mutations(
            CASES, check,
            ("Standalone previous; { const auto exports = capture_exports();",
             "Standalone previous; const auto exports = capture_exports(); {"),
            ("fresh.start_cooked(exports->edited, RuntimeConfig{})", "fresh.start_cooked(exports->retained, RuntimeConfig{})"),
            ("!previous.start_cooked(exports->retained, RuntimeConfig{}) ||", ""),
            ("fresh.cooked_scene() != exports->edited.get() ||", ""),
            ("!matches_launch(previous, fixture::pose_a) ||", ""),
            ("matches_launch(previous, fixture::pose_b) ||", ""),
            ("live.epoch == old.epoch ||", ""),
            ("fresh.world()->alive(old) ||", ""),
            ("|| previous.world()->alive(live)", ""),
            ("world->world_position(leaf) == pose.projected &&", ""),
            ("world->alive(world->find(fixture::branch_id)) &&", ""),
            ("authoring_image_cases::same_roles(graph, nested::authored_roles())", "true"),
            ("fresh.world()->alive(live) && matches_launch(fresh, fixture::pose_b)", "true"),
        )

    def test_each_crossed_ray_is_a_current_miss_that_clears_selection(self):
        def check(source):
            run = body(source, CAPTURE)
            require_order(run, """
                const auto entry_a = request(*editor, *frame_a);
                const auto ray_a = fixture::actor_ray(fixture::pose_a);
                const auto ray_b = fixture::actor_ray(fixture::pose_b);
                if (editor->click(frame_a, ray_a) != ViewportAction::Selected || !fixture::selected_actor(*editor, fixture::pose_a) ||
                    pick_viewport(*frame_a->presentation, frame_a->bounds, frame_a->bounds.epoch, ray_b).status != PickStatus::Miss ||
                    pick_and_cook_entry(*editor, frame_a, ray_b, entry_a) || editor->selection()) { return {}; }
                auto a = pick_and_cook_entry(*editor, frame_a, ray_a, entry_a);
            """, "const auto entry_b = request(*editor, *frame_b);", """
                if (!refused_hit(root_ray, fixture::root_id) || !refused_hit(branch_ray, fixture::branch_id)) {
                    return {};
                }
                if (editor->click(frame_b, ray_b) != ViewportAction::Selected || !fixture::selected_actor(*editor, fixture::pose_b) ||
                    pick_viewport(*frame_b->presentation, frame_b->bounds, frame_b->bounds.epoch, ray_a).status != PickStatus::Miss ||
                    pick_and_cook_entry(*editor, frame_b, ray_a, entry_b) || editor->selection()) { return {}; }
                auto b = pick_and_cook_entry(*editor, frame_b, ray_b, entry_b);
            """)

        wrong_revision = (
            "CookSelection(editor->history(), frame_a->bounds.revision + 1, nested::entry, nested::instance, "
            "nested::root, fixture::root_id, {{nested::root, fixture::root_id}, {nested::actor, fixture::actor_id}})"
        )
        mutations = []
        for pose, other, wrong_request in (("a", "b", wrong_revision), ("b", "a", "entry_a")):
            frame, matching, crossed, entry = f"frame_{pose}", f"ray_{pose}", f"ray_{other}", f"entry_{pose}"
            click = f"editor->click({frame}, {matching}) != ViewportAction::Selected"
            selection = f"!fixture::selected_actor(*editor, fixture::pose_{pose})"
            miss = f"pick_viewport(*{frame}->presentation, {frame}->bounds, {frame}->bounds.epoch, {crossed})"
            cook = f"pick_and_cook_entry(*editor, {frame}, {crossed}, {entry})"
            matched = f"pick_and_cook_entry(*editor, {frame}, {matching}, {entry})"
            mutations.extend((
                (f"{click} ||", ""),
                (f"{click} || {selection} ||", f"{click} ||"),
                (f"{miss}.status != PickStatus::Miss ||", ""),
                (miss, miss.replace(f", {crossed})", f", {matching})")),
                (f"{cook} || editor->selection()", "editor->selection()"),
                (f"{cook} || editor->selection()", cook),
                (cook, matched),
                (cook, f"pick_and_cook_entry(*editor, {frame}, {crossed}, {wrong_request})"),
                (f"auto {pose} = {matched};", f"auto {pose} = {cook};"),
            ))
        self.assert_mutations(CASES, check, *mutations)

    def test_each_launch_has_no_outcome_before_start_and_zero_clock_after(self):
        def check(source):
            self.assertEqual(body(source, "inline bool at_tick_zero("), compact("""
                const auto outcome = session.outcome();
                return outcome && !outcome->scheduled && !outcome->completed && !outcome->outstanding && !outcome->remainder;
            """))
            run = body(source, "inline bool run()")
            require_order(run, """
                if (!exports || fresh.outcome() || previous.outcome() ||
                    !fresh.start_cooked(exports->edited, RuntimeConfig{}) ||
                    !at_tick_zero(fresh) || fresh.cooked_scene() != exports->edited.get() ||
                    !previous.start_cooked(exports->retained, RuntimeConfig{}) ||
                    !at_tick_zero(previous) || previous.cooked_scene() != exports->retained.get() ||
                    !check_saved_edit(*exports, fresh, previous)) { return false; }
            """)
            self.assertNotIn(".advance(", run)

        self.assert_mutations(
            CASES, check,
            ("fresh.outcome() ||", ""),
            ("previous.outcome() ||", ""),
            ("!at_tick_zero(fresh) ||", ""),
            ("!at_tick_zero(previous) ||", ""),
            ("return outcome && !outcome->scheduled", "return !outcome->scheduled"),
            ("!outcome->scheduled &&", ""),
            ("!outcome->completed &&", ""),
            ("!outcome->outstanding &&", ""),
            ("&& !outcome->remainder", ""),
            ("!at_tick_zero(fresh) ||", "!fresh.advance(10) || !at_tick_zero(fresh) ||"),
        )

    def test_saved_b_reopens_into_independent_generic_start_and_rejects_a(self):
        def check(source):
            require_order(body(source, CAPTURE), """
                auto b = pick_and_cook_entry(*editor, frame_b, ray_b, entry_b);
            """, """
                auto saved = encode_authoring(editor->history());
                if (!saved || saved->version != 2) { return {}; }
                return Exports{ std::move(*a), std::move(*b), std::move(*saved), editor->history().retained_field_limit() };
            """)
            self.assertIn(compact('#include "editor_reversed_cases.h"'), source)
            self.assertEqual(body(source, "inline bool check_saved_edit("), compact("""
                const auto reopened = decode_authoring(exports.saved, exports.field_limit);
                if (!reopened || reopened->current().explicit_value(nested::actor_local) != fixture::pose_b.local) {
                    return false;
                }
                const auto &draft = reopened->current();
                Standalone independent;
                if (!independent.start(draft, nested::root, RuntimeConfig{}) || !at_tick_zero(independent) ||
                    !independent.world() || independent.cooked_scene()) {
                    return false;
                }
                const auto rows = independent.world()->snapshot();
                const auto actor = independent.world()->find(fixture::actor_id);
                if (rows != fixture::expected_rows(fixture::pose_b) || !independent.world()->alive(actor) ||
                    independent.world()->world_position(actor) != fixture::pose_b.projected ||
                    !matches_reopened(fresh, draft, rows) || matches_reopened(previous, draft, rows) ||
                    !previous.world() || actor.epoch == fresh.world()->find(fixture::actor_id).epoch ||
                    actor.epoch == previous.world()->find(fixture::actor_id).epoch) {
                    return false;
                }
                if (!editor_reversed_cases::check(exports.saved, exports.field_limit, draft, rows, fresh,
                        at_tick_zero, matches_reopened)) {
                    return false;
                }
                independent.stop();
                return !independent.world();
            """))
            require_order(body(source, "inline bool run()"),
                          "!check_saved_edit(*exports, fresh, previous)) { return false; } }",
                          "!matches_launch(fresh, fixture::pose_b) || !matches_launch(previous, fixture::pose_a)")

        self.assert_mutations(
            CASES, check,
            ("encode_authoring(editor->history())", "nested::author()"),
            ("!saved || saved->version != 2", "!saved"),
            ("std::move(*saved), editor->history().retained_field_limit()", "AuthoringImage{}, 0"),
            ("decode_authoring(exports.saved, exports.field_limit)", "decode_authoring(exports.saved)"),
            ("reopened->current().explicit_value(nested::actor_local) != fixture::pose_b.local", "false"),
            ("!independent.start(draft, nested::root, RuntimeConfig{}) ||",
             "!independent.start_cooked(exports.edited, RuntimeConfig{}) ||"),
            ("!at_tick_zero(independent) ||", ""),
            ("|| independent.cooked_scene()", ""),
            ("const auto rows = independent.world()->snapshot();", "const auto rows = exports.edited.get()->scene;"),
            ("rows != fixture::expected_rows(fixture::pose_b) ||", ""),
            ("independent.world()->world_position(actor) != fixture::pose_b.projected ||", ""),
            ("!matches_reopened(fresh, draft, rows) ||", ""),
            ("matches_reopened(previous, draft, rows) ||", ""),
            ("!matches_reopened(fresh, draft, rows) || matches_reopened(previous, draft, rows)",
             "!matches_reopened(previous, draft, rows) || matches_reopened(fresh, draft, rows)"),
            ("actor.epoch == fresh.world()->find(fixture::actor_id).epoch ||", ""),
            ("actor.epoch == previous.world()->find(fixture::actor_id).epoch", "false"),
            ('#include "editor_reversed_cases.h"', ""),
            ("!editor_reversed_cases::check(exports.saved, exports.field_limit, draft, rows, fresh, "
             "at_tick_zero, matches_reopened)", "false"),
            ("at_tick_zero, matches_reopened)) { return false; }", "at_tick_zero, matches_reopened)) { return true; }"),
            ("exports.field_limit, draft, rows, fresh,", "exports.field_limit, draft, rows, previous,"),
            ("independent.stop();", ""),
            ("!check_saved_edit(*exports, fresh, previous)) { return false; }",
             "!check_saved_edit(*exports, fresh, previous)) { return true; }"),
        )

    def test_reopened_graph_checks_roles_separately_from_equal_rows(self):
        def check(source):
            self.assertEqual(body(source, "inline bool matches_reopened("), compact("""
                const auto *data = session.cooked_scene();
                const auto &source = draft.scene();
                if (!data || !session.world() || !source.roles || data->entry.doc != source.entry.doc ||
                    data->entry.revision != source.entry.revision || data->instance != source.instance ||
                    draft.id(nested::root) != data->root || data->nodes.size() != 2) {
                    return false;
                }
                const SceneRoles graph{ { data->nodes[0].binding, data->nodes[1].binding }, data->trees, data->sequences };
                if (!authoring_image_cases::same_roles(graph, *source.roles)) { return false; }
                for (const auto &node : data->nodes) {
                    const auto member = draft.member(node.id);
                    if (draft.id(node.binding.key) != node.id || !member || member->owner != node.member.owner ||
                        member->placed_root != node.member.placed_root || member->cell != node.member.cell ||
                        member->order != node.member.order) { return false; }
                }
                return data->scene == rows && session.world()->snapshot() == rows;
            """))

        self.assert_mutations(
            CASES, check,
            ("data->entry.revision != source.entry.revision ||", ""),
            ("data->instance != source.instance ||", ""),
            ("draft.id(nested::root) != data->root ||", ""),
            ("{ data->nodes[0].binding, data->nodes[1].binding }", "{ data->nodes[1].binding, data->nodes[0].binding }"),
            ("const SceneRoles graph{ { data->nodes[0].binding, data->nodes[1].binding }, data->trees, data->sequences };",
             "SceneRoles graph{ { data->nodes[0].binding, data->nodes[1].binding }, data->trees, data->sequences };"
             'graph.trees.front().root_task = SceneSequenceId{ "shared" };'),
            ("!authoring_image_cases::same_roles(graph, *source.roles)", "data->scene != rows"),
            ("draft.id(node.binding.key) != node.id ||", ""),
            ("member->owner != node.member.owner ||", ""),
            ("member->placed_root != node.member.placed_root ||", ""),
            ("member->cell != node.member.cell ||", ""),
            ("|| member->order != node.member.order", ""),
            ("data->scene == rows && session.world()->snapshot() == rows", "session.world()->snapshot() == rows"),
        )

        def check_role_links(source):
            require_order(body(source, "inline bool same_roles("),
                          "x.role != y.role || x.behavior_tree != y.behavior_tree) { return false; }",
                          "x.root_task != y.root_task || x.child_ids != y.child_ids || x.override_names != y.override_names",
                          "x.identity != y.identity || x.child_ids != y.child_ids || x.override_names != y.override_names")

        self.assert_mutations(
            NATIVE / "authoring_image_cases.h", check_role_links,
            ("|| x.behavior_tree != y.behavior_tree", ""),
            ("x.root_task != y.root_task ||", ""),
            ("x.identity != y.identity || x.child_ids != y.child_ids", "x.identity != y.identity"),
        )

    def test_reversed_children_change_graph_under_equal_rows_and_independent_owner(self):
        def check(source):
            signature = """inline bool check(const AuthoringImage &saved, std::size_t field_limit, const Draft &original,
                const Snapshot &rows, const Standalone &fresh, bool (&at_tick_zero)(const Standalone &),
                bool (&matches_reopened)(const Standalone &, const Draft &, const Snapshot &))"""
            self.assertEqual(body(source, signature), compact("""
                if (!saved.scene.roles || saved.scene.roles->trees.size() != 1 || !at_tick_zero(fresh) ||
                    rows != fixture::expected_rows(fixture::pose_b) || !matches_reopened(fresh, original, rows)) {
                    return false;
                }
                auto reversed = saved;
                auto &children = reversed.scene.roles->trees.front().child_ids;
                if (children.size() != 2 || children[0] != "right" || children[1] != "left") {
                    return false;
                }
                std::swap(children[0], children[1]);
                const auto history = decode_authoring(reversed, field_limit);
                if (!history || history->current().explicit_value(nested::actor_local) != fixture::pose_b.local) {
                    return false;
                }
                const CookSelection selection(*history, history->revision(), nested::entry, nested::instance,
                    nested::root, fixture::root_id, { { nested::root, fixture::root_id }, { nested::actor, fixture::actor_id } });
                const auto product = cook_entry(*history, selection);
                Standalone alternate;
                if (!product || !alternate.start_cooked(*product, RuntimeConfig{}) || !at_tick_zero(alternate)) {
                    return false;
                }
                const auto *data = alternate.cooked_scene();
                const auto *world = alternate.world();
                if (!data || data != product->get() || data == fresh.cooked_scene() || data->trees.size() != 1 ||
                    data->trees.front().child_ids != children || !world || !fresh.world() ||
                    world->epoch() == fresh.world()->epoch() || data->scene != rows || world->snapshot() != rows) {
                    return false;
                }
                const auto actor = world->find(fixture::actor_id);
                const auto &changed = history->current();
                const bool matched = world->alive(actor) && world->world_position(actor) == fixture::pose_b.projected &&
                    matches_reopened(alternate, changed, rows) && !matches_reopened(alternate, original, rows) &&
                    !matches_reopened(fresh, changed, rows);
                alternate.stop();
                return matched && !alternate.world() && !alternate.cooked_scene() && matches_reopened(fresh, original, rows);
            """))

        self.assert_mutations(
            NATIVE / "editor_reversed_cases.h", check,
            ("|| !matches_reopened(fresh, original, rows)", ""),
            ('children[0] != "right" || children[1] != "left"', 'children[0] == children[1]'),
            ("std::swap(children[0], children[1]);", ""),
            ("decode_authoring(reversed, field_limit)", "decode_authoring(saved, field_limit)"),
            ("CookSelection selection(*history, history->revision(),", "CookSelection selection(*history, history->revision() + 1,"),
            ("!alternate.start_cooked(*product, RuntimeConfig{}) ||", ""),
            ("!at_tick_zero(alternate)", "false"),
            ("data != product->get() ||", ""),
            ("data == fresh.cooked_scene() ||", ""),
            ("data->trees.front().child_ids != children ||", ""),
            ("world->epoch() == fresh.world()->epoch() ||", ""),
            ("data->scene != rows ||", ""),
            ("|| world->snapshot() != rows", ""),
            ("world->world_position(actor) == fixture::pose_b.projected &&", ""),
            ("matches_reopened(alternate, changed, rows) &&", ""),
            ("!matches_reopened(alternate, original, rows) &&", ""),
            ("!matches_reopened(fresh, changed, rows)", "true"),
            ("alternate.stop();", ""),
            ("&& matches_reopened(fresh, original, rows)", ""),
        )

        def check_tree_order(source):
            require_order(body(source, "inline bool same_roles("),
                          "for (std::size_t i = 0; i < a.trees.size(); ++i)",
                          "x.identity != y.identity || x.root_task != y.root_task || x.child_ids != y.child_ids")

        self.assert_mutations(
            NATIVE / "authoring_image_cases.h", check_tree_order,
            ("x.root_task != y.root_task || x.child_ids != y.child_ids", "x.root_task != y.root_task"),
            ("x.root_task != y.root_task || x.child_ids != y.child_ids",
             "x.root_task != y.root_task || x.child_ids.size() != y.child_ids.size()"),
        )

    def test_exported_wrapper_calls_editor_suite_and_propagates_failure(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_editor_cook_cases()"), compact(r"""
                if (!egp::native_world_test::editor_cook_cases::run()) {
                    std::cerr << "native_world editor cook: frame selection or independent launch mismatch\n";
                    return false;
                }
                return true;
            """))

        self.assert_mutations(
            CASES, check,
            ("!egp::native_world_test::editor_cook_cases::run()", "!::run_cooked_scene_cases()"),
            ('mismatch\\n"; return false;', 'mismatch\\n"; return true;'),
        )


if __name__ == "__main__":
    unittest.main()
