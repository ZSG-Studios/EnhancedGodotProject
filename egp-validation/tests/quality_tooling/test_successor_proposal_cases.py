"""Portable omission controls for the trusted successor proposal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/successor_proposal_cases.h"


class SuccessorProposalCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.run_body = body(cls.source, "inline bool run()")

    def check_mutations(self, source, verify, mutations):
        verify(source)
        for old, new in mutations:
            needle, replacement = compact(old), compact(new)
            with self.subTest(mutation=old):
                self.assertEqual(source.count(needle), 1)
                self.assertNotEqual(needle, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, replacement, 1))

    def test_q80_survives_loss_and_exact_restage_rejects_abandoned_q81(self):
        def verify(source):
            require_order(
                source,
                "const auto q80 = Proposal::capture(*slot, *initial, writer, first);",
                "!q80 || !q80->still_staged(*slot, *initial, writer) || q80->selected_by(*slot, writer) || "
                "slot->publish(*initial, writer, true) != moves::first_result",
                "const auto selected_s = [&] { return owner::selected(*slot, s) && q80->selected_by(*slot, writer) && "
                "!q80->still_staged(*slot, *initial, writer); };",
                "const auto lost = slot->prepare_successor(s, second, true);",
                "const auto abandoned = Proposal::capture(*slot, *lost, writer, second);",
                "!abandoned || !abandoned->still_staged(*slot, *lost, writer) || abandoned->selected_by(*slot, writer) || "
                "!selected_s() || !slot->detach(writer) || !owner::detached(*slot, s) || !selected_s() || "
                "abandoned->still_staged(*slot, *lost, writer) || abandoned->selected_by(*slot, writer) || "
                "!slot->recover_latest(writer, s) || !selected_s() || !moves::attached(*slot, moves::Stage::S) || "
                "abandoned->still_staged(*slot, *lost, writer) || abandoned->selected_by(*slot, writer)",
                "const auto fresh = slot->prepare_successor(s, second, true); "
                "if (!fresh || fresh->epoch == lost->epoch) { return false; }",
                "winner = Proposal::capture(*slot, *fresh, writer, second);",
                "const auto abandoned_inert = [&] { return !abandoned->selected_by(*slot, writer) && "
                "!abandoned->still_staged(*slot, *lost, writer) && !abandoned->still_staged(*slot, *fresh, writer); };",
                "!winner || !selected_s() || !abandoned_inert() || winner->selected_by(*slot, writer) || "
                "winner->still_staged(*slot, *lost, writer) || slot->publish(*lost, writer, true) || "
                "!winner->still_staged(*slot, *fresh, writer) || slot->receipt(first, writer) != moves::first_result || "
                "slot->receipt(second, writer) || slot->publish(*fresh, writer, true) != moves::second_result",
            )

        self.check_mutations(self.run_body, verify, (
            ("!q80->still_staged(*slot, *initial, writer) ||", ""),
            ("owner::selected(*slot, s) && q80->selected_by(*slot, writer)", "owner::selected(*slot, s)"),
            ("!slot->recover_latest(writer, s) || !selected_s() ||", "!slot->recover_latest(writer, s) ||"),
            ("const auto fresh = slot->prepare_successor(s, second, true);",
             "const auto fresh = slot->prepare_successor(s, first, true);"),
            ("fresh->epoch == lost->epoch", "false"),
            ("!abandoned->still_staged(*slot, *lost, writer) &&", ""),
            ("&& !abandoned->still_staged(*slot, *fresh, writer)", ""),
            ("slot->publish(*lost, writer, true) ||", ""),
            ("!winner->still_staged(*slot, *fresh, writer) ||", ""),
            ("slot->receipt(second, writer) || slot->publish(*fresh", "slot->publish(*fresh"),
        ))

    def test_only_fresh_q81_selects_t_and_receipts_survive_recovery(self):
        def verify(source):
            require_order(
                source,
                "slot->publish(*fresh, writer, true) != moves::second_result",
                "const auto t = slot->selected_image();",
                "const auto only_winner = [&] { return owner::selected(*slot, t) && !q80->selected_by(*slot, writer) && "
                "!q80->still_staged(*slot, *initial, writer) && !q80->still_staged(*slot, *fresh, writer) && "
                "abandoned_inert() && winner->selected_by(*slot, writer) && "
                "!winner->still_staged(*slot, *fresh, writer); };",
                "if (!only_winner() || !moves::attached(*slot, moves::Stage::T) || "
                "slot->receipt(first, writer) != moves::first_result || slot->receipt(second, writer) != moves::second_result || "
                "!slot->detach(writer) || !owner::detached(*slot, t) || !only_winner() || "
                "slot->receipt(first, writer) || slot->receipt(second, writer) || "
                "!slot->recover_latest(writer, t) || !only_winner() || !moves::attached(*slot, moves::Stage::T)) "
                "{ return false; }",
                "winner.reset(); return middle.expired() && slot->receipt(first, writer) == moves::first_result && "
                "slot->receipt(second, writer) == moves::second_result && moves::attached(*slot, moves::Stage::T);",
            )

        self.check_mutations(self.run_body, verify, (
            ("owner::selected(*slot, t) && !q80->selected_by(*slot, writer) &&", "owner::selected(*slot, t) &&"),
            ("abandoned_inert() && winner->selected_by(*slot, writer)", "winner->selected_by(*slot, writer)"),
            ("&& !winner->still_staged(*slot, *fresh, writer);", ";"),
            ("slot->receipt(second, writer) != moves::second_result ||", ""),
            ("!owner::detached(*slot, t) || !only_winner() ||", "!owner::detached(*slot, t) ||"),
            ("slot->receipt(first, writer) || slot->receipt(second, writer) ||", "slot->receipt(first, writer) ||"),
            ("!slot->recover_latest(writer, t) || !only_winner() ||", "!slot->recover_latest(writer, t) ||"),
            ("middle.expired() && slot->receipt(first, writer) == moves::first_result &&", "middle.expired() &&"),
            ("slot->receipt(second, writer) == moves::second_result &&", ""),
        ))

    def test_strong_observations_end_before_weak_checks(self):
        def verify(source):
            require_order(
                source,
                "std::weak_ptr<CellMoveSave::Image::element_type> middle; std::optional<Proposal> winner; "
                "CellMoveRequest second; {",
                "const auto q80 = Proposal::capture(*slot, *initial, writer, first);",
                "const auto s = slot->selected_image(); middle = s;",
                "auto reader = CellMovePublication::recover(registry, *clock, writer, s);",
                "const auto abandoned = Proposal::capture(*slot, *lost, writer, second);",
                "if (!fresh || fresh->epoch == lost->epoch) { return false; } "
                "winner = Proposal::capture(*slot, *fresh, writer, second);",
                "!slot->recover_latest(writer, t) || !only_winner() || !moves::attached(*slot, moves::Stage::T)) "
                "{ return false; } } if (middle.expired() || !winner->selected_by(*slot, writer)) { return false; }",
                "winner.reset(); return middle.expired() &&",
            )

        self.check_mutations(self.run_body, verify, (
            ("std::weak_ptr<CellMoveSave::Image::element_type> middle;", "CellMoveSave::Image middle;"),
            ("CellMoveRequest second; {", "CellMoveRequest second;"),
            ("winner = Proposal::capture(*slot, *fresh, writer, second);",
             "const auto winner = Proposal::capture(*slot, *fresh, writer, second);"),
            ("if (middle.expired() ||", "if (!middle.expired() ||"),
            ("winner.reset(); return middle.expired() &&", "return middle.expired() &&"),
        ))

    def test_unique_global_wrapper_forwards_fixture_failure(self):
        signature = "inline bool run_successor_proposal_cases()"
        delegation = "return egp::native_world_test::successor_proposal_cases::run();"

        def verify(source):
            self.assertEqual(source.count(compact(signature)), 1)
            self.assertEqual(body(source, signature), compact(delegation))
            namespace_body = body(source, "namespace egp::native_world_test::successor_proposal_cases")
            self.assertNotIn(compact(signature), namespace_body)
            self.assertTrue(source.endswith(compact(signature + " {" + delegation + "}")))

        self.check_mutations(self.source, verify, (
            (delegation, "return egp::native_world_test::cell_move_successor_cases::run();"),
            (delegation, "return true;"),
            (signature, signature + " { return true; } " + signature),
        ))


if __name__ == "__main__":
    unittest.main()
