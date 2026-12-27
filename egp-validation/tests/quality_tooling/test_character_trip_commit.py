"""Portable source controls for CharacterTrip staging, publication and reads."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class CharacterTripCommitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = compact((WORLD / "character_publication.h").read_text(encoding="utf-8"))
        cls.provider = compact((WORLD / "character_publication.cpp").read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *mutations):
        verify(source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_prepare_requires_the_original_mapping_and_exact_destination_placement(self):
        def verify(source):
            self.assertEqual(body(source, "bool same_key("), compact("""
                return !(a < b) && !(b < a);
            """))
            self.assertEqual(body(source, "bool matches("), compact("""
                const auto live = capture_authoring_reference(draft, ref.key);
                return live && live->level == ref.level && live->id == ref.id && live->cell == ref.cell && ref.cell != Cell{};
            """))
            self.assertEqual(body(source, "bool root_role("), compact("""
                const auto &roles = draft.scene().roles;
                return roles && matches(draft, root) &&
                       std::any_of(roles->nodes.begin(), roles->nodes.end(), [&](const SceneNodeBinding &node) {
                           return node.role == SceneNodeRole::scene_root && same_key(node.key, root.key);
                       });
            """))
            self.assertEqual(body(source, "bool one_placement("), compact("""
                for (const auto &row : rows) {
                    const auto member = draft.member(row.id);
                    if (!member || member->owner != root.key.scene || member->cell != root.cell ||
                            member->placed_root != root.id || (row.id == root.id) != (row.parent == 0)) {
                        return false;
                    }
                }
                return !rows.empty();
            """))
            self.assertEqual(body(source, "CharacterTrip::Ticket CharacterTrip::prepare("), compact("""
                if (arrived || pending || !same_key(selection.root.source.key, origin.root.key) ||
                        selection.scalar_types.size() != 1 || selection.scalar_types.front() != applied->columns.opaque.id ||
                        !root_role(destination->current(), selection.root.destination)) {
                    return 0;
                }
                const auto rows = destination->current().activation_snapshot();
                if (!rows || !one_placement(destination->current(), selection.root.destination, *rows)) { return 0; }
                pending = travel->prepare(selection, arrival, { selection.root.destination.cell });
                return pending;
            """))

        self.check_mutations(
            self.provider, verify,
            ("return !(a < b) && !(b < a);", "return !(a < b);"),
            ("capture_authoring_reference(draft, ref.key)", "capture_authoring_reference(draft, {})"),
            ("live->level == ref.level &&", ""),
            ("live->id == ref.id &&", ""),
            ("live->cell == ref.cell &&", ""),
            ("ref.cell != Cell{}", "true"),
            ("roles && matches(draft, root) &&", "roles &&"),
            ("node.role == SceneNodeRole::scene_root &&", ""),
            ("same_key(node.key, root.key)", "node.key.object == root.key.object"),
            ("member->owner != root.key.scene ||", ""),
            ("member->cell != root.cell ||", ""),
            ("member->placed_root != root.id ||", ""),
            ("|| (row.id == root.id) != (row.parent == 0)", ""),
            ("return !rows.empty();", "return true;"),
            ("arrived || pending || !same_key(selection.root.source.key, origin.root.key)",
             "pending || !same_key(selection.root.source.key, origin.root.key)"),
            ("arrived || pending || !same_key(selection.root.source.key, origin.root.key)",
             "arrived || !same_key(selection.root.source.key, origin.root.key)"),
            ("!same_key(selection.root.source.key, origin.root.key) ||", ""),
            ("selection.scalar_types.size() != 1 ||", "selection.scalar_types.empty() ||"),
            ("selection.scalar_types.front() != applied->columns.opaque.id ||", ""),
            ("!root_role(destination->current(), selection.root.destination)", "false"),
            ("!one_placement(destination->current(), selection.root.destination, *rows)", "false"),
            ("travel->prepare(selection, arrival, { selection.root.destination.cell })",
             "travel->prepare(selection, arrival, { selection.root.source.cell })"),
            ("travel->prepare(selection, arrival, { selection.root.destination.cell })",
             "travel->prepare(selection, {}, { selection.root.destination.cell })"),
            ("pending = travel->prepare(selection, arrival, { selection.root.destination.cell });",
             "active = travel->prepare(selection, arrival, { selection.root.destination.cell });"),
        )

    def test_receipt_mismatch_leaves_state_and_matching_failure_consumes_only_candidate(self):
        cancel_guard = "if (!ticket || ticket != pending || !travel->cancel(ticket)) { return false; }"
        publish_guard = "if (!ticket || ticket != pending) { return false; }"
        attempt = "const bool committed = travel->publish(ticket);"
        mark = "if (committed) { active = ticket; arrived = true; }"

        def verify(source):
            self.assertEqual(body(source, "bool CharacterTrip::cancel("),
                             compact(cancel_guard + "pending = 0; return true;"))
            self.assertEqual(body(source, "bool CharacterTrip::publish("),
                             compact(publish_guard + attempt + "pending = 0;" + mark + "return committed;"))

        self.check_mutations(
            self.provider, verify,
            (cancel_guard, "if (ticket != pending || !travel->cancel(ticket)) { return false; }"),
            (cancel_guard, "if (!ticket || !travel->cancel(ticket)) { return false; }"),
            (cancel_guard, "if (!ticket || ticket != pending) { return false; }"),
            (cancel_guard, "if (!ticket || ticket != pending || !travel->cancel(ticket)) { pending = 0; return false; }"),
            (cancel_guard + "pending = 0;", cancel_guard + "pending = 0; active = 0;"),
            (publish_guard, "if (!ticket) { return false; }"),
            (publish_guard, "if (!ticket || ticket != pending) { pending = 0; return false; }"),
            (publish_guard + attempt, attempt + publish_guard),
            (attempt, "const bool committed = travel->publish(active);"),
            (attempt + "pending = 0;", attempt + "if (committed) { pending = 0; }"),
            (mark, "active = ticket; arrived = committed;"),
            (mark, "if (committed) { active = ticket; }"),
            ("return committed;", "return true;"),
        )

    def test_observers_read_the_active_trip_and_preserve_borrowed_owner_lifetimes(self):
        def verify_header(source):
            definition = compact("class CharacterTrip {")
            self.assertIn(definition, source)
            trip = body(source[source.index(definition):], "class CharacterTrip")
            require_order(
                trip,
                "CharacterTrip(const CharacterTrip &) = delete;",
                "CharacterTrip &operator=(const CharacterTrip &) = delete;",
                "CharacterTrip(CharacterTrip &&) = delete;",
                "CharacterTrip &operator=(CharacterTrip &&) = delete;",
                "Ticket ticket() const { return active; }",
                "FixedStep::Count tick() const { return applied->tick(); }",
                "FixedStep::Count duration() const { return settled.timed.timers().duration; }",
                "CharacterCheckpoint origin_checkpoint() const { return settled; }",
                "std::optional<documents::PlayerActor> resolve(Ticket ticket) const;",
                "std::optional<WorldCheckpoint> capture() const;",
                "private:",
                "std::unique_ptr<CharacterReceiver> applied;",
                "const CharacterOrigin origin;",
                "const CharacterCheckpoint settled;",
                "const std::shared_ptr<const documents::History> source;",
                "const std::shared_ptr<const documents::History> destination;",
                "LevelTransition levels;",
                "documents::AuthoringPublisher publisher;",
                "std::unique_ptr<documents::PlayerTravel> travel;",
                "Ticket active = 0; Ticket pending = 0; bool arrived = false;",
            )

        self.check_mutations(
            self.header, verify_header,
            ("CharacterTrip(CharacterTrip &&) = delete;", "CharacterTrip(CharacterTrip &&) = default;"),
            ("const std::shared_ptr<const documents::History> destination;",
             "const documents::History *destination;"),
            ("const CharacterCheckpoint settled;", "CharacterCheckpoint settled;"),
            ("std::unique_ptr<CharacterReceiver> applied;", ""),
            ("LevelTransition levels; documents::AuthoringPublisher publisher;",
             "documents::AuthoringPublisher publisher; LevelTransition levels;"),
            ("Ticket ticket() const { return active; }", "Ticket ticket() const { return pending; }"),
            ("return applied->tick();", "return settled.timed.world().tick;"),
            ("return settled.timed.timers().duration;", "return 0;"),
            ("CharacterCheckpoint origin_checkpoint() const", "const CharacterCheckpoint &origin_checkpoint() const"),
        )

        def verify_provider(source):
            self.assertEqual(body(source, "CharacterTrip::resolve(Ticket ticket) const"),
                             compact("return travel->resolve(ticket);"))
            self.assertEqual(body(source, "CharacterTrip::capture() const"), compact("return levels.capture();"))

        self.check_mutations(
            self.provider, verify_provider,
            ("return travel->resolve(ticket);", "return travel->resolve(active);"),
            ("return travel->resolve(ticket);", "return travel->resolve(pending);"),
            ("return levels.capture();", "return settled.timed.world();"),
            ("return levels.capture();", "pending = 0; return levels.capture();"),
        )


if __name__ == "__main__":
    unittest.main()
