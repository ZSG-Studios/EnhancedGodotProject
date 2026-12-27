"""Source controls for staging a local authored Character replacement."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
STAGE = "stage_behavior_replacement("
PROPOSAL = "Proposal begin_proposal("
VALIDATE = "bool validate(Proposal &result)"
COMMIT = "bool History::commit_bound_scene("


def read(name):
    return compact((WORLD / name).read_text(encoding="utf-8"))


class CharacterRoleEditTests(unittest.TestCase):
    def rejects(self, source, check, mutations):
        check(source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                original = compact(before)
                self.assertEqual(source.count(original), 1)
                replacement = compact(after)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_staging_requires_current_leaf_and_exact_explicit_roles(self):
        declaration = """std::optional<SceneCandidate> stage_behavior_replacement(History &history,
            std::uint64_t expected, StableId selected, const Key &prior, const Node &replacement,
            const SceneRoles &roles, StableId reserved_through = 0);"""
        self.assertIn(compact(declaration), read("scene_operations.h"))

        def check(source):
            prefix, marker, _ = source.partition(compact("Proposal result = begin_proposal("))
            self.assertTrue(marker)
            self.assertEqual(prefix, compact("""
                const Draft &draft = history.current();
                const Scene &source = draft.scene();
                if (expected != history.revision() || expected == UINT64_MAX || draft.revision() == UINT64_MAX ||
                        source.entry.revision == UINT64_MAX || source.roles || source.definitions.size() != 1 ||
                        !source.definitions.front().placements.empty() || !selected || !prior.path.empty() ||
                        draft.id(prior) != selected || !replacement.parent || roles.nodes.size() != 2) {
                    return {};
                }
                if (draft.explicit_value(local_target(prior)) || draft.authored_fields(prior)) { return {}; }
                const auto tree = Inspector(history).hierarchy();
                if (!tree || !tree->conflicts.empty()) { return {}; }
                const Key player{ source.instance, {}, *replacement.parent };
                const Key created{ source.instance, {}, replacement.id };
                const auto parent = draft.id(player);
                if (!parent || *parent == selected || !draft.member(selected) || !draft.member(*parent)) { return {}; }
                for (const auto &row : tree->rows) {
                    if (row.key.object >= replacement.id || row.parent != (row.id == *parent ? 0 : *parent)) {
                        return {};
                    }
                }
                for (const auto &binding : roles.nodes) {
                    const Key &required = binding.role == SceneNodeRole::scene_root ? player : created;
                    if ((binding.role != SceneNodeRole::scene_root && binding.role != SceneNodeRole::behavior_player) ||
                            binding.key < required || required < binding.key) {
                        return {};
                    }
                }
            """))

        self.rejects(body(read("scene_operations.cpp"), STAGE), check, (
            ("expected != history.revision() ||", ""),
            ("source.roles ||", ""),
            ("!source.definitions.front().placements.empty() ||", ""),
            ("!prior.path.empty() ||", ""),
            ("draft.id(prior) != selected", "prior.object != replacement.id"),
            ("|| draft.authored_fields(prior)", ""),
            ("draft.explicit_value(local_target(prior)) ||", ""),
            ("|| !tree->conflicts.empty()", ""),
            ("|| !draft.member(*parent)", ""),
            ("|| !draft.member(selected)", ""),
            ("row.key.object >= replacement.id", "row.key.object > replacement.id"),
            ("|| row.parent != (row.id == *parent ? 0 : *parent)", ""),
            ("binding.role != SceneNodeRole::scene_root && binding.role != SceneNodeRole::behavior_player", "false"),
            ("binding.key < required || required < binding.key", "binding.key.object != required.object"),
        ))

    def test_staging_only_builds_and_validates_one_private_candidate(self):
        scene = read("scene_operations.cpp")

        def check(source):
            _, marker, proposal = source.partition(compact("Proposal result = begin_proposal("))
            self.assertTrue(marker)
            self.assertEqual(proposal, compact("""
                history, tree->rows, selected, reserved_through);
                auto &entry = result.scene.definitions.front();
                ++result.scene.entry.revision;
                entry.pin = result.scene.entry;
                std::erase_if(entry.nodes, [&](const Node &node) { return node.id == prior.object; });
                entry.nodes.push_back(replacement);
                result.scene.roles = roles;
                result.ids.erase(prior);
                result.ids.emplace(created, 0);
                if (!validate(result)) { return {}; }
                const StableId after = result.ids.at(created);
                return SceneStager::finish(history, std::move(result.scene), std::move(result.ids),
                        std::move(result.overrides), result.high_water, std::move(result.records), selected, after);
            """))

        self.rejects(body(scene, STAGE), check, (
            ("entry.pin = result.scene.entry;", ""),
            ("node.id == prior.object", "node.id != prior.object"),
            ("result.scene.roles = roles;", ""),
            ("result.ids.erase(prior);", ""),
            ("result.ids.emplace(created, 0);", "result.ids.emplace(created, selected);"),
            ("if (!validate(result))", "if (false)"),
            ("result.ids.at(created)", "selected"),
            ("return SceneStager::finish(", "return history.commit_bound_scene("),
        ))

    def test_both_stagers_keep_the_shared_reservation_and_survivor_rules(self):
        scene = read("scene_operations.cpp")
        require_order(body(scene, "stage_scene("),
                      "expected != history.revision()", "command.valueless_by_exception()",
                      "begin_proposal(history, rows, selected, reserved_through)", "if (!validate(result))",
                      "SceneStager::finish(history")

        def check_floor(source):
            require_order(source, "std::max(reserved_through, SceneStager::floor(history))",
                          "std::max(result.high_water, row.id)", "result.ids.emplace(row.key, row.id)",
                          "result.overrides.emplace(target, *value)")

        self.rejects(body(scene, PROPOSAL), check_floor, (
            ("std::max(reserved_through, SceneStager::floor(history))", "reserved_through"),
            ("std::max(reserved_through, SceneStager::floor(history))", "SceneStager::floor(history)"),
            ("std::max(result.high_water, row.id)", "result.high_water"),
            ("result.ids.emplace(row.key, row.id);", ""),
            ("result.overrides.emplace(target, *value);", ""),
        ))

        def check_allocation(source):
            require_order(source, "if (!binding.second)",
                          "if (result.high_water == UINT64_MAX) { return false; }",
                          "binding.second = ++result.high_water;",
                          "Draft::rehydrate(result.scene, result.ids, result.overrides, result.high_water)",
                          "check->activation_snapshot()", "result.records = std::move(*records)")

        self.rejects(body(scene, VALIDATE), check_allocation, (
            ("if (!binding.second)", "if (binding.second)"),
            ("result.high_water == UINT64_MAX", "false"),
            ("binding.second = ++result.high_water;", "binding.second = result.high_water++;"),
            ("check->activation_snapshot()", "std::optional<Snapshot>{}"),
        ))
        self.assertEqual(body(scene, "static StableId floor("), compact("return history.reserved;"))

    def test_bound_commit_and_history_keep_identity_and_sticky_floor(self):
        history = read("document_history.cpp")

        def check_commit(source):
            require_order(source, "candidate.revision != expected", "candidate.owner.lock() != identity",
                          "candidate.high_water < reserved", "candidate.scene.entry.revision != source.entry.revision + 1",
                          "prior ? *prior != id : id <= reserved", "next->activation_snapshot() != candidate.records",
                          "next->carry_fields(current(), candidate.selection_before, candidate.selection_after, field_limit)",
                          "append(std::move(*next));", "reserved = floor;")

        self.rejects(body(history, COMMIT), check_commit, (
            ("candidate.revision != expected", "false"),
            ("candidate.owner.lock() != identity", "false"),
            ("candidate.high_water < reserved", "false"),
            ("prior ? *prior != id : id <= reserved", "id < reserved"),
            ("next->activation_snapshot() != candidate.records", "false"),
            ("append(std::move(*next)); reserved = floor;", "reserved = floor; append(std::move(*next));"),
        ))
        self.assertEqual(body(history, "History::save_authoring("), compact("return current().save_with_floor(reserved);"))
        require_order(body(read("documents.cpp"), "Draft::save_with_floor("),
                      "saved->high_water = std::max(saved->high_water, floor)")
        for operation, cursor, depth, count in (
            ("undo", "--cursor;", "--depth;", "undo_count"),
            ("redo", "++cursor;", "++depth;", "redo_count"),
        ):
            with self.subTest(operation=operation):
                self.assertEqual(body(history, f"bool History::{operation}("), compact(f"""
                    if (version != expected || version == UINT64_MAX || !{count}()) {{ return false; }}
                    {cursor} {depth} ++version; return true;
                """))


if __name__ == "__main__":
    unittest.main()
