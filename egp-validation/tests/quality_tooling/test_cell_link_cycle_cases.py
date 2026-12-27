"""Portable source controls for reciprocal and shared-target cell links."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_link_cycle_cases.h"


class CellLinkCycleCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_all_five_routes_run_independently_and_are_required(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_cell_link_cycle_cases()"), compact("""
                namespace cases = egp::native_world_test::cell_link_cycle_cases;
                const bool required = cases::reciprocal(egp::LinkRequirement::Required, true);
                const bool west = cases::reciprocal(egp::LinkRequirement::Deferred, true);
                const bool east = cases::reciprocal(egp::LinkRequirement::Deferred, false);
                const bool one = cases::shared_target(true);
                const bool two = cases::shared_target(false);
                return required && west && east && one && two;
            """))

        self.check_mutations(
            verify,
            ("cases::reciprocal(egp::LinkRequirement::Required, true)",
             "cases::reciprocal(egp::LinkRequirement::Deferred, true)"),
            ("cases::reciprocal(egp::LinkRequirement::Deferred, false)",
             "cases::reciprocal(egp::LinkRequirement::Deferred, true)"),
            ("const bool west = cases::reciprocal", "const bool west = required && cases::reciprocal"),
            ("cases::shared_target(false)", "cases::shared_target(true)"),
            ("const bool two = cases::shared_target(false);", "const bool two = true;"),
            ("return required && west && east && one && two;", "return required && west && east && one;"),
            ("return required && west && east && one && two;", "return true;"),
        )

    def test_ticket_helper_rejects_raw_cancelled_and_consumed_activation(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool blocked("), compact("""
                const auto image = level.capture();
                const f::Observation before(*level.world());
                return image && level.capture_resume() && !level.deactivate_for_resume_with_links(cell, scalar) &&
                    before.matches(*level.world()) && level.capture() == image && level.cells()->active(cell) &&
                    level.capture_resume().has_value();
            """))
            self.assertEqual(body(source, "inline bool return_cell("), compact("""
                auto &cells = *level.cells();
                const auto &world = *level.world();
                const auto image = level.capture();
                const f::Observation before(world);
                const auto cancelled = cells.prepare(cell);
                if (!image || !cancelled || level.capture_resume() || cells.activate(cancelled) ||
                    !before.matches(world) || level.capture() != image || !cells.cancel(cancelled) ||
                    cells.active(cell) || !before.matches(world) || level.capture() != image || !level.capture_resume()) {
                    return false;
                }
                const auto next = cells.prepare(cell);
                return next && next != cancelled &&
                    !level.activate_for_resume_with_links(before.epoch, cell, cancelled, scalar) &&
                    before.matches(world) && level.capture() == image &&
                    level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&
                    !level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&
                    cells.active(cell) && world.epoch() == before.epoch && level.capture_resume().has_value();
            """))

        self.check_mutations(
            verify,
            ("&& !level.deactivate_for_resume_with_links(cell, scalar)", ""),
            ("before.matches(*level.world()) && level.capture() == image", "level.capture() == image"),
            ("|| cells.activate(cancelled)", ""),
            ("|| !cells.cancel(cancelled)", ""),
            ("next && next != cancelled", "next"),
            ("!level.activate_for_resume_with_links(before.epoch, cell, cancelled, scalar) &&", ""),
            ("before.matches(world) && level.capture() == image &&", ""),
            ("level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&\n"
             "\t\t\t!level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&",
             "level.activate_for_resume_with_links(before.epoch, cell, next, scalar) &&"),
        )

    def test_reciprocal_required_blocks_both_and_deferred_restores_both_orders(self):
        def verify(source):
            route = body(source, "inline bool reciprocal(")
            self.assertNotIn("returntrue;", route)
            require_order(
                route,
                """const CellLinkPlan plan{ refs->entry, { input::reference_id, field, policy },
                    { { refs->source, refs->target }, { refs->target, refs->source } } };""",
                """const auto both = [&]() {
                    return world.epoch() == epoch && level.capture() == original && clock.completed() == 0 && clock.begun() == 0 &&
                        input::source_intact(level, world.find(f::west_child)) &&
                        resolves(level, f::west_child, f::east_child) && resolves(level, f::east_child, f::west_child);
                };
                if (!original || original->components != rows || !both()) { return false; }
                if (policy == LinkRequirement::Required) {
                    const bool left = blocked(level, f::west, &input::opaque);
                    const bool right = blocked(level, f::east, &input::opaque);
                    return left && right && both();
                }""",
                """if (!level.deactivate_for_resume_with_links(f::west, &input::opaque) ||
                    level.resolve_link(east, input::reference_id.id, field) != CellLinkResult{ CellLinkFailure::Unloaded } ||
                    !level.deactivate_for_resume_with_links(f::east, &input::opaque) ||
                    world.alive(west) || world.alive(east) || !level.capture_resume()) { return false; }""",
                """const auto first = west_first ? f::west : f::east;
                const auto last = west_first ? f::east : f::west;
                const auto source = west_first ? f::west_child : f::east_child;
                if (!return_cell(level, first, &input::opaque)) { return false; }
                const auto fresh = world.find(source);
                return world.alive(fresh) &&
                    level.resolve_link(fresh, input::reference_id.id, field) == CellLinkResult{ CellLinkFailure::Unloaded } &&
                    return_cell(level, last, &input::opaque) && world.find(source) == fresh &&
                    !world.alive(west) && !world.alive(east) && both();""",
            )

        self.check_mutations(
            verify,
            ("{ refs->target, refs->source }", "{ refs->source, refs->target }"),
            ("const bool right = blocked(level, f::east, &input::opaque);", "const bool right = true;"),
            ("return left && right && both();", "return left && both();"),
            ("const auto first = west_first ? f::west : f::east;", "const auto first = f::west;"),
            ("level.resolve_link(fresh, input::reference_id.id, field) == CellLinkResult{ CellLinkFailure::Unloaded }",
             "true"),
            ("return_cell(level, last, &input::opaque) && world.find(source) == fresh", "world.find(source) == fresh"),
        )

    def test_shared_target_waits_for_each_source_and_restores_original_columns(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool resolves("), compact("""
                const auto &world = *level.world();
                const auto from = world.find(source), to = world.find(target);
                return world.alive(from) && world.alive(to) &&
                    level.resolve_link(from, input::reference_id.id, field) == CellLinkResult{ to } &&
                    level.resolve_link(from, input::opaque.id, field) == CellLinkResult{ CellLinkFailure::BindingMismatch };
            """))
            route = body(source, "inline bool shared_target(")
            self.assertNotIn("returntrue;", route)
            require_order(
                route,
                """const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Required },
                    { { refs->source, refs->target }, { *extra, refs->target } } };
                auto rows = input::seeds();
                rows[0].rows.push_back({ north_child, f::east_child });
                rows[1].rows.push_back({ north_child, f::west_child, ComponentSwitch{ true } });""",
                """const auto first = west_first ? f::west : north;
                const auto last = west_first ? north : f::west;
                const auto remaining = west_first ? north_child : f::west_child;
                const auto survivor = world.find(remaining);
                if (!original || original->components != rows || !resolves(level, f::west_child, f::east_child) ||
                    !resolves(level, north_child, f::east_child) || !blocked(level, f::east, nullptr) ||
                    !level.deactivate_for_resume_with_links(first, &input::opaque) || !blocked(level, f::east, nullptr) ||
                    world.find(remaining) != survivor || world.find(f::east_child) != target ||
                    !resolves(level, remaining, f::east_child)) { return false; }""",
                """return level.deactivate_for_resume_with_links(last, &input::opaque) &&
                    level.deactivate_for_resume_with_links(f::east) && !world.alive(target) &&
                    return_cell(level, f::east, nullptr) && return_cell(level, last, &input::opaque) &&
                    return_cell(level, first, &input::opaque) && world.epoch() == epoch && level.capture() == original &&
                    input::fresh_target(level, target, world.find(f::east_child), epoch) &&
                    input::source_intact(level, world.find(f::west_child)) &&
                    resolves(level, f::west_child, f::east_child) && resolves(level, north_child, f::east_child) &&
                    clock.begun() == 0 && clock.completed() == 0;""",
            )

        self.check_mutations(
            verify,
            ("{ *extra, refs->target }", "{ *extra, refs->source }"),
            ("{ north_child, f::west_child, ComponentSwitch{ true } }",
             "{ north_child, f::east_child, ComponentSwitch{ true } }"),
            ("const auto first = west_first ? f::west : north;", "const auto first = f::west;"),
            ("!level.deactivate_for_resume_with_links(first, &input::opaque) || !blocked(level, f::east, nullptr) ||",
             "!level.deactivate_for_resume_with_links(first, &input::opaque) ||"),
            ("return level.deactivate_for_resume_with_links(last, &input::opaque) &&",
             "return true &&"),
            ("return_cell(level, f::east, nullptr) && return_cell(level, last, &input::opaque)",
             "return_cell(level, last, &input::opaque) && return_cell(level, f::east, nullptr)"),
            ("input::fresh_target(level, target, world.find(f::east_child), epoch)", "world.alive(world.find(f::east_child))"),
            ("== CellLinkResult{ CellLinkFailure::BindingMismatch }", "== CellLinkResult{ to }"),
        )


if __name__ == "__main__":
    unittest.main()
