"""Portable source controls for the detached proposal lifetime fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/proposal_lifetime_cases.h"
SETUP = """
    using WeakImage = std::weak_ptr<CellMoveSave::Image::element_type>;
    WeakImage parent, successor;
    std::optional<Proposal> retained;
    const auto request = [](const documents::Draft &draft) {
        return CellMoveRequest{ writer, 80, 9, 23, draft.revision(), draft.scene().entry.revision,
            { instance, { documents::Placement{ 2 } }, documents::Object{ 1 } }, east_root, east, west };
    };
"""
PROVIDERS = """
    TypeRegistry types;
    const auto clock = FixedStep::from_completed(10, 2, 7);
    if (!clock || !types.freeze()) {
        return false;
    }
    const documents::Draft draft(fixture_scene(), west_root);
    const auto move = request(draft);
"""
SOURCE_SCOPE = "{ " + PROVIDERS + """
    auto slot = CellMoveSave::create(types, *clock, writer, move.parent, move.tail, draft,
            WorldCheckpoint{ 7, owner::rows, {} });
    if (!slot || !owner::attached(*slot, east)) {
        return false;
    }
    parent = slot->selected_image();
    const auto ticket = slot->prepare(move, true);
    if (!ticket) {
        return false;
    }
    retained = Proposal::capture(*slot, *ticket, writer, move);
    if (!retained || !retained->still_staged(*slot, *ticket, writer) ||
            slot->publish(*ticket, writer, true) != committed || !owner::attached(*slot, west)) {
        return false;
    }
    successor = slot->selected_image();
    if (parent.lock() == successor.lock() || !retained->selected_by(*slot, writer) ||
            !slot->detach(writer) || !owner::detached(*slot, successor.lock()) ||
            !retained->selected_by(*slot, writer) || retained->still_staged(*slot, *ticket, writer)) {
        return false;
    }
}
if (!check(!parent.expired() && !successor.expired(),
            "proposal keeps both images alive after the source slot and providers are destroyed")) {
    return false;
}
"""
PEER_LIFETIME = PROVIDERS + """
    auto peer = CellMoveSave::create(types, *clock, writer, move.parent, move.tail, draft,
            WorldCheckpoint{ 7, owner::rows, {} });
    if (!peer || peer->selected_image() == parent.lock() || retained->selected_by(*peer, writer)) {
        return false;
    }
    const auto ticket = peer->prepare(move, true);
    if (!ticket) {
        return false;
    }
    const auto local = Proposal::capture(*peer, *ticket, writer, move);
    if (!local || !local->still_staged(*peer, *ticket, writer) ||
            retained->still_staged(*peer, *ticket, writer) ||
            peer->publish(*ticket, writer, true) != committed ||
            peer->selected_image() == successor.lock() || !local->selected_by(*peer, writer) ||
            retained->selected_by(*peer, writer) || peer->receipt(move, writer) != committed ||
            parent.expired() || successor.expired()) {
        return false;
    }
    retained.reset();
    return check(parent.expired() && successor.expired() && owner::attached(*peer, west) &&
            local->selected_by(*peer, writer) && peer->receipt(move, writer) == committed,
            "releasing the proposal frees both source images and preserves the equal-receipt peer");
"""


class ProposalLifetimeCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.scenario = body(cls.source, "bool detached_proposal_lifetime()")

    def assert_lifetime(self, scenario):
        # Check the entire scope so extra image or slot owners cannot outlive the source block.
        self.assertEqual(scenario, compact(SETUP + SOURCE_SCOPE + PEER_LIFETIME))

    def rejects_mutations(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_only_the_proposal_keeps_both_images_past_source_destruction(self):
        self.rejects_mutations(
            self.scenario, self.assert_lifetime,
            ("} if (!check(!parent.expired()",
             "} auto surviving = parent.lock(); if (!check(!parent.expired()"),
            ("retained.reset();", "auto surviving = successor.lock(); retained.reset();"),
            ("successor = slot->selected_image();",
             "successor = slot->selected_image(); retained.reset();"),
            ("!slot->detach(writer) ||", ""),
            ("!parent.expired() && !successor.expired()", "!parent.expired() || !successor.expired()"),
            (SOURCE_SCOPE, SOURCE_SCOPE.replace("}\nif (!check", "if (!check") + "}"),
        )

    def test_same_receipt_peer_selects_only_its_own_proposal(self):
        self.rejects_mutations(
            self.scenario, self.assert_lifetime,
            ("peer->selected_image() == parent.lock() ||", ""),
            ("peer->selected_image() == successor.lock() ||", ""),
            ("retained->still_staged(*peer, *ticket, writer) ||", ""),
            ("retained->selected_by(*peer, writer) || peer->receipt",
             "local->selected_by(*peer, writer) || peer->receipt"),
            ("const auto local = Proposal::capture(*peer, *ticket, writer, move);",
             "const auto local = retained;"),
        )

    def test_only_releasing_the_proposal_expires_both_images(self):
        self.rejects_mutations(
            self.scenario, self.assert_lifetime,
            ("parent.expired() || successor.expired()", "parent.expired() && successor.expired()"),
            ("retained.reset();", "auto retained_copy = retained; retained.reset();"),
            ("retained.reset();", "peer.reset();"),
            ("retained.reset();", ""),
            ("parent.expired() && successor.expired()", "parent.expired() || successor.expired()"),
            ("local->selected_by(*peer, writer) && peer->receipt(move, writer) == committed",
             "peer->receipt(move, writer) == committed"),
        )

    def test_wrapper_propagates_the_scenario_result(self):
        expected = "return egp::native_world_test::proposal_lifetime_cases::detached_proposal_lifetime();"

        def verify(source):
            self.assertEqual(body(source, "bool run_proposal_lifetime_cases()"), compact(expected))

        self.rejects_mutations(self.source, verify, (expected, "return true;"))
