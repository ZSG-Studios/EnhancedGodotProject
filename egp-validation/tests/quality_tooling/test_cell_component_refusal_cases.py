"""Source controls for the forward scalar-resume fixture.

Native registration depends on LevelTransition's scalar unload and activation APIs.
"""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_component_refusal_cases.h"
WRAPPER = "inline bool run_cell_component_refusal_cases()"


class CellComponentRefusalCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_donors_share_resident_rows_and_only_scalar_route_carries_east(self):
        def verify(source):
            self.assertIn(compact('inline const TypeDescriptor resident{ 9, "resume.west", 1, ValueKind::StableId };'),
                          source)
            require_order(
                body(source, "inline WorldCheckpoint image(bool dormant, bool payload)"),
                "auto result = base::expected(dormant); result.components.front().type = resident;",
                """if (!dormant) {
                       result.records[2].local = { 9, 1, 0 };
                       if (payload) {
                           result.components.push_back({ marker, { { east_child, StableId{ 92 },
                                                                      ComponentSwitch{ false } } } });
                       }
                   }
                   return result;""",
            )
            require_order(
                body(source, "inline std::optional<LevelResume> save(bool payload)"),
                "if (!clock || !register_columns(types, &marker) || !types.freeze()) { return std::nullopt; }",
                "const auto full = image(false, payload); const auto ticket = level.prepare(draft, { west, east }, full.components);",
                "level.capture() != full) { return std::nullopt; } const Observation before(world);",
                """if (payload) {
                       if (level.deactivate_for_resume(east) || !before.matches(world) || level.capture() != full ||
                           level.deactivate_for_resume_with_pose(east) || !before.matches(world) || level.capture() != full ||
                           level.deactivate_for_resume_with_scalar(east, resident) || !before.matches(world) ||
                           level.capture() != full || !level.deactivate_for_resume_with_scalar(east, marker)) {
                           return std::nullopt;
                       }
                   } else if (level.deactivate_for_resume_with_scalar(east, marker) || !before.matches(world) ||
                              level.capture() != full || !level.deactivate_for_resume_with_pose(east)) {
                       return std::nullopt;
                   }""",
                """if (level.capture() != image(true, false) || world.find(west_child) != west_owner || world.alive(east_owner) ||
                       !level.components()->snapshot(marker.id).empty() || level.cells()->active(east)) {
                       return std::nullopt;
                   }
                   return level.capture_resume();""",
            )

        self.check_mutations(
            verify,
            ('resident{ 9, "resume.west", 1, ValueKind::StableId }', 'resident{ 10, "resume.west", 1, ValueKind::StableId }'),
            ("if (!dormant)", "if (true)"),
            ("{ east_child, StableId{ 92 }, ComponentSwitch{ false } }",
             "{ east_child, StableId{ 92 }, ComponentSwitch{ true } }"),
            ("level.deactivate_for_resume(east) ||", ""),
            ("level.deactivate_for_resume_with_pose(east) ||", ""),
            ("level.deactivate_for_resume_with_scalar(east, resident) ||", ""),
            ("!level.deactivate_for_resume_with_scalar(east, marker)", "!level.deactivate_for_resume_with_pose(east)"),
            ("else if (level.deactivate_for_resume_with_scalar(east, marker) ||", "else if ("),
            ("world.find(west_child) != west_owner ||", ""),
        )

    def test_incompatible_east_schema_refuses_and_allows_pose_on_same_receiver(self):
        def verify(source):
            require_order(
                body(source, "inline bool register_columns("),
                "return types.register_type(resident) == RegistrationResult::Added &&",
                "(!extra || types.register_type(*extra) == RegistrationResult::Added);",
            )
            require_order(
                body(source, "inline bool mismatch("),
                """if (!clock || !register_columns(types, variant) || !types.freeze() || !types.frozen() ||
                       types.register_type(marker) != RegistrationResult::Frozen) { return false; }""",
                """LevelTransition receiver(types, *clock);
                   if (receiver.prepare_resume(saved) || !base::hidden(receiver) ||
                       clock->begun() != 7 || clock->completed() != 7) { return false; }""",
                """const auto ticket = receiver.prepare_resume(pose);
                   return ticket && base::hidden(receiver) && receiver.publish(ticket) &&
                          receiver.capture() == image(true, false) && receiver.components() &&
                          receiver.components()->snapshot(marker.id).empty();""",
            )
            require_order(
                body(source, "inline bool run()"),
                """const auto saved = save(true); const auto pose = save(false);
                   if (!saved || !pose || saved->tick() != 7 || pose->tick() != 7) { return false; }""",
                """const TypeDescriptor variants[]{
                       { marker.id, marker.name, 2, marker.kind },
                       { marker.id, "resume.renamed", marker.version, marker.kind },
                       { marker.id, marker.name, marker.version, ValueKind::Vec3 },
                       { 11, marker.name, marker.version, marker.kind },
                   };""",
                "if (!mismatch(*saved, *pose, nullptr)) { return false; }",
                "for (const auto &variant : variants) { if (!mismatch(*saved, *pose, &variant)) { return false; } }",
                "return recover(*saved);",
            )

        self.check_mutations(
            verify,
            ("types.register_type(resident) == RegistrationResult::Added &&", ""),
            ("!extra || types.register_type(*extra) == RegistrationResult::Added", "true"),
            ("types.register_type(marker) != RegistrationResult::Frozen", "false"),
            ("{ marker.id, marker.name, 2, marker.kind }", "{ marker.id, marker.name, marker.version, marker.kind }"),
            ('{ marker.id, "resume.renamed", marker.version, marker.kind }', "{ marker.id, marker.name, marker.version, marker.kind }"),
            ("{ marker.id, marker.name, marker.version, ValueKind::Vec3 }", "{ marker.id, marker.name, marker.version, marker.kind }"),
            ("{ 11, marker.name, marker.version, marker.kind }", "{ marker.id, marker.name, marker.version, marker.kind }"),
            ("!mismatch(*saved, *pose, nullptr)", "false"),
            ("!mismatch(*saved, *pose, &variant)", "false"),
            ("receiver.prepare_resume(saved) || !base::hidden(receiver)", "receiver.prepare_resume(saved)"),
            ("receiver.prepare_resume(pose)", "receiver.prepare_resume(saved)"),
            ("receiver.capture() == image(true, false)", "true"),
        )

    def test_epoch_and_ticket_refusals_are_atomic_and_retry_is_exact(self):
        def verify(source):
            require_order(
                body(source, "inline bool recover("),
                "if (!clock || !register_columns(types, &marker)) { return false; }",
                """LevelTransition old(types, *clock);
                   if (old.prepare_resume(saved) || !base::hidden(old) || !types.freeze()) { return false; }
                   const auto ticket = old.prepare_resume(saved);""",
                """old_epoch = old.world()->epoch(); old_ticket = old.cells()->prepare(east);
                   if (!old_ticket || !old.cells()->cancel(old_ticket)) { return false; } }
                   LevelTransition level(types, *clock);""",
                """const auto abandoned = level.prepare_resume(saved);
                   if (!abandoned || !base::hidden(level) || !level.cancel(abandoned) || level.publish(abandoned)) {
                       return false;
                   }""",
                """const auto publication = level.prepare_resume(saved);
                   if (!publication || !level.publish(publication) || !level.world() || !level.cells() ||
                       !level.components() || level.capture() != image(true, false)) { return false; }""",
                """const auto west_intact = [&] {
                       return world.find(west_root) == root && world.find(west_child) == child &&
                              owns(cells, west_child, west_root, west) &&
                              level.components()->snapshot(resident.id) == std::vector<ComponentRow>{
                                  { west_child, child, StableId{ 91 }, ComponentSwitch{ true } }
                              };
                   };""",
                """const Observation before(world);
                   const auto untouched = [&] {
                       return before.matches(world) && west_intact() && !cells.active(east) && !cells.member(east_child) &&
                              level.capture() == image(true, false) && level.components()->snapshot(marker.id).empty();
                   };""",
                """const auto ticket = cells.prepare(east);
                   if (!ticket || ticket != old_ticket || epoch == old_epoch ||
                       level.activate_for_resume_with_scalar(old_epoch, east, old_ticket, marker) || !untouched() ||
                       cells.activate(ticket) || !untouched() ||
                       level.activate_for_resume_with_scalar(epoch, east, ticket, resident) || !untouched() ||
                       !cells.cancel(ticket) || !untouched() || !level.capture_resume()) { return false; }""",
                """const auto retry = cells.prepare(east);
                   if (!retry || retry == ticket || level.activate_for_resume_with_scalar(epoch, east, ticket, marker) ||
                       !untouched() || !level.activate_for_resume_with_scalar(epoch, east, retry, marker)) {
                       return false;
                   }""",
                """const auto owner = world.find(east_child);
                   const auto restored = [&] {
                       return west_intact() && level.capture() == image(false, true) && owns(cells, east_child, east_root, east) &&
                              world.world_position(owner) == Vec3{ 9, 4, 0 } &&
                              level.components()->snapshot(marker.id) == std::vector<ComponentRow>{
                                  { east_child, owner, StableId{ 92 }, ComponentSwitch{ false } }
                              } && level.components()->find(owner, marker.id) == ComponentValue{ StableId{ 92 } } &&
                              level.components()->activation(owner, marker.id) == ComponentSwitch{ false };
                   };""",
                """const Observation after(world);
                   return restored() && !level.activate_for_resume_with_scalar(epoch, east, retry, marker) &&
                          after.matches(world) && restored();""",
            )

        self.check_mutations(
            verify,
            ("old.prepare_resume(saved) || !base::hidden(old) || !types.freeze()", "!types.freeze()"),
            ("!level.cancel(abandoned) || level.publish(abandoned)", "!level.cancel(abandoned)"),
            ("ticket != old_ticket ||", ""),
            ("epoch == old_epoch ||", ""),
            ("old_epoch, east, old_ticket, marker", "epoch, east, old_ticket, marker"),
            ("cells.activate(ticket) || !untouched() ||", ""),
            ("old_epoch, east, old_ticket, marker) || !untouched()", "old_epoch, east, old_ticket, marker)"),
            ("epoch, east, ticket, resident) || !untouched()", "epoch, east, ticket, marker) || !untouched()"),
            ("epoch, east, ticket, resident) || !untouched()", "epoch, east, ticket, resident)"),
            ("return before.matches(world) && west_intact() &&", "return west_intact() &&"),
            ("!cells.member(east_child) &&", ""),
            ("!cells.cancel(ticket) || !untouched() || !level.capture_resume()", "!cells.cancel(ticket)"),
            ("level.activate_for_resume_with_scalar(epoch, east, ticket, marker) ||", ""),
            ("retry == ticket ||", ""),
            ("{ west_child, child, StableId{ 91 }, ComponentSwitch{ true } }",
             "{ west_child, child, StableId{ 91 }, ComponentSwitch{ false } }"),
            ("{ east_child, owner, StableId{ 92 }, ComponentSwitch{ false } }",
             "{ east_child, owner, StableId{ 92 }, ComponentSwitch{ true } }"),
            ("world.world_position(owner) == Vec3{ 9, 4, 0 } &&", ""),
            ("level.components()->find(owner, marker.id) == ComponentValue{ StableId{ 92 } } &&", ""),
            ("level.capture() == image(false, true) &&", ""),
            ("after.matches(world) && restored()", "true"),
        )

    def test_global_wrapper_propagates_the_fixture_result(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            self.assertNotIn(compact(WRAPPER),
                             body(source, "namespace egp::native_world_test::cell_component_refusal_cases"))
            self.assertEqual(body(source, WRAPPER),
                             compact("return egp::native_world_test::cell_component_refusal_cases::run();"))

        self.check_mutations(
            verify,
            ("return egp::native_world_test::cell_component_refusal_cases::run();", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
