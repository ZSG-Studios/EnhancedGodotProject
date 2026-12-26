"""Source controls for resume provenance in the actual cell controllers."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class ResumeControllerSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lifecycle = compact((ENGINE / "cell_lifecycle.cpp").read_text(encoding="utf-8"))
        cls.header = compact((ENGINE / "cell_lifecycle.h").read_text(encoding="utf-8"))
        cls.transition = compact((ENGINE / "level_transition.cpp").read_text(encoding="utf-8"))
        cls.move = compact((ENGINE / "cell_move.cpp").read_text(encoding="utf-8"))

    def check_mutants(self, source, verify, *mutants):
        verify(source)
        for old, new in mutants:
            with self.subTest(mutation=old):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(needle, compact(new), 1))

    def test_direct_success_clears_qualification_only_after_world_accepts(self):
        def verify(source):
            self.assertEqual(body(source, "bool CellLifecycle::activate("), compact("""
                Group *group = request(ticket);
                if (!group || !available(*group)) { return false; }
                const bool published = group->records.empty() ||
                    (group->unloaded ? world.reload_cell(group->records) : world.spawn_batch(group->records));
                if (!published) { return false; }
                group->pending = 0;
                group->unloaded = false;
                group->live = true;
                group->resume_qualified = false;
                return true;
            """))
            self.assertEqual(body(source, "bool CellLifecycle::deactivate("), compact("""
                if (!active(cell)) { return false; }
                auto &group = groups.at(cell);
                if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }
                group.live = false;
                group.unloaded = true;
                group.resume_qualified = false;
                return true;
            """))
            for entry in ("CellLifecycle::prepare(", "bool CellLifecycle::cancel("):
                self.assertNotIn("resume_qualified", body(source, entry))

        self.check_mutants(
            self.lifecycle, verify,
            ("group->resume_qualified = false;", ""),
            ("group.resume_qualified = false;", ""),
            ("if (!published) { return false; }", "if (!published) { group->resume_qualified = false; return false; }"),
            ("if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }",
             "group.resume_qualified = false; if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }"),
            ("it->second.pending = next++;", "it->second.resume_qualified = false; it->second.pending = next++;"),
            ("group->pending = 0; return true;", "group->pending = 0; group->resume_qualified = false; return true;"),
        )

    def test_resume_checks_current_group_provenance_even_at_same_tick(self):
        def verify(source):
            groups = body(source, "LevelTransition::resume_groups(")
            require_order(groups,
                          "if (!controller.valid() || !controller.resume_origin || image.tags) { return std::nullopt; }",
                          "if (group.pending || group.records.empty() || (group.live && group.unloaded) || "
                          "group.unloaded != group.resume_qualified) { return std::nullopt; }",
                          "const auto proof = level.evidence.find(cell);",
                          "if (group.unloaded && (proof == level.evidence.end() || proof->second.rows != group.records || "
                          "proof->second.members.size() != group.records.size())) { return std::nullopt; }")
            qualify = body(source, "bool LevelTransition::deactivate_for_resume(")
            require_order(qualify,
                          "if (pending || !active || !active->cells->active(cell)) { return false; }",
                          "auto proof = LevelResume::stage_unload(active->pinned, cell, *before);",
                          "if (!proof) { return false; }",
                          "if (!controller.deactivate(cell)) { return false; }",
                          "active->evidence.swap(staged);", "group.resume_qualified = true;")
            self.assertEqual(qualify.count("resume_qualified"), 1)
            require_order(body(source, "LevelTransition::capture_resume("),
                          "if (pending) { return std::nullopt; }",
                          "const auto states = resume_groups(*active, *image);")
            require_order(body(source, "LevelTransition::prepare_resume("),
                          "if (const auto *proof = std::get_if<LevelResume::Unload>(&state->second)) { "
                          "candidate->evidence.emplace(cell, *proof); group.unloaded = true; group.resume_qualified = true; }",
                          "if (!restored || *restored != saved.world || !resume_groups(*candidate, *restored)) { return 0; }",
                          "pending = std::move(candidate);")

        self.check_mutants(
            self.transition, verify,
            (" || !controller.resume_origin", ""),
            ("group.pending || group.records.empty()", "group.records.empty()"),
            ("group.unloaded != group.resume_qualified", "false"),
            ("if (!controller.deactivate(cell)) { return false; }",
             "group.resume_qualified = true; if (!controller.deactivate(cell)) { return false; }"),
            ("if (pending) { return std::nullopt; }", ""),
            ("*restored != saved.world || !resume_groups(*candidate, *restored)", "*restored != saved.world"),
        )

    def test_ordinary_origin_and_resident_adoption_are_distinct(self):
        def verify(source):
            require_order(source,
                          "bool resume_qualified = false;", "bool resume_origin = true;",
                          "CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft) : world(source)",
                          "initialize(draft, staging.snapshot());",
                          "CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft, const Snapshot &live, "
                          "const std::vector<Cell> &active_cells) : world(source), resume_origin(false)")
            self.assertNotIn("resume_origin", body(source,
                "CellLifecycle::CellLifecycle(World &source, const documents::Draft &draft)"))
            self.assertEqual(body(source, "void CellLifecycle::adopt("), compact(
                "groups.swap(candidate.groups); membership.swap(candidate.membership); resume_origin = false;"))
            require_order(body(source, "bool CellLifecycle::fully_resident("),
                          "if (!group.live || group.pending || group.unloaded) { return false; }")
            require_order(body(source, "CellMovePublication::recover("),
                          "result->resident.reset(new CellLifecycle(result->world(), image->draft, "
                          "image->checkpoint->records, image->active_cells));")
            self.assertEqual(body(source, "CellMovePublication::prepare("), compact(
                "if (active->move) { return {}; } return stage(request, destination_ready);"))
            self.assertEqual(body(source, "CellMovePublication::prepare_successor("), compact(
                "if (!active->move || active->prior || request.operation == active->move->operation) { return {}; } "
                "return stage(request, destination_ready);"))
            require_order(body(source, "CellMovePublication::stage("),
                          "if (!destination_ready ||",
                          "auto moved = draft();",
                          "auto candidate = std::unique_ptr<CellLifecycle>(new CellLifecycle(world(), moved, "
                          "active->checkpoint->records, active->active_cells));",
                          "if (!candidate->valid()) { return {}; }",
                          "const auto after = candidate->member(id);",
                          "pending = std::make_unique<Pending>(Pending{ ticket, active, std::move(successor), "
                          "std::move(candidate),")
            require_order(body(source, "CellMovePublication::publish("),
                          "if (!pending || pending->ticket != ticket) { return {}; }",
                          "auto staged = std::move(pending);", "!unchanged()) { return {}; }",
                          "resident->adopt(*staged->cells);", "active.swap(staged->successor);")

        self.check_mutants(
            self.header + self.lifecycle + self.move, verify,
            ("bool resume_qualified = false;", "bool resume_qualified = true;"),
            ("bool resume_origin = true;", "bool resume_origin = false;"),
            ("resume_origin(false)", "resume_origin(true)"),
            ("resume_origin = false;", "resume_origin = candidate.resume_origin;"),
            ("resume_origin = false;", "resume_origin = false; next = candidate.next;"),
            ("!group.live || group.pending || group.unloaded", "!group.live || group.unloaded"),
            ("result->world(), image->draft, image->checkpoint->records, image->active_cells",
             "result->world(), image->draft"),
            ("if (active->move) { return {}; } return stage(request, destination_ready);",
             "if (active->move) { return {}; } return stage(request, true);"),
            ("request.operation == active->move->operation) { return {}; } return stage(request, destination_ready);",
             "request.operation == active->move->operation) { return {}; } return prepare(request, destination_ready);"),
            ("new CellLifecycle(world(), moved, active->checkpoint->records, active->active_cells)",
             "new CellLifecycle(world(), moved)"),
            ("if (!candidate->valid()) { return {}; }", ""),
            ("Pending{ ticket, active, std::move(successor), std::move(candidate),",
             "Pending{ ticket, active, std::move(successor), {},"),
            ("if (!pending || pending->ticket != ticket) { return {}; }", "if (!pending) { return {}; }"),
            ("resident->adopt(*staged->cells); active.swap(staged->successor);",
             "active.swap(staged->successor); resident->adopt(*staged->cells);"),
        )
