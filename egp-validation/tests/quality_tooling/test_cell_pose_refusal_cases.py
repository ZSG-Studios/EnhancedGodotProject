"""Portable source controls for strict and pose-aware cell refusal cases."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "cell_pose_refusal_cases.h"


class CellPoseRefusalCasesTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_both_routes_immediately_preserve_the_same_live_observation(self):
        def verify(source):
            require_order(
                body(source, "inline bool refuse_both("),
                """const auto *world = level.world();
                const auto *store = level.components();
                const auto *cells = level.cells();
                if (!world || !store || !cells || !cells->active(east) ||
                    !owns(*cells, east_root, east_root, east) || !owns(*cells, east_child, east_root, east)) {
                    return false;
                }
                const Observation before(*world);""",
                """for (const auto &row : before.records) {
                    if (const auto member = cells->member(row.id)) {
                        const auto handle = world->find(row.id);
                        membership.emplace_back(row.id, member->owner, member->placed_root, member->cell, member->order,
                            world->world_position(handle), world->children(handle));
                    }
                }
                return std::tuple{ level.instance(), cells->active(west), cells->active(east), membership,
                    world->retired_ids(), store->snapshot(base::marker.id), level.capture(), level.capture_resume().has_value(),
                    clock.duration(), clock.scheduled(), clock.begun(), clock.completed(), clock.outstanding(),
                    clock.remainder(), clock.paused() };""",
                """const auto saved = observe();
                const auto unchanged = [&] {
                    return level.world() == world && level.components() == store && level.cells() == cells &&
                        before.matches(*world) && observe() == saved;
                };
                return !level.deactivate_for_resume(east) && unchanged() &&
                    !level.deactivate_for_resume_with_pose(east) && unchanged();""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("!level.deactivate_for_resume(east) && unchanged() &&", ""),
            ("&& !level.deactivate_for_resume_with_pose(east) && unchanged()", ""),
            ("!level.deactivate_for_resume_with_pose(east)", "!level.deactivate_for_resume(east)"),
            ("!level.deactivate_for_resume(east) && unchanged()", "!level.deactivate_for_resume(east)"),
            ("!level.deactivate_for_resume_with_pose(east) && unchanged()", "!level.deactivate_for_resume_with_pose(east)"),
            ("&& level.components() == store", ""),
            ("before.matches(*world) &&", ""),
            ("&& observe() == saved", ""),
            ("member->cell, member->order", "member->cell, 0"),
            ("world->world_position(handle), world->children(handle)", "world->world_position(handle)"),
            ("world->retired_ids(), store->snapshot(base::marker.id),", "world->retired_ids(),"),
            ("world->retired_ids(), store->snapshot(base::marker.id),", "store->snapshot(base::marker.id),"),
            ("level.capture(), level.capture_resume().has_value(),", "level.capture(),"),
            ("clock.completed(), clock.outstanding(), clock.remainder()", "clock.completed(), clock.remainder()"),
            ("clock.remainder(), clock.paused()", "clock.remainder(), false"),
        )

        def verify_observation(source):
            observation = body(source, "struct Observation")
            require_order(
                observation,
                """explicit Observation(const World &world) :
                    records(world.snapshot()), events(world.events()), epoch(world.epoch()), hash(world.state_hash()) {
                    for (const Record &record : records) { handles.push_back(world.find(record.id)); }
                }""",
            )
            self.assertEqual(body(observation, "bool matches(const World &world) const"), compact("""
                if (records != world.snapshot() || events != world.events() ||
                    epoch != world.epoch() || hash != world.state_hash()) { return false; }
                for (std::size_t index = 0; index < records.size(); ++index) {
                    if (world.find(records[index].id) != handles[index] || !world.alive(handles[index])) { return false; }
                }
                return true;
            """))

        self.check_mutations(
            NATIVE / "cell_cases.h", verify_observation,
            ("|| events != world.events()", ""),
            ("|| epoch != world.epoch()", ""),
            ("|| hash != world.state_hash()", ""),
            ("world.find(records[index].id) != handles[index]", "world.find(records[index].id).slot != handles[index].slot"),
            ("|| !world.alive(handles[index])", ""),
        )

    def test_detached_and_reparented_hierarchy_and_both_payload_switches_refuse(self):
        def verify(source):
            require_order(
                body(source, "inline bool hierarchy("),
                "const auto root = world.find(east_root); const auto child = world.find(east_child);",
                """if (!world.reparent(child, {}, Preserve::Local) || world.parent(child) != Handle{} ||
                    world.local_position(child) != Vec3{ 0, 3, 0 } || !level.capture() || level.capture_resume() ||
                    !refuse_both(level, clock)) { return false; }
                return world.reparent(child, root, Preserve::World) && world.parent(child) == root &&
                    world.local_position(child) == Vec3{ -2, 3, 0 } &&
                    world.world_position(child) == Vec3{ 0, 3, 0 } && level.capture_resume() && refuse_both(level, clock);""",
            )
            require_order(
                body(source, "inline bool root_payload("),
                """const auto root = level.world()->find(east_root);
                auto &store = *level.components();
                const auto intact = [&](bool enabled) {
                    return store.find(root, base::marker.id) == ComponentValue{ StableId{ 92 } } &&
                        store.activation(root, base::marker.id) == ComponentSwitch{ enabled } &&
                        level.capture_resume() && refuse_both(level, clock);
                };""",
                """return store.insert(root, base::marker.id, StableId{ 92 }) && intact(true) &&
                    store.set_enabled(root, base::marker.id, false) == SwitchResult::Changed && intact(false);""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("!world.reparent(child, {}, Preserve::Local)", "false"),
            ("|| world.parent(child) != Handle{}", ""),
            ("!level.capture() || level.capture_resume() || !refuse_both(level, clock)",
             "!level.capture() || !refuse_both(level, clock)"),
            ("world.reparent(child, root, Preserve::World)", "world.reparent(child, root, Preserve::Local)"),
            ("&& world.local_position(child) == Vec3{ -2, 3, 0 }", ""),
            ("&& world.world_position(child) == Vec3{ 0, 3, 0 }", ""),
            ("const auto root = level.world()->find(east_root);", "const auto root = level.world()->find(east_child);"),
            ("store.activation(root, base::marker.id) == ComponentSwitch{ enabled } &&", ""),
            ("&& intact(true)", ""),
            ("&& intact(false)", ""),
            ("store.set_enabled(root, base::marker.id, false)", "store.set_enabled(root, base::marker.id, true)"),
        )

    def test_pending_replacement_and_activation_survive_both_wrong_unloads(self):
        def verify(source):
            require_order(
                body(source, "inline bool pending_work("),
                """const Draft draft(fixture_scene(), west_root);
                const auto replacement = level.prepare(draft, { west, east });
                if (!replacement || level.capture_resume() || !refuse_both(level, clock) ||
                    !level.cancel(replacement) || level.publish(replacement) || !level.capture_resume()) { return false; }""",
                """if (!level.components()->remove(level.world()->find(west_child), base::marker.id) ||
                    !level.deactivate_for_resume(west) || !level.capture_resume()) { return false; }
                auto &cells = *level.cells();
                const auto activation = cells.prepare(west);
                if (!activation || cells.active(west) || level.capture_resume() || !refuse_both(level, clock)) { return false; }
                return cells.cancel(activation) && !cells.activate(activation) && level.capture_resume() &&
                    cells.active(east) && !cells.active(west);""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("!replacement || level.capture_resume() || !refuse_both(level, clock)", "!replacement || level.capture_resume()"),
            ("!level.cancel(replacement) ||", ""),
            ("|| level.publish(replacement)", ""),
            ("!level.components()->remove(level.world()->find(west_child), base::marker.id) ||", ""),
            ("!level.deactivate_for_resume(west) ||", ""),
            ("cells.prepare(west)", "cells.prepare(east)"),
            ("cells.active(west) || level.capture_resume() || !refuse_both(level, clock)",
             "cells.active(west) || level.capture_resume()"),
            ("return cells.cancel(activation) && !cells.activate(activation)", "return !cells.activate(activation)"),
            ("&& !cells.activate(activation)", ""),
            ("cells.active(east) && !cells.active(west)", "!cells.active(west)"),
        )

    def test_open_tick_refusal_keeps_debt_and_all_groups_are_mandatory(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool open_tick("), compact("""
                LevelTransition level(types, clock);
                if (!base::launch(level) || !clock.advance(25) || clock.begin_tick() != 8 ||
                    clock.completed() != 7 || clock.outstanding() != 2 || clock.remainder() != 5 ||
                    level.capture() || !refuse_both(level, clock)) { return false; }
                auto expected = base::expected(false);
                expected.tick = 9;
                return clock.complete_tick(8) && clock.begin_tick() == 9 && clock.complete_tick(9) &&
                    !clock.outstanding() && clock.remainder() == 5 && level.capture() == expected;
            """))
            self.assertEqual(body(source, "inline bool run_cell_pose_refusal_cases()"), compact("""
                namespace cases = egp::native_world_test::cell_pose_refusal_cases;
                egp::TypeRegistry types;
                auto clock = egp::FixedStep::from_completed(10, 2, 7);
                if (!clock || types.register_type(cases::base::marker) != egp::RegistrationResult::Added ||
                    !types.freeze()) { return false; }
                const bool hierarchy = cases::hierarchy(types, *clock);
                const bool payload = cases::root_payload(types, *clock);
                const bool pending = cases::pending_work(types, *clock);
                const bool barrier = cases::open_tick(types, *clock);
                return hierarchy && payload && pending && barrier;
            """))

        self.check_mutations(
            FIXTURE, verify,
            ("!clock.advance(25)", "!clock.advance(20)"),
            ("|| clock.outstanding() != 2", ""),
            ("level.capture() || !refuse_both(level, clock)", "level.capture()"),
            ("clock.complete_tick(8) && clock.begin_tick() == 9", "clock.complete_tick(8) && clock.advance(10) && clock.begin_tick() == 9"),
            ("&& clock.complete_tick(9)", ""),
            ("&& clock.remainder() == 5", ""),
            ("&& level.capture() == expected", ""),
            ("const bool barrier = cases::open_tick(types, *clock);", "const bool barrier = pending && cases::open_tick(types, *clock);"),
            ("return hierarchy && payload && pending && barrier;", "return hierarchy && payload && pending;"),
        )


if __name__ == "__main__":
    unittest.main()
