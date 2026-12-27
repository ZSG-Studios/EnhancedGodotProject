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
        cls.resume = compact((ENGINE / "cell_resume.h").read_text(encoding="utf-8"))
        cls.world = compact((ENGINE / "world.h").read_text(encoding="utf-8"))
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
                if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) { return false; }
                const auto &rows = group->resume_rows ? *group->resume_rows : group->records;
                const bool published = group->records.empty() ||
                    (group->unloaded ? world.reload_cell(rows) : world.spawn_batch(group->records));
                if (!published) { return false; }
                group->pending = 0;
                group->unloaded = false;
                group->live = true;
                group->resume_qualified = false;
                group->resume_rows.reset();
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
                operation = body(source, entry)
                self.assertNotIn("resume_qualified", operation)
                self.assertNotIn("resume_rows", operation)

        self.check_mutants(
            self.lifecycle, verify,
            ("group->resume_qualified = false;", ""),
            ("group.resume_qualified = false;", ""),
            ("if (!published) { return false; }", "if (!published) { group->resume_qualified = false; return false; }"),
            ("if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }",
             "group.resume_qualified = false; if (!group.records.empty() && !world.unload_cell(group.records)) { return false; }"),
            ("it->second.pending = next++;", "it->second.resume_qualified = false; it->second.pending = next++;"),
            ("group->pending = 0; return true;", "group->pending = 0; group->resume_qualified = false; return true;"),
            ("group->resume_rows.reset();", ""),
            ("world.reload_cell(rows)", "world.reload_cell(group->records)"),
            ("if (!published) { return false; }", "group->resume_rows.reset(); if (!published) { return false; }"),
            ("group->pending = 0; return true;", "group->pending = 0; group->resume_rows.reset(); return true;"),
            ("if (group->resume_rows && (!group->unloaded || !group->resume_qualified)) { return false; }", ""),
            ("if (!group || !available(*group)) { return false; }", "if (!group) { return false; }"),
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
                          "proof->second.resume_rows != group.resume_rows || "
                          "proof->second.members.size() != group.records.size())) { return std::nullopt; }")
            for entry, flag in (("deactivate_for_resume", "false"), ("deactivate_for_resume_with_pose", "true")):
                self.assertEqual(body(source, f"bool LevelTransition::{entry}("),
                                 compact(f"return unload_for_resume(cell, {flag});"))
            qualify = body(source, "bool LevelTransition::unload_for_resume(")
            self.assertEqual(qualify, compact("""
                          if (pending || !active || !active->cells->active(cell)) { return false; }
                          const auto before = capture();
                          if (!before || !resume_groups(*active, *before)) { return false; }
                          auto proof = LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose);
                          if (!proof) { return false; }
                          auto staged = active->evidence;
                          const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;
                          auto &controller = *active->cells;
                          auto &group = controller.groups.at(cell);
                          if (!controller.deactivate(cell)) { return false; }
                          group.resume_rows = entry->second.resume_rows;
                          active->evidence.swap(staged);
                          group.resume_qualified = true;
                          return true;
            """))
            self.assertEqual(body(source, "bool LevelTransition::at_boundary()"),
                             compact("return clock.valid() && clock.begun() == clock.completed();"))
            require_order(body(source, "LevelTransition::capture()"),
                          "if (!active || !at_boundary() || !active->cells->valid()) { return std::nullopt; }",
                          "return active->scene.capture(clock.completed());")
            require_order(body(source, "LevelTransition::capture_resume("),
                          "if (pending) { return std::nullopt; }",
                          "const auto states = resume_groups(*active, *image);")
            require_order(body(source, "LevelTransition::prepare_resume("),
                          "if (const auto *proof = std::get_if<LevelResume::Unload>(&state->second)) { "
                          "candidate->evidence.emplace(cell, *proof); group.resume_rows = proof->resume_rows; "
                          "group.unloaded = true; group.resume_qualified = true; }",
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
            ("return unload_for_resume(cell, false);", "return unload_for_resume(cell, true);"),
            ("return unload_for_resume(cell, true);", "return unload_for_resume(cell, false);"),
            (" || proof->second.resume_rows != group.resume_rows", ""),
            ("group.resume_rows = proof->resume_rows;", ""),
            ("group.resume_rows = entry->second.resume_rows;", ""),
            ("const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;", ""),
            ("clock.begun() == clock.completed()", "true"),
        )

    def test_pose_allows_only_selected_parentless_root_translations(self):
        def verify(source):
            require_order(body(source, "struct Record"),
                          "StableId id; StableId parent; Vec3 local;",
                          "return id == other.id && parent == other.parent && local == other.local;")
            qualify = body(source, "static std::optional<Unload> stage_unload(")
            self.assertEqual(qualify, compact("""
                const auto authored = pinned.activation_snapshot();
                if (!authored || cell == Cell{}) { return std::nullopt; }
                Unload result;
                std::map<StableId, Record> expected;
                for (const auto &row : *authored) {
                    const auto member = pinned.member(row.id);
                    if (!member || member->owner != pinned.scene().instance) { return std::nullopt; }
                    if (member->cell == cell && !expected.emplace(row.id, row).second) { return std::nullopt; }
                    if (member->cell == cell) { result.members.emplace(row.id, *member); }
                }
                if (expected.empty()) { return std::nullopt; }
                Snapshot live;
                for (const auto &row : before.records) {
                    const auto it = expected.find(row.id);
                    if (it == expected.end()) {
                        if (result.members.count(row.id) || result.members.count(row.parent)) { return std::nullopt; }
                        continue;
                    }
                    const auto &original = it->second;
                    if (row.parent != original.parent || (row.parent && !result.members.count(row.parent))) {
                        return std::nullopt;
                    }
                    if (row != original && (!preserve_pose || row.parent || result.members.at(row.id).placed_root != row.id)) {
                        return std::nullopt;
                    }
                    result.rows.push_back(original);
                    if (preserve_pose) { live.push_back(row); }
                    expected.erase(it);
                }
                if (!expected.empty()) { return std::nullopt; }
                for (StableId id : before.retired_ids) {
                    if (result.members.count(id)) { return std::nullopt; }
                }
                for (const auto &column : before.components) {
                    for (const auto &row : column.rows) {
                        if (result.members.count(row.owner)) { return std::nullopt; }
                    }
                }
                if (before.tags) {
                    for (const auto &column : *before.tags) {
                        for (StableId id : column.members) {
                            if (result.members.count(id)) { return std::nullopt; }
                        }
                    }
                }
                if (preserve_pose) { result.resume_rows = std::make_shared<const Snapshot>(std::move(live)); }
                return result;
            """))

        self.check_mutants(
            self.world + self.resume, verify,
            ("row.parent != original.parent || ", ""),
            ("!preserve_pose || row.parent ||", "!preserve_pose ||"),
            (" || result.members.at(row.id).placed_root != row.id", ""),
            ("if (row != original && (!preserve_pose ||", "if (row != original && ("),
            ("continue; } const auto &original = it->second;", "return std::nullopt; } const auto &original = it->second;"),
            ("if (result.members.count(row.owner))", "if (true)"),
            ("for (StableId id : column.members) { if (result.members.count(id))",
             "for (StableId id : column.members) { if (true)"),
            ("result.rows.push_back(original);", "result.rows.push_back(row);"),
            ("if (preserve_pose) { result.resume_rows =", "if (true) { result.resume_rows ="),
            ("if (expected.empty()) { return std::nullopt; } Snapshot live;",
             "if (expected.empty() || !before.components.empty()) { return std::nullopt; } Snapshot live;"),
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
