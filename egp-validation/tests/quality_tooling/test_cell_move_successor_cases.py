"""Portable assertion and omission controls for the real two-move fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/cell_move_successor_cases.h"


class CellMoveSuccessorCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_fragments(self, source, fragments, mutations):
        require_order(source, *fragments)
        for old, new in mutations:
            with self.subTest(mutation=old):
                needle = compact(old)
                replacement = compact(new)
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, replacement)
                with self.assertRaises(AssertionError):
                    require_order(source.replace(needle, replacement, 1), *fragments)

    def test_live_placement_and_recovered_receipts(self):
        self.check_fragments(body(self.source, "inline bool placement("), (
            "if (!cells.active(west) || !cells.active(east) || world.snapshot() != owner::rows || "
            "!world.retired_ids().empty() || world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } })",
            "const auto cell = root == east_root ? (stage == Stage::P ? east : west) : "
            "(stage == Stage::T ? east : west);",
            "!member || !owns(cells, row.id, root, cell) || member->order != (row.id == east_root ? 1u : 0u) || "
            "!world.alive(handle) || world.parent(handle) != (row.parent ? world.find(row.parent) : Handle{})",
        ), (
            ("(stage == Stage::P ? east : west)", "east"),
            ("(stage == Stage::T ? east : west)", "west"),
            ("!owns(cells, row.id, root, cell)", "false"),
            ("!world.alive(handle) ||", ""),
            ("world.parent(handle) != (row.parent ? world.find(row.parent) : Handle{})", "false"),
        ))
        self.check_fragments(body(self.source, "inline bool recovered("), (
            "const auto count = stage == Stage::P ? 0u : (stage == Stage::S ? 1u : 2u);",
            "const auto a = reader.receipt(first); const auto b = reader.receipt(second);",
            "return placement(world, reader.cells(), stage) && reader.draft().revision() == first.draft_revision + count && "
            "reader.draft().scene().entry.revision == first.entry_revision + count && "
            "reader.draft().id(first.root) == east_root && reader.draft().id(second.root) == west_root && "
            "(stage == Stage::P ? !a : a == first_result) && (stage == Stage::T ? b == second_result : !b) &&",
            "{ west_child, world.find(west_child), east_child },",
            "{ east_child, world.find(east_child), west_root, ComponentSwitch{ false } },",
            "reader.tags()->contains(world.find(east_root), raw::tagged);",
        ), (
            ("stage == Stage::P ? !a : a == first_result", "!a"),
            ("stage == Stage::T ? b == second_result : !b", "b == second_result"),
            ("first.entry_revision + count", "first.entry_revision"),
            ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
        ))

    def test_refused_cancelled_and_failed_attempts_keep_s(self):
        self.check_fragments(body(self.source, "inline bool refusals("), (
            "return owner::selected(slot, s) && attached(slot, Stage::S) && before.matches(*slot.world()) && "
            "slot.receipt(first, writer) == first_result && !slot.receipt(second, writer);",
            "reused.operation = first.operation; auto stale = second; --stale.identity.term;",
            "if (!unchanged() || slot.receipt(reused, writer) || slot.prepare_successor(s, reused, true) || "
            "slot.prepare(second, true) || slot.prepare_successor(p, second, true) || slot.prepare_successor(sibling, second, true) || "
            "slot.prepare_successor(Image{ sibling, s.get() }, second, true) || "
            "slot.prepare_successor(Image{ s, sibling.get() }, second, true) || "
            "slot.prepare_successor(s, stale, true) || slot.prepare_successor(s, second, false) || !unchanged()",
            "if (!cancelled || !slot.cancel(*cancelled, writer) || !unchanged()) { return false; }",
            "if (!fenced || slot.publish(*cancelled, writer, true) || slot.prepare_successor(s, second, true) != fenced || "
            "slot.publish(*fenced, stale.identity, true) || slot.cancel(*fenced, writer) || !unchanged()) { return false; }",
            "if (!blocked || slot.publish(*blocked, writer, false) || slot.cancel(*blocked, writer) || !unchanged()) { return false; }",
            "return lost && slot.detach(writer) && owner::detached(slot, s) && slot.recover_latest(writer, s) && "
            "attached(slot, Stage::S) && slot.world()->epoch() != before.epoch && !slot.publish(*lost, writer, true) && "
            "owner::selected(slot, s) && slot.receipt(first, writer) == first_result && !slot.receipt(second, writer);",
        ), (
            ("before.matches(*slot.world()) &&", ""),
            ("slot.receipt(reused, writer) ||", ""),
            ("slot.prepare_successor(sibling, second, true) ||", ""),
            ("slot.prepare_successor(Image{ s, sibling.get() }, second, true) ||", ""),
            ("!slot.cancel(*cancelled, writer) ||", ""),
            ("slot.publish(*fenced, stale.identity, true)", "slot.publish(*fenced, writer, true)"),
            ("slot.cancel(*blocked, writer) ||", ""),
            ("!slot.publish(*lost, writer, true) &&", ""),
        ))

    def test_exact_retries_and_changed_request_refusal_at_t(self):
        self.check_fragments(body(self.source, "inline bool retries("), (
            "changed_first.root.object = Object{ 2 };",
            "changed_second.owner = west_child;",
            "third.operation = 82; third.parent = second_result.generation; third.tail = second_result.tail;",
            "return slot.receipt(first, writer) == first_result && slot.receipt(second, writer) == second_result && "
            "!slot.receipt(changed_first, writer) && !slot.receipt(changed_second, writer) && "
            "!slot.receipt(first, stale) && !slot.receipt(second, stale) && "
            "!slot.prepare(first, true) && !slot.prepare(second, true) && "
            "!slot.prepare_successor(t, first, true) && !slot.prepare_successor(t, second, true) && "
            "!slot.prepare_successor(t, changed_first, true) && !slot.prepare_successor(t, changed_second, true) && "
            "!slot.prepare(third, true) && !slot.prepare_successor(t, third, true) && "
            "slot.receipt(first, writer) == first_result && slot.receipt(second, writer) == second_result && "
            "owner::selected(slot, t) && attached(slot, Stage::T) && before.matches(*slot.world());",
        ), (
            ("changed_second.owner = west_child;", ""),
            ("!slot.receipt(changed_first, writer) &&", ""),
            ("!slot.prepare_successor(t, changed_second, true) &&", ""),
            ("!slot.prepare_successor(t, third, true) &&", ""),
            ("attached(slot, Stage::T) && before.matches(*slot.world())", "attached(slot, Stage::T)"),
        ))

    def test_real_successor_and_separate_recovery(self):
        self.check_fragments(self.source, (
            "inline constexpr CellMoveReceipt first_result{ 80, 10, 24, 7 };",
            "inline constexpr CellMoveReceipt second_result{ 81, 11, 25, 7 };",
        ), (
            ("second_result{ 81, 11, 25, 7 }", "second_result{ 80, 10, 24, 7 }"),
        ))
        self.check_fragments(body(self.source, "inline bool run()"), (
            "auto slot = CellMoveSave::create(registry, *clock, writer, first.parent, first.tail, draft, saved, policy);",
            "if (!slot || !attached(*slot, Stage::P) || slot->receipt(first, writer))",
            "if (!initial || slot->publish(*initial, writer, true) != first_result || !attached(*slot, Stage::S))",
            "second = { writer, 81, receipt->generation, receipt->tail, reader->draft().revision(), "
            "reader->draft().scene().entry.revision, { instance, { Placement{ 1 } }, Object{ 1 } }, west_root, west, east };",
            "if (!ancestor || !branch || !recovered(*ancestor, Stage::P, first, second) || "
            "!recovered(*reader, Stage::S, first, second))",
            "branch->publish(*fork, writer, true) != first_result || branch->published() == s || "
            "!recovered(*branch, Stage::S, first, second) || !refusals(*slot, p, s, branch->published(), first, second)",
            "const auto ticket = slot->prepare_successor(s, second, true);",
            "retained = CellSaveProposal::capture(*slot, *ticket, writer, second); "
            "const Observation live(*slot->world());",
            "auto alternate = second; alternate.root = first.root; alternate.owner = first.owner; "
            "auto stale = writer; --stale.term;",
            "if (!retained || slot->receipt(first, writer) != first_result || slot->receipt(second, writer) || "
            "slot->receipt(first, stale) || slot->cancel(*ticket, stale) || "
            "slot->prepare_successor(s, alternate, true) || slot->prepare_successor(s, second, true) != ticket || "
            "!owner::selected(*slot, s) || !attached(*slot, Stage::S) || !live.matches(*slot->world())) "
            "{ return false; }",
            "if (!retained->still_staged(*slot, *ticket, writer) || retained->selected_by(*slot, writer) || "
            "slot->publish(*ticket, writer, true) != second_result || !attached(*slot, Stage::T) || "
            "slot->receipt(first, writer) != first_result || slot->receipt(second, writer) != second_result || "
            "!slot->detach(writer) || !retained->selected_by(*slot, writer)) { return false; }",
            "slot->recover_latest(writer, p) || slot->recover_latest(writer, s) || "
            "slot->recover_latest(writer, branch->published()) || !owner::detached(*slot, t) || "
            "!slot->recover_latest(writer, t) || !retries(*slot, t, first, second) || "
            "slot->world()->epoch() == live.epoch || slot->publish(*ticket, writer, true)",
            "for (const auto handle : live.handles) { if (slot->world()->alive(handle)) { return false; } }",
            "!recovered(*ancestor, Stage::P, first, second) || !recovered(*reader, Stage::S, first, second) || "
            "ancestor->world().epoch() == reader->world().epoch()",
        ), (
            ("writer, 81, receipt->generation, receipt->tail", "writer, 81, first.parent, first.tail"),
            ("branch->published() == s ||", ""),
            ("!refusals(*slot, p, s, branch->published(), first, second)", "false"),
            ("alternate.root = first.root;", ""),
            ("alternate.owner = first.owner;", ""),
            ("!retained || slot->receipt(first, writer) != first_result ||",
             "!retained || !slot->receipt(first, writer) ||"),
            ("slot->receipt(second, writer) || slot->receipt(first, stale)", "slot->receipt(first, stale)"),
            ("slot->cancel(*ticket, stale) ||", ""),
            ("slot->prepare_successor(s, alternate, true) ||", ""),
            ("slot->prepare_successor(s, alternate, true) || "
             "slot->prepare_successor(s, second, true) != ticket", "slot->prepare_successor(s, alternate, true)"),
            ("!live.matches(*slot->world())", "false"),
            ("!retained->still_staged(*slot, *ticket, writer) ||", ""),
            ("slot->publish(*ticket, writer, true) != second_result", "false"),
            ("!attached(*slot, Stage::T) || slot->receipt(first, writer) != first_result ||",
             "!attached(*slot, Stage::T) ||"),
            ("slot->receipt(second, writer) != second_result || !slot->detach(writer)", "!slot->detach(writer)"),
            ("slot->recover_latest(writer, s) ||", ""),
            ("!retries(*slot, t, first, second) ||", ""),
            ("slot->world()->epoch() == live.epoch ||", ""),
        ))

    def test_proposal_release_and_final_aggregation(self):
        self.check_fragments(body(self.source, "inline bool run()"), (
            "} if (middle.expired() || !retained->selected_by(*slot, writer)) { return false; } retained.reset();",
            "if (!middle.expired() || original.expired() || !retries(*slot, latest, first, second) || "
            "!slot->detach(writer) || !owner::historical(slot->inspect_parent(writer, first)) || "
            "!owner::detached(*slot, latest) || !slot->recover_latest(writer, latest) || "
            "!retries(*slot, latest, first, second))",
            "auto final_reader = CellMovePublication::recover(registry, *clock, writer, latest, policy);",
            "if (!final_reader || final_reader->world().epoch() == slot->world()->epoch() || "
            "!recovered(*final_reader, Stage::T, first, second) || clock->completed() != 7)",
            "const std::weak_ptr last{ latest }; final_reader.reset(); latest.reset(); slot.reset(); "
            "return original.expired() && last.expired();",
        ), (
            ("retained.reset();", ""),
            ("!middle.expired() || original.expired()", "original.expired()"),
            ("!owner::historical(slot->inspect_parent(writer, first)) ||", ""),
            ("!slot->recover_latest(writer, latest) ||", ""),
            ("final_reader.reset();", ""),
            ("return original.expired() && last.expired();", "return true;"),
        ))
        wrapper = body(self.source, "inline bool run_cell_move_successor_cases()")
        self.check_fragments(wrapper, (
            "return egp::native_world_test::cell_move_successor_cases::run();",
        ), (
            ("return egp::native_world_test::cell_move_successor_cases::run();",
             "return egp::native_world_test::cell_move_owner_cases::run();"),
        ))


if __name__ == "__main__":
    unittest.main()
