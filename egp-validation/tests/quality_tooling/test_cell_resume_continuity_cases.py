"""Portable source controls for paired resident and complete cell recovery."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_resume_continuity_cases.h"
EXERCISE = "inline bool exercise(bool populated)"
WRAPPER = "inline bool run_cell_resume_continuity_cases()"


class CellResumeContinuityCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_common_donor_captures_both_values_at_the_same_dormant_barrier(self):
        def verify(source):
            self.assertEqual(body(source, "struct Captures"), compact("""
                WorldCheckpoint resident;
                LevelResume complete;
                Handle old_child;
            """))
            require_order(
                body(source, "inline std::optional<Captures> capture_pair("),
                """TypeRegistry types;
                   auto clock = FixedStep::from_completed(10, 2, full.tick);
                   if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
                       return std::nullopt;
                   }""",
                """LevelTransition donor(types, *clock);
                   const Draft draft(fixture_scene(), west_root);
                   const auto ticket = donor.prepare_tagged(draft, { east, west }, initial, full.components);
                   if (!ticket || !donor.publish(ticket) || !donor.world()) { return std::nullopt; }""",
                """auto &world = *donor.world();
                   const auto old_child = world.find(east_child);
                   const auto temporary = world.create(cell_resume_cases::unrelated);
                   if (!world.alive(old_child) || !world.destroy(temporary) ||
                       !world.apply_root_translations({ { east_root, world.find(east_root), fixture::moved } }) ||
                       donor.capture() != full || !donor.deactivate_for_resume_with_tags(east, &marker)) { return std::nullopt; }
                   const auto resident = donor.capture();
                   const auto complete = donor.capture_resume();
                   if (!resident || !complete || *resident != dormant || complete->tick() != resident->tick) {
                       return std::nullopt;
                   }
                   return Captures{ *resident, *complete, old_child };""",
            )

        self.check_mutations(
            verify,
            ("WorldCheckpoint resident;", "const WorldCheckpoint &resident;"),
            ("LevelResume complete;", "const LevelResume &complete;"),
            ("!world.destroy(temporary) ||", ""),
            ("fixture::moved", "Vec3{}"),
            ("donor.capture() != full ||", ""),
            ("!donor.deactivate_for_resume_with_tags(east, &marker)", "!donor.cells()->deactivate(east)"),
            ("const auto resident = donor.capture();", "const auto resident = std::optional{ dormant };"),
            ("const auto complete = donor.capture_resume();", "donor.cells()->prepare(east); const auto complete = donor.capture_resume();"),
            ("*resident != dormant ||", ""),
            ("complete->tick() != resident->tick", "false"),
        )

    def test_resident_restore_accepts_only_visible_payload_with_the_reduced_policy(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """RuntimeTags initial;
                   auto full = fixture::expected(true, false, false);
                   auto dormant = fixture::expected(true, true, false);
                   if (populated) {
                       initial.policy = { { fixture::a, fixture::b, fixture::c }, 4 };
                       initial.seeds = { { fixture::a, west_child }, { fixture::a, east_root },
                           { fixture::b, east_root }, { fixture::b, east_child } };
                   } else {
                       full.tags = TagSnapshot{};
                       dormant.tags = TagSnapshot{};
                   }""",
                """const auto saved = capture_pair(initial, full, dormant);
                   TypeRegistry types;
                   if (!saved || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
                       return false;
                   }""",
                """auto live_policy = initial.policy;
                   if (populated) { live_policy.capacity = 1; }
                   {
                       const auto runtime = RestoredRuntime::from_checkpoint(types, saved->resident, 10, 2, 1, {}, live_policy);
                       if (!runtime || !runtime->world() || !runtime->tags() || !runtime->components() ||
                           runtime->capture() != saved->resident || runtime->tags()->size() != (populated ? 1u : 0u) ||
                           runtime->world()->find(east_root) != Handle{} || runtime->world()->find(east_child) != Handle{} ||
                           runtime->world()->alive(saved->old_child) || runtime->components()->snapshot(marker.id).size() != 1) {
                           return false;
                       }
                   }
                   auto clock = FixedStep::from_completed(10, 2, saved->complete.tick());""",
            )

        self.check_mutations(
            verify,
            ("initial.policy = { { fixture::a, fixture::b, fixture::c }, 4 };",
             "initial.policy = { { fixture::a, fixture::b, fixture::c }, 1 };"),
            ("{ fixture::b, east_root }, { fixture::b, east_child }", "{ fixture::b, east_root }"),
            ("full.tags = TagSnapshot{};", "full.tags.reset();"),
            ("dormant.tags = TagSnapshot{};", "dormant.tags.reset();"),
            ("live_policy.capacity = 1;", "live_policy.capacity = 4;"),
            ("saved->resident, 10, 2, 1, {}, live_policy", "saved->resident, 10, 2, 1, {}, initial.policy"),
            ("runtime->capture() != saved->resident ||", ""),
            ("runtime->world()->find(east_root) != Handle{} ||", ""),
            ("runtime->world()->find(east_child) != Handle{} ||", ""),
            ("runtime->world()->alive(saved->old_child) ||", ""),
            ("runtime->components()->snapshot(marker.id).size() != 1", "false"),
        )

    def test_complete_recovery_requires_policy_then_qualified_same_ticket_reentry(self):
        def verify(source):
            require_order(
                body(source, EXERCISE),
                """LevelTransition level(types, *clock);
                   if (level.prepare_resume(saved->complete) ||
                       (populated && level.prepare_resume_tagged(saved->complete, live_policy)) ||
                       !cell_resume_cases::hidden(level) || level.tags()) { return false; }""",
                """const auto epoch = level.prepare_resume_tagged(saved->complete, initial.policy);
                   if (!epoch || !level.publish(epoch) || !level.world() || !level.cells() || !level.tags() || !level.components() ||
                       level.capture() != saved->resident || level.world()->epoch() != epoch) { return false; }""",
                """const auto survivor = level.world()->find(west_child);
                   const auto request = level.cells()->prepare(east);
                   if (!request || level.cells()->activate(request) ||
                       !level.activate_for_resume_with_tags(epoch, east, request, &marker)) { return false; }""",
                """const auto child = level.world()->find(east_child);
                   return level.capture() == full && level.capture_resume().has_value() && level.world()->alive(child) &&
                          !level.world()->alive(saved->old_child) && level.world()->find(west_child) == survivor &&
                          owns(*level.cells(), east_child, east_root, east) && level.world()->world_position(child) == Vec3{ 9, 4, 0 } &&
                          level.components()->find(child, marker.id) == ComponentValue{ StableId{ 92 } } &&
                          level.components()->activation(child, marker.id) == ComponentSwitch{ false } &&
                          level.tags()->size() == (populated ? 4u : 0u) && (!populated || level.tags()->contains(child, fixture::b));""",
            )

        self.check_mutations(
            verify,
            ("level.prepare_resume(saved->complete) ||", ""),
            ("(populated && level.prepare_resume_tagged(saved->complete, live_policy)) ||", ""),
            ("!cell_resume_cases::hidden(level) || level.tags()", "false"),
            ("level.prepare_resume_tagged(saved->complete, initial.policy)", "level.prepare_resume_tagged(saved->complete, live_policy)"),
            ("level.capture() != saved->resident ||", ""),
            ("level.world()->epoch() != epoch", "false"),
            ("level.cells()->activate(request) ||", ""),
            ("epoch, east, request, &marker", "epoch, east, level.cells()->prepare(east), &marker"),
            ("epoch, east, request, &marker", "epoch, east, request, nullptr"),
            ("level.capture() == full &&", ""),
            ("level.capture_resume().has_value() &&", ""),
            ("!level.world()->alive(saved->old_child) &&", ""),
            ("level.world()->find(west_child) == survivor &&", ""),
            ("owns(*level.cells(), east_child, east_root, east) &&", ""),
            ("Vec3{ 9, 4, 0 }", "Vec3{ 2, 3, 0 }"),
            ("ComponentValue{ StableId{ 92 } }", "ComponentValue{ StableId{ 91 } }"),
            ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
            ("level.tags()->size() == (populated ? 4u : 0u)", "level.tags()->size() == 4u"),
            ("(!populated || level.tags()->contains(child, fixture::b))", "true"),
        )

    def test_global_wrapper_runs_both_policy_modes_independently(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            self.assertNotIn(compact(WRAPPER), body(source, "namespace egp::native_world_test::cell_resume_continuity_cases"))
            self.assertEqual(body(source, WRAPPER), compact("""
                namespace cases = egp::native_world_test::cell_resume_continuity_cases;
                const bool populated = cases::exercise(true);
                const bool empty = cases::exercise(false);
                return populated && empty;
            """))

        self.check_mutations(
            verify,
            ("const bool empty = cases::exercise(false);", "const bool empty = populated && cases::exercise(false);"),
            ("const bool empty = cases::exercise(false);", "const bool empty = cases::exercise(true);"),
            ("return populated && empty;", "return populated;"),
            ("return populated && empty;", "return empty;"),
        )


if __name__ == "__main__":
    unittest.main()
