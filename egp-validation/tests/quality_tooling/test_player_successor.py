"""Portable source controls for successor binding through a live arrival receipt."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class PlayerSuccessorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.travel, cls.header, cls.transfer, cls.publisher, cls.transfer_impl, cls.publisher_header = (
            compact((WORLD / name).read_text(encoding="utf-8"))
            for name in (
                "player_travel.cpp", "player_travel.h", "persistent_transfer.h",
                "authoring_publication.cpp", "persistent_transfer.cpp", "authoring_publication.h",
            )
        )

    def check_mutations(self, source, verify, *mutations):
        verify(source)
        for old, new in mutations:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, compact(new))
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_only_published_arrival_can_bind_successor(self):
        def verify(source):
            self.assertEqual(body(source, "PlayerTravel::bind_next("), compact("""
                if (current == donor || current != active->ticket) { return {}; }
                auto successor = bind(player, *transfer.target, destination, next_destination, levels, current, active->role);
                if (successor) { successor->retained_donor = transfer.target; }
                return successor;
            """))
            require_order(body(source, "PlayerTravel::prepare("),
                          "if (pending || active->ticket != donor || !resolve(donor)) { return 0; }",
                          "const Ticket ticket = transfer.prepare(donor, selection, std::move(cells));",
                          "if (ticket) { next->ticket = ticket; pending = std::move(next); }")
            self.assertEqual(body(source, "bool PlayerTravel::publish("), compact("""
                if (!pending || pending->ticket != ticket) { return false; }
                if (!transfer.publish(ticket)) { pending.reset(); return false; }
                active = std::move(pending);
                return true;
            """))

        self.check_mutations(
            self.travel, verify,
            ("current == donor || ", ""),
            ("current != active->ticket", "current != pending->ticket"),
            ("player, *transfer.target, destination, next_destination, levels, current, active->role",
             "player, publisher, source, next_destination, levels, current, active->role"),
            ("levels, current, active->role", "levels, donor, active->role"),
            ("destination, next_destination, levels, current", "destination, destination, levels, current"),
            ("levels, current, active->role", "levels, current, pending->role"),
            ("if (successor) { successor->retained_donor = transfer.target; }", ""),
            ("if (successor) { successor->retained_donor = transfer.target; }",
             "successor->retained_donor = transfer.target;"),
            ("successor->retained_donor = transfer.target;",
             "successor->retained_donor = std::make_shared<AuthoringPublisher>(next_destination, levels);"),
            ("pending || active->ticket != donor || !resolve(donor)", "pending || !resolve(donor)"),
            ("if (!transfer.publish(ticket)) { pending.reset(); return false; } active = std::move(pending);",
             "active = std::move(pending); if (!transfer.publish(ticket)) { pending.reset(); return false; }"),
        )

    def test_successor_resolves_exact_borrowed_publisher_and_fresh_actor(self):
        def verify(source):
            require_order(body(source, "PlayerTravel::describe("),
                          "same_key(entry.key, role.key) && entry.identity == role.identity && "
                          "entry.role == role.role && entry.behavior_tree == role.behavior_tree;",
                          "const auto reference = capture_authoring_reference(draft, node->key);")
            require_order(source,
                          "player(initial), publisher(owner), source(from), destination(to), levels(coordinator), "
                          "transfer(owner, from, to, coordinator), donor(departure->ticket), active(std::move(departure)) {}")
            require_order(body(source, "PlayerTravel::bind("),
                          "if (!player.key || !donor) { return {}; }",
                          "auto binding = describe(source.current(), departure);",
                          "if (!binding) { return {}; }",
                          "binding->ticket = donor;",
                          "new PlayerTravel(player, publisher, source, destination, levels, std::move(binding))",
                          "if (!owner->resolve(donor)) { return {}; } return owner;")
            self.assertEqual(body(source, "PlayerTravel::resolve("), compact("""
                if (ticket != active->ticket) { return {}; }
                const auto live = ticket == donor ? publisher.resolve(source, levels, donor) : transfer.resolve(ticket);
                if (!live) { return {}; }
                const auto &ref = active->reference;
                const auto view = observe_authoring_availability(*live, ref);
                if (!view || resolve_authoring_reference(live->host, ref, *view) != ReferenceDecision::Resolved) {
                    return {};
                }
                const auto *world = levels.world();
                const Handle handle = world->find(ref.id);
                if (!world->alive(handle)) { return {}; }
                return PlayerActor{ player, active->role, active->task, ref.id, handle };
            """))
            require_order(body(source, "AuthoringPublisher::current("),
                          "return source.revision() == record.revision && scene.instance == record.instance && "
                          "scene.entry.doc == record.entry.doc && scene.entry.revision == record.entry.revision;")
            require_order(body(source, "AuthoringPublisher::resolve("),
                          "if (&host != &source || &levels != &destination || !ticket || active.ticket != ticket || !current(active)) "
                          "{ return {}; }",
                          "if (!world || world->epoch() != ticket || destination.instance() != active.instance || !cells || "
                          "!cells->valid()) { return {}; }",
                          "return AuthoringPublication{ source, active.revision, destination, active.ticket };")

        self.check_mutations(
            self.travel + self.publisher, verify,
            (" && entry.identity == role.identity", ""),
            ("publisher(owner), source(from), destination(to)", "publisher(owner), source(to), destination(from)"),
            ("if (!owner->resolve(donor)) { return {}; }", ""),
            ("if (ticket != active->ticket) { return {}; }", ""),
            ("publisher.resolve(source, levels, donor)", "publisher.resolve(destination, levels, donor)"),
            ("resolve_authoring_reference(live->host, ref, *view) != ReferenceDecision::Resolved", "false"),
            ("if (!world->alive(handle)) { return {}; }", ""),
            ("source.revision() == record.revision &&", ""),
            ("&host != &source ||", ""),
            ("&levels != &destination ||", ""),
            ("active.ticket != ticket ||", ""),
            ("world->epoch() != ticket ||", ""),
        )

    def test_publisher_borrow_is_const_and_target_remains_private(self):
        def verify(source):
            travel = body(source, "class PlayerTravel")
            public, private = travel.split("private:", 1)
            self.assertIn(compact("std::unique_ptr<PlayerTravel> bind_next(Ticket current, "
                                  "const History &next_destination) const;"), public)
            self.assertEqual(public.count("AuthoringPublisher"), 1)
            self.assertIn(compact("const AuthoringPublisher &publisher"), public)
            self.assertNotIn("public:", private)
            self.assertNotIn("protected:", private)
            fields = compact("""
                const LocalPlayerRecord player;
                std::shared_ptr<const AuthoringPublisher> retained_donor;
                const AuthoringPublisher &publisher;
                const History &source;
                const History &destination;
                LevelTransition &levels;
                PersistentTransfer transfer;
                const Ticket donor;
                std::unique_ptr<Binding> active;
                std::unique_ptr<Binding> pending;
            """)
            self.assertEqual(private[private.index("constLocalPlayerRecordplayer;"):], fields)
            transfer = body(source, "class PersistentTransfer")
            public, private = transfer.split("private:", 1)
            self.assertEqual(public.count("AuthoringPublisher"), 1)
            self.assertIn(compact("const AuthoringPublisher &publisher"), public)
            self.assertNotIn("public:", private)
            self.assertNotIn("protected:", private)
            self.assertIn("friendclassPlayerTravel;", private)
            fields = compact("""
                const AuthoringPublisher &publisher;
                const History &source;
                const History &destination;
                LevelTransition &levels;
                std::shared_ptr<AuthoringPublisher> target;
                std::optional<Pending> pending;
            """)
            self.assertEqual(private[private.index("constAuthoringPublisher&publisher;"):], fields)
            publisher = body(source, "class AuthoringPublisher")
            fields = compact("""
                const History &source;
                LevelTransition &destination;
                Record pending{};
                Record active{};
                bool current(const Record &record) const;
            """)
            self.assertEqual(publisher[publisher.index("constHistory&source;"):], fields)

        self.check_mutations(
            self.header + self.transfer + self.publisher_header, verify,
            ("bind_next(Ticket current, const History &next_destination) const;",
             "bind_next(Ticket current, const History &next_destination);"),
            ("retained_donor; const AuthoringPublisher &publisher;", "retained_donor; AuthoringPublisher &publisher;"),
            ("std::shared_ptr<const AuthoringPublisher> retained_donor;",
             "std::shared_ptr<AuthoringPublisher> retained_donor;"),
            ("std::shared_ptr<const AuthoringPublisher> retained_donor;", ""),
            ("std::shared_ptr<const AuthoringPublisher> retained_donor; const AuthoringPublisher &publisher;",
             "const AuthoringPublisher &publisher; std::shared_ptr<const AuthoringPublisher> retained_donor;"),
            ("std::shared_ptr<const AuthoringPublisher> retained_donor;",
             "std::shared_ptr<const AuthoringPublisher> retained_donor; std::shared_ptr<const History> extra_history;"),
            ("Record active{};", "Record active{}; std::map<int, int> extra_map;"),
            ("friend class PlayerTravel;", ""),
            ("const LocalPlayerRecord player;", "public: AuthoringPublisher &mutable_publisher(); const LocalPlayerRecord player;"),
            ("std::shared_ptr<AuthoringPublisher> target;", "public: std::shared_ptr<AuthoringPublisher> target;"),
            ("LocalPlayerRecord record() const", "AuthoringPublisher &mutable_publisher(); LocalPlayerRecord record() const"),
        )

    def test_one_target_publisher_keeps_authority_through_publication(self):
        def verify(source):
            require_order(source,
                          "publisher(owner), source(from), destination(to), levels(coordinator), "
                          "target(std::make_shared<AuthoringPublisher>(to, coordinator)) {}")
            require_order(body(source, "PersistentTransfer::prepare("),
                          "if (pending || !publisher.resolve(source, levels, donor)) { return 0; }",
                          "const Ticket ticket = target->prepare(std::move(cells), seeds);",
                          "pending.emplace(Pending{ ticket, donor, levels.world()->events().size(), std::move(*image) });")
            self.assertEqual(body(source, "PersistentTransfer::cancel("), compact("""
                if (!pending || pending->ticket != ticket) { return false; }
                pending.reset();
                return target->cancel(ticket);
            """))
            require_order(body(source, "PersistentTransfer::publish("),
                          "if (!publisher.resolve(source, levels, pending->donor) || "
                          "levels.world()->events().size() != pending->events || levels.capture() != pending->checkpoint) "
                          "{ (void)cancel(ticket); return false; }",
                          "pending.reset(); return target->publish(ticket);")
            self.assertEqual(body(source, "PersistentTransfer::resolve("),
                             compact("return target->resolve(destination, levels, ticket);"))

        self.check_mutations(
            self.transfer_impl, verify,
            ("target(std::make_shared<AuthoringPublisher>(to, coordinator))",
             "target(std::make_shared<AuthoringPublisher>(from, coordinator))"),
            ("if (pending || !publisher.resolve(source, levels, donor))", "if (pending)"),
            ("target->prepare(std::move(cells), seeds)",
             "std::make_shared<AuthoringPublisher>(destination, levels)->prepare(std::move(cells), seeds)"),
            ("return target->cancel(ticket);", "return false;"),
            ("return target->publish(ticket);", "return true;"),
            ("target->resolve(destination, levels, ticket)", "publisher.resolve(source, levels, ticket)"),
        )
