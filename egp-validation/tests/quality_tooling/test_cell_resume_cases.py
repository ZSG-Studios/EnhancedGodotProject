"""Portable source controls for the LevelTransition resume fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/cell_resume_cases.h"


class CellResumeCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = FIXTURE.read_text(encoding="utf-8")

    def assert_controls(self, check, *mutations):
        original = compact(self.source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                self.assertEqual(self.source.count(before), 1)
                changed = compact(self.source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_qualified_resume_is_owned_after_donor_release(self):
        def check(source):
            require_order(body(source, "inline WorldCheckpoint expected("), """
                WorldCheckpoint image{7, {{west_root, 0, {2, 0, 0}}, {west_child, west_root, {0, 3, 0}}},
                    {{marker, {{west_child, StableId{91}}}}}, {unrelated}};
                if (unloaded) { image.retired_ids = {east_root, east_child, unrelated}; }
            """)
            require_order(body(source, "inline bool launch("), "const auto ticket = level.prepare(draft, {east, west}, seeds);",
                          "const auto temporary = world.create(unrelated);",
                          "return world.alive(temporary) && world.destroy(temporary) && level.capture() == initial;")
            require_order(body(source, "inline bool run()"), """
                std::optional<LevelResume> saved;
                WorldCheckpoint qualified;
                Handle old_west, old_east;
                {
                    LevelTransition donor(types, *clock);
                    if (!launch(donor)) { return false; }
                    auto &world = *donor.world();
                    old_west = world.find(west_child);
                    old_east = world.find(east_child);
                    if (!world.alive(old_west) || !world.alive(old_east) || !donor.deactivate_for_resume(east) ||
                        !world.alive(old_west) || world.alive(old_east) || donor.cells()->active(east)) { return false; }
                    const auto image = donor.capture();
                    const auto proof = donor.capture_resume();
                    if (!image || *image != expected(true) || !proof) { return false; }
                    saved.emplace(*proof);
                    qualified = *image;
                }
            """, 'return check(ordinary_controls(types, *clock, qualified),',
                'check(rejects_loss(types, *clock, false),', 'check(rejects_loss(types, *clock, true),',
                'check(recover(types, *saved, qualified, old_west, old_east),')
            self.assertEqual(body(source, "inline bool run_cell_resume_cases()"),
                             compact("return egp::native_world_test::cell_resume_cases::run();"))

        self.assert_controls(check, ("image.retired_ids = { east_root, east_child, unrelated };",
                                     "image.retired_ids = { east_root, east_child };"),
                             ("world.destroy(temporary) && level.capture() == initial", "level.capture() == initial"),
                             ("!world.alive(old_east) || !donor.deactivate_for_resume(east)",
                              "!world.alive(old_east) || !donor.cells()->deactivate(east)"),
                             ("saved.emplace(*proof);", ""),
                             ("qualified = *image;\n\t}\n\treturn check", "qualified = *image;\n\treturn check"),
                             ("check(recover(types, *saved, qualified, old_west, old_east),",
                              "check(true,"))

    def test_identical_ordinary_images_and_loss_controls_refuse(self):
        def check(source):
            self.assertTrue(body(source, "inline bool ordinary_controls(").endswith(compact("""
                return world.destroy(world.find(east_child)) && world.destroy(world.find(east_root)) &&
                    destroyed.capture() == qualified && !destroyed.capture_resume() &&
                    ordinary.cells()->deactivate(east) && ordinary.capture() == qualified && !ordinary.capture_resume();
            """)))
            require_order(body(source, "inline bool rejects_loss("), """
                if (!launch(level, payload)) { return false; }
                auto &world = *level.world();
                if (!payload && !world.apply_root_translations({{east_root, world.find(east_root), {9, 1, 0}}})) {
                    return false;
                }
                const Observation before(world);
                const auto image = level.capture();
                return image && !level.deactivate_for_resume(east) && before.matches(world) && level.capture() == image &&
                    level.cells()->active(east) && owns(*level.cells(), east_child, east_root, east);
            """)
            require_order(body(source, "inline bool launch("), """
                if (east_payload) { seeds.front().rows.push_back({east_child, StableId{92}, ComponentSwitch{false}}); }
            """)

        self.assert_controls(check, ("destroyed.capture() == qualified", "true"),
                             ("ordinary.capture() == qualified", "true"),
                             ("!ordinary.capture_resume()", "true"),
                             ("ordinary.cells()->deactivate(east)", "ordinary.deactivate_for_resume(east)"),
                             ("ComponentSwitch{ false }", "ComponentSwitch{ true }"),
                             ("!payload && !world.apply_root_translations", "payload && !world.apply_root_translations"),
                             ("!level.deactivate_for_resume(east) && before.matches(world)", "!level.deactivate_for_resume(east)"))

    def test_private_preparation_cancel_and_fresh_epoch(self):
        def check(source):
            self.assertEqual(body(source, "inline bool hidden("), compact("""
                return !level.world() && !level.components() && !level.cells() && !level.capture() &&
                    !level.capture_resume() && level.instance() == documents::Instance{};
            """))
            require_order(body(source, "inline bool recover("), """
                auto early = FixedStep::from_completed(10, 2, 6);
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!early || !clock || saved.tick() != 7) { return false; }
                LevelTransition wrong_tick(types, *early);
                LevelTransition level(types, *clock);
                if (wrong_tick.prepare_resume(saved) || !hidden(wrong_tick)) { return false; }
                const auto cancelled = level.prepare_resume(saved);
                if (!cancelled || !hidden(level) || level.prepare_resume(saved) || !level.cancel(cancelled) ||
                    level.publish(cancelled) || !hidden(level)) { return false; }
                const auto ticket = level.prepare_resume(saved);
                if (!ticket || ticket == cancelled || !hidden(level) || !level.publish(ticket) ||
                    level.prepare_resume(saved) || level.instance() != instance || !level.world() ||
                    !level.cells() || !level.components() || level.capture() != qualified || !level.capture_resume()) { return false; }
            """, """
                if (world.epoch() != ticket || world.epoch() == old_west.epoch || world.alive(old_west) || world.alive(old_east) ||
                    world.events() != std::vector<Event>{{EventKind::Restored, 0, 0}} || !west_intact() ||
                    cells.active(east) || cells.member(east_root) || cells.member(east_child)) { return false; }
            """)

        self.assert_controls(check, ("wrong_tick.prepare_resume(saved)", "false"),
                             ("!level.cancel(cancelled)", "false"),
                             ("level.publish(cancelled)", "false"),
                             ("ticket == cancelled", "false"),
                             ("world.epoch() == old_west.epoch", "false"),
                             ("|| world.alive(old_west) || world.alive(old_east)", ""),
                             ("EventKind::Restored, 0, 0", "EventKind::Created, 0, 0"))

    def test_cell_cancel_retry_and_same_tick_invalidation(self):
        def check(source):
            require_order(body(source, "inline bool recover("), """
                const auto west_intact = [&] {
                    return cells.active(west) && owns(cells, west_root, west_root, west) && owns(cells, west_child, west_root, west) &&
                        world.alive(root) && world.alive(child) && world.find(west_root) == root && world.find(west_child) == child &&
                        world.parent(child) == root && level.components()->find(child, marker.id) == ComponentValue{StableId{91}} &&
                        !level.components()->find(old_west, marker.id);
                };
            """, """
                const auto first = cells.prepare(east);
                if (!first || level.capture_resume() || !cells.cancel(first) || cells.activate(first) ||
                    !before.matches(world) || level.capture() != qualified || !level.capture_resume()) { return false; }
                const auto next = cells.prepare(east);
                if (!next || next == first || !cells.activate(next) || cells.activate(next) ||
                    !west_intact() || !cells.active(east) || !owns(cells, east_root, east_root, east) ||
                    !owns(cells, east_child, east_root, east) || world.alive(old_east) ||
                    world.parent(world.find(east_child)) != world.find(east_root) ||
                    world.create(unrelated) != Handle{} || level.capture() != expected(false) || !level.capture_resume()) {
                    return false;
                }
                const auto parent_info = cells.member(east_root);
                const auto child_info = cells.member(east_child);
                return parent_info && parent_info->order == 1 && child_info && child_info->order == 0 &&
                    cells.deactivate(east) && level.capture() == qualified && !level.capture_resume() &&
                    west_intact() && clock->begun() == 7 && clock->completed() == 7;
            """)

        self.assert_controls(check, ("owns(cells, west_child, west_root, west)", "true"),
                             ("!level.components()->find(old_west, marker.id)", "true"),
                             ("!cells.cancel(first) || cells.activate(first)", "false"),
                             ("!cells.activate(next) || cells.activate(next)", "!cells.activate(next)"),
                             ("!owns(cells, east_child, east_root, east)", "false"),
                             ("world.create(unrelated) != Handle{}", "false"),
                             ("cells.deactivate(east) && level.capture() == qualified && !level.capture_resume()",
                              "cells.deactivate(east) && level.capture() == qualified"),
                             ("clock->begun() == 7 && clock->completed() == 7", "true"))


    def test_unrelated_same_tick_residency_preserves_east_qualification(self):
        def check(source):
            require_order(body(source, "inline bool independent_residency("), """
                const documents::Draft draft(fixture_scene(), west_root);
                const auto rows = draft.activation_snapshot();
                LevelTransition donor(types, clock);
                const auto start = donor.prepare(draft, {west, east});
                if (!rows || !start || !donor.publish(start) || !donor.cells() || !donor.world() ||
                    !donor.deactivate_for_resume(east) || !donor.capture_resume()) { return false; }
                const auto old = donor.world()->find(west_child);
                const auto dormant = donor.capture();
                if (!dormant || dormant->retired_ids != std::vector<StableId>{east_root, east_child} ||
                    !donor.world()->alive(old) || !donor.deactivate_for_resume(west) || !donor.capture_resume()) { return false; }
                const auto west_ticket = donor.cells()->prepare(west);
                if (!west_ticket || !donor.cells()->activate(west_ticket) || donor.world()->alive(old) ||
                    donor.capture() != dormant || donor.cells()->active(east)) { return false; }
                const auto proof = donor.capture_resume();
                const Observation unchanged(*donor.world());
                LevelTransition restored(types, clock);
                if (!proof || proof->tick() != 7) { return false; }
                const auto ticket = restored.prepare_resume(*proof);
                if (!ticket || ticket == start || !restored.publish(ticket) || !restored.cells() || !restored.world() ||
                    restored.capture() != dormant || restored.world()->alive(donor.world()->find(west_child))) { return false; }
                const auto east_ticket = restored.cells()->prepare(east);
                return east_ticket && restored.cells()->activate(east_ticket) && restored.world()->snapshot() == *rows &&
                    restored.world()->retired_ids().empty() && owns(*restored.cells(), east_child, east_root, east) &&
                    unchanged.matches(*donor.world()) && donor.capture() == dormant && donor.capture_resume() &&
                    clock.begun() == 7 && clock.completed() == 7;
            """)
            require_order(body(source, "inline bool run()"), """
                check(independent_residency(types, *clock), "cycling west must preserve east reload proof") &&
            """, "check(recover(")

        self.assert_controls(check, ("!donor.deactivate_for_resume(west)", "false"),
                             ("!donor.cells()->activate(west_ticket)", "false"),
                             ("restored.world()->alive(donor.world()->find(west_child))", "false"),
                             ("restored.cells()->activate(east_ticket)", "true"),
                             ("restored.world()->retired_ids().empty()", "true"),
                             ("unchanged.matches(*donor.world())", "true"),
                             ('check(independent_residency(types, *clock), "cycling west must preserve east reload proof") &&', ""))


if __name__ == "__main__":
    unittest.main()
