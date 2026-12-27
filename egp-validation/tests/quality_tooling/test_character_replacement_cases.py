"""Portable source controls for character replacement observations."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "character_replacement_cases.h"


class CharacterReplacementCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def reject_mutations(self, verify, *mutations):
        verify(self.source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                needle = compact(before)
                self.assertEqual(self.source.count(needle), 1)
                changed = self.source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, self.source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_direct_replacement_preserves_pose_identity_and_exact_journal(self):
        def verify(source):
            self.assertIn(compact("inline constexpr StableId parent = 5, player = 10, replacement = 20, original = 30, peer = 40;"), source)
            require_order(body(source, "inline bool exercise()"), """
                auto collision = request;
                collision.replacement = peer;
                if (StructuralCommit::replace_leaf(world,store,collision) != Handle{} || world.events() != journal ||
                    scene.capture(clock->completed()) != before || world.find(original) != a || world.find(peer) != other ||
                    world.find(player) != p || world.find(parent) != root) { return false; }
                const auto b = StructuralCommit::replace_leaf(world,store,request);
                journal.push_back({EventKind::Created,replacement,parent});
                journal.push_back({EventKind::Destroyed,original,parent});
                if (!world.alive(b) || world.find(replacement) != b || b.slot == a.slot || world.epoch() != epoch ||
                    world.find(player) != p || world.find(peer) != other || world.find(parent) != root ||
                    world.parent(b) != root || world.children(root) != std::vector<Handle>{b,other} ||
                    world.local_position(b) != Vec3{0,3,0} || world.world_position(b) != Vec3{2,3,0} ||
                    world.alive(a) || world.find(original) != Handle{} || world.events() != journal ||
                    store.find(a,motion.id) || store.activation(a,marker.id) || store.prune_stale() != 0) { return false; }
            """)

        created = "journal.push_back({EventKind::Created,replacement,parent});"
        destroyed = "journal.push_back({EventKind::Destroyed,original,parent});"
        self.reject_mutations(verify,
                              ("replacement = 20, original = 30", "replacement = 30, original = 20"),
                              ("collision.replacement = peer;", "collision.replacement = replacement;"),
                              ("scene.capture(clock->completed()) != before", "false"),
                              (created + destroyed, destroyed + created),
                              (destroyed, ""),
                              ("b.slot == a.slot || world.epoch() != epoch", "false"),
                              ("world.children(root) != std::vector<Handle>{b,other}",
                               "world.children(root) != std::vector<Handle>{other,b}"),
                              ("world.world_position(b) != Vec3{2,3,0}", "false"),
                              ("store.prune_stale() != 0", "false"))

    def test_checkpoint_and_read_frame_keep_opaque_number_and_switch(self):
        def verify(source):
            self.assertIn(compact("inline constexpr ComponentSwitch disabled{false};"), source)
            self.assertEqual(body(source, "inline bool projected("), compact("""
                const auto *binding = frame.find({player,p},link.id);
                const auto *vector = frame.find(actor,motion.id);
                const auto *number = frame.find({peer,other},marker.id);
                return binding && *binding == ComponentValue{actor.id} && vector &&
                    *vector == ComponentValue{velocity} && !frame.find(actor,marker.id) &&
                    number && *number == ComponentValue{original};
            """))
            require_order(body(source, "inline bool exercise()"), """
                const auto prior = ReadFrame::capture(scene,types,*clock,reads);
            """, "const auto b = StructuralCommit::replace_leaf(world,store,request);", """
                const auto after = scene.capture(clock->completed());
                const auto current = ReadFrame::capture(scene,types,*clock,reads);
                const ComponentSnapshot expected{
                    {link,{{player,replacement}}},
                    {motion,{{replacement,velocity},{peer,velocity}}},
                    {marker,{{player,original},{replacement,original,disabled},{peer,original}}},
                };
                if (!after || after->components != expected || after->retired_ids != std::vector<StableId>{original} ||
                    !current || !projected(*prior,p,{original,a},other) || !projected(*current,p,{replacement,b},other) ||
                    prior->find({replacement,b},motion.id) || current->find({original,a},motion.id)) { return false; }
            """)

        self.reject_mutations(verify,
                              ("ComponentSwitch disabled{false}", "ComponentSwitch disabled{true}"),
                              ("{replacement,original,disabled}", "{replacement,replacement,disabled}"),
                              ("{replacement,original,disabled}", "{replacement,original}"),
                              ("!frame.find(actor,marker.id)", "true"),
                              ("number && *number == ComponentValue{original}", "true"),
                              ("!projected(*prior,p,{original,a},other)", "false"),
                              ("current->find({original,a},motion.id)", "false"))

    def test_observed_delta_is_published_once_and_cursors_are_independent(self):
        def verify(source):
            require_order(body(source, "inline bool observed("), """
                const std::vector<ComponentChange> expected{
                    {link,player,ComponentValue{original},ComponentValue{replacement}},
                    {motion,replacement,std::nullopt,ComponentValue{velocity}},
                    {motion,original,ComponentValue{velocity},std::nullopt},
                    {marker,replacement,std::nullopt,ComponentValue{original},{},disabled},
                    {marker,original,ComponentValue{original},std::nullopt,disabled,{}},
                };
                return !delta.records.reset() && delta.before_tick == 50 && delta.after_tick == 50 &&
                    changes.size() == 2 && changes[0].id == replacement && !changes[0].before && changes[0].after &&
                    changes[1].id == original && changes[1].before && !changes[1].after &&
                    changes[0].after->world == Vec3{2,3,0} && changes[1].before->world == changes[0].after->world &&
                    delta.components == expected && delta.retired_added == std::vector<StableId>{original} &&
                    delta.retired_removed.empty() && delta.tags.empty();
            """)
            exercise = body(source, "inline bool exercise()")
            self.assertEqual(exercise.count("stream.publish_state("), 1)
            require_order(exercise, "ChangeStream stream(1,epoch); SaveCursor save; QueryCursor query;", """
                !stream.resync(save,stream.position()) || !stream.resync(query,stream.position())
            """, "const auto b = StructuralCommit::replace_leaf(world,store,request);", """
                const auto delta = diff_checkpoints(*before,epoch,*after,world.epoch());
                if (!observed(delta) || stream.publish_state(delta) != PublishStatus::Published) { return false; }
                const auto s = stream.read(save), q = stream.read(query);
                if (s.status != ChangeStatus::Ready || q.status != ChangeStatus::Ready || !s.state || q.state != s.state ||
                    !observed(*s.state) || s.position.sequence != 1 || q.position.sequence != 1 ||
                    stream.acknowledge(query,s) || !stream.acknowledge(save,s) ||
                    stream.read(save).status != ChangeStatus::CaughtUp || stream.read(query).status != ChangeStatus::Ready ||
                    !stream.acknowledge(query,q)) { return false; }
            """, "stream.read(query).status == ChangeStatus::CaughtUp && reopen(types,*after,request,b);")

        self.reject_mutations(verify,
                              ("changes.size() == 2", "true"),
                              ("delta.components == expected", "true"),
                              ("stream.publish_state(delta) != PublishStatus::Published", "false"),
                              ("const auto s = stream.read(save), q = stream.read(query);",
                               "stream.publish_state(delta); const auto s = stream.read(save), q = stream.read(query);"),
                              ("s.position.sequence != 1 || q.position.sequence != 1", "false"),
                              ("stream.acknowledge(query,s) ||", ""),
                              ("stream.read(query).status != ChangeStatus::Ready", "false"),
                              ("!stream.acknowledge(query,q)", "false"))

    def test_exact_reopen_observations_and_wrapper_failure_propagate(self):
        def verify(source):
            require_order(body(source, "inline bool reopen("), """
                CheckpointScene receiver(types);
                if (!receiver.restore(saved,50) || receiver.capture(50) != saved) { return false; }
            """, """
                const auto journal = world.events();
                if (world.epoch() == fresh.epoch || world.alive(fresh) || world.alive(request.player) ||
                    world.alive(request.character) || world.find(original) != Handle{} || world.create(original) != Handle{} ||
                    StructuralCommit::replace_leaf(world,store,request) != Handle{} || receiver.capture(50) != saved ||
                    store.find(p,link.id) != ComponentValue{replacement} || store.activation(b,marker.id) != disabled ||
                    store.set_enabled(b,marker.id,true) != SwitchResult::Changed || world.events() != journal) { return false; }
            """, """
                const auto delta = diff_checkpoints(saved,world.epoch(),*enabled,world.epoch());
                return delta.records.changes.empty() && delta.retired_added.empty() && delta.retired_removed.empty() &&
                    delta.components == std::vector<ComponentChange>{
                        {marker,replacement,ComponentValue{original},ComponentValue{original},disabled,ComponentSwitch{}}
                    };
            """)
            require_order(body(source, "inline bool exercise()"), """
                return StructuralCommit::replace_leaf(world,store,request) == Handle{} && world.create(original) == Handle{} &&
                    world.events() == journal && scene.capture(clock->completed()) == after && world.find(replacement) == b &&
                    world.find(player) == p && world.find(peer) == other && world.find(parent) == root &&
                    stream.read(query).status == ChangeStatus::CaughtUp && reopen(types,*after,request,b);
            """)
            self.assertEqual(body(source, "inline bool run_character_replacement_cases()"), compact(
                "return egp::native_world_test::character_replacement_cases::exercise();"
            ))

        self.reject_mutations(verify,
                              ("!receiver.restore(saved,50) || receiver.capture(50) != saved",
                               "!receiver.restore(saved,50)"),
                              ("world.alive(request.character) ||", ""),
                              ("world.create(original) != Handle{} ||", ""),
                              ("store.activation(b,marker.id) != disabled ||", ""),
                              ("SwitchResult::Changed || world.events() != journal", "SwitchResult::Changed"),
                              ("ComponentValue{original},ComponentValue{original},disabled,ComponentSwitch{}",
                               "ComponentValue{original},ComponentValue{replacement},disabled,ComponentSwitch{}"),
                              ("&& reopen(types,*after,request,b)", ""),
                              ("return egp::native_world_test::character_replacement_cases::exercise();",
                               "return true;"))


if __name__ == "__main__":
    unittest.main()
