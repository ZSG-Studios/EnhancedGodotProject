"""Portable source controls for the editor's scene export association."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
EXPORT = WORLD / "scene_export_entry.h"


class SceneExportEntryTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutated = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutated, source)
                with self.assertRaises(AssertionError):
                    verify(mutated)

    def test_export_uses_one_current_gesture_and_refuses_stale_selection(self):
        def verify(source):
            factory = body(source, "inline std::optional<SceneExportEntry> pick_and_export_entry(")
            self.assertEqual(factory.count("pick_and_cook_entry("), 1)
            require_order(
                factory,
                """const auto &history = editor.history();
                const auto revision = history.revision();
                auto product = pick_and_cook_entry(editor, frame, ray, entry, hit_index);
                if (!product || !product->get()) { return std::nullopt; }""",
                """const auto picked = editor.selection();
                auto hierarchy = editor.hierarchy();
                const auto &draft = history.current();
                const auto &roles = draft.scene().roles;
                const auto &issued = *product->get();
                if (!picked || !hierarchy || hierarchy->revision != revision || history.revision() != revision ||
                    !hierarchy->conflicts.empty() || hierarchy->rows.size() != issued.scene.size() ||
                    !roles || !SceneExportEntry::same_roles(issued, *roles)) { return std::nullopt; }""",
                "return SceneExportEntry({ std::move(*product), revision, draft.revision(), picked->root.row.id, std::move(output) });",
            )

        self.check_mutations(
            EXPORT, verify,
            ("auto product = pick_and_cook_entry(editor, frame, ray, entry, hit_index);",
             "auto product = cook_entry(editor.history(), entry);"),
            ("pick_and_cook_entry(editor, frame, ray, entry, hit_index)",
             "pick_and_cook_entry(editor, frame, ray, entry, 0)"),
            ("if (!product || !product->get()) { return std::nullopt; }",
             "if (!product || !product->get()) { product = pick_and_cook_entry(editor, frame, ray, entry, hit_index); }"),
            ("!picked || !hierarchy", "!hierarchy"),
            ("|| hierarchy->revision != revision", ""),
            ("|| history.revision() != revision", ""),
            ("|| !hierarchy->conflicts.empty()", ""),
            ("|| hierarchy->rows.size() != issued.scene.size()", ""),
            ("|| !SceneExportEntry::same_roles(issued, *roles)", ""),
            ("revision, draft.revision(), picked->root.row.id", "history.revision(), draft.revision(), issued.root"),
        )

        def verify_cook(source):
            require_order(
                body(source, "inline std::optional<CookedScene> pick_and_cook_entry("),
                """const auto action = editor.click(frame, ray, hit_index);
                if (action != ViewportAction::Selected && action != ViewportAction::Unchanged) {
                    return std::nullopt;
                }""",
                "const auto picked = editor.selection(); if (!picked) { return std::nullopt; }",
                "auto product = cook_entry(editor.history(), entry);",
                """if (row.id == data.root || row.membership.placed_root != data.root) { return std::nullopt; }
                for (const auto &node : data.nodes) {
                    const auto &key = node.binding.key;
                    if (node.id == row.id && !(key < row.key) && !(row.key < key)) { return product; }
                }
                return std::nullopt;""",
            )

        self.check_mutations(
            WORLD / "editor_cook_selection.h", verify_cook,
            ("action != ViewportAction::Selected && action != ViewportAction::Unchanged",
             "action == ViewportAction::Cleared"),
            ("if (!picked) { return std::nullopt; }", ""),
            ("&& !(row.key < key)", ""),
        )

        def verify_click(source):
            require_order(
                body(source, "ViewportAction EditorSession::click("),
                "if (playing() || !projection || !frame || frame != displayed) { return ViewportAction::StaleEpoch; }",
                "const auto action = viewport.click(*frame->presentation, frame->bounds, frame->draft_revision, ray, hit_index);",
            )

        self.check_mutations(
            WORLD / "editor_session.cpp", verify_click,
            ("|| frame != displayed", ""),
            ("frame->bounds, frame->draft_revision, ray", "frame->bounds, author.current().revision(), ray"),
        )

    def test_all_activation_rows_retain_resolved_keys_pins_and_labels(self):
        def verify(source):
            require_order(
                body(source, "inline std::optional<SceneExportEntry> pick_and_export_entry("),
                "auto &rows = hierarchy->rows;",
                "std::sort(rows.begin(), rows.end(), [](const HierarchyRow &a, const HierarchyRow &b) { return a.id < b.id; });",
                "std::vector<SceneExportRow> output; output.reserve(rows.size());",
                """for (std::size_t i = 0; i < rows.size(); ++i) {
                    auto &row = rows[i];
                    const auto &record = issued.scene[i];
                    if (row.id != record.id || row.parent != record.parent || row.key.scene != issued.instance ||
                        draft.id(row.key) != row.id) { return std::nullopt; }
                    output.push_back({ row.id, std::move(row.key), row.pin, std::move(row.label) });
                }
                return SceneExportEntry({ std::move(*product), revision, draft.revision(), picked->root.row.id, std::move(output) });""",
            )

        self.check_mutations(
            EXPORT, verify,
            ("return a.id < b.id;", "return a.label < b.label;"),
            ("std::size_t i = 0; i < rows.size();", "std::size_t i = 1; i < rows.size();"),
            ("row.id != record.id ||", ""),
            ("|| row.parent != record.parent", ""),
            ("|| row.key.scene != issued.instance", ""),
            ("|| draft.id(row.key) != row.id", ""),
            ("output.push_back({ row.id, std::move(row.key), row.pin, std::move(row.label) });",
             "if (!row.label.empty()) { output.push_back({ row.id, std::move(row.key), row.pin, std::move(row.label) }); }"),
            ("row.pin, std::move(row.label)", "row.pin, {}"),
        )

        def verify_projection(source):
            require_order(
                body(source, "std::shared_ptr<const Hierarchy> project("),
                "const Definition &definition = *catalog.at(branch.definition);",
                "for (const Node &node : definition.nodes) { Key key{ scene.instance, branch.path, node.id };",
                "const auto id = draft.id(key);",
                "children[parent].push_back({ *id, parent, 0, std::move(key), definition.pin, node.label, *member, node.local });",
                "pending.push_back({ place.source.doc, branch.path, anchor }); pending.back().path.push_back(place.id);",
            )

        self.check_mutations(
            WORLD / "inspector.cpp", verify_projection,
            ("definition.pin, node.label", "scene.entry, node.label"),
            ("definition.pin, node.label", "definition.pin, {}"),
            ("pending.back().path.push_back(place.id);", ""),
        )

    def test_entry_exposes_immutable_identity_and_requires_ordered_roles_and_tasks(self):
        def verify(source):
            require_order(
                body(source, "class SceneExportEntry"),
                "[[nodiscard]] const Data *get() const noexcept { return data.get(); }",
                "[[nodiscard]] bool matches(const CookedScene &candidate, const SceneRoles &expected) const",
                "private:",
                """friend std::optional<SceneExportEntry> pick_and_export_entry(EditorSession &,
                        const std::shared_ptr<const EditorFrame> &, ViewportRay, const CookSelection &, std::size_t);""",
                "std::shared_ptr<const Data> data;",
                "explicit SceneExportEntry(Data value) : data(std::make_shared<const Data>(std::move(value))) {}",
            )
            self.assertEqual(body(source, "bool matches("), compact("""
                const auto *issued = candidate.get();
                return data && issued && data->product.get() == issued && same_roles(*issued, expected);
            """))
            self.assertEqual(body(source, "static bool same_roles("), compact("""
                const auto same_node = [](const CookedNode &node, const SceneNodeBinding &b) {
                    const auto &a = node.binding;
                    return !(a.key < b.key) && !(b.key < a.key) && a.identity == b.identity &&
                           a.role == b.role && a.behavior_tree == b.behavior_tree;
                };
                const auto same_task = [](const auto &a, const auto &b) {
                    return a.identity == b.identity && a.child_ids == b.child_ids && a.override_names == b.override_names;
                };
                const auto same_tree = [&](const SceneTree &a, const SceneTree &b) {
                    return a.root_task == b.root_task && same_task(a, b);
                };
                return std::equal(product.nodes.begin(), product.nodes.end(), expected.nodes.begin(), expected.nodes.end(), same_node) &&
                       std::equal(product.trees.begin(), product.trees.end(), expected.trees.begin(), expected.trees.end(), same_tree) &&
                       std::equal(product.sequences.begin(), product.sequences.end(), expected.sequences.begin(), expected.sequences.end(), same_task);
            """))

        self.check_mutations(
            EXPORT, verify,
            ("const Data *get() const noexcept", "Data *get() const noexcept"),
            ("private:", "public:"),
            ("std::shared_ptr<const Data> data;", "std::shared_ptr<Data> data;"),
            ("std::make_shared<const Data>", "std::make_shared<Data>"),
            ("data->product.get() == issued", "data->product.get()->root == issued->root"),
            ("same_roles(*issued, expected)", "true"),
            ("&& !(b.key < a.key)", ""),
            ("&& a.behavior_tree == b.behavior_tree", ""),
            ("a.child_ids == b.child_ids", "std::is_permutation(a.child_ids.begin(), a.child_ids.end(), b.child_ids.begin(), b.child_ids.end())"),
            ("&& a.override_names == b.override_names", ""),
            ("a.root_task == b.root_task && same_task(a, b)", "same_task(a, b)"),
            ("product.trees.end(), expected.trees.begin(), expected.trees.end(), same_tree",
             "product.trees.end(), expected.trees.begin(), same_tree"),
            ("&& std::equal(product.sequences.begin(), product.sequences.end(), expected.sequences.begin(), expected.sequences.end(), same_task)", ""),
        )


if __name__ == "__main__":
    unittest.main()
