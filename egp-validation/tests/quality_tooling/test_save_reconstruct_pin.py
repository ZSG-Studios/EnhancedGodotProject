"""Offline source checks for the joined authored prefab-pin reconstruction."""
from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
NATIVE = ROOT / "egp-validation/tests/native_world"
WORLD = ROOT / "egp-engine/core/egp_world"


class ReconstructPinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candidate = compact((NATIVE / "save_reconstruct_cases.h").read_text(encoding="utf-8"))
        cls.documents = compact((WORLD / "documents.cpp").read_text(encoding="utf-8"))
        cls.api = compact((WORLD / "documents.h").read_text(encoding="utf-8"))
        cls.cells = compact((NATIVE / "cell_cases.h").read_text(encoding="utf-8"))
        cls.rows = compact((NATIVE / "cell_move_owner_cases.h").read_text(encoding="utf-8"))

    def reject(self, source, verify, mutations):
        verify(source)
        for old, new in mutations:
            with self.subTest(change=old):
                anchor = compact(old)
                self.assertEqual(source.count(anchor), 1)
                modified = source.replace(anchor, compact(new), 1)
                self.assertNotEqual(source, modified)
                with self.assertRaises(AssertionError):
                    verify(modified)

    def test_compares_actual_pins_before_create_and_after_replay(self):
        def verify(source):
            compare = body(source, "inline bool same_authored_dependencies(")
            require_order(compare,
                "a.instance != b.instance || a.entry.doc != b.entry.doc || a.roles || b.roles",
                "a.definitions.size() != b.definitions.size() || candidate.high_water() != selected.high_water()",
                "(replayed && (candidate.revision() != selected.revision() || a.entry.revision != b.entry.revision))",
                "for (const auto &definition : b.definitions)",
                "return item.pin.doc == definition.pin.doc;",
                "const bool entry = definition.pin.doc == b.entry.doc;",
                "found == a.definitions.end() || ((!entry || replayed) && found->pin.revision != definition.pin.revision)",
                "found->nodes.size() != definition.nodes.size() || found->placements.size() != definition.placements.size()",
                "left.id != right.id || left.parent != right.parent || left.local != right.local || left.label != right.label",
                "left.id != right.id || left.parent != right.parent || left.source.doc != right.source.doc || "
                "left.source.revision != right.source.revision || ((!entry || replayed) && left.cell != right.cell)")
            replay = body(source, "inline bool reconstruct_with(")
            require_order(replay,
                "!required || value.duration() != required || !at_cut(clock, required, value.checkpoint().tick) || "
                "!cut.image.expired() || !base || (stage != Stage::S && stage != Stage::T) || "
                "!value.matches(selection) || value.identity() != writer || "
                "!same_authored_dependencies(*base, value.draft(), false)) { return false; }",
                "saved.records != owner::rows",
                "value.draft().scene().entry.revision != base->scene().entry.revision + moves.size()",
                "CellMoveSave::create(registry, clock, writer, 9, 23, *base, saved, policy)",
                "const auto rebuilt = CellMoveValue::selected(*slot, writer);",
                "!rebuilt || rebuilt->duration() != required || "
                "!same_authored_dependencies(rebuilt->draft(), value.draft(), true) || "
                "rebuilt->matches(selection) || rebuilt->outcomes() != moves || "
                "rebuilt->active_cells() != value.active_cells() || rebuilt->checkpoint() != saved",
                "const auto peer = capture_from(stage, base->scene(), required);",
                "!peer || !peer->image.expired() || peer->value.duration() != required ||",
                "!same_authored_dependencies(peer->value.draft(), rebuilt->draft(), true)",
                "return at_cut(clock, required, saved.tick);")
            self.assertEqual(compare.count("returntrue;"), 1)

        self.reject(self.candidate, verify, (
            ("found->pin.revision != definition.pin.revision", "false"),
            ("(!entry || replayed) && found->pin.revision", "entry && found->pin.revision"),
            ("return item.pin.doc == definition.pin.doc;", "return item.pin.revision == definition.pin.revision;"),
            ("left.source.doc != right.source.doc ||", ""),
            ("left.source.revision != right.source.revision ||", ""),
            ("left.local != right.local ||", ""),
            ("(!entry || replayed) && left.cell != right.cell", "!entry && left.cell != right.cell"),
            ("!same_authored_dependencies(*base, value.draft(), false)", "false"),
            ("!same_authored_dependencies(rebuilt->draft(), value.draft(), true)",
             "!same_authored_dependencies(rebuilt->draft(), value.draft(), false)"),
            ("!required || value.duration() != required || !at_cut", "!required || !at_cut"),
        ))

    def test_alternate_catalog_keeps_activated_rows_and_both_matches_are_required(self):
        def verify(source):
            probe = body(source, "inline bool pinned_base_case(")
            require_order(probe,
                "auto alternate = fixture_scene();",
                "auto &placements = alternate.definitions.at(0).placements;",
                "auto &prefab = alternate.definitions.at(1).pin;",
                "if (placements.size() != 2) { return false; }",
                "++prefab.revision; for (auto &placement : placements) { placement.source = prefab; }",
                "const Draft base(fixture_scene(), west_root); const Draft other(alternate, west_root);",
                "const auto rows = base.activation_snapshot();",
                "!rows || other.activation_snapshot() != rows || other.revision() != base.revision() || "
                "other.scene().entry.revision != base.scene().entry.revision || other.high_water() != base.high_water()",
                "for (const auto &place : placements) { for (const auto object : { Object{ 1 }, Object{ 2 } }) { "
                "const Key key{ instance, { place.id }, object }; if (!base.id(key) || base.id(key) != other.id(key))",
                "const auto original = capture(stage); const auto revised = capture_from(stage, alternate);",
                "original->value.outcomes() != revised->value.outcomes() || "
                "original->value.checkpoint() != revised->value.checkpoint() || "
                "original->value.active_cells() != revised->value.active_cells()",
                "const bool original_ok = reconstruct(*original, original->selected, &base, stage);",
                "const bool revised_ok = reconstruct(*revised, revised->selected, &other, stage);",
                "const bool wrong_revision = reconstruct(*original, original->selected, &other, stage);",
                "const bool old_revision = reconstruct(*revised, revised->selected, &base, stage);",
                "return original_ok && revised_ok && !wrong_revision && !old_revision;")
            self.assertEqual(probe.count("reconstruct("), 4)
            self.assertEqual(probe.count("return"), 5)
            require_order(body(source, "inline std::optional<Cut> capture_from("),
                          "const Draft base(scene, west_root);",
                          "const WorldCheckpoint saved{ 7, owner::rows,",
                          "CellMoveSave::create(registry, *clock, writer, 9, 23, base, saved,",
                          "for (const auto &move : expected(base, stage))")

        self.reject(self.candidate, verify, (
            ("++prefab.revision;", ""),
            ("placement.source = prefab;", "placements.front().source = prefab;"),
            ("const Draft other(alternate, west_root);", "const Draft other(fixture_scene(), west_root);"),
            ("other.activation_snapshot() != rows ||", ""),
            ("other.high_water() != base.high_water()", "false"),
            ("const bool wrong_revision = reconstruct(*original, original->selected, &other, stage);",
             "const bool wrong_revision = reconstruct(*original, original->selected, &base, stage);"),
            ("const bool old_revision = reconstruct(*revised, revised->selected, &base, stage);",
             "const bool old_revision = reconstruct(*revised, revised->selected, &other, stage);"),
            ("!wrong_revision && !old_revision", "wrong_revision && !old_revision"),
            ("!wrong_revision && !old_revision", "!wrong_revision && old_revision"),
            ("base.id(key) != other.id(key)", "false"),
            ("capture_from(stage, alternate)", "capture(stage)"),
            ("original->value.checkpoint() != revised->value.checkpoint() ||", ""),
            ("const bool revised_ok = reconstruct(*revised, revised->selected, &other, stage);",
             "const bool revised_ok = true;"),
            ("const bool wrong_revision = reconstruct(*original, original->selected, &other, stage);",
             "const bool wrong_revision = reconstruct(*original, revised->selected, &other, stage);"),
            ("const bool old_revision = reconstruct(*revised, revised->selected, &base, stage);",
             "const bool old_revision = reconstruct(*revised, original->selected, &base, stage);"),
            ("return original_ok && revised_ok && !wrong_revision && !old_revision;", "return original_ok && !wrong_revision;"),
            ("const Draft base(scene, west_root);", "const Draft base(fixture_scene(), west_root);"),
        ))

    def test_legacy_wrapper_forwards_the_exact_donor_catalog_and_fixed_clock(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool reconstruct("), compact("""
                const auto clock = FixedStep::from_completed(10, 2, cut.value.checkpoint().tick);
                return clock && reconstruct_with(cut, selection, base, stage, 10, *clock);
            """))
        self.reject(self.candidate, verify, (
            ("FixedStep::from_completed(10, 2, cut.value.checkpoint().tick)",
             "FixedStep::from_completed(10, 2, 7)"),
            ("return clock && reconstruct_with(cut, selection, base, stage, 10, *clock);",
             "return reconstruct_with(cut, selection, base, stage, 10, *clock);"),
            ("reconstruct_with(cut, selection, base, stage, 10, *clock)",
             "reconstruct_with(cut, cut.selected, base, stage, 10, *clock)"),
            ("reconstruct_with(cut, selection, base, stage, 10, *clock)",
             "reconstruct_with(cut, selection, nullptr, stage, 10, *clock)"),
            ("reconstruct_with(cut, selection, base, stage, 10, *clock)",
             "reconstruct_with(cut, selection, base, Stage::S, 10, *clock)"),
            ("reconstruct_with(cut, selection, base, stage, 10, *clock)",
             "reconstruct_with(cut, selection, base, stage, cut.value.duration(), *clock)"),
        ))

    def test_authored_api_enforces_pin_coherence_and_keeps_rows_separate(self):
        self.assertIn(compact("std::optional<Snapshot> activation_snapshot() const;"), self.api)
        self.assertIn(compact("const Scene &scene() const { return data.scene; }"), self.api)
        self.assertEqual(body(self.documents, "Draft::activation_snapshot() const"), compact(
            "if (!ready_for_activation()) { return std::nullopt; } return records;"))

        def check_logic(source):
            require_order(body(source, "bool index_scene("),
                "catalog.emplace(def.pin.doc, &def)",
                "const auto entry = catalog.find(scene.entry.doc);",
                "entry->second->pin.revision != scene.entry.revision",
                "for (const Place &place : def.placements)",
                "const auto source = catalog.find(place.source.doc);",
                "source == catalog.end() || source->second->pin.revision != place.source.revision")
            require_order(body(source, "bool Draft::move("),
                "if (def.pin.doc != next.scene.entry.doc) { continue; }",
                "place.cell = destination; ++def.pin.revision; ++next.scene.entry.revision; return commit(std::move(next));")
        self.reject(self.documents, check_logic, (
            ("source->second->pin.revision != place.source.revision", "false"),
            ("place.cell = destination; ++def.pin.revision; ++next.scene.entry.revision;",
             "place.cell = destination; ++def.pin.revision;"),
        ))
        require_order(body(self.cells, "inline Scene fixture_scene()"),
            "const Pin entry{ Doc{ 1 }, 1 };", "const Pin prefab{ Doc{ 2 }, 1 };",
            "{ entry, {}, { { Placement{ 1 }, prefab, {}, west }, { Placement{ 2 }, prefab, {}, east } } }",
            '{ prefab, { { root, {}, { 2, 0, 0 }, "root" }, { Object{ 2 }, root, { 0, 3, 0 }, "child" } }, {} }')
        self.assertEqual(body(self.rows, "inline const Snapshot rows"), compact("""
            { west_root, 0, { 2, 0, 0 } }, { west_child, west_root, { 0, 3, 0 } },
            { east_root, 0, { 9, 4, 1 } }, { east_child, east_root, { 0, 3, 0 } },
        """))


if __name__ == "__main__":
    unittest.main()
