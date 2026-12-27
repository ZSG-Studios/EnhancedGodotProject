"""Source controls for selection witnesses in the resident reconstruction fixture."""

from pathlib import Path
import re
import unittest


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"
WITNESS = FIXTURES / "save_reconstruct_cases.h"
REFUSAL_MATCHES = {
    "!required": ("!value.matches(selection)",),
    "!rebuilt": ("rebuilt->matches(selection)",),
    "!current": ("!rebuilt->matches(*current)", "value.matches(*current)"),
    "!peer": (
        "!peer->value.matches(peer->selected)",
        "peer->value.matches(selection)",
        "value.matches(peer->selected)",
        "rebuilt->matches(peer->selected)",
        "peer->value.matches(*current)",
    ),
}


def compact(source):
    return re.sub(r"\s+", "", source)


def function_body(source, name):
    definition = re.search(
        rf"(?ms)^inline [^\n]*\b{re.escape(name)}\([^{{]*\)\s*\{{\n(.*?)^\}}", source
    )
    if definition is None:
        raise AssertionError(f"Missing fixture definition {name}")
    return definition[1]


class SaveJoinedWitnessTests(unittest.TestCase):
    def setUp(self):
        self.source = WITNESS.read_text(encoding="utf-8")

    def assert_witnesses(self, source):
        code = function_body(source, "reconstruct_with")
        code = re.sub(r"(?m)//[^\n]*", "", code)
        guards = {}
        previous_end = 0
        for prefix, expected in REFUSAL_MATCHES.items():
            guard = re.search(
                rf"(?ms)^\s*if \(({re.escape(prefix)}\b.*?)\)\s*\{{\s*return false;\s*\}}", code
            )
            self.assertIsNotNone(guard, f"Missing refusal guard {prefix}")
            self.assertGreaterEqual(guard.start(), previous_end)
            previous_end = guard.end()
            terms = compact(guard[1]).split("||")
            self.assertEqual([term for term in terms if ".matches(" in term or "->matches(" in term],
                             list(expected))
            guards[prefix] = terms

        self.assertEqual(len(re.findall(r"(?:\.|->)matches\(", code)), 9)
        self.assertIn("!cut.image.expired()", guards["!required"])
        for term in (
            "rebuilt->duration()!=required",
            "!same_authored_dependencies(rebuilt->draft(),value.draft(),true)",
            "rebuilt->outcomes()!=moves", "rebuilt->active_cells()!=value.active_cells()",
            "rebuilt->checkpoint()!=saved",
        ):
            self.assertIn(term, guards["!rebuilt"])
        for term in (
            "!peer->image.expired()", "peer->value.duration()!=required",
            "peer->value.outcomes()!=moves", "peer->value.checkpoint()!=saved",
            "peer->value.active_cells()!=value.active_cells()",
            "!same_authored_dependencies(peer->value.draft(),rebuilt->draft(),true)",
        ):
            self.assertIn(term, guards["!peer"])

        for binding, guard in (
            ("auto slot = CellMoveSave::create(registry, clock, writer, 9, 23, *base, saved, policy);", "!rebuilt"),
            ("const auto rebuilt = CellMoveValue::selected(*slot, writer);", "!rebuilt"),
            ("const auto current = CellMoveValue::selection(*slot, writer);", "!current"),
            ("const auto peer = capture_from(stage, base->scene(), required);", "!peer"),
        ):
            self.assertEqual(code.count(binding), 1)
            self.assertLess(code.index(binding), code.index(f"if ({guard}"))
        self.assertIn("!apply(*slot,value.outcomes()[i],i!=0)", compact(code))
        self.assertLess(code.index("if (!peer"), code.index("CellMovePublication::recover("))

    def assert_stage_dispatch(self, source):
        wrapper = compact(function_body(source, "run_save_reconstruct_cases"))
        self.assertEqual(wrapper, compact("""
            namespace replay = egp::native_world_test::save_reconstruct_cases;
            const bool original = replay::run();
            const bool s = replay::pinned_base_case(replay::Stage::S);
            const bool t = replay::pinned_base_case(replay::Stage::T);
            return original && s && t;
        """))
        original = compact(function_body(source, "run"))
        self.assertEqual(original, compact("""
            const auto s = capture(Stage::S);
            const auto t = capture(Stage::T);
            const auto sibling = capture(Stage::T);
            const Draft base(fixture_scene(), west_root);
            return s && t && sibling && sibling->image.expired() && t->value.outcomes() == sibling->value.outcomes() &&
                    !reconstruct(*t, sibling->selected, &base, Stage::T) && !reconstruct(*s, s->selected, nullptr, Stage::S) &&
                    !reconstruct(*s, t->selected, &base, Stage::S) && reconstruct(*s, s->selected, &base, Stage::S) &&
                    reconstruct(*t, t->selected, &base, Stage::T);
        """))

    def test_nine_selection_combinations_and_guard_inputs(self):
        self.assert_witnesses(self.source)

    def test_both_stages_take_the_same_witness_path(self):
        self.assert_stage_dispatch(self.source)

    def test_rejects_missing_or_inverted_witness_comparisons(self):
        body = function_body(self.source, "reconstruct_with")
        for terms in REFUSAL_MATCHES.values():
            for term in terms:
                pattern = rf"(?<![\w.>!]){re.escape(term)}"
                self.assertEqual(len(re.findall(pattern, body)), 1)
                inverted = term[1:] if term.startswith("!") else f"!{term}"
                for changed in ("false", inverted):
                    with self.subTest(term=term, changed=changed), self.assertRaises(AssertionError):
                        self.assert_witnesses(self.source.replace(body, re.sub(pattern, changed, body, count=1), 1))

    def test_rejects_aliased_or_unchecked_witnesses(self):
        for before, after in (
            ("!cut.image.expired()", "false"),
            ("!peer->image.expired()", "false"),
            ("capture_from(stage, base->scene(), required)", "capture_from(stage, base->scene())"),
            ("peer->value.checkpoint() != saved", "false"),
            ("peer->value.outcomes() != moves", "false"),
            ("peer->value.active_cells() != value.active_cells()", "false"),
            ("!same_authored_dependencies(peer->value.draft(), rebuilt->draft(), true)", "false"),
            ("const auto current = CellMoveValue::selection(*slot, writer);", "const auto current = selection;"),
            ("const auto rebuilt = CellMoveValue::selected(*slot, writer);", "const auto rebuilt = value;"),
        ):
            self.assertEqual(self.source.count(before), 1)
            with self.subTest(before=before), self.assertRaises(AssertionError):
                self.assert_witnesses(self.source.replace(before, after, 1))

    def test_rejects_stage_or_witness_bypass(self):
        for before, after in (
            ("replay::pinned_base_case(replay::Stage::S)", "true"),
            ("replay::pinned_base_case(replay::Stage::T)", "replay::pinned_base_case(replay::Stage::S)"),
            ("original && s && t", "original && s"),
            ("const bool original = replay::run();", "const bool original = true;"),
            ("const bool t = replay::pinned_base_case(replay::Stage::T);",
             "const bool t = s && replay::pinned_base_case(replay::Stage::T);"),
            ("!reconstruct(*t, sibling->selected, &base, Stage::T)", "true"),
        ):
            self.assertEqual(self.source.count(before), 1)
            with self.subTest(before=before, after=after), self.assertRaises(AssertionError):
                self.assert_stage_dispatch(self.source.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
