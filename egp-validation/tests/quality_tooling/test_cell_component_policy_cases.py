"""Portable source controls for the dormant component policy fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
FIXTURE = NATIVE / "cell_component_policy_cases.h"


class CellComponentPolicyCasesTests(unittest.TestCase):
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

    def test_mixed_group_uses_the_same_number_under_distinct_live_descriptors(self):
        def verify(source):
            require_order(
                source,
                'inline const TypeDescriptor west_link{ 42, "resume.west_link", 1, ValueKind::StableId };',
                "inline const TypeDescriptor changed{ marker.id, marker.name, 2, marker.kind };",
            )
            self.assertEqual(body(source, "inline bool configure("), compact("""
                return types.register_type(marker) == RegistrationResult::Added &&
                       types.register_type(west_link) == RegistrationResult::Added && types.freeze();
            """))
            self.assertEqual(body(source, "inline WorldCheckpoint resident()"), compact("""
                auto result = base::expected(false);
                result.components.front().rows.push_back({ east_child, west_child, ComponentSwitch{ false } });
                return result;
            """))
            require_order(
                body(source, "inline std::optional<LevelResume> save()"),
                "if (!base::launch(level)) { return std::nullopt; }",
                """auto &world = *level.world();
                auto &store = *level.components();
                const auto root = world.find(east_root);
                const auto child = world.find(east_child);
                if (!store.insert(root, west_link.id, west_child) ||
                    !store.insert(child, marker.id, west_child, ComponentSwitch{ false })) { return std::nullopt; }""",
                """auto mixed = resident();
                mixed.components.push_back({ west_link, { { east_root, west_child } } });""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ('{ 42, "resume.west_link", 1, ValueKind::StableId }', '{ 42, "resume.west_link", 1, ValueKind::Vec3 }'),
            ("changed{ marker.id, marker.name, 2, marker.kind }", "changed{ marker.id, marker.name, 1, marker.kind }"),
            ("&& types.freeze()", ""),
            ("{ east_child, west_child, ComponentSwitch{ false } }", "{ east_child, StableId{ 999 }, ComponentSwitch{ false } }"),
            ("store.insert(root, west_link.id, west_child)", "store.insert(root, west_link.id, west_root)"),
            ("!store.insert(child, marker.id, west_child, ComponentSwitch{ false }))",
             "!store.insert(child, marker.id, west_child))"),
            ("mixed.components.push_back({ west_link, { { east_root, west_child } } });", ""),
        )

        def verify_base(source):
            require_order(
                source,
                'inline const TypeDescriptor marker{ 10, "resume.marker", 1, ValueKind::StableId };',
                "inline constexpr StableId unrelated = 200;",
            )
            require_order(
                body(source, "inline WorldCheckpoint expected("),
                """WorldCheckpoint image{ 7, { { west_root, 0, { 2, 0, 0 } }, { west_child, west_root, { 0, 3, 0 } } },
                    { { marker, { { west_child, StableId{ 91 } } } } }, { unrelated } };
                if (unloaded) { image.retired_ids = { east_root, east_child, unrelated }; }""",
            )
            require_order(
                body(source, "inline bool launch("),
                """if (east_payload) {
                    seeds.front().rows.push_back({ east_child, StableId{ 92 }, ComponentSwitch{ false } });
                }""",
                "const auto ticket = level.prepare(draft, { east, west }, seeds);",
                "if (!ticket || !level.publish(ticket) || !level.world() || !level.cells() || !level.components())",
                "initial.components = seeds;",
                "return world.alive(temporary) && world.destroy(temporary) && level.capture() == initial;",
            )

        self.check_mutations(
            NATIVE / "cell_resume_cases.h", verify_base,
            ("{ west_child, west_root, { 0, 3, 0 } }", "{ west_child, 0, { 0, 3, 0 } }"),
            ("{ west_child, StableId{ 91 } }", "{ west_child, StableId{ 11 } }"),
            ("{ east_root, east_child, unrelated }", "{ east_root, east_child }"),
            ("seeds.front().rows.push_back({ east_child, StableId{ 92 }, ComponentSwitch{ false } });",
             "seeds.front().rows.push_back({ west_child, StableId{ 92 }, ComponentSwitch{ false } });"),
            ("world.destroy(temporary) &&", ""),
        )

    def test_mixed_routes_and_wrong_policy_refuse_before_exact_opaque_save(self):
        def verify(source):
            require_order(
                body(source, "inline std::optional<LevelResume> save()"),
                """const Observation before(world);
                const auto intact = [&](const WorldCheckpoint &expected) {
                    return before.matches(world) && level.capture() == expected && level.cells()->active(east) &&
                        owns(*level.cells(), east_root, east_root, east) && owns(*level.cells(), east_child, east_root, east);
                };""",
                """if (!intact(mixed) || level.deactivate_for_resume(east) || !intact(mixed) ||
                    level.deactivate_for_resume_with_pose(east) || !intact(mixed) ||
                    level.deactivate_for_resume_with_scalar(east, marker) || !intact(mixed) ||
                    !store.remove(child, marker.id)) { return std::nullopt; }""",
                """auto link_only = base::expected(false);
                link_only.components.push_back(mixed.components.back());
                if (!intact(link_only) || level.deactivate_for_resume_with_scalar(east, marker) || !intact(link_only) ||
                    !store.remove(root, west_link.id) || !store.insert(child, marker.id, west_child, ComponentSwitch{ false }) ||
                    !intact(resident()) || level.deactivate_for_resume_with_scalar(east, changed) || !intact(resident()) ||
                    !level.deactivate_for_resume_with_scalar(east, marker) || level.capture() != base::expected(true)) {
                    return std::nullopt;
                }
                return level.capture_resume();""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("before.matches(world) && level.capture() == expected", "level.capture() == expected"),
            ("&& owns(*level.cells(), east_child, east_root, east);", ";"),
            ("level.deactivate_for_resume(east) || !intact(mixed) ||", ""),
            ("level.deactivate_for_resume_with_pose(east) || !intact(mixed) ||", ""),
            ("level.deactivate_for_resume_with_pose(east) || !intact(mixed)", "level.deactivate_for_resume_with_pose(east)"),
            ("level.deactivate_for_resume_with_scalar(east, marker) || !intact(mixed) ||", ""),
            ("|| !store.remove(child, marker.id)", ""),
            ("level.deactivate_for_resume_with_scalar(east, marker) || !intact(link_only) ||", ""),
            ("!store.remove(root, west_link.id) ||", ""),
            ("!intact(resident()) || level.deactivate_for_resume_with_scalar(east, changed)", "!intact(resident())"),
            ("!level.deactivate_for_resume_with_scalar(east, marker) || level.capture() != base::expected(true)",
             "!level.deactivate_for_resume_with_scalar(east, changed)"),
        )

    def test_failed_activation_preserves_world_and_same_pending_ticket(self):
        def verify(source):
            require_order(
                body(source, "inline bool run()"),
                """const auto saved = save();
                TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!saved || !clock || !configure(types)) { return false; }
                LevelTransition level(types, *clock);
                const auto publication = level.prepare_resume(*saved);
                if (!publication || !level.publish(publication) || !level.world() ||
                    !level.cells() || !level.components()) { return false; }""",
                """auto &world = *level.world();
                auto &store = *level.components();
                const auto survivor = world.find(west_child);
                const auto epoch = world.epoch();
                const Observation before(world);
                const auto ticket = level.cells()->prepare(east);
                const auto unchanged = [&]() {
                    return before.matches(world) && !level.cells()->active(east) &&
                           level.capture() == base::expected(true) && store.snapshot(west_link.id).empty();
                };
                if (!ticket || !unchanged() || level.activate_for_resume_with_scalar(epoch, east, ticket, west_link) ||
                    !unchanged() || level.activate_for_resume_with_scalar(epoch, east, ticket, changed) || !unchanged() ||
                    !level.activate_for_resume_with_scalar(epoch, east, ticket, marker)) { return false; }""",
            )

        self.check_mutations(
            FIXTURE, verify,
            ("const auto saved = save();", "const auto saved = std::optional<LevelResume>{};"),
            ("|| !level.publish(publication)", ""),
            ("const auto survivor = world.find(west_child);", "const auto survivor = world.find(west_root);"),
            ("before.matches(world) && !level.cells()->active(east)", "!level.cells()->active(east)"),
            ("level.capture() == base::expected(true) && store.snapshot(west_link.id).empty()",
             "store.snapshot(west_link.id).empty()"),
            ("|| level.activate_for_resume_with_scalar(epoch, east, ticket, west_link)", ""),
            ("|| level.activate_for_resume_with_scalar(epoch, east, ticket, changed)", ""),
            ("level.activate_for_resume_with_scalar(epoch, east, ticket, changed) || !unchanged()",
             "level.activate_for_resume_with_scalar(epoch, east, ticket, changed)"),
            ("!level.activate_for_resume_with_scalar(epoch, east, ticket, marker)",
             "!level.activate_for_resume_with_scalar(epoch, east, level.cells()->prepare(east), marker)"),
        )

    def test_preservation_observer_compares_full_handles_and_journal(self):
        def verify(source):
            self.assertIn(compact("inline constexpr StableId west_child = 11;"), source)
            require_order(
                body(source, "struct Observation"),
                """records(world.snapshot()), events(world.events()), epoch(world.epoch()), hash(world.state_hash()) {
                    for (const Record &record : records) { handles.push_back(world.find(record.id)); }
                }""",
                """if (records != world.snapshot() || events != world.events() ||
                    epoch != world.epoch() || hash != world.state_hash()) { return false; }
                for (std::size_t index = 0; index < records.size(); ++index) {
                    if (world.find(records[index].id) != handles[index] || !world.alive(handles[index])) { return false; }
                }""",
            )

        self.check_mutations(
            NATIVE / "cell_cases.h", verify,
            ("west_child = 11;", "west_child = 111;"),
            ("|| events != world.events()", ""),
            ("world.find(records[index].id) != handles[index]", "world.find(records[index].id).slot != handles[index].slot"),
            ("|| !world.alive(handles[index])", ""),
        )

    def test_same_owner_refuses_mixed_columns_then_restores_only_the_scalar(self):
        def verify(source):
            self.assertTrue(body(source, "inline bool run()").startswith(compact("""
                if (!same_owner()) { return false; }
                const auto saved = save();
            """)))
            same_owner = body(source, "inline bool same_owner()")
            self.assertNotIn("returntrue;", same_owner)
            require_order(
                same_owner,
                """TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!clock || !configure(types)) { return false; }
                LevelTransition level(types, *clock);
                if (!base::launch(level, true)) { return false; }""",
                """const auto owner = world.find(east_child);
                const auto target = world.find(west_child);
                const Observation before(world);""",
                """auto scalar_only = base::expected(false);
                scalar_only.components.front().rows.push_back(
                    { east_child, StableId{ 92 }, ComponentSwitch{ false } });
                auto both = scalar_only;
                both.components.push_back({ west_link, { { east_child, west_child } } });
                if (!store.insert(owner, west_link.id, west_child)) { return false; }""",
                """const auto unchanged = [&]() {
                    return before.matches(world) && cells.active(east) && owns(cells, east_child, east_root, east) &&
                        level.capture() == both && store.find(owner, marker.id) == ComponentValue{ StableId{ 92 } } &&
                        store.activation(owner, marker.id) == ComponentSwitch{ false } &&
                        store.find(owner, west_link.id) == ComponentValue{ west_child } &&
                        store.activation(owner, west_link.id) == ComponentSwitch{ true };
                };
                if (!unchanged() || level.deactivate_for_resume_with_scalar(east, marker) || !unchanged()) {
                    return false;
                }""",
                """if (!store.remove(owner, west_link.id) || !before.matches(world) || level.capture() != scalar_only ||
                    !store.snapshot(west_link.id).empty() || !level.deactivate_for_resume_with_scalar(east, marker) ||
                    world.alive(owner) || cells.active(east) || level.capture() != base::expected(true)) {
                    return false;
                }
                const auto request = cells.prepare(east);
                if (!request || !level.activate_for_resume_with_scalar(world.epoch(), east, request, marker)) {
                    return false;
                }""",
            )
            self.assertTrue(same_owner.endswith(compact("""
                const auto restored = world.find(east_child);
                return restored != owner && world.alive(restored) && !world.alive(owner) &&
                    world.find(west_child) == target && cells.active(east) &&
                    owns(cells, east_child, east_root, east) && level.capture() == scalar_only &&
                    store.find(restored, marker.id) == ComponentValue{ StableId{ 92 } } &&
                    store.activation(restored, marker.id) == ComponentSwitch{ false } &&
                    !store.find(restored, west_link.id) && !store.activation(restored, west_link.id) &&
                    store.snapshot(west_link.id).empty();
            """)))

        self.check_mutations(
            FIXTURE, verify,
            ("if (!same_owner()) { return false; }", "same_owner();"),
            ("!base::launch(level, true)", "!base::launch(level)"),
            ("store.insert(owner, west_link.id, west_child)", "store.insert(target, west_link.id, west_child)"),
            ("return before.matches(world) && cells.active(east)", "return cells.active(east)"),
            ("store.activation(owner, west_link.id) == ComponentSwitch{ true }",
             "store.activation(owner, west_link.id).has_value()"),
            ("if (!unchanged() || level.deactivate_for_resume_with_scalar(east, marker) || !unchanged())",
             "if (!unchanged() || level.deactivate_for_resume_with_scalar(east, marker))"),
            ("store.remove(owner, west_link.id)", "store.remove(owner, marker.id)"),
            ("store.remove(owner, west_link.id)", "store.remove(target, west_link.id)"),
            ("|| level.capture() != scalar_only", ""),
            ("activate_for_resume_with_scalar(world.epoch(), east, request, marker)",
             "activate_for_resume_with_scalar(world.epoch(), east, request, west_link)"),
            ("store.find(restored, marker.id) == ComponentValue{ StableId{ 92 } }",
             "store.find(restored, marker.id) == ComponentValue{ west_child }"),
            ("store.activation(restored, marker.id) == ComponentSwitch{ false }",
             "store.activation(restored, marker.id) == ComponentSwitch{ true }"),
            ("!store.find(restored, west_link.id)", "store.find(restored, west_link.id).has_value()"),
            ("&& !store.activation(restored, west_link.id)", ""),
            ("!store.activation(restored, west_link.id) && store.snapshot(west_link.id).empty()",
             "!store.activation(restored, west_link.id)"),
        )

    def test_live_scalar_survives_as_disabled_and_removed_link_stays_absent(self):
        def verify(source):
            run = body(source, "inline bool run()")
            self.assertNotIn("returntrue;", run)
            self.assertTrue(run.endswith(compact("""
                const auto root = world.find(east_root);
                const auto child = world.find(east_child);
                return world.alive(survivor) && world.find(west_child) == survivor && world.alive(root) && world.alive(child) &&
                    owns(*level.cells(), east_child, east_root, east) && level.capture() == resident() &&
                    store.find(child, marker.id) == ComponentValue{ west_child } &&
                    store.activation(child, marker.id) == ComponentSwitch{ false } &&
                    !store.find(root, west_link.id) && !store.activation(root, west_link.id) &&
                    store.snapshot(west_link.id).empty();
            """)))
            self.assertEqual(body(source, "inline bool run_cell_component_policy_cases()"),
                             "returnegp::native_world_test::cell_component_policy_cases::run();")

        self.check_mutations(
            FIXTURE, verify,
            ("world.find(west_child) == survivor", "world.id(survivor) == west_child"),
            ("&& world.alive(root) && world.alive(child)", ""),
            ("&& level.capture() == resident()", ""),
            ("store.find(child, marker.id) == ComponentValue{ west_child }", "store.find(child, marker.id).has_value()"),
            ("store.activation(child, marker.id) == ComponentSwitch{ false }", "store.activation(child, marker.id).has_value()"),
            ("&& !store.find(root, west_link.id)", ""),
            ("&& !store.activation(root, west_link.id)", ""),
            ("!store.activation(root, west_link.id) && store.snapshot(west_link.id).empty()",
             "!store.activation(root, west_link.id)"),
            ("const auto saved = save();", "return true; const auto saved = save();"),
            ("return egp::native_world_test::cell_component_policy_cases::run();", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
