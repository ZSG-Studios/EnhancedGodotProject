"""Portable source checks for the trusted local player handoff, without running C++."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
SOURCE = "player_travel.cpp"


class PlayerBindingTests(unittest.TestCase):
    def challenge(self, filename, check, *mutations):
        source = compact((WORLD / filename).read_text(encoding="utf-8"))
        check(source)
        for original, replacement in mutations:
            with self.subTest(file=filename, original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    check(mutant)

    def exact(self, filename, signature, expected, *mutations):
        def check(source):
            self.assertEqual(body(source, signature), compact(expected))

        self.challenge(filename, check, *mutations)

    def test_record_outlives_the_actor_and_pending_is_private(self):
        def check(source):
            self.assertEqual(body(source, "struct LocalPlayerRecord"), compact("""
                std::uint64_t key = 0;
                std::int64_t value = 0;
            """))
            self.assertEqual(body(source, "struct PlayerActor"), compact("""
                LocalPlayerRecord player; SceneNodeBinding role; SceneSequenceId task;
                StableId id; Handle handle;
            """))
            owner = body(source, "class PlayerTravel")
            require_order(owner, "LocalPlayerRecord record() const { return player; }",
                          "private:", "struct Binding { SceneNodeBinding role; SceneSequenceId task;"
                          "AuthoringReference reference; Ticket ticket; };",
                          "const LocalPlayerRecord player;", "PersistentTransfer transfer;",
                          "const Ticket donor;", "std::unique_ptr<Binding> active;",
                          "std::unique_ptr<Binding> pending;")
            self.assertNotIn("Handle", owner)
            self.assertNotIn("public:", owner.split("private:", 1)[1])

        self.challenge("player_travel.h", check,
                       ("std::uint64_t key", "Handle key"),
                       ("std::int64_t value", "StableId value"),
                       ("const LocalPlayerRecord player;", "const LocalPlayerRecord &player;"),
                       ("PersistentTransfer transfer;", "PersistentTransfer &transfer;"),
                       ("private:", "public:"),
                       ("Ticket ticket;", "Ticket ticket; Handle cached;"))

    def test_exact_role_and_task_are_owned(self):
        def check(source):
            self.assertEqual(body(source, "bool same_key("), compact("return !(a < b) && !(b < a);"))
            describe = body(source, "PlayerTravel::describe(")
            require_order(describe,
                          "if (!roles || role.role != SceneNodeRole::behavior_player || !role.behavior_tree) { return {}; }",
                          "return same_key(entry.key, role.key) && entry.identity == role.identity &&"
                          "entry.role == role.role && entry.behavior_tree == role.behavior_tree;",
                          "if (node == roles->nodes.end()) { return {}; }",
                          "capture_authoring_reference(draft, node->key)",
                          "return entry.identity == *node->behavior_tree;",
                          "if (!reference || tree == roles->trees.end() ||",
                          "std::none_of(roles->sequences.begin(), roles->sequences.end(),",
                          "return entry.identity == tree->root_task; })) { return {}; }",
                          "return std::make_unique<Binding>(Binding{ *node, tree->root_task, *reference, 0 });")
            self.assertEqual(describe.count("return"), 7)

        self.challenge(SOURCE, check,
                       ("!(a < b) && !(b < a)", "a.object == b.object"),
                       ("entry.identity == role.identity &&", ""),
                       ("entry.role == role.role &&", ""),
                       ("entry.behavior_tree == role.behavior_tree", "true"),
                       ("entry.identity == *node->behavior_tree", "true"),
                       ("entry.identity == tree->root_task", "true"))

    def test_donor_must_resolve_on_the_bound_session(self):
        def check(source):
            require_order(source, "PlayerTravel::PlayerTravel(",
                          "player(initial), publisher(owner), source(from), destination(to), levels(coordinator),"
                          "transfer(owner, from, to, coordinator), donor(departure->ticket), active(std::move(departure)) {}")
            self.assertEqual(body(source, "PlayerTravel::bind("), compact("""
                if (!player.key || !donor) { return {}; }
                auto binding = describe(source.current(), departure);
                if (!binding) { return {}; }
                binding->ticket = donor;
                auto owner = std::unique_ptr<PlayerTravel>(new PlayerTravel(player, publisher, source,
                    destination, levels, std::move(binding)));
                if (!owner->resolve(donor)) { return {}; }
                return owner;
            """))

        self.challenge(SOURCE, check,
                       ("player(initial)", "player({departure->ticket, 0})"),
                       ("transfer(owner, from, to, coordinator)", "transfer(owner, to, from, coordinator)"),
                       ("!player.key || !donor", "!donor"),
                       ("if (!owner->resolve(donor))", "if (false)"))

    def test_only_exact_member_pair_can_stage_hidden_replacement(self):
        self.exact(SOURCE, "PlayerTravel::prepare(", """
            if (pending || active->ticket != donor || !resolve(donor)) { return 0; }
            auto next = describe(destination.current(), arrival);
            if (!next || std::none_of(selection.members.begin(), selection.members.end(),
                    [&](const PersistentBinding &pair) {
                        return same_key(pair.source.key, active->role.key) && same_key(pair.destination.key, next->role.key);
                    })) { return 0; }
            const Ticket ticket = transfer.prepare(donor, selection, std::move(cells));
            if (ticket) { next->ticket = ticket; pending = std::move(next); }
            return ticket;
        """, ("pending || active->ticket != donor ||", ""),
            ("|| !resolve(donor)", ""),
            ("destination.current(), arrival", "source.current(), arrival"),
            ("same_key(pair.source.key, active->role.key) &&", ""),
            ("same_key(pair.destination.key, next->role.key)", "true"),
            ("transfer.prepare(donor,", "transfer.prepare(0,"),
            ("pending = std::move(next)", "active = std::move(next)"),
            ("if (ticket) { next->ticket", "{ next->ticket"))

    def test_cancel_and_publish_only_consume_matching_attempt(self):
        self.exact(SOURCE, "PlayerTravel::cancel(", """
            if (!pending || pending->ticket != ticket || !transfer.cancel(ticket)) { return false; }
            pending.reset(); return true;
        """, ("pending->ticket != ticket || !transfer.cancel(ticket)", "!transfer.cancel(ticket)"),
            ("!transfer.cancel(ticket)", "!levels.cancel(ticket)"),
            ("pending.reset(); return true;", "return true;"))
        self.exact(SOURCE, "PlayerTravel::publish(", """
            if (!pending || pending->ticket != ticket) { return false; }
            if (!transfer.publish(ticket)) { pending.reset(); return false; }
            active = std::move(pending);
            return true;
        """, ("if (!pending || pending->ticket != ticket)", "if (!pending)"),
            ("if (!transfer.publish(ticket))", "return true; if (!transfer.publish(ticket))"),
            ("transfer.publish(ticket)", "levels.publish(ticket)"),
            ("pending.reset(); return false;", "return false;"),
            ("active = std::move(pending);", ""),
            ("active = std::move(pending);", "return true; active = std::move(pending);"))

    def test_resolution_reacquires_a_live_full_handle(self):
        self.exact(SOURCE, "PlayerTravel::resolve(", """
            if (ticket != active->ticket) { return {}; }
            const auto live = ticket == donor ? publisher.resolve(source, levels, donor) : transfer.resolve(ticket);
            if (!live) { return {}; }
            const auto &ref = active->reference;
            const auto view = observe_authoring_availability(*live, ref);
            if (!view || resolve_authoring_reference(live->host, ref, *view) != ReferenceDecision::Resolved) { return {}; }
            const auto *world = levels.world();
            const Handle handle = world->find(ref.id);
            if (!world->alive(handle)) { return {}; }
            return PlayerActor{ player, active->role, active->task, ref.id, handle };
        """, ("ticket != active->ticket", "ticket != pending->ticket"),
            ("transfer.resolve(ticket)", "publisher.resolve(source, levels, ticket)"),
            ("if (!live) { return {}; }", ""),
            ("active->reference", "pending->reference"),
            ("ReferenceDecision::Resolved", "ReferenceDecision::Unloaded"),
            ("world->find(ref.id)", "world->find(player.key)"),
            ("!world->alive(handle)", "!handle.epoch"),
            ("PlayerActor{ player,", "PlayerActor{ { ref.id, 0 },"))
        self.exact("world.cpp", "bool World::alive(", """
            if (h.epoch == 0 || h.epoch != current_epoch || h.slot >= state.slots.size()) { return false; }
            const Slot &slot = state.slots[h.slot];
            return slot.id != 0 && slot.generation == h.generation;
        """, ("h.epoch != current_epoch ||", ""), ("&& slot.generation == h.generation", ""))

    def test_foreign_publisher_and_abandoned_session(self):
        def target_lifetime(source):
            transfer = body(source, "class PersistentTransfer")
            require_order(transfer, "private:", "friend class PlayerTravel;",
                          "std::shared_ptr<AuthoringPublisher> target;", "std::optional<Pending> pending;")
            self.assertNotIn("~PersistentTransfer(", transfer)
            self.assertNotIn("public:", transfer.split("private:", 1)[1])

        self.challenge("persistent_transfer.h", target_lifetime,
                       ("std::shared_ptr<AuthoringPublisher> target;", "AuthoringPublisher &target;"),
                       ("std::shared_ptr<AuthoringPublisher> target;",
                        "std::shared_ptr<const AuthoringPublisher> target;"),
                       ("friend class PlayerTravel;", ""),
                       ("private:", "public:"))

        def donor_lifetime(source):
            owner = body(source, "class PlayerTravel")
            require_order(owner, "private:", "std::shared_ptr<const AuthoringPublisher> retained_donor;",
                          "const AuthoringPublisher &publisher;", "PersistentTransfer transfer;")
            self.assertNotIn("~PlayerTravel(", owner)
            self.assertNotIn("public:", owner.split("private:", 1)[1])

        retained = "std::shared_ptr<const AuthoringPublisher> retained_donor;"
        borrowed = "const AuthoringPublisher &publisher;"
        borrowed_members = (
            f"{borrowed} const History &source; const History &destination; LevelTransition &levels; "
            "PersistentTransfer transfer;"
        )
        self.challenge("player_travel.h", donor_lifetime,
                       (retained, "std::shared_ptr<AuthoringPublisher> retained_donor;"),
                       (retained, "std::weak_ptr<const AuthoringPublisher> retained_donor;"),
                       (retained, ""),
                       (f"{retained} {borrowed_members}", f"{borrowed_members} {retained}"),
                       (f"{retained}\n\t{borrowed}", f"{borrowed}\n\t{retained}"),
                       ("const Ticket donor;", "~PlayerTravel() { retained_donor.reset(); } const Ticket donor;"))

        self.exact(SOURCE, "PlayerTravel::bind_next(", """
            if (current == donor || current != active->ticket) { return {}; }
            auto successor = bind(player, *transfer.target, destination, next_destination, levels, current, active->role);
            if (successor) { successor->retained_donor = transfer.target; }
            return successor;
        """, ("current == donor ||", ""),
            ("current != active->ticket", "current != pending->ticket"),
            ("*transfer.target, destination", "publisher, destination"),
            ("if (successor)", "if (true)"),
            ("successor->retained_donor = transfer.target;", ""),
            ("successor->retained_donor = transfer.target;", "successor->retained_donor = successor->transfer.target;"))

        def active_target(source):
            require_order(source, "PersistentTransfer::PersistentTransfer(",
                          "target(std::make_shared<AuthoringPublisher>(to, coordinator)) {}")
            require_order(body(source, "PersistentTransfer::prepare("),
                          "const Ticket ticket = target->prepare(std::move(cells), seeds);",
                          "if (ticket) { pending.emplace(")
            require_order(body(source, "PersistentTransfer::cancel("),
                          "pending.reset();", "return target->cancel(ticket);")
            require_order(body(source, "PersistentTransfer::publish("),
                          "pending.reset();", "return target->publish(ticket);")

        self.challenge("persistent_transfer.cpp", active_target,
                       ("std::make_shared<AuthoringPublisher>(to, coordinator)",
                        "std::make_shared<AuthoringPublisher>(from, coordinator)"),
                       ("target->prepare(std::move(cells), seeds)", "levels.prepare(std::move(cells), seeds)"),
                       ("target->cancel(ticket)", "levels.cancel(ticket)"),
                       ("target->publish(ticket)", "levels.publish(ticket)"))

        def publisher(source):
            self.assertEqual(body(source, "AuthoringPublisher::~AuthoringPublisher()"),
                             compact("if (pending.ticket) { (void)destination.cancel_for(this, pending.ticket); }"))
            require_order(body(source, "AuthoringPublisher::prepare("),
                          "destination.prepare_for(this, draft, std::move(cells), seeds);")
            require_order(body(source, "AuthoringPublisher::resolve("),
                          "if (&host != &source || &levels != &destination || !ticket || active.ticket != ticket ||"
                          "!current(active)) { return {}; }",
                          "if (!world || world->epoch() != ticket || destination.instance() != active.instance ||"
                          "!cells || !cells->valid()) { return {}; }",
                          "return AuthoringPublication{ source, active.revision, destination, active.ticket };")

        self.challenge("authoring_publication.cpp", publisher,
                       ("destination.prepare_for(this,", "destination.prepare_for(nullptr,"),
                       ("destination.cancel_for(this, pending.ticket)", "destination.cancel(pending.ticket)"),
                       ("&host != &source ||", ""), ("&levels != &destination ||", ""),
                       ("|| !current(active)", ""), ("world->epoch() != ticket ||", ""))
        self.exact("persistent_transfer.cpp", "PersistentTransfer::resolve(",
                   "return target->resolve(destination, levels, ticket);",
                   ("target->resolve(destination, levels, ticket)", "publisher.resolve(source, levels, ticket)"))

        def ownership(source):
            for method in ("cancel", "publish"):
                self.assertEqual(body(source, f"LevelTransition::{method}("),
                                 compact(f"return {method}_for(nullptr, ticket);"))
                guard = body(source, f"LevelTransition::{method}_for(")
                self.assertTrue(guard.startswith(compact(
                    "if (!pending || pending_owner != owner || pending->scene.world().epoch() != ticket")))
            require_order(body(source, "LevelTransition::prepare_for("),
                          "pending = std::move(candidate);", "pending_owner = owner;")

        self.challenge("level_transition.cpp", ownership,
                       ("pending_owner = owner;", "pending_owner = nullptr;"),
                       ("cancel_for(nullptr, ticket)", "cancel_for(pending_owner, ticket)"),
                       ("publish_for(nullptr, ticket)", "publish_for(pending_owner, ticket)"),
                       ("pending_owner != owner || pending->scene.world().epoch() != ticket)",
                        "pending->scene.world().epoch() != ticket)"),
                       ("pending_owner != owner || pending->scene.world().epoch() != ticket ||",
                        "pending->scene.world().epoch() != ticket ||"))


if __name__ == "__main__":
    unittest.main()
