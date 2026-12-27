"""Portable source controls for the atomic character replacement refusal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "character_replacement_rejection_cases.h"


class CharacterReplacementRejectionCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original, replacement = compact(original), compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_refusal_preserves_complete_observations_and_rejects_foreign_store(self):
        def verify(source):
            require_order(
                source,
                """explicit Observation(CheckpointScene &scene) :
                       image(scene.capture(7)), events(scene.world().events()), epoch(scene.world().epoch()),
                       hash(scene.world().state_hash()) {
                       if (image) {
                           for (const auto &row : image->records) {
                               const auto owner = scene.world().find(row.id);
                               handles.push_back(owner);
                               children.push_back(scene.world().children(owner));
                               positions.push_back(scene.world().world_position(owner));
                           }
                       }
                   }
                   bool operator==(const Observation &) const = default;""",
                """bool refuses(const LeafReplacement &candidate) {
                       const Observation before(scene);
                       return before.image && StructuralCommit::replace_leaf(scene.world(), scene.components(), candidate) == Handle{} &&
                           before == Observation(scene);
                   }""",
                """const Observation left(test.scene), right(control.scene);
                   if (!left.image || !right.image || left.image != right.image ||
                       StructuralCommit::replace_leaf(test.scene.world(), control.scene.components(), test.request()) != Handle{} ||
                       left != Observation(test.scene) || right != Observation(control.scene)) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("events(scene.world().events()),", ""),
            ("epoch(scene.world().epoch()),", ""),
            ("hash(scene.world().state_hash())", "hash(0)"),
            ("handles.push_back(owner);", ""),
            ("children.push_back(scene.world().children(owner));", ""),
            ("positions.push_back(scene.world().world_position(owner));", ""),
            ("&& before == Observation(scene)", ""),
            ("candidate) == Handle{}", "candidate) != Handle{}"),
            ("test.scene.world(), control.scene.components(), test.request()", "test.scene.world(), test.scene.components(), test.request()"),
            ("|| right != Observation(control.scene)", ""),
        )

    def test_rejects_wrong_mapping_from_live_recycled_and_foreign_handles(self):
        def verify(source):
            require_order(
                body(source, "bool seed()"),
                """stale_player = world.create(91);
                   if (!world.destroy(stale_player)) { return false; }
                   p = world.create(player, { 2, 3, 4 });
                   stale_actor = world.create(92);
                   if (!world.destroy(stale_actor)) { return false; }
                   a = world.create(actor, { 5, 6, 7 }, p);""",
                """stale_player.slot == p.slot && stale_player.generation != p.generation &&
                   stale_actor.slot == a.slot && stale_actor.generation != a.generation""",
            )
            require_order(
                body(source, "inline bool invalid_requests("),
                """const auto reject = [&](auto change) {
                       auto candidate = test.request();
                       change(candidate);
                       return test.refuses(candidate);
                   };
                   for (StableId id : { StableId{ 0 }, peer, actor, StableId{ 92 } }) {
                       if (!reject([&](auto &r) { r.replacement = id; })) { return false; }
                   }
                   return reject([&](auto &r) { r.player = test.stale_player; }) &&
                       reject([&](auto &r) { r.character = test.stale_actor; }) &&
                       reject([&](auto &r) { r.player = control.p; }) &&
                       reject([&](auto &r) { r.character = control.a; }) &&
                       reject([](auto &r) { r.player = r.character; }) &&
                       reject([](auto &r) { r.character_link = edge; }) &&
                       reject([](auto &r) { r.carry_types = { vector_type }; }) &&
                       reject([](auto &r) { r.carry_types.push_back(edge); }) &&
                       reject([](auto &r) { r.carry_types.push_back(opaque); }) &&
                       reject([](auto &r) { r.opaque_types.clear(); }) &&
                       reject([](auto &r) { r.opaque_types.push_back(opaque); }) &&
                       reject([](auto &r) { r.opaque_types.push_back(vector_type); }) &&
                       reject([](auto &r) { r.opaque_types.push_back(link); }) &&
                       reject([](auto &r) { r.participants = LeafParticipants::Unspecified; }) &&
                       reject([](auto &r) { r.participants = LeafParticipants::Additional; });""",
            )

        self.check_mutations(
            verify,
            ("stale_actor.generation != a.generation", "stale_actor.generation == a.generation"),
            ("peer, actor, StableId{ 92 }", "peer, actor"),
            ("r.replacement = id;", "r.replacement = fresh;"),
            ("r.player = test.stale_player;", "r.player = test.p;"),
            ("r.character = test.stale_actor;", "r.character = test.a;"),
            ("r.character = control.a;", "r.character = test.a;"),
            ("r.character_link = edge;", "r.character_link = link;"),
            ("r.carry_types.push_back(opaque);", "r.carry_types.push_back(vector_type);"),
            ("r.opaque_types.clear();", ""),
            ("r.participants = LeafParticipants::Additional;", ""),
        )

    def test_disabled_incoming_links_block_while_opaque_and_stale_rows_survive(self):
        def verify(source):
            require_order(
                body(source, "inline bool relationships("),
                """if (!world.reparent(test.q, test.a, Preserve::Local) ||
                       !control.scene.world().reparent(control.q, control.a, Preserve::Local) || !test.refuses(request) ||
                       !world.reparent(test.q, test.p, Preserve::Local) ||
                       !control.scene.world().reparent(control.q, control.p, Preserve::Local)) { return false; }""",
                """if (store.set_enabled(test.p, link, false) != SwitchResult::Changed || !test.refuses(request) ||
                       store.set_enabled(test.p, link, true) != SwitchResult::Changed ||
                       !store.remove(test.p, link) || !test.refuses(request) ||
                       !store.insert(test.p, link, peer) || !test.refuses(request) ||
                       !store.remove(test.p, link) || !store.insert(test.p, link, actor)) { return false; }""",
                """auto outgoing = request;
                   outgoing.carry_types.push_back(edge);
                   if (!store.insert(test.a, edge, peer) || !test.refuses(outgoing) || !store.remove(test.a, edge) ||
                       !store.insert(test.q, edge, actor) || !test.refuses(request) || !store.remove(test.q, edge)) {
                       return false;
                   }""",
                """for (StableId id : { actor, fresh }) {
                       if (!store.remove(test.q, opaque) || !store.insert(test.q, opaque, id, ComponentSwitch{ false }) ||
                           !store.insert(test.q, edge, id, ComponentSwitch{ false }) || !test.refuses(request) ||
                           !store.remove(test.q, edge)) { return false; }
                   }""",
                """const auto obsolete = world.create(93);
                   const auto unused = control.scene.world().create(93);
                   return store.insert(obsolete, opaque, peer) && world.destroy(obsolete) && control.scene.world().destroy(unused) &&
                       test.refuses(request) && store.prune_stale() == 1;""",
            )

        self.check_mutations(
            verify,
            ("!test.refuses(outgoing) ||", ""),
            ("!store.insert(test.q, edge, actor) || !test.refuses(request) ||", "!store.insert(test.q, edge, actor) ||"),
            ("for (StableId id : { actor, fresh })", "for (StableId id : { actor })"),
            ("store.insert(test.q, edge, id, ComponentSwitch{ false })", "store.insert(test.q, edge, id, ComponentSwitch{ true })"),
            ("store.insert(test.q, opaque, id, ComponentSwitch{ false })", "store.insert(test.q, opaque, peer, ComponentSwitch{ false })"),
            ("store.insert(test.q, edge, id, ComponentSwitch{ false }) || !test.refuses(request) ||", "store.insert(test.q, edge, id, ComponentSwitch{ false }) ||"),
            ("store.insert(obsolete, opaque, peer) &&", ""),
            ("test.refuses(request) && store.prune_stale() == 1", "store.prune_stale() == 1 && test.refuses(request)"),
            ("store.prune_stale() == 1", "store.prune_stale() == 0"),
        )

    def test_corrected_retry_preserves_opaque_rows_handles_and_next_allocation(self):
        def verify(source):
            require_order(
                body(source, "inline bool run()"),
                """const auto original = test.request();
                   if (!invalid_requests(test, control) || !relationships(test, control)) { return false; }""",
                """const auto before = test.scene.capture(7);
                   if (!before || before != control.scene.capture(7) || world.events() != other.events()) { return false; }
                   const auto replacement = StructuralCommit::replace_leaf(world, store, original);
                   const auto expected = StructuralCommit::replace_leaf(other, control.scene.components(), control.request());
                   if (!world.alive(replacement) || !other.alive(expected) || world.find(fresh) != replacement ||
                       replacement.slot != expected.slot || replacement.generation != expected.generation ||
                       world.alive(test.a) || world.find(player) != test.p || world.find(peer) != test.q ||
                       store.find(test.p, link) != ComponentValue{ fresh } || store.find(test.q, opaque) != ComponentValue{ fresh } ||
                       store.activation(test.q, opaque) != ComponentSwitch{ false } ||
                       store.find(replacement, opaque) != ComponentValue{ actor } ||
                       store.activation(replacement, opaque) != ComponentSwitch{ false } ||
                       store.prune_stale() != 0 || !test.refuses(original)) { return false; }""",
                """const auto follow = world.create(60);
                   const auto reference = other.create(60);
                   const auto after = test.scene.capture(7);
                   return world.alive(follow) && other.alive(reference) && follow.slot == reference.slot &&
                       follow.generation == reference.generation && after && after == control.scene.capture(7) &&
                       world.events() == other.events();""",
            )
            self.assertEqual(
                body(source, "inline bool run_character_replacement_rejection_cases()"),
                compact("return egp::native_world_test::character_replacement_rejection_cases::run();"),
            )

        self.check_mutations(
            verify,
            ("!invalid_requests(test, control) ||", ""),
            ("replace_leaf(world, store, original)", "replace_leaf(world, store, test.request())"),
            ("replacement.generation != expected.generation ||", ""),
            ("world.find(player) != test.p ||", ""),
            ("store.find(test.p, link) != ComponentValue{ fresh } ||", ""),
            ("store.activation(test.q, opaque) != ComponentSwitch{ false } ||", ""),
            ("store.find(replacement, opaque) != ComponentValue{ actor } ||", ""),
            ("|| !test.refuses(original)", ""),
            ("&& follow.slot == reference.slot", ""),
            ("follow.generation == reference.generation &&", ""),
            ("after == control.scene.capture(7) &&", ""),
            ("&& world.events() == other.events();", ";"),
            ("return egp::native_world_test::character_replacement_rejection_cases::run();", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
