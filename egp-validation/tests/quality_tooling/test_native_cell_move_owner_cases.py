"""Check that the native cell-move owner fixture retains its discriminators."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/cell_move_owner_cases.h"


class CellMoveOwnerFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def check_mutations(self, verify, *mutations):
        verify(self.source)
        for old, new in mutations:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(self.source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(self.source.replace(needle, compact(new), 1))

    def test_wrapper_and_pending_candidate_failures(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_cell_move_owner_cases()"),
                             compact("return egp::native_world_test::cell_move_owner_cases::exercise();"))
            require_order(body(source, "inline bool exercise()"),
                          "const auto interrupted = save->prepare(move, true);",
                          "if (!check(interrupted && save->detach(writer) && detached(*save, parent_watch.lock()) && "
                          "!save->inspect_parent(writer, move) && !save->publish(*interrupted, writer, true) && "
                          "save->recover_latest(writer, parent_watch.lock()) && attached(*save, east) && "
                          "!save->receipt(move, writer) && save->world()->epoch() != interrupted->epoch, "
                          '"pending loss recovers only the selected parent")) { return false; }',
                          "const auto rejected = save->prepare(move, true);",
                          "save->prepare(move, true) == rejected && !save->publish(*rejected, foreign, true) && "
                          "!save->cancel(*rejected, writer) && !save->publish(*rejected, writer, true) && "
                          "!save->receipt(move, writer) && selected(*save, parent_watch.lock()) && attached(*save, east) && "
                          'before.matches(*save->world()), "failed writer recheck consumes only the candidate")) { return false; }',
                          "const auto retry = save->prepare(move, true);",
                          "if (!check(retry && *retry != *rejected && retry->epoch == before.epoch && "
                          "!save->publish(*interrupted, writer, true) && save->prepare(move, true) == retry && "
                          "selected(*save, parent_watch.lock()) && !save->receipt(move, writer) && before.matches(*save->world()), "
                          '"stale completion leaves the fresh pending ticket intact")) { return false; }')

        self.check_mutations(
            verify,
            ("return egp::native_world_test::cell_move_owner_cases::exercise();", "return true;"),
            ("save->world()->epoch() != interrupted->epoch", "true"),
            ("!save->publish(*rejected, foreign, true)", "!save->publish(*rejected, writer, false)"),
            ("!save->cancel(*rejected, writer) &&", ""),
            ("save->prepare(move, true) == retry", "save->prepare(move, true).has_value()"),
            ("*retry != *rejected", "*retry == *rejected"),
        )

    def test_image_identity_and_refused_recovery_leave_selection_detached(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool selected("), compact(
                "const auto actual = save.selected_image(); "
                "return actual && actual == image && !actual.owner_before(image) && !image.owner_before(actual);"))
            self.assertEqual(body(source, "inline bool detached("), compact(
                "return !save.world() && !save.cells() && selected(save, image);"))
            require_order(body(source, "inline Image sibling("),
                          "CellMovePublication::recover(registry, clock, writer, parent)",
                          "if (!ticket || branch->publish(*ticket, writer, true) != committed || "
                          "branch->receipt(move) != committed || branch->publish(*ticket, writer, true) || "
                          "!placement(branch->world(), branch->cells(), west)) { return {}; }",
                          "return branch->published();")
            require_order(body(source, "inline bool rejects_branches("),
                          "--lower.term; ++higher.term;",
                          "return !save.recover_latest(identity, candidate) && detached(save, latest);",
                          "return other && other != latest && other != parent && refuses(writer, {}) && "
                          "refuses(writer, parent) && refuses(writer, other) && refuses(lower, latest) && "
                          "refuses(higher, latest) && refuses(writer, Image{ other, latest.get() }) && "
                          "refuses(writer, Image{ latest, other.get() });")
            require_order(body(source, "inline bool exercise()"),
                          "const auto other = sibling(registry, *clock, parent, move);",
                          'if (!check(rejects_branches(*save, parent, latest, other), '
                          '"only the exact selected successor can attach")) { return false; }')

        self.check_mutations(
            verify,
            (" && !actual.owner_before(image) && !image.owner_before(actual)", ""),
            ("!save.world() && !save.cells()", "!save.world()"),
            ("return branch->published();", "return parent;"),
            (" || branch->receipt(move) != committed || branch->publish(*ticket, writer, true) || "
             "!placement(branch->world(), branch->cells(), west)", ""),
            (" && refuses(writer, other)", ""),
            (" && refuses(higher, latest)", ""),
            (" && refuses(writer, Image{ other, latest.get() })", ""),
            ("rejects_branches(*save, parent, latest, other)", "bool(other)"),
        )

    def test_attached_checks_live_placement_at_requested_destination(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool attached("),
                compact("return save.world() && save.cells() && placement(*save.world(), *save.cells(), destination);"),
            )

        self.check_mutations(
            verify,
            (" && placement(*save.world(), *save.cells(), destination)", ""),
            ("placement(*save.world(), *save.cells(), destination)",
             "placement(*save.world(), *save.cells(), east)"),
        )

    def test_commit_recovery_preserves_history_and_refuses_replay(self):
        def verify(source):
            require_order(body(source, "inline bool placement("),
                          "world.snapshot() == rows && world.retired_ids().empty()",
                          "owns(cells, east_root, east_root, destination)",
                          "owns(cells, east_child, east_root, destination)")
            require_order(body(source, "inline bool exercise()"),
                          "if (!save->publish(*retry, writer, true)) { return false; }",
                          "const std::weak_ptr latest_watch{ save->selected_image() };",
                          "if (!save->detach(writer)) { return false; }",
                          "if (!historical(view) || !detached(*save, latest_watch.lock())) { return false; }",
                          "view->records.clear(); view->membership.clear();",
                          "if (!historical(save->inspect_parent(writer, move)) || !detached(*save, latest_watch.lock())) "
                          "{ return false; }",
                          "for (int restart = 0; restart < 2; ++restart)",
                          "!save->recover_latest(writer, latest) || !attached(*save, west) || "
                          "save->world()->epoch() == previous.epoch || !selected(*save, latest)",
                          "if (save->world()->alive(handle)) { return false; }",
                          "save->receipt(move, writer) == committed && !save->recover_latest(writer, latest) && "
                          "!save->inspect_parent(writer, move) && !save->receipt(move, foreign) && "
                          "!save->receipt(foreign_request, writer) && !save->detach(foreign)",
                          "save->receipt(move, writer) == committed && !save->prepare(move, true) && "
                          "!save->publish(*retry, writer, true) && save->receipt(move, writer) == committed && "
                          "selected(*save, latest) && attached(*save, west) && previous.matches(*save->world()) && "
                          'save->detach(writer) && detached(*save, latest), "recovering the committed reply never moves the '
                          'placement twice")) { return false; }',
                          "if (!clock->advance(10) || clock->begin_tick() != 8 || !clock->complete_tick(8) || "
                          "save->recover_latest(writer, latest_watch.lock()) || !detached(*save, latest_watch.lock()) || "
                          "parent_watch.expired()) { return false; }",
                          'save.reset(); return check(parent_watch.expired() && latest_watch.expired(), '
                          '"slot release frees both retained generations");')

        self.check_mutations(
            verify,
            ("owns(cells, east_child, east_root, destination)", "owns(cells, east_child, east_root, east)"),
            ("!historical(save->inspect_parent(writer, move))", "false"),
            ("restart < 2", "restart < 1"),
            ("save->world()->epoch() == previous.epoch", "false"),
            ("if (save->world()->alive(handle)) { return false; }", ""),
            (" && !save->prepare(move, true)", ""),
            ("!save->publish(*retry, writer, true) && save->receipt(move, writer) == committed",
             "save->receipt(move, writer) == committed"),
            ("save->recover_latest(writer, latest_watch.lock())", "false"),
            (" || !detached(*save, latest_watch.lock()) || parent_watch.expired()", ""),
            ("parent_watch.expired() && latest_watch.expired()", "latest_watch.expired()"),
        )
