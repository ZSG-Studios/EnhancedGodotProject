"""Source-only controls for the synchronous editor pick and cook boundary."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class EditorCookSelectionTests(unittest.TestCase):
    def check_mutations(self, filename, verify, *mutations):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        verify(source)
        for old, new in mutations:
            with self.subTest(file=filename, change=old):
                self.assertEqual(source.count(compact(old)), 1)
                changed = source.replace(compact(old), compact(new))
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_only_the_displayed_frame_reaches_the_requested_hit(self):
        def verify(source):
            click = body(source, "ViewportAction EditorSession::click(")
            self.assertTrue(click.startswith(compact("""
                if (playing() || !projection || !frame || frame != displayed) {
                    return ViewportAction::StaleEpoch;
                }
                ViewportController viewport(*projection, author, tree);
                const auto action = viewport.click(*frame->presentation, frame->bounds,
                    frame->draft_revision, ray, hit_index);
            """)))
            self.assertTrue(click.endswith(compact("return action;")))
            self.assertEqual(click.count("return"), 2)

        self.check_mutations("editor_session.cpp", verify,
                             ("frame != displayed", "frame->bounds.revision != displayed->bounds.revision"),
                             ("frame->draft_revision, ray, hit_index", "frame->draft_revision, ray, 0"))

    def test_stale_invalid_and_both_miss_paths(self):
        def verify(source):
            click = body(source, "ViewportAction ViewportController::click(")
            stale = "if (const auto reason = stale()) { return *reason; }"
            require_order(click, """
                if (!frame.epoch || frame.epoch != world.epoch() || bounds.epoch != frame.epoch) {
                    return ViewportAction::StaleEpoch;
                }
                if (draft_revision != history.current().revision()) { return ViewportAction::StaleDraft; }
                if (bounds.revision != history.revision()) { return ViewportAction::StaleHistory; }
            """, stale, """
                const auto pick = pick_viewport(frame, bounds, world.epoch(), ray);
                if (pick.status == PickStatus::StaleEpoch) { return ViewportAction::StaleEpoch; }
                const bool miss = pick.status == PickStatus::Miss;
                if (miss ? hit_index != 0 : (pick.status != PickStatus::Hit || hit_index >= pick.hits.size())) {
                    return ViewportAction::InvalidPick;
                }
            """, "if (tree->revision != pick.revision) { return ViewportAction::StaleHistory; }",
                          "if (!miss) { id = pick.hits[hit_index].id;",
                          "history.current().id(row->key) != id || !world.alive(world.find(id))")
            # An empty miss and a repeated hit can both return Unchanged.
            tail = compact("const auto selected = hierarchy.selection();" + stale + """
                if (miss) {
                    if (!selected) { return ViewportAction::Unchanged; }
                    hierarchy.clear();
                    return ViewportAction::Cleared;
                }
                if (selected && selected->root.row.id == id) { return ViewportAction::Unchanged; }
                if (!hierarchy.select(pick.revision, id)) { return stale().value_or(ViewportAction::Unmapped); }
                return ViewportAction::Selected;
            """)
            self.assertTrue(click.endswith(tail))
            self.assertEqual(click.count("ViewportAction::Unchanged"), 2)

        self.check_mutations("viewport_controller.cpp", verify,
                             ("bounds.revision != history.revision()", "false"),
                             ("draft_revision != history.current().revision()", "false"),
                             ("hierarchy.clear(); return ViewportAction::Cleared;", "return ViewportAction::Unchanged;"),
                             ("hit_index >= pick.hits.size()", "false"))

    def test_one_click_one_product_full_leaf_identity(self):
        def verify(source):
            gesture = body(source, "pick_and_cook_entry(")
            self.assertEqual(gesture, compact("""
                const auto action = editor.click(frame, ray, hit_index);
                if (action != ViewportAction::Selected && action != ViewportAction::Unchanged) {
                    return std::nullopt;
                }
                const auto picked = editor.selection();
                if (!picked) { return std::nullopt; }
                auto product = cook_entry(editor.history(), entry);
                if (!product || !product->get()) { return std::nullopt; }
                const auto &data = *product->get();
                const auto &row = picked->root.row;
                if (row.id == data.root || row.membership.placed_root != data.root) {
                    return std::nullopt;
                }
                for (const auto &node : data.nodes) {
                    const auto &key = node.binding.key;
                    if (node.id == row.id && !(key < row.key) && !(row.key < key)) {
                        return product;
                    }
                }
                return std::nullopt;
            """))

        self.check_mutations("editor_cook_selection.h", verify,
                             ("editor.click(frame, ray, hit_index)", "editor.click(frame, ray, 0)"),
                             ("action != ViewportAction::Unchanged", "action != ViewportAction::Cleared"),
                             ("const auto action = editor.click(frame, ray, hit_index);",
                              "const auto previous = editor.selection(); const auto action = editor.click(frame, ray, hit_index);"),
                             ("const auto picked = editor.selection();", "const auto picked = previous_selection;"),
                             ("if (!picked) { return std::nullopt; }", ""),
                             ("node.id == row.id &&", ""),
                             ("row.id == data.root ||", ""),
                             ("row.membership.placed_root != data.root", "false"),
                             ("!(key < row.key) && !(row.key < key)", "key.object == row.key.object"),
                             ("return product;", "return cook_entry(editor.history(), entry);"))

    def test_history_owner_cursor_and_assigned_root(self):
        def verify(source):
            require_order(source, "owner(history.revision() == expected_revision ? history.identity : nullptr)",
                          "return owner == history.identity && revision == history.revision();")
            cook = body(source, "inline std::optional<CookedScene> cook_entry(")
            require_order(cook, "if (!selection.current(history)) { return std::nullopt; }",
                          "const Draft &draft = history.current();",
                          "source.roles->nodes.size() != selection.assigned.size()",
                          "selection.assigned.find(binding.key)", "expected->second != *id",
                          "member->placed_root != selection.root_id",
                          "binding.role == SceneNodeRole::scene_root && (*id != selection.root_id || row->parent ||",
                          "binding.key < selection.root || selection.root < binding.key",
                          "return CookedScene({source.entry, source.instance, selection.root_id,")

        self.check_mutations("cooked_scene.h", verify,
                             ("owner == history.identity &&", ""),
                             ("revision == history.revision();", "true;"),
                             ("*id != selection.root_id ||", ""))

    def test_consumer_retains_the_supplied_product(self):
        def verify(source):
            start = body(source, "bool Standalone::start_cooked(")
            self.assertNotIn("cook_entry(", start)
            require_order(start, "auto candidate = product;", "const auto &data = *candidate.get();",
                          "config.scene = data.scene;",
                          "const bool started = destination ? runtime.start_bound(std::move(config), *destination) "
                          ": runtime.start(std::move(config)); if (!started) { return false; }",
                          "cooked.emplace(std::move(candidate)); return true;")
            plain = body(source, "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config)")
            self.assertEqual(plain, compact("return start_cooked(product, std::move(config), {});"))

        self.check_mutations("standalone.cpp", verify,
                             ("auto candidate = product;", "auto candidate = previous;"),
                             ("config.scene = data.scene;", "config.scene = cook_entry(history, entry)->get()->scene;"),
                             ("return start_cooked(product, std::move(config), {});",
                              "return start_cooked(product, std::move(config), {}, &destination);"))


if __name__ == "__main__":
    unittest.main()
