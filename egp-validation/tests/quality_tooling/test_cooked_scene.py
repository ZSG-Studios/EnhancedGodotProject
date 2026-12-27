"""Structural controls for the in-memory cooked entry producer, without running C++."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
ENTRY = "inline std::optional<CookedScene> cook_entry("


class CookedSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (WORLD / "cooked_scene.h").read_text(encoding="utf-8")

    def controls(self, check, *changes):
        check(compact(self.source))
        for old, new in changes:
            with self.subTest(remove=old, substitute=new):
                self.assertEqual(self.source.count(old), 1)
                changed = self.source.replace(old, new, 1)
                with self.assertRaises(AssertionError):
                    check(compact(changed))

    def test_owner_and_revision_at_selection_and_use(self):
        def check(source):
            selection = body(source.rsplit(compact("class CookSelection;"), 1)[-1], "class CookSelection")
            require_order(selection,
                          "owner(history.revision() == expected_revision ? history.identity : nullptr),"
                          "revision(expected_revision)")
            self.assertEqual(body(source, "bool current(const History &history) const"),
                             compact("return owner == history.identity && revision == history.revision();"))
            self.assertTrue(body(source, ENTRY).startswith(compact("""
                if (!selection.current(history)) { return std::nullopt; }
                const Draft &draft = history.current();
            """)))

        self.controls(check,
                      ("history.revision() == expected_revision", "true"),
                      ("owner == history.identity", "true"),
                      ("revision == history.revision()", "revision == history.current().revision()"),
                      ("!selection.current(history)", "false"))

    def test_expected_entry_and_conflict_gate(self):
        header = compact((WORLD / "documents.h").read_text(encoding="utf-8"))
        impl = compact((WORLD / "documents.cpp").read_text(encoding="utf-8"))
        self.assertEqual(body(header, "bool ready_for_activation() const"),
                         compact("return valid && unresolved.empty();"))
        self.assertEqual(body(impl, "Draft::activation_snapshot() const"),
                         compact("if (!ready_for_activation()) { return std::nullopt; } return records;"))

        def check(source):
            require_order(body(source, ENTRY), """
                const Scene &source = draft.scene();
                if (!source.roles || source.entry.doc != selection.entry.doc ||
                    source.entry.revision != selection.entry.revision ||
                    source.instance != selection.instance || source.roles->nodes.size() != selection.assigned.size()) {
                    return std::nullopt;
                }
                auto snapshot = draft.activation_snapshot();
                if (!snapshot) { return std::nullopt; }
            """, "for (const auto &binding : roles.nodes)")

        self.controls(check,
                      ("!source.roles", "false"),
                      ("source.entry.doc != selection.entry.doc", "false"),
                      ("source.entry.revision != selection.entry.revision", "false"),
                      ("source.instance != selection.instance", "false"),
                      ("!= selection.assigned.size()", "> selection.assigned.size()"),
                      ("draft.activation_snapshot()", "std::optional<Snapshot>(Snapshot{})"),
                      ("if (!snapshot)", "if (false)"))

    def test_independent_assignment_and_placement(self):
        def check(source):
            require_order(source, "root_id(stable_root), assigned(std::move(bindings))",
                          "std::map<Key, StableId> assigned;")
            loop = body(body(source, ENTRY), "for (const auto &binding : roles.nodes)")
            require_order(loop, """
                const auto expected = selection.assigned.find(binding.key);
                const auto id = draft.id(binding.key);
                if (!id || expected == selection.assigned.end() || expected->second != *id) {
                    return std::nullopt;
                }
                const auto member = draft.member(*id);
                const auto row = std::lower_bound(snapshot->begin(), snapshot->end(), *id,
                    [](const Record &record, StableId value) { return record.id < value; });
                if (!member || member->owner != source.instance || member->placed_root != selection.root_id ||
                    row == snapshot->end() || row->id != *id) { return std::nullopt; }
                if (binding.role == SceneNodeRole::scene_root &&
                    (*id != selection.root_id || row->parent || binding.key < selection.root ||
                     selection.root < binding.key)) { return std::nullopt; }
                nodes.push_back({ binding, *id, *member });
            """)

        self.controls(check,
                      ("assigned(std::move(bindings))", "assigned()"),
                      ("assigned.find(binding.key)", "assigned.find(selection.root)"),
                      ("draft.id(binding.key)", "draft.id(selection.root)"),
                      ("expected->second != *id", "*id != *id"),
                      ("member->owner != source.instance", "false"),
                      ("member->placed_root != selection.root_id", "false"),
                      ("row->id != *id", "false"),
                      ("*id != selection.root_id", "false"),
                      ("row->parent", "false"),
                      ("binding.key < selection.root", "false"),
                      ("selection.root < binding.key", "false"))

    def test_borrow_requires_retained_product_across_start(self):
        def check(source):
            self.assertEqual(body(source, "const Data *get() const noexcept"), compact("return data.get();"))
            require_order(source, "std::shared_ptr<const Data> data;")

        self.controls(check, ("return data.get();", "return nullptr;"))

        startup = (WORLD / "standalone.cpp").read_text(encoding="utf-8")
        fixture = Path(__file__).resolve().parents[1] / "native_world/cooked_start_cases.h"
        cases = fixture.read_text(encoding="utf-8")

        def handoff(consumer, tests):
            signature = (
                "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config, "
                "PlayerOps ops, const terrain::GeneratorBinding *destination)"
            )
            start = body(compact(consumer), signature)
            require_order(start,
                          "if (running() || !config.scene.empty() || !product.get()) { return false; }",
                          "auto candidate = product; const auto &data = *candidate.get();",
                          "config.scene = data.scene;",
                          "const bool started = destination ? runtime.start_bound(std::move(config), *destination) "
                          ": runtime.start(std::move(config)); if (!started) { return false; }",
                          "cooked.emplace(std::move(candidate)); return true;")
            self.assertEqual(start.count("runtime.start("), 1)
            self.assertEqual(start.count("runtime.start_bound("), 1)
            self.assertNotIn("snapshot(", start)
            require_order(body(compact(tests), "inline bool check_independent_sessions()"),
                          "{ auto cooked = cook_v2_fixture();",
                          "const auto destination = std::move(*cooked);",
                          "if (!cooked || cooked->get() || !destination.get() || !closed(refused) ||"
                          "refused.start_cooked(*cooked, config_for(1)) || !closed(refused) || refused.advance(10))"
                          "{ return false; }",
                          "if (!serial.start_cooked(destination, config_for(1)) ||"
                          "!parallel.start_cooked(destination, config_for(2))) { return false; }",
                          "} } const auto first = initial_members(serial);",
                          "if (!first || !second || !roles_visible(serial) || !roles_visible(parallel) ||")

        handoff(startup, cases)
        for original, replacement in (
            ("auto candidate = product;", "const auto &candidate = product;"),
            ("std::move(config), *destination", "std::move(config), terrain::current_identity()"),
            ("destination ? runtime.start_bound", "true ? runtime.start_bound"),
            ("if (!started) {", "if (!started && !runtime.start(std::move(config))) {"),
            ("config.scene = data.scene;", "config.scene = data.scene; auto copy = runtime.world()->snapshot();"),
        ):
            self.assertEqual(startup.count(original), 1)
            with self.subTest(changed=original), self.assertRaises(AssertionError):
                handoff(startup.replace(original, replacement, 1), cases)
        with self.assertRaises(AssertionError):
            handoff(startup, cases.replace("std::move(*cooked)", "*cooked"))
        with self.assertRaises(AssertionError):
            handoff(startup, cases.replace("cooked->get() || !destination.get()", "!destination.get()"))

    def test_owned_full_snapshot_and_role_graph(self):
        def check(source):
            require_order(source, "SceneNodeBinding binding; StableId id; Member member;",
                          "Snapshot scene; std::vector<CookedNode> nodes; std::vector<SceneTree> trees;"
                          "std::vector<SceneSequence> sequences;",
                          "data(std::make_shared<const Data>(std::move(value)))",
                          "std::shared_ptr<const Data> data;")
            entry = body(source, ENTRY)
            # Only the activation result, presence guard, read-only row lookup and final move use snapshot.
            self.assertEqual(entry.count("snapshot"), 7)
            self.assertTrue(entry.endswith(compact("""
                nodes.push_back({ binding, *id, *member });
                }
                return CookedScene({ source.entry, source.instance, selection.root_id,
                    std::move(*snapshot), std::move(nodes), roles.trees, roles.sequences });
            """)))

        self.controls(check,
                      ("Snapshot scene;", "const Snapshot &scene;"),
                      ("SceneNodeBinding binding;", "const SceneNodeBinding &binding;"),
                      ("std::shared_ptr<const Data>", "std::shared_ptr<Data>"),
                      ("nodes.reserve(roles.nodes.size());", "snapshot->resize(roles.nodes.size());"),
                      ("std::move(*snapshot)", "Snapshot{}"),
                      ("roles.trees, roles.sequences", "roles.trees, {}"))


if __name__ == "__main__":
    unittest.main()
