"""Portable source controls for the resident move-value fixture."""
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"


class MoveValueFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (NATIVE / "cell_move_value_cases.h").read_text(encoding="utf-8")
        cls.source = compact(cls.raw)
        cls.owner = compact((NATIVE / "cell_move_owner_cases.h").read_text(encoding="utf-8"))

    def reject(self, verify, *mutations, source=None):
        source = self.source if source is None else source
        verify(source)
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(new), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_capture_preserves_staged_ownership_and_rejects_stale_tickets(self):
        def verify(source):
            capture = body(source, "inline std::optional<Trace> capture()")
            self.assertEqual(capture.count("slot->prepare_successor("), 5)
            self.assertEqual(capture.count("Value::staged("), 13)
            self.assertEqual(capture.count("returnTrace{"), 1)
            self.assertNotIn("returntrue;", capture)
            require_order(
                capture,
                "const auto staged_s = Value::staged(*slot, *start, writer, first);",
                "staged_s->matches(*kp) || Value::selection(*slot, writer) != kp",
                "!staged_s->matches(*ks) || !s->matches(*ks) || Value::staged(*slot, *start, writer, first)",
                "current && current->matches(*ks) && Value::selection(*slot, writer) == ks && "
                "before.matches(*slot->world()) && moves::attached(*slot, Stage::S) && "
                "slot->receipt(first, writer) == moves::first_result && !slot->receipt(second, writer)",
                "slot->prepare_successor(image, second, false) || !unchanged()",
                "const auto a = slot->prepare_successor(image, second, true);",
                "!cancelled || cancelled->matches(*ks) || !unchanged() || !slot->cancel(*a, writer) || "
                "Value::staged(*slot, *a, writer, second) || !unchanged()",
                "const auto b = slot->prepare_successor(image, second, true);",
                "!b || *b == *a",
                "!refused || refused->matches(*ks) || slot->publish(*b, writer, false) || "
                "Value::staged(*slot, *b, writer, second) || slot->publish(*b, writer, true) || !unchanged()",
                "const auto c = slot->prepare_successor(image, second, true);",
                "!c || *c == *a || *c == *b || slot->prepare_successor(image, second, true) != c",
                "auto changed = second; ++changed.operation;",
                "!staged_t || staged_t->matches(*ks) || Value::staged(*slot, *c, wrong, second) || "
                "Value::staged(*slot, *c, writer, changed) || Value::staged(*slot, *a, writer, second) || "
                "slot->cancel(*a, writer) || slot->publish(*b, writer, true) || !unchanged()",
                "const auto repeated = Value::staged(*slot, *c, writer, second);",
                "slot->publish(*c, writer, true) != moves::second_result || "
                "slot->publish(*c, writer, true) || Value::staged(*slot, *c, writer, second)",
                "slot->receipt(first, writer) != moves::first_result || slot->receipt(second, writer) != moves::second_result",
                "!kt || !slot->detach(writer) || Value::selection(*slot, writer) != kt || "
                "Value::staged(*slot, *c, writer, second)",
                "const auto t = Value::selected(*slot, writer);",
                "!t || !t->matches(*kt)",
            )

        self.reject(
            verify,
            ("staged_s->matches(*kp) || Value::selection(*slot, writer) != kp", "false"),
            ("!staged_s->matches(*ks) || !s->matches(*ks)", "!s->matches(*ks)"),
            ("before.matches(*slot->world()) && moves::attached(*slot, Stage::S)", "true"),
            ("slot->prepare_successor(image, second, false) || !unchanged()", "false"),
            ("!slot->cancel(*a, writer) || Value::staged(*slot, *a, writer, second)", "!slot->cancel(*a, writer)"),
            ("slot->publish(*b, writer, false)", "slot->publish(*b, writer, true)"),
            ("!c || *c == *a || *c == *b", "!c"),
            ("Value::staged(*slot, *c, wrong, second)", "false"),
            ("Value::staged(*slot, *c, writer, changed)", "false"),
            ("slot->cancel(*a, writer) || slot->publish(*b, writer, true)", "false"),
            ("const auto repeated = Value::staged(*slot, *c, writer, second);", "const auto repeated = staged_t;"),
            ("slot->publish(*c, writer, true) || Value::staged(*slot, *c, writer, second)", "false"),
            ("!slot->detach(writer) || Value::selection(*slot, writer) != kt", "false"),
            ("!t || !t->matches(*kt)", "!t"),
        )

    def test_siblings_share_outcomes_but_only_the_winning_attempt_matches(self):
        def verify(source):
            retained = body(source, "inline bool retained(")
            require_order(
                retained,
                "const auto first = first_move(base);",
                "const CellMoveRequest second{ writer, 81, 10, 24, first.draft_revision + 1, "
                "first.entry_revision + 1, { instance, { Placement{ 1 } }, Object{ 1 } }, west_root, west, east };",
                "if (stage != Stage::P) { outcomes.push_back({ first, moves::first_result }); }",
                "if (stage == Stage::T) { outcomes.push_back({ second, moves::second_result }); }",
                "const auto count = outcomes.size();",
                "value.identity() != writer || value.generation() != 9 + count || value.tail() != 23 + count || "
                "value.outcomes() != outcomes || value.checkpoint() != payload()",
                "value.matches(trace.kp) != (stage == Stage::P) || value.matches(trace.ks) != (stage == Stage::S) || "
                "value.matches(trace.kt) != winner || value.matches(sibling.kp) || value.matches(sibling.ks) || "
                "value.matches(sibling.kt)",
            )
            self.assertEqual(retained.count("returntrue;"), 1)
            self.assertEqual(retained.count("returnfalse;"), 3)
            expected = (
                ("p", "P", "false"), ("staged_s", "S", "false"), ("s", "S", "false"),
                ("cancelled", "T", "false"), ("refused", "T", "false"), ("staged_t", "T", "true"),
                ("repeated", "T", "true"), ("t", "T", "true"),
            )
            self.assertEqual(tuple(re.findall(r"verify\(trace\.(\w+),Stage::(\w+),(true|false)\)", retained)), expected)
            suffix = "return " + " && ".join(f"verify(trace.{item}, Stage::{stage}, {win})" for item, stage, win in expected) + ";"
            self.assertTrue(retained.endswith(compact(suffix)))
            self.assertEqual(body(source, "inline bool run()"), compact("""
                const auto first = capture(); const auto sibling = capture(); const bool clocks = clock_refusals();
                return first && sibling && retained(*first, *sibling) && retained(*sibling, *first) && clocks;
            """))
            self.assertEqual(body(source, "inline bool run_cell_move_value_cases()"),
                             "returnegp::native_world_test::cell_move_value_cases::run();")

        self.reject(
            verify,
            ("const auto sibling = capture();", "const auto sibling = first;"),
            ("retained(*sibling, *first) && clocks", "clocks"),
            ("outcomes.push_back({ second, moves::second_result });", "outcomes.push_back({first, moves::second_result});"),
            ("value.generation() != 9 + count", "value.generation() != 9"),
            ("value.tail() != 23 + count", "value.tail() != 24 + count"),
            ("value.outcomes() != outcomes ||", ""),
            ("value.matches(sibling.kp) ||", ""),
            ("value.matches(sibling.ks) ||", ""),
            ("|| value.matches(sibling.kt)", ""),
            ("verify(trace.cancelled, Stage::T, false)", "verify(trace.cancelled, Stage::T, true)"),
            ("verify(trace.refused, Stage::T, false)", "verify(trace.refused, Stage::T, true)"),
            ("verify(trace.repeated, Stage::T, true) &&", ""),
            ("verify(trace.t, Stage::T, true);", "true;"),
            ("const auto &draft = value.draft();", "return true; const auto &draft = value.draft();"),
        )

    def test_retained_payload_checks_all_rows_links_tags_and_placements(self):
        def verify(source):
            self.assertEqual(body(source, "inline WorldCheckpoint payload()"), compact("""
                return { 7, cell_move_owner_cases::rows,
                    { { link_type(), { { west_child, east_child },
                    { east_child, west_root, ComponentSwitch{ false } } } } },
                    {}, TagSnapshot{ { raw::tagged, { east_root } } } };
            """))
            require_order(
                body(source, "inline bool retained("),
                "value.checkpoint() != payload() || value.types() != types",
                "value.active_cells() != std::vector<Cell>{ west, east } || !value.tag_policy() || "
                "value.tag_policy()->capacity != 4 || "
                "value.tag_policy()->declarations != std::vector<TagId>{ raw::tagged }",
                "draft.revision() != first.draft_revision + count || draft.scene().entry.revision != first.entry_revision + count",
                "draft.high_water() != base.high_water() || draft.id(first.root) != east_root || draft.id(second.root) != west_root || "
                "draft.id({ instance, { Placement{ 1 } }, Object{ 2 } }) != west_child || "
                "draft.id({ instance, { Placement{ 2 } }, Object{ 2 } }) != east_child",
                "for (const auto &row : cell_move_owner_cases::rows)",
                "const auto root = row.parent ? row.parent : row.id;",
                "const auto cell = root == east_root ? (stage == Stage::P ? east : west) : (stage == Stage::T ? east : west);",
                "const auto member = draft.member(row.id);",
                "!member || member->owner != instance || member->placed_root != root || member->cell != cell || "
                "member->order != (row.id == east_root ? 1u : 0u)",
            )

        def verify_rows(source):
            self.assertEqual(body(source, "inline const Snapshot rows"), compact("""
                { west_root, 0, { 2, 0, 0 } }, { west_child, west_root, { 0, 3, 0 } },
                { east_root, 0, { 9, 4, 1 } }, { east_child, east_root, { 0, 3, 0 } },
            """))

        self.reject(
            verify,
            ("{ west_child, east_child },", ""),
            ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
            ("TagSnapshot{ { raw::tagged, { east_root } } }", "TagSnapshot{}"),
            ("value.checkpoint() != payload() ||", ""),
            ("value.tag_policy()->capacity != 4", "false"),
            ("draft.high_water() != base.high_water() ||", ""),
            ("draft.id({ instance, { Placement{ 1 } }, Object{ 2 } }) != west_child", "false"),
            ("member->placed_root != root ||", ""),
            ("member->cell != cell ||", ""),
            ("member->order != (row.id == east_root ? 1u : 0u)", "false"),
        )
        self.reject(verify_rows, ("{ east_child, east_root, { 0, 3, 0 } },", ""),
                    ("{ west_child, west_root, { 0, 3, 0 } }", "{ west_child, 0, { 0, 3, 0 } }"),
                    source=self.owner)

    def test_trace_never_retains_a_strong_image(self):
        def verify(source):
            self.assertIn(compact("using Weak = std::weak_ptr<CellMoveSave::Image::element_type>;"), source)
            self.assertEqual(body(source, "struct Trace"),
                             compact("Value p, staged_s, s, cancelled, refused, staged_t, repeated, t; "
                                     "CellMoveSelection kp, ks, kt; Weak original, middle, latest;"))
            capture = body(source, "inline std::optional<Trace> capture()")
            self.assertNotIn("static", capture)
            require_order(capture, "const Weak original = slot->selected_image();",
                          "const auto image = slot->selected_image();",
                          "const Weak latest = slot->selected_image();",
                          "return Trace{ *p, *staged_s, *s, *cancelled, *refused, *staged_t, *repeated, *t, "
                          "*kp, *ks, *kt, original, Weak{ image }, latest };")
            self.assertTrue(body(source, "inline bool retained(").startswith(
                compact("if (!trace.original.expired() || !trace.middle.expired() || !trace.latest.expired()) { return false; }")))

        self.reject(
            verify,
            ("using Weak = std::weak_ptr<CellMoveSave::Image::element_type>;",
             "using Weak = std::shared_ptr<CellMoveSave::Image::element_type>;"),
            ("Weak original, middle, latest;", "Weak original, middle, latest; CellMoveSave::Image retained;"),
            ("original, Weak{ image }, latest", "original, Weak{}, latest"),
            ("const auto image = slot->selected_image();", "static const auto image = slot->selected_image();"),
            ("!trace.original.expired() ||", ""),
            ("!trace.middle.expired() ||", ""),
            ("|| !trace.latest.expired()", ""),
        )

    def test_pause_fraction_and_debt_refuse_both_values_without_moving_selection(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool clock_refusals()"), compact("""
                TypeRegistry registry;
                const auto clock = FixedStep::from_completed(10, 2, 7);
                const documents::Draft draft(fixture_scene(), west_root);
                if (!clock) { return false; }
                auto slot = open_slot(registry, *clock, draft);
                if (!slot || !moves::attached(*slot, Stage::P)) { return false; }
                const auto request = first_move(draft);
                const auto ticket = slot->prepare(request, true);
                const auto key = Value::selection(*slot, writer);
                if (!ticket || !key) { return false; }
                const auto pending = CellSaveProposal::capture(*slot, *ticket, writer, request);
                const Observation before(*slot->world());
                const auto probe = [&](bool clean, bool paused, std::uint64_t debt, std::uint64_t fraction) {
                    const auto selected = Value::selected(*slot, writer);
                    const auto staged = Value::staged(*slot, *ticket, writer, request);
                    return selected.has_value() == clean && staged.has_value() == clean &&
                        (!clean || (selected->matches(*key) && !staged->matches(*key))) &&
                        Value::selection(*slot, writer) == key && pending && pending->still_staged(*slot, *ticket, writer) &&
                        !slot->receipt(request, writer) && before.matches(*slot->world()) && moves::attached(*slot, Stage::P) &&
                        clock->paused() == paused && clock->duration() == 10 && clock->completed() == 7 && clock->begun() == 7 &&
                        clock->scheduled() == 7 + debt && clock->outstanding() == debt && clock->remainder() == fraction;
                };
                if (!probe(true, false, 0, 0)) { return false; }
                clock->pause();
                if (!probe(false, true, 0, 0)) { return false; }
                clock->resume();
                return probe(true, false, 0, 0) && clock->advance(1) && probe(false, false, 0, 1) &&
                    clock->advance(9) && probe(false, false, 1, 0) && slot->cancel(*ticket, writer);
            """))

        self.reject(
            verify,
            ("!probe(false, true, 0, 0)", "false"),
            ("clock->resume();", ""),
            ("probe(false, false, 0, 1)", "probe(true, false, 0, 1)"),
            ("clock->advance(9) && probe(false, false, 1, 0)", "probe(false, false, 0, 1)"),
            ("selected.has_value() == clean &&", ""),
            ("staged.has_value() == clean &&", ""),
            ("Value::selection(*slot, writer) == key &&", ""),
            ("pending && pending->still_staged(*slot, *ticket, writer) &&", ""),
            ("before.matches(*slot->world()) && moves::attached(*slot, Stage::P)", "true"),
            ("clock->scheduled() == 7 + debt &&", ""),
            ("clock->remainder() == fraction", "true"),
        )


if __name__ == "__main__":
    unittest.main()
