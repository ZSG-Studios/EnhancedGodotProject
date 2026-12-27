"""Portable source controls for explicit authored behavior targets."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
TARGET = WORLD / "behavior_target.h"


class BehaviorTargetTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_cook_requires_current_history_and_same_selection(self):
        def verify_target(source):
            factory = body(source, "inline std::optional<BehaviorLaunch> cook_behavior(")
            self.assertEqual(factory.count("cook_entry("), 1)
            self.assertTrue(factory.startswith(compact("""
                auto product = cook_entry(history, selection);
                if (!product || bindings.empty() || bindings.size() > product->get()->nodes.size()) {
                    return std::nullopt;
                }
                const auto &data = *product->get();
                const auto &draft = history.current();
            """)))

        self.check_mutations(
            TARGET, verify_target,
            ("cook_entry(history, selection)", "cook_entry(history, CookSelection{})"),
            ("!product || bindings.empty()", "bindings.empty()"),
            ("|| bindings.size() > product->get()->nodes.size()", ""),
            ("const auto &draft = history.current();", "const auto &draft = unrelated.current();"),
        )

        def verify_cook(source):
            require_order(
                source,
                "class CookSelection {",
                "owner(history.revision() == expected_revision ? history.identity : nullptr),",
                "revision(expected_revision),",
            )
            self.assertEqual(body(source, "bool current(const History &history) const"),
                             compact("return owner == history.identity && revision == history.revision();"))
            require_order(
                body(source, "inline std::optional<CookedScene> cook_entry("),
                "if (!selection.current(history)) { return std::nullopt; }",
                """const Draft &draft = history.current();
                const Scene &source = draft.scene();
                if (!source.roles || source.entry.doc != selection.entry.doc ||
                    source.entry.revision != selection.entry.revision || source.instance != selection.instance ||
                    source.roles->nodes.size() != selection.assigned.size()) { return std::nullopt; }""",
                """const auto expected = selection.assigned.find(binding.key);
                const auto id = draft.id(binding.key);
                if (!id || expected == selection.assigned.end() || expected->second != *id) {
                    return std::nullopt;
                }""",
            )

        self.check_mutations(
            WORLD / "cooked_scene.h", verify_cook,
            ("owner(history.revision() == expected_revision ? history.identity : nullptr)", "owner(history.identity)"),
            ("owner == history.identity && revision == history.revision()", "revision == history.revision()"),
            ("&& revision == history.revision()", ""),
            ("if (!selection.current(history)) { return std::nullopt; }", ""),
            ("|| source.entry.revision != selection.entry.revision", ""),
            ("|| source.roles->nodes.size() != selection.assigned.size()", ""),
            ("|| expected->second != *id", ""),
        )

    def test_each_cooked_player_consumes_one_exact_binding_and_budget(self):
        def verify(source):
            require_order(
                body(source, "inline std::optional<BehaviorLaunch> cook_behavior("),
                "if (!product || bindings.empty() || bindings.size() > product->get()->nodes.size()) { return std::nullopt; }",
                """std::map<Key, const BehaviorBinding *> by_actor;
                for (const auto &binding : bindings) {
                    if (!binding.budget || binding.budget > BehaviorSequence::max_visits ||
                        !by_actor.emplace(binding.actor, &binding).second) { return std::nullopt; }
                }
                std::vector<SequenceLimit> limits;
                limits.reserve(bindings.size());
                for (const auto &node : data.nodes) {
                    if (node.binding.role != SceneNodeRole::behavior_player) { continue; }
                    const auto found = by_actor.find(node.binding.key);
                    if (found == by_actor.end() || found->second->expected_actor != node.id ||
                        !node.binding.behavior_tree || !(*node.binding.behavior_tree == found->second->tree)) {
                        return std::nullopt;
                    }
                    const auto &binding = *found->second;""",
                """limits.push_back({ node.id, binding.budget, target });
                    by_actor.erase(found);
                }
                if (!by_actor.empty()) { return std::nullopt; }
                return BehaviorLaunch(std::move(*product), std::move(limits));""",
            )

        self.check_mutations(
            TARGET, verify,
            ("|| bindings.empty()", ""),
            ("!binding.budget ||", ""),
            ("binding.budget > BehaviorSequence::max_visits", "binding.budget >= BehaviorSequence::max_visits"),
            ("!by_actor.emplace(binding.actor, &binding).second", "(by_actor.emplace(binding.actor, &binding), false)"),
            ("for (const auto &node : data.nodes)", "for (const auto &node : data.nodes | std::views::take(1))"),
            ("node.binding.role != SceneNodeRole::behavior_player", "node.binding.role == SceneNodeRole::behavior_player"),
            ("by_actor.find(node.binding.key)", "by_actor.begin()"),
            ("|| found->second->expected_actor != node.id", ""),
            ("|| !(*node.binding.behavior_tree == found->second->tree)", ""),
            ("limits.push_back({ node.id, binding.budget, target });", "limits.push_back({ node.id, 1, target });"),
            ("by_actor.erase(found);", ""),
            ("if (!by_actor.empty()) { return std::nullopt; }", ""),
        )

    def test_optional_target_matches_key_id_and_active_membership_without_fallback(self):
        def verify(source):
            self.assertEqual(body(source, "struct TargetField"), compact("Key key; StableId expected;"))
            self.assertEqual(body(source, "struct BehaviorBinding"), compact("""
                Key actor;
                StableId expected_actor;
                SceneTreeId tree;
                std::size_t budget;
                std::optional<TargetField> target{};
            """))
            require_order(
                body(source, "inline std::optional<BehaviorLaunch> cook_behavior("),
                """const auto &binding = *found->second;
                std::optional<StableId> target;
                if (binding.target) {
                    target = draft.id(binding.target->key);
                    if (!target || *target != binding.target->expected) { return std::nullopt; }
                    const auto member = draft.member(*target);
                    const auto row = std::lower_bound(data.scene.begin(), data.scene.end(), *target,
                        [](const Record &record, StableId id) { return record.id < id; });
                    if (!member || member->owner != data.instance || member->placed_root != data.root ||
                        row == data.scene.end() || row->id != *target) { return std::nullopt; }
                }
                limits.push_back({ node.id, binding.budget, target });""",
            )

        self.check_mutations(
            TARGET, verify,
            ("std::optional<TargetField> target{};", "TargetField target;"),
            ("std::optional<StableId> target;", "std::optional<StableId> target = data.root;"),
            ("if (binding.target) {", "if (true) {"),
            ("draft.id(binding.target->key)", "binding.target->expected"),
            ("draft.id(binding.target->key)", "draft.id(binding.actor)"),
            ("|| *target != binding.target->expected", ""),
            ("if (!target || *target != binding.target->expected) { return std::nullopt; }",
             "if (!target || *target != binding.target->expected) { target = data.root; }"),
            ("|| member->owner != data.instance", ""),
            ("|| member->placed_root != data.root", ""),
            ("|| row == data.scene.end()", ""),
            ("|| row->id != *target", ""),
            ("limits.push_back({ node.id, binding.budget, target });",
             "limits.push_back({ node.id, binding.budget, target.value_or(data.root) });"),
        )

    def test_launch_owns_paired_scene_and_limits_and_uses_sequence_opt_in(self):
        def verify(source):
            launch = body(source, "class BehaviorLaunch")
            public, separator, private = launch.partition("private:")
            self.assertEqual(separator, "private:")
            self.assertEqual(body(public, "const CookedScene &product() const"), "returnscene;")
            self.assertEqual(body(public, "const std::vector<SequenceLimit> &limits() const"), "returnplayers;")
            self.assertEqual(body(public, "bool start(Standalone &session, RuntimeConfig config) const"),
                             compact("return session.start_cooked_with_sequences(scene, std::move(config), players);"))
            require_order(
                private,
                """friend std::optional<BehaviorLaunch> cook_behavior(const History &, const CookSelection &,
                    const std::vector<BehaviorBinding> &);""",
                """BehaviorLaunch(CookedScene cooked, std::vector<SequenceLimit> resolved) :
                    scene(std::move(cooked)), players(std::move(resolved)) {}
                CookedScene scene;
                std::vector<SequenceLimit> players;""",
            )
            self.assertTrue(body(source, "inline std::optional<BehaviorLaunch> cook_behavior(").endswith(
                compact("return BehaviorLaunch(std::move(*product), std::move(limits));")
            ))

        self.check_mutations(
            TARGET, verify,
            ("CookedScene scene;", "const CookedScene &scene;"),
            ("std::vector<SequenceLimit> players;", "const std::vector<SequenceLimit> &players;"),
            ("start_cooked_with_sequences(scene, std::move(config), players)", "start_cooked(scene, std::move(config))"),
            ("start_cooked_with_sequences(scene, std::move(config), players)", "start_cooked_with_sequences(scene, std::move(config), {})"),
            ("return BehaviorLaunch(std::move(*product), std::move(limits));",
             "return BehaviorLaunch(std::move(*product), {});"),
        )


if __name__ == "__main__":
    unittest.main()
