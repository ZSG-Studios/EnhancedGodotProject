"""Portable source controls for Terrain identity across level recovery."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "terrain_resume_cases.h"
EXERCISE = "inline bool exercise(bool bound, bool linked)"


class TerrainResumeCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original):
                original, replacement = compact(original), compact(replacement)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def assert_exercise(self, source):
        # Comparison covers every statement, including gaps between the recovery phases.
        self.assertEqual(body(source, EXERCISE), compact("""
            TypeRegistry types;
            auto clock = FixedStep::from_completed(10, 2, 7);
            const auto recipe = terrain::current_identity();
            const auto destination = terrain::GeneratorBinding::make(recipe);
            const auto refs = input::endpoints(documents::Draft(f::fixture_scene(), f::west_root));
            if (!clock || !destination || !refs || !input::register_types(types)) {
                return false;
            }
            const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
                { { refs->source, refs->target } } };
            const TagPolicy policy{ { a, b }, 2 };
            WorldCheckpoint full{ 7, { { f::west_root, 0, { 2, 0, 0 } }, { f::west_child, f::west_root, { 0, 3, 0 } },
                { f::east_root, 0, { 2, 0, 0 } }, { f::east_child, f::east_root, { 0, 3, 0 } } }, {} };
            if (bound) {
                full.generator = recipe;
            }
            if (linked) {
                full.components = input::seeds();
                full.tags = TagSnapshot{ { a, { f::west_child } }, { b, { f::east_child } } };
            }
            auto dormant = full;
            dormant.records.resize(2);
            dormant.retired_ids = { f::east_root, f::east_child };
            if (linked) {
                dormant.tags = TagSnapshot{ { a, { f::west_child } }, { b, {} } };
            }

            Handle old_source, old_target;
            std::optional<LevelResume> saved;
            {
                LevelTransition donor(types, *clock);
                const documents::Draft draft(f::fixture_scene(), f::west_root);
                const auto selection = terrain::GeneratorBinding::make(terrain::current_identity());
                const RuntimeTags initial{ { { a, b }, 2 }, { { a, f::west_child }, { b, f::east_child } } };
                const CellLinkPlan declared{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
                    { { refs->source, refs->target } } };
                if (!selection) {
                    return false;
                }
                const auto ticket = bound ? donor.prepare_bound(*selection, draft, { f::west, f::east }, full.components,
                        linked ? &initial : nullptr, linked ? &declared : nullptr) :
                        linked ? donor.prepare_linked(draft, { f::west, f::east }, full.components, declared, &initial) :
                                 donor.prepare(draft, { f::west, f::east });
                if (!ticket || !donor.publish(ticket) || !donor.world() || donor.capture() != full) {
                    return false;
                }
                old_source = donor.world()->find(f::west_child);
                old_target = donor.world()->find(f::east_child);
                if (!donor.world()->alive(old_source) || !donor.world()->alive(old_target) ||
                        !(linked ? donor.deactivate_for_resume_with_links(f::east) : donor.deactivate_for_resume(f::east)) ||
                        donor.capture() != dormant || donor.world()->alive(old_target) || !donor.world()->alive(old_source)) {
                    return false;
                }
                const auto proof = donor.capture_resume();
                if (!proof || proof->tick() != 7) {
                    return false;
                }
                saved.emplace(*proof);
            }

            LevelTransition level(types, *clock);
            const auto stable = [&]() {
                return clock->valid() && clock->duration() == 10 && clock->begun() == 7 && clock->completed() == 7 &&
                        clock->scheduled() == 7 && !clock->outstanding() && !clock->remainder() && !clock->paused();
            };
            const auto hidden = [&](bool pending) {
                return !level.world() && !level.cells() && !level.components() && !level.tags() && !level.capture() &&
                        !level.capture_resume() && level.action_clock() == (pending ? nullptr : clock.get()) && stable();
            };
            const auto prepare = [&](bool checked, const TagPolicy *tags, const CellLinkPlan *expected) {
                if (checked) {
                    return level.prepare_resume_bound(*destination, *saved, tags, expected);
                }
                return expected ? level.prepare_resume_linked(*saved, *expected, tags) : level.prepare_resume(*saved);
            };
            const auto *tags = linked ? &policy : nullptr;
            const auto *expected = linked ? &plan : nullptr;
            if (linked) {
                const CellLinkPlan changed{ plan.entry, { input::reference_id, field, LinkRequirement::Required }, plan.bindings };
                const TagPolicy short_budget{ { a, b }, 1 };
                if (prepare(bound, tags, &changed) || !hidden(false) || prepare(bound, &short_budget, expected) || !hidden(false)) {
                    return false;
                }
            }
            // Only the selection changes between refusal and the first accepted request.
            if (prepare(!bound, tags, expected) || !hidden(false)) {
                return false;
            }
            const auto cancelled = prepare(bound, tags, expected);
            if (!cancelled || cancelled == old_source.epoch || !hidden(true) || level.publish(old_source.epoch) ||
                    level.cancel(old_source.epoch) || !hidden(true) || !level.cancel(cancelled) || !hidden(false)) {
                return false;
            }
            const auto epoch = prepare(bound, tags, expected);
            if (!epoch || epoch == cancelled || epoch == old_source.epoch || !hidden(true) || level.publish(cancelled) ||
                    level.cancel(cancelled) || !hidden(true) || !level.publish(epoch) || level.publish(epoch) || level.cancel(epoch) ||
                    !level.world() || !level.cells() || !level.components() || level.action_clock() != clock.get() || !stable() ||
                    level.capture() != dormant || !level.capture_resume()) {
                return false;
            }
            const auto &world = *level.world();
            auto &cells = *level.cells();
            const auto source = world.find(f::west_child);
            if (world.epoch() != epoch || world.generator() != full.generator || world.alive(old_source) || world.alive(old_target) ||
                    !world.alive(source) || source.epoch != epoch || !cells.active(f::west) ||
                    !f::owns(cells, f::west_child, f::west_root, f::west) || !input::absent(level, dormant.retired_ids) ||
                    (level.tags() != nullptr) != linked) {
                return false;
            }
            if (linked && (!input::source_intact(level, source) || level.tags()->capacity() != 2 ||
                    !level.tags()->contains(source, a) || level.set_tag(source, b, true) ||
                    level.resolve_link(source, input::reference_id.id, field) != CellLinkResult{ CellLinkFailure::Unloaded })) {
                return false;
            }
            const auto reload = cells.prepare(f::east);
            if (!reload || level.capture_resume() || level.capture() != dormant ||
                    !(linked ? level.activate_for_resume_with_links(epoch, f::east, reload) : cells.activate(reload))) {
                return false;
            }
            const auto target = world.find(f::east_child);
            return world.epoch() == epoch && world.generator() == full.generator && world.find(f::west_child) == source &&
                    input::fresh_target(level, old_target, target, epoch) && cells.active(f::east) &&
                    (!linked || (input::source_intact(level, source) && level.tags() && level.tags()->contains(target, b) &&
                            level.resolve_link(source, input::reference_id.id, field) == CellLinkResult{ target })) &&
                    level.capture() == full && level.capture_resume() && level.action_clock() == clock.get() && stable();
        """))

    def test_owned_donor_capture_and_independent_destination_expectation(self):
        self.check_mutations(
            self.assert_exercise,
            ("if (bound) { full.generator = recipe; }", "full.generator = recipe;"),
            ("const auto destination = terrain::GeneratorBinding::make(recipe);", "const auto destination = std::nullopt;"),
            ("dormant.retired_ids = { f::east_root, f::east_child };", "dormant.retired_ids = {};"),
            ("dormant.tags = TagSnapshot{ { a, { f::west_child } }, { b, {} } };", "dormant.tags.reset();"),
            ("donor.capture() != full", "false"),
            ("donor.capture() != dormant ||", ""),
            ("|| !donor.world()->alive(old_source)", ""),
            ("!proof || proof->tick() != 7", "!proof"),
            ("saved.emplace(*proof);", ""),
        )

    def test_mismatch_leaves_empty_coordinator_and_exact_retry_uses_fresh_ticket(self):
        self.check_mutations(
            self.assert_exercise,
            ("&& clock->completed() == 7", ""),
            ("(pending ? nullptr : clock.get())", "clock.get()"),
            ("prepare_resume_bound(*destination, *saved, tags, expected)", "prepare_resume(*saved)"),
            ("prepare(bound, tags, &changed)", "prepare(bound, tags, expected)"),
            ("prepare(bound, &short_budget, expected)", "prepare(bound, tags, expected)"),
            ("prepare(!bound, tags, expected)", "prepare(bound, tags, expected)"),
            ("|| !level.cancel(cancelled)", ""),
            ("const auto epoch = prepare(bound, tags, expected);", "const auto epoch = cancelled;"),
            ("epoch == cancelled ||", ""),
            ("|| level.publish(cancelled)", ""),
            ("level.cancel(cancelled) || !hidden(true)", "!hidden(true)"),
            ("|| level.publish(epoch) || level.cancel(epoch)", ""),
        )

    def test_reactivation_uses_real_dormant_ticket_and_preserves_exact_identity(self):
        self.check_mutations(
            self.assert_exercise,
            ("world.generator() != full.generator", "world.generator() != dormant.generator.value_or(recipe)"),
            ("world.generator() == full.generator", "world.generator() == world.generator()"),
            ("|| world.alive(old_target)", ""),
            ("!input::absent(level, dormant.retired_ids) ||", ""),
            ("CellLinkFailure::Unloaded", "CellLinkFailure::Missing"),
            ("const auto reload = cells.prepare(f::east);", "const auto reload = cells.prepare(f::west);"),
            ("!reload || level.capture_resume() ||", "!reload ||"),
            ("input::fresh_target(level, old_target, target, epoch) &&", ""),
            ("&& level.tags()->contains(target, b)", ""),
            ("level.capture() == full &&", ""),
        )

    def test_cannot_report_success_before_recovery_and_reactivation(self):
        anchors = (
            "TypeRegistry types;",
            "const auto stable = [&]()",
            "const auto &world = *level.world();",
            "const auto cancelled = prepare(bound, tags, expected);",
            "const auto epoch = prepare(bound, tags, expected);",
            "const auto reload = cells.prepare(f::east);",
        )
        self.check_mutations(
            self.assert_exercise,
            *((anchor, f"return true; {anchor}") for anchor in anchors),
            ("if (linked) { const CellLinkPlan changed", "if (linked) { return true; const CellLinkPlan changed"),
        )

    def test_four_recovery_modes_are_independent_and_required(self):
        def verify(source):
            self.assertEqual(
                body(source, "inline bool run_terrain_resume_cases()"),
                compact("""namespace cases = egp::native_world_test::terrain_resume_cases;
                           const bool plain = cases::exercise(false, false);
                           const bool bound = cases::exercise(true, false);
                           const bool plain_linked = cases::exercise(false, true);
                           const bool bound_linked = cases::exercise(true, true);
                           return plain && bound && plain_linked && bound_linked;"""),
            )

        self.check_mutations(
            verify,
            ("cases::exercise(true, false)", "cases::exercise(false, false)"),
            ("const bool plain_linked = cases::exercise(false, true);", ""),
            ("const bool bound_linked = cases::exercise", "if (!plain_linked) { return false; } const bool bound_linked = cases::exercise"),
            ("const bool bound = cases::exercise", "const bool bound = plain && cases::exercise"),
            ("return plain && bound && plain_linked && bound_linked;", "return plain && bound && plain_linked;"),
        )


if __name__ == "__main__":
    unittest.main()
