"""Source and mutation controls for the typed cell save proposal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/cell_save_proposal_cases.h"


class CellSaveProposalCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_control(self, source, verify, *mutations):
        verify(source)
        for old, new in mutations:
            needle = compact(old)
            replacement = compact(new)
            with self.subTest(mutation=old):
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, replacement, 1))

    def test_matching_failed_publish_consumes_only_peer_candidate(self):
        def verify(source):
            require_order(source,
                          "const auto parent = slot.selected_image(); const auto peer_parent = peer.selected_image();",
                          "if (!parent || !peer_parent || parent == peer_parent || !owner::attached(slot, east) || "
                          "!owner::attached(peer, east)) { return false; }",
                          "const auto foreign = peer.prepare(move, true);",
                          "const auto a = slot.prepare(move, true);",
                          "if (!a || a->epoch == foreign->epoch || a->serial != foreign->serial) { return false; }",
                          "const auto blocked = Proposal::capture(peer, *foreign, writer, move);",
                          "if (!check(blocked && blocked->still_staged(peer, *foreign, writer) && "
                          "!peer.publish(*foreign, writer, false) && !peer.cancel(*foreign, writer) && "
                          "!blocked->still_staged(peer, *foreign, writer) && !blocked->selected_by(peer, writer) && "
                          "!Proposal::capture(peer, *foreign, writer, move) && !peer.receipt(move, writer) && "
                          "owner::selected(peer, peer_parent) && owner::attached(peer, east) && pending(),",
                          '"failed readiness consumes only the peer candidate")) { return false; }')

        self.check_control(body(self.source, "bool exercise("), verify,
                           ("peer.publish(*foreign, writer, false)", "peer.publish(*a, writer, false)"),
                           ("!peer.cancel(*foreign, writer) &&", ""),
                           ("!blocked->still_staged(peer, *foreign, writer) &&", ""),
                           ("owner::selected(peer, peer_parent)", "owner::selected(peer, peer.selected_image())"),
                           ("owner::attached(peer, east) && pending(),", "owner::attached(peer, east),"))

    def test_repeated_capture_and_identical_restage_keep_exact_ticket_identity(self):
        def verify(source):
            require_order(source,
                          "const Observation before(*slot.world());",
                          "const auto untouched = [&] { return owner::selected(slot, parent) && owner::attached(slot, east) && "
                          "before.matches(*slot.world()) && !slot.receipt(move, writer); };",
                          "auto input = move; const auto first = Proposal::capture(slot, *a, writer, input); "
                          "input.root.path.clear(); const auto again = Proposal::capture(slot, *a, writer, move);",
                          "return first && again && first->still_staged(slot, *a, writer) && again->still_staged(slot, *a, writer) && "
                          "!first->selected_by(slot, writer) && !again->selected_by(slot, writer) && untouched();",
                          "return !Proposal::capture(slot, ticket, identity, request) && pending();",
                          "if (!check(pending() && refused(*foreign, writer, move) && refused(*a, writer, altered) && "
                          "refused(*a, writer, wrong_term) && refused(*a, lower, move) && refused(*a, higher, move) &&",
                          "if (!slot.cancel(*a, writer) || Proposal::capture(slot, *a, writer, move) || "
                          "first->still_staged(slot, *a, writer) || again->still_staged(slot, *a, writer) || "
                          "first->selected_by(slot, writer) || !untouched()) { return false; }",
                          "const auto b = slot.prepare(move, true); if (!b || *b == *a || b->epoch != a->epoch) { return false; }",
                          "const auto second = Proposal::capture(slot, *b, writer, move);",
                          "if (!check(second && !Proposal::capture(slot, *a, writer, move) && "
                          "!first->still_staged(slot, *b, writer) && !again->still_staged(slot, *b, writer) && "
                          "!second->still_staged(slot, *a, writer) && !second->selected_by(slot, writer) && "
                          "!slot.publish(*a, writer, true) && second->still_staged(slot, *b, writer) && untouched(),",
                          '"identical restage invalidates A even with B\'s current ticket")) { return false; }')

        self.check_control(body(self.source, "bool exercise("), verify,
                           ("input.root.path.clear();", ""),
                           ("!Proposal::capture(slot, ticket, identity, request) && pending()", "pending()"),
                           ("refused(*a, writer, altered)", "refused(*a, writer, wrong_term)"),
                           ("!first->still_staged(slot, *b, writer)", "!first->still_staged(slot, *a, writer)"),
                           ("!slot.publish(*a, writer, true)", "!slot.publish(*a, writer, false)"),
                           ("!slot.publish(*a, writer, true) && second->still_staged(slot, *b, writer) && untouched()",
                            "!slot.publish(*a, writer, true) && untouched()"))

    def test_detached_peer_can_only_select_its_fresh_proposal(self):
        def verify(source):
            require_order(source,
                          "const auto interrupted = peer.prepare(move, true); if (!interrupted) { return false; }",
                          "const auto abandoned = Proposal::capture(peer, *interrupted, writer, move);",
                          "if (!abandoned || !abandoned->still_staged(peer, *interrupted, writer) || !peer.detach(writer) || "
                          "!owner::detached(peer, peer_parent) || Proposal::capture(peer, *interrupted, writer, move) || "
                          "abandoned->still_staged(peer, *interrupted, writer) || abandoned->selected_by(peer, writer) || "
                          "!peer.recover_latest(writer, peer_parent) || !owner::attached(peer, east) || "
                          "peer.world()->epoch() == interrupted->epoch || peer.receipt(move, writer)) { return false; }",
                          "const auto other = peer.prepare(move, true); if (!other) { return false; }",
                          "const auto parallel = Proposal::capture(peer, *other, writer, move);",
                          "if (!parallel || abandoned->still_staged(peer, *other, writer) || peer.publish(*interrupted, writer, true) || "
                          "parallel->still_staged(slot, *b, writer) || second->still_staged(peer, *other, writer) || "
                          "!parallel->still_staged(peer, *other, writer) || peer.publish(*other, writer, true) != committed || "
                          "!parallel->selected_by(peer, writer) || blocked->selected_by(peer, writer) || abandoned->selected_by(peer, writer) || "
                          "second->selected_by(peer, writer) || !second->still_staged(slot, *b, writer)) { return false; }")

        self.check_control(body(self.source, "bool exercise("), verify,
                           ("!owner::detached(peer, peer_parent)", "!owner::detached(peer, peer.selected_image())"),
                           ("!peer.recover_latest(writer, peer_parent)", "!peer.recover_latest(writer, peer.selected_image())"),
                           ("peer.world()->epoch() == interrupted->epoch", "false"),
                           ("peer.publish(*interrupted, writer, true)", "peer.publish(*interrupted, writer, false)"),
                           ("parallel->still_staged(slot, *b, writer)", "false"),
                           ("second->selected_by(peer, writer) || !second->still_staged(slot, *b, writer)", "false"))

    def test_only_b_survives_detach_sibling_refusal_and_exact_receipt(self):
        def verify(source):
            require_order(source,
                          "if (slot.publish(*b, writer, true) != committed || !owner::attached(slot, west) || "
                          "!before.matches(*slot.world()) || second->still_staged(slot, *b, writer)) { return false; }",
                          "const auto latest = slot.selected_image();",
                          "const auto only_b = [&] { return owner::selected(slot, latest) && second->selected_by(slot, writer) && "
                          "!second->selected_by(slot, lower) && !second->selected_by(slot, higher) && "
                          "!first->selected_by(slot, writer) && !again->selected_by(slot, writer) && "
                          "!parallel->selected_by(slot, writer) && !second->selected_by(peer, writer); };",
                          "if (!latest || latest == parent || latest == peer.selected_image() || !only_b() || "
                          "!slot.detach(writer) || !owner::detached(slot, latest) || !only_b() || "
                          "slot.receipt(move, writer) || Proposal::capture(slot, *b, writer, move) || "
                          "second->still_staged(slot, *b, writer)) { return false; }",
                          "const auto sibling = owner::sibling(registry, clock, parent, move);",
                          "if (!sibling || sibling == latest || slot.recover_latest(writer, sibling) || "
                          "!owner::detached(slot, latest) || !only_b() || !slot.recover_latest(writer, latest) || "
                          "!owner::attached(slot, west) || slot.world()->epoch() == before.epoch || !only_b()) { return false; }",
                          "const Observation restored(*slot.world());",
                          "return check(slot.receipt(move, writer) == committed && !slot.receipt(altered, writer) && "
                          "!slot.receipt(move, lower) && !slot.receipt(move, higher) && "
                          "!Proposal::capture(slot, *b, writer, move) && !second->still_staged(slot, *b, writer) && "
                          "!slot.prepare(move, true) && !slot.publish(*b, writer, true) && only_b() && "
                          "slot.receipt(move, writer) == committed && owner::attached(slot, west) && restored.matches(*slot.world()),",
                          '"recovery returns the exact committed receipt without replay");')

        self.check_control(body(self.source, "bool exercise("), verify,
                           ("slot.publish(*b, writer, true) != committed", "!slot.publish(*b, writer, true)"),
                           ("!parallel->selected_by(slot, writer)", "true"),
                           ("!slot.detach(writer) || !owner::detached(slot, latest) || !only_b()", "!slot.detach(writer)"),
                           ("owner::sibling(registry, clock, parent, move)", "owner::sibling(registry, clock, latest, move)"),
                           ("slot.recover_latest(writer, sibling)", "false"),
                           ("slot.world()->epoch() == before.epoch", "false"),
                           ("slot.receipt(move, writer) == committed && !slot.receipt(altered, writer)",
                            "slot.receipt(move, writer).has_value() && !slot.receipt(altered, writer)"),
                           ("only_b() && slot.receipt(move, writer) == committed", "only_b()"))

    def test_wrapper_runs_fixture_before_release_and_checks_independent_peer(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_cell_save_proposal_cases()"),
                             compact("return egp::native_world_test::cell_save_proposal_cases::run();"))
            require_order(body(source, "inline bool run()"),
                          "auto slot = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, image);",
                          "auto peer = CellMoveSave::create(registry, *clock, writer, move.parent, move.tail, draft, image);",
                          "if (!slot || !peer) { return false; }",
                          "const std::weak_ptr original{ slot->selected_image() };",
                          "if (!exercise(registry, *clock, *slot, *peer, move) || original.expired()) { return false; }",
                          "const std::weak_ptr latest{ slot->selected_image() }; slot.reset();",
                          "return original.expired() && latest.expired() && owner::attached(*peer, west) && "
                          "peer->receipt(move, writer) == committed;")

        self.check_control(self.source, verify,
                           ("return egp::native_world_test::cell_save_proposal_cases::run();", "return true;"),
                           ("exercise(registry, *clock, *slot, *peer, move)", "exercise(registry, *clock, *slot, *slot, move)"),
                           ("original.expired() && latest.expired()", "latest.expired()"),
                           ("peer->receipt(move, writer) == committed", "true"))


if __name__ == "__main__":
    unittest.main()
