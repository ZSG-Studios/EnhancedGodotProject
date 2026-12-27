"""Portable source controls for the authored character replacement fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/character_role_edit_cases.h"


class CharacterRoleEditCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check(self, source, verify, *mutations):
        verify(source)
        for old, replacement in mutations:
            with self.subTest(changed=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_entry_and_state_oracle_require_scene_bindings_and_saved_reservation(self):
        self.assertEqual(body(self.source, "inline bool run_character_role_edit_cases()"),
                         compact("return egp::native_world_test::character_role_edit_cases::run();"))
        self.assertIn(compact("using authoring_image_cases::same_scene;"), self.source)
        self.assertEqual(body(self.source, "inline bool binding("), compact("""
            const auto ref = capture_authoring_reference(draft, key);
            return ref && ref->level == Doc{ 1 } && ref->cell == Cell{ 1 } && ref->id == id &&
                !(key < ref->key) && !(ref->key < key);
        """))
        expected = """
            const auto &draft = history.current();
            const auto saved = history.save_authoring();
            const auto image = saved ? History::reopen_authoring(*saved) : nullptr;
            const bool prior = !oracle.scene().roles;
            return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
                draft.high_water() == floor && image && image->current().high_water() == reserved &&
                draft.revision() == oracle.revision() && same_scene(draft.scene(), oracle.scene()) &&
                draft.activation_snapshot() == oracle.activation_snapshot() &&
                binding(draft, player, 10) && binding(draft, peer, 30) &&
                (prior ? binding(draft, old_actor, 20) && !draft.id(successor) && !draft.member(40) :
                         binding(draft, successor, 40) && !draft.id(old_actor) && !draft.member(20));
        """
        self.check(body(self.source, "inline bool state("),
                   lambda source: self.assertEqual(source, compact(expected)),
                   ("oracle.scene().roles", "draft.scene().roles"),
                   ("image->current().high_water() == reserved", "draft.high_water() == reserved"),
                   ("draft.revision() == oracle.revision() &&", ""),
                   ("same_scene(draft.scene(), oracle.scene())", "same_scene(draft.scene(), draft.scene())"),
                   ("draft.activation_snapshot() == oracle.activation_snapshot() &&", ""),
                   ("history.undo_count() == undo && history.redo_count() == redo",
                    "history.undo_count() == redo && history.redo_count() == undo"),
                   ("binding(draft, successor, 40)", "binding(draft, old_actor, 40)"),
                   (" && !draft.member(20)", ""))

    def test_stage_uses_explicit_edit_and_independent_reopened_oracle(self):
        def verify(source):
            require_order(source, """
                auto source = character_authored_source::make();
                if (!source) { return false; }
                auto &history = *source->before;
                const Draft original = history.current();
                const Draft after = source->after->current();
                const Node node{ successor.object, player.object, { 0, 3, 0 }, "Character" };
                const auto roles = roles_for(successor);
                if (!state(history, original, 1, 0, 0, 30, 30) ||
                    !state(*source->after, after, 1, 0, 0, 40, 40)) { return false; }
            """, """
                const auto candidate = stage_behavior_replacement(history, 1, 20, old_actor, node, roles, 39);
                if (!candidate || candidate->revision != 1 || candidate->selection_before != 20 ||
                    candidate->selection_after != 40 || candidate->high_water != 40 || !candidate->overrides.empty() ||
                    candidate->ids.size() != 3 || candidate->ids.contains(old_actor) ||
                    !candidate->ids.contains(successor) || candidate->ids.at(successor) != 40 ||
                    !same_scene(candidate->scene, after.scene()) || after.activation_snapshot() != candidate->records ||
                    !state(history, original, 1, 0, 0, 30, 30)) { return false; }
                for (const auto &[key, id] : candidate->ids) {
                    if (after.id(key) != id) { return false; }
                }
            """, "History twin(original);")
        self.assertEqual(body(self.source, "inline SceneRoles roles_for("), compact("""
            return {
                { { player, "player_root", SceneNodeRole::scene_root, {} },
                  { actor, "new_actor", SceneNodeRole::behavior_player, SceneTreeId{ "departure" } } },
                { { SceneTreeId{ "departure" }, SceneSequenceId{ "leave" }, {}, {} } },
                { { SceneSequenceId{ "leave" }, {}, {} } },
            };
        """))
        self.check(body(self.source, "inline bool run()"), verify,
                   ("const Draft after = source->after->current();", "const Draft after = history.current();"),
                   ("successor.object, player.object", "successor.object, peer.object"),
                   ("const auto roles = roles_for(successor);", "const auto roles = *after.scene().roles;"),
                   ("candidate->revision != 1", "candidate->revision != 2"),
                   ("candidate->ids.contains(old_actor)", "candidate->ids.contains(peer)"),
                   ("after.activation_snapshot() != candidate->records ||", ""),
                   ("!same_scene(candidate->scene, after.scene()) ||", ""),
                   ("after.id(key) != id", "original.id(key) != id"))

    def test_wrong_owner_and_stale_commit_preserve_redo_and_exact_revisions(self):
        twin_redo = "!twin.redo(3) || !state(twin, after, 4, 1, 0, 40, 40)"
        history_redo = "!history.redo(3) || !state(history, after, 4, 1, 0, 40, 40)"

        def verify(source):
            require_order(source, """
                History twin(original);
                if (twin.commit_bound_scene(1, *candidate) || !state(twin, original, 1, 0, 0, 30, 30) ||
                    !history.commit_bound_scene(1, *candidate) || !state(history, after, 2, 1, 0, 40, 40) ||
                    !history.undo(2) || !state(history, original, 3, 0, 1, 30, 40)) { return false; }
                const auto paired = stage_behavior_replacement(twin, 1, 20, old_actor, node, roles, 39);
                if (!paired || !twin.commit_bound_scene(1, *paired) || !twin.undo(2) ||
                    !state(twin, original, 3, 0, 1, 30, 40)) { return false; }
            """, "const auto undone = history.save_authoring();", f"""
                const auto stale = stage_behavior_replacement(history, 3, 20, old_actor, node, roles, 39);
                if (!stale || stale->selection_after != 41 || !unchanged() ||
                    twin.commit_bound_scene(3, *stale) || !state(twin, original, 3, 0, 1, 30, 40) ||
                    {twin_redo} || {history_redo} ||
                    !history.undo(4) || !state(history, original, 5, 0, 1, 30, 40) ||
                    history.commit_bound_scene(5, *stale) || !state(history, original, 5, 0, 1, 30, 40) ||
                    !branch(history, original, after, 5, 30, 1)) {{ return false; }}
            """)
        self.check(body(self.source, "inline bool run()"), verify,
                   ("twin.commit_bound_scene(1, *candidate) ||", ""),
                   ("!history.commit_bound_scene(1, *candidate)", "!history.commit_bound_scene(2, *candidate)"),
                   ("!state(history, after, 2, 1, 0, 40, 40) ||", ""),
                   ("!twin.commit_bound_scene(1, *paired)", "!twin.commit_bound_scene(1, *candidate)"),
                   ("twin.commit_bound_scene(3, *stale) ||", ""),
                   (twin_redo + " || " + history_redo, history_redo + " || " + twin_redo),
                   ("!history.undo(4)", "!history.undo(3)"),
                   ("history.commit_bound_scene(5, *stale)", "history.commit_bound_scene(3, *stale)"),
                   ("!state(history, original, 5, 0, 1, 30, 40) || !branch", "!branch"))

    def test_every_stage_refusal_has_its_own_unchanged_state_check(self):
        refusals = (
            "stage_behavior_replacement(history, 2, 20, old_actor, node, roles)",
            "stage_behavior_replacement(history, 3, 20, foreign, node, roles)",
            "stage_behavior_replacement(history, 3, 20, peer, node, roles)",
            "stage_behavior_replacement(history, 3, 20, old_actor, reused, roles_for(old_actor))",
            "stage_behavior_replacement(history, 3, 20, old_actor, node, roles_for(peer))",
            "stage_behavior_replacement(history, 3, 20, old_actor, node, broken)",
            "stage_behavior_replacement(history, 3, 20, old_actor, node, roles, (std::numeric_limits<StableId>::max)())",
        )
        pairs = [f"{call} || !unchanged()" for call in refusals]

        def verify(source):
            require_order(source, """
                const auto undone = history.save_authoring();
                const auto unchanged = [&] { return state(history, original, 3, 0, 1, 30, 40); };
                auto broken = roles;
                broken.trees.front().root_task = SceneSequenceId{ "missing" };
                const Key foreign{ Instance{ 19 }, {}, old_actor.object };
                const Node reused{ old_actor.object, player.object, node.local, node.label };
            """, "if (!undone || " + " || ".join(pairs) + ") { return false; }")
        self.check(body(self.source, "inline bool run()"), verify,
                   *((pair, call) for call, pair in zip(refusals, pairs, strict=True)),
                   *((pair, "!unchanged()") for pair in pairs),
                   *((left + " || " + right, right + " || " + left)
                     for left, right in zip(pairs[:-1], pairs[1:], strict=True)))

    def test_alternate_branch_and_independent_reopen_retain_the_reserved_floor(self):
        expected = """
            const Node node{ alternate.object, player.object, { 0, 3, 0 }, "Character" };
            const auto proposal = stage_behavior_replacement(history, revision, 20, old_actor, node, roles_for(alternate));
            if (!proposal || proposal->selection_before != 20 || proposal->selection_after != 41 ||
                proposal->high_water != 41 || !state(history, original, revision, 0, redo, floor, 40) ||
                !history.commit_bound_scene(revision, *proposal)) { return false; }
            auto expected = after.scene();
            expected.definitions.front().nodes.back().id = alternate.object;
            expected.roles = roles_for(alternate);
            const auto &draft = history.current();
            return !history.redo(revision + 1) && history.revision() == revision + 1 &&
                history.undo_count() == 1 && history.redo_count() == 0 && draft.revision() == 2 &&
                draft.high_water() == 41 && same_scene(draft.scene(), expected) &&
                binding(draft, player, 10) && binding(draft, peer, 30) && binding(draft, alternate, 41) &&
                !draft.id(old_actor) && !draft.id(successor) && !draft.member(20) && !draft.member(40) &&
                draft.activation_snapshot() == Snapshot{
                    { 10, 0, { 2, 0, 0 } }, { 30, 10, { 0, 0, 7 } }, { 41, 10, { 0, 3, 0 } }
                };
        """
        self.check(body(self.source, "inline bool branch("),
                   lambda source: self.assertEqual(source, compact(expected)),
                   ("node, roles_for(alternate));", "node, roles_for(alternate), 40);"),
                   ("proposal->selection_after != 41", "proposal->selection_after != 40"),
                   ("history.commit_bound_scene(revision, *proposal)", "history.commit_bound_scene(revision + 1, *proposal)"),
                   ("!history.redo(revision + 1) &&", ""),
                   ("history.redo_count() == 0 &&", ""),
                   ("binding(draft, alternate, 41)", "binding(draft, successor, 41)"),
                   (" && !draft.member(40)", ""),
                   ("auto expected = after.scene();", "auto expected = history.current().scene();"))
        tail = """
            auto reopened = History::reopen_authoring(*undone);
            return reopened && state(*reopened, original, 1, 0, 0, 40, 40) &&
                branch(*reopened, original, after, 1, 40, 0) && state(*source->after, after, 1, 0, 0, 40, 40);
        """
        self.check(body(self.source, "inline bool run()"),
                   lambda source: self.assertTrue(source.endswith(compact(tail))),
                   ("History::reopen_authoring(*undone)", "History::reopen_authoring(*history.save_authoring())"),
                   ("state(*reopened, original, 1, 0, 0, 40, 40)", "state(*reopened, original, 5, 0, 1, 30, 40)"),
                   ("branch(*reopened, original, after, 1, 40, 0) &&", ""),
                   ("&& state(*source->after, after, 1, 0, 0, 40, 40);", ";"))
