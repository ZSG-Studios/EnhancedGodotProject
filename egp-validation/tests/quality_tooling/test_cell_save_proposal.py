"""Portable source controls for the typed, in-memory staged move proposal."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
NATIVE = Path(__file__).resolve().parents[1] / "native_world"
PROPOSAL = WORLD / "cell_save_proposal.h"
PUBLICATION = WORLD / "cell_move.h"
PRODUCER = WORLD / "cell_move.cpp"
OWNER = WORLD / "cell_move_owner.h"
FIXTURE = NATIVE / "cell_save_proposal_cases.h"
CAPTURE = """[[nodiscard]] static std::optional<CellSaveProposal> capture(const CellMoveSave &slot,
    CellMoveTicket ticket, const CellSaveIdentity &writer, const CellMoveRequest &request)"""
STAGED = """[[nodiscard]] bool still_staged(const CellMoveSave &slot, CellMoveTicket ticket,
    const CellSaveIdentity &writer) const"""
SELECTED = """[[nodiscard]] bool selected_by(const CellMoveSave &slot, const CellSaveIdentity &writer) const"""
HOOK = """staged_for_save(CellMoveTicket ticket, const CellSaveIdentity &writer,
    const CellMoveRequest &request, CellMoveReceipt &prospective) const"""


class CellSaveProposalTests(unittest.TestCase):
    def assert_mutations(self, path, check, *mutations):
        source = path.read_text(encoding="utf-8")
        check(compact(source))
        for old, new in mutations:
            with self.subTest(path=path.name, old=old, new=new):
                self.assertEqual(source.count(old), 1)
                changed = compact(source.replace(old, new, 1))
                self.assertNotEqual(changed, compact(source))
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_capture_and_revalidation_only_observe_exact_owned_images(self):
        def check(source):
            self.assertEqual(body(source, CAPTURE), compact("""
                if (writer != slot.scope || !slot.current()) { return {}; }
                CellMoveReceipt prospective{};
                auto staged = slot.live->staged_for_save(ticket, writer, request, prospective);
                if (!staged) { return {}; }
                return CellSaveProposal(slot.selected, std::move(staged), request, prospective);
            """))
            self.assertEqual(body(source, STAGED), compact("""
                if (writer != slot.scope || !slot.current() || !slot.same_image(parent, slot.selected)) { return false; }
                CellMoveReceipt result{};
                const auto staged = slot.live->staged_for_save(ticket, writer, move, result);
                return slot.same_image(successor, staged) && result == outcome;
            """))
            self.assertEqual(body(source, SELECTED), compact("""
                return writer == slot.scope && slot.same_image(successor, slot.selected);
            """))

        self.assert_mutations(
            PROPOSAL, check,
            ("CellMoveReceipt prospective{};", "slot.live->prepare(request, true); CellMoveReceipt prospective{};"),
            ("CellMoveReceipt prospective{};", "slot.live->publish(ticket, writer, true); CellMoveReceipt prospective{};"),
            ("writer != slot.scope || !slot.current())", "!slot.current())"),
            ("slot.live->staged_for_save(ticket, writer, request, prospective)", "slot.selected"),
            ("return CellSaveProposal(slot.selected, std::move(staged), request, prospective);",
             "return CellSaveProposal(staged, std::move(staged), request, prospective);"),
            ("|| !slot.same_image(parent, slot.selected)", ""),
            ("slot.same_image(successor, staged) && result == outcome", "staged && result == outcome"),
            ("writer == slot.scope && slot.same_image(successor, slot.selected)", "slot.same_image(successor, slot.selected)"),
            ("slot.same_image(successor, slot.selected)", "slot.same_image(parent, slot.selected)"),
        )

        def check_identity(source):
            self.assertEqual(body(source, "static bool same_image(const Image &a, const Image &b) noexcept"),
                             compact("return a && a == b && !a.owner_before(b) && !b.owner_before(a);"))

        self.assert_mutations(
            OWNER, check_identity,
            ("a && a == b && !a.owner_before(b) && !b.owner_before(a)", "a && a == b"),
            ("a && a == b && !a.owner_before(b) && !b.owner_before(a)",
             "a && b && !a.owner_before(b) && !b.owner_before(a)"),
        )

    def test_producer_only_reads_matching_pending_successor(self):
        def check(source):
            self.assertEqual(body(source, "CellMovePublication::Image CellMovePublication::" + HOOK), compact("""
                if (!pending || pending->ticket != ticket || writer != active->identity || request.identity != writer) {
                    return {};
                }
                const auto &image = *pending->successor;
                const World &current_world = resident->world;
                const auto *current_tags = scene.tags();
                if (!pending->based_on(active) || image.move != request || ticket.epoch != current_world.epoch() ||
                    pending->event_count != current_world.events().size() ||
                    pending->tag_revision != (current_tags ? current_tags->revision() : 0) || !unchanged()) {
                    return {};
                }
                prospective = image.outcome();
                return pending->successor;
            """))
            require_order(body(source, "std::optional<CellMoveTicket> CellMovePublication::stage("),
                          "auto successor = std::make_shared<const Generation>(Generation{ active->identity, active->number + 1,",
                          "active->tail + 1, std::move(moved), active->checkpoint, active->active_cells, active->types, "
                          "active->move ? active->original_pin : active, request, std::move(prior), active->attempt }",
                          "const CellMoveTicket ticket{ world().epoch(), next };",
                          "pending = std::make_unique<Pending>(Pending{ ticket, active, std::move(successor), std::move(candidate),",
                          "++next; return ticket;")
            self.assertEqual(body(source, "CellMoveValue::staged("), compact("""
                if (writer != slot.scope || !slot.current()) { return {}; }
                CellMoveReceipt prospective{};
                auto image = slot.live->staged_for_save(ticket, writer, request, prospective);
                if (!image || image->parent_attempt != slot.selected->attempt || image->outcome() != prospective) {
                    return {};
                }
                return project(slot, image);
            """))
            require_order(body(source, "CellMoveValue::selection("),
                          "const auto &image = slot.selected;",
                          "if (writer != slot.scope || !image || image->identity != writer || !image->attempt) { return {}; }",
                          "return CellMoveSelection(writer, image->number, image->tail, image->parent_attempt, image->attempt);")
            require_order(body(source, "CellMoveValue::project("),
                          "Data value{ CellMoveSelection(image->identity, image->number, image->tail, "
                          "image->parent_attempt, image->attempt),")

        self.assert_mutations(
            PRODUCER, check,
            ("pending->ticket != ticket || writer != active->identity", "writer != active->identity"),
            ("writer != active->identity || request.identity != writer", "request.identity != writer"),
            ("|| request.identity != writer", ""),
            ("!pending->based_on(active) ||", ""),
            ("Pending{ ticket, active,", "Pending{ ticket, active->original_pin,"),
            ("std::move(prior), active->attempt", "std::move(prior), active->original_pin->attempt"),
            ("std::move(prior), active->attempt", "std::move(prior), active->number"),
            ("image->parent_attempt != slot.selected->attempt || ", ""),
            ("image->parent_attempt != slot.selected->attempt", "image->attempt != slot.selected->attempt"),
            ("image->parent_attempt != slot.selected->attempt", "image->parent_attempt != slot.selected->parent_attempt"),
            ("CellMoveSelection(writer, image->number, image->tail, image->parent_attempt, image->attempt)",
             "CellMoveSelection(writer, image->number, image->tail, image->attempt, image->attempt)"),
            ("CellMoveSelection(image->identity, image->number, image->tail, image->parent_attempt, image->attempt)",
             "CellMoveSelection(image->identity, image->number, image->tail, image->parent_attempt, image->number)"),
            ("image.move != request ||", ""),
            ("ticket.epoch != current_world.epoch() ||", ""),
            ("pending->event_count != current_world.events().size() ||", ""),
            ("pending->tag_revision != (current_tags ? current_tags->revision() : 0) ||", ""),
            ("prospective = image.outcome();",
             "prospective = { request.operation, active->number, active->tail, active->checkpoint->tick };"),
            ("return pending->successor;", "return active;"),
            ("std::make_shared<const Generation>(Generation{ active->identity, active->number + 1,",
             "std::make_shared<const Generation>(Generation{ active->identity, active->number,"),
        )

    def test_unpublished_image_remains_private(self):
        def check_proposal(source):
            proposal = body(source, "class CellSaveProposal")
            public, separator, private = proposal.partition("private:")
            self.assertTrue(separator)
            expected = "public:"
            for signature in (CAPTURE, STAGED, SELECTED):
                expected += compact(signature) + "{" + body(source, signature) + "}"
            self.assertEqual(public, expected)
            require_order(private, "CellMoveSave::Image parent;", "CellMoveSave::Image successor;",
                          "CellMoveRequest move;", "CellMoveReceipt outcome;",
                          "CellSaveProposal(CellMoveSave::Image before, CellMoveSave::Image after,",
                          "parent(std::move(before)), successor(std::move(after)), move(request), outcome(prospective) {}")
            self.assertNotIn("public:", private)

        self.assert_mutations(
            PROPOSAL, check_proposal,
            ("private:\n\tCellMoveSave::Image parent;", "public:\n\tCellMoveSave::Image parent;"),
            ("private:\n\tCellMoveSave::Image parent;",
             "CellMoveSave::Image staged_image() const { return successor; }\nprivate:\n\tCellMoveSave::Image parent;"),
            ("CellMoveRequest move;", "const CellMoveRequest &move;"),
        )

        def check_publication(source):
            publication = body(source, "class CellMovePublication")
            public, separator, private = publication.partition("private:")
            self.assertTrue(separator)
            self.assertNotIn("staged_for_save(", public)
            self.assertNotIn("prepare_successor(", public)
            self.assertNotIn("stage(", public)
            self.assertNotIn("public:", private)
            require_order(private, "friend class CellSaveProposal;", "friend class CellMoveSave;",
                          "prepare_successor(", "stage(", "[[nodiscard]] Image " + HOOK + ";")

        self.assert_mutations(
            PUBLICATION, check_publication,
            ("prepare_successor(", "renamed_successor("),
            ("private:\n\tfriend class CellSaveProposal;", "public:\n\tfriend class CellSaveProposal;"),
        )

    def test_native_fixture_distinguishes_real_restaged_and_foreign_images(self):
        def check(source):
            require_order(body(source, "inline bool run()"),
                          "auto slot = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, image);",
                          "auto peer = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, image);",
                          "!exercise(registry, *clock, *slot, *peer, move)")
            require_order(body(source, "inline bool exercise("),
                          "const auto foreign = peer.prepare(move, true);",
                          "Proposal::capture(slot, *foreign, writer, move) || !untouched()",
                          "const auto a = slot.prepare(move, true);",
                          "a->epoch == foreign->epoch || a->serial != foreign->serial",
                          "const auto first = Proposal::capture(slot, *a, writer, input);",
                          "!slot.cancel(*a, writer) || Proposal::capture(slot, *a, writer, move)",
                          "const auto b = slot.prepare(move, true);",
                          "*b == *a || b->epoch != a->epoch",
                          "const auto second = Proposal::capture(slot, *b, writer, move);",
                          "!first->still_staged(slot, *b, writer) && !again->still_staged(slot, *b, writer)",
                          "peer.publish(*other, writer, true) != committed",
                          "slot.publish(*b, writer, true) != committed",
                          "second->selected_by(slot, writer)",
                          "!first->selected_by(slot, writer) && !again->selected_by(slot, writer)",
                          "latest == peer.selected_image()",
                          "const auto sibling = owner::sibling(registry, clock, parent, move);",
                          "sibling == latest || slot.recover_latest(writer, sibling)")

        self.assert_mutations(
            FIXTURE, check,
            ("Proposal::capture(slot, *foreign, writer, move) || !untouched()", "!untouched()"),
            ("a->serial != foreign->serial", "false"),
            ("!slot.cancel(*a, writer) ||", ""),
            ("!first->still_staged(slot, *b, writer) &&", ""),
            ("peer.publish(*other, writer, true) != committed", "false"),
            ("!first->selected_by(slot, writer) && !again->selected_by(slot, writer) &&\n",
             "!again->selected_by(slot, writer) &&\n"),
            ("latest == peer.selected_image() ||", ""),
            ("sibling == latest || slot.recover_latest(writer, sibling)", "sibling == latest"),
        )


if __name__ == "__main__":
    unittest.main()
