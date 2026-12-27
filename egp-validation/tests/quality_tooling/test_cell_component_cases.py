"""Portable controls for the scalar cell round-trip fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_component_cases.h"


class CellComponentCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations, path=FIXTURE):
        source = path.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_donor_captures_distinct_disabled_and_enabled_transactions(self):
        def check_launch(source):
            require_order(source, 'marker{ 10, "resume.marker", 1, ValueKind::StableId }')
            require_order(body(source, "inline bool launch("), """
                if (east_payload) {
                    seeds.front().rows.push_back({ east_child, StableId{ 92 }, ComponentSwitch{ false } });
                }
                const auto ticket = level.prepare(draft, { east, west }, seeds);
            """)

        self.assert_controls(check_launch,
                             ('marker{ 10, "resume.marker"', 'marker{ 11, "resume.marker"'),
                             ("east_child, StableId{ 92 }, ComponentSwitch{ false }",
                              "east_child, StableId{ 92 }, ComponentSwitch{ true }"),
                             path=FIXTURE.with_name("cell_resume_cases.h"))

        def check(source):
            require_order(source, """
                inline constexpr Sample first{ { 9, 1, 0 }, { 9, 4, 0 }, 92, ComponentSwitch{ false } };
                inline constexpr Sample second{ { -4, 6, 2 }, { -4, 9, 2 }, 93, ComponentSwitch{ true } };
            """)
            require_order(body(source, "inline WorldCheckpoint resident("),
                          "auto image = base::expected(false);", "image.records[2].local = sample.root;",
                          "image.components.front().rows.push_back({ east_child, sample.value, sample.activation });")
            require_order(body(source, "inline bool direct("), """
                if (!store.insert(root, marker.id, StableId{ 94 }) || !store.remove(root, marker.id) ||
                        !world.apply_root_translations({ { east_root, root, sample.root } }) ||
                        level.capture() != resident(sample) || !level.deactivate_for_resume_with_scalar(east, marker)) {
                    return false;
                }
                const auto proof = level.capture_resume();
                if (!proof || proof->tick() != 7 || level.world() != &world || level.components() != &store ||
                        world.find(west_child) != survivor) {
                    return false;
                }
                saved.emplace(Saved{ *proof, root, child, survivor });
                return reenter(level, *saved, sample);
            """)
            require_order(body(source, "inline bool run()"), """
                std::optional<Saved> disabled, enabled;
                {
                    TypeRegistry types;
                    auto clock = FixedStep::from_completed(10, 2, 7);
                    if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
                        return false;
                    }
                    LevelTransition donor(types, *clock);
                    if (!base::launch(donor, true) || !direct(donor, first, disabled)) { return false; }
                    const auto child = donor.world()->find(east_child);
                    auto &store = *donor.components();
                    if (!store.remove(child, marker.id) || !store.insert(child, marker.id, second.value, first.activation) ||
                            store.set_enabled(child, marker.id, true) != SwitchResult::Changed ||
                            !direct(donor, second, enabled) || clock->begun() != 7 || clock->completed() != 7) {
                        return false;
                    }
                }
                const bool original = restored(*disabled, first);
                const bool changed = restored(*enabled, second);
                return original && changed;
            """)

        self.assert_controls(check,
                             ("92, ComponentSwitch{ false }", "92, ComponentSwitch{ true }"),
                             ("93, ComponentSwitch{ true }", "92, ComponentSwitch{ true }"),
                             ("second.value, first.activation", "second.value, second.activation"),
                             ("store.set_enabled(child, marker.id, true) != SwitchResult::Changed", "false"),
                             ("!store.remove(root, marker.id)", "false"),
                             ("!level.deactivate_for_resume_with_scalar(east, marker)", "!level.cells()->deactivate(east)"),
                             ("const auto proof = level.capture_resume();", "const auto proof = build_resume();"),
                             ("return reenter(level, *saved, sample);", "return true;"),
                             ("const bool changed = restored(*enabled, second);", "const bool changed = restored(*disabled, first);"))

    def test_prepare_cancel_stale_and_replay_preserve_exact_transaction_state(self):
        def check(source):
            require_order(body(source, "inline bool reenter("), """
                const auto same_providers = [&]() {
                    return level.world() == &world && level.cells() == &cells && level.components() == &store;
                };
                const auto stale_absent = [&]() {
                    return !world.alive(saved.root) && !world.alive(saved.child) &&
                           !store.find(saved.child, marker.id) && !store.activation(saved.child, marker.id);
                };
                const auto hidden = [&]() {
                    return same_providers() && before.matches(world) && stale_absent() && !cells.active(east) &&
                           !cells.member(east_root) && !cells.member(east_child) && owns(cells, west_child, west_root, west) &&
                           level.capture() == base::expected(true) && store.snapshot(marker.id) == west_only;
                };
                if (!hidden() || !level.capture_resume()) { return false; }
                const auto cancelled = cells.prepare(east);
                if (!cancelled || cells.activate(cancelled) || !hidden() || level.capture_resume() ||
                        !cells.cancel(cancelled) || !hidden() || !level.capture_resume()) {
                    return false;
                }
                const auto ticket = cells.prepare(east);
                if (!ticket || ticket == cancelled || level.activate_for_resume_with_scalar(epoch, east, cancelled, marker) ||
                        !hidden() || !level.activate_for_resume_with_scalar(epoch, east, ticket, marker)) {
                    return false;
                }
            """, """
                const Observation visible(world);
                return !level.activate_for_resume_with_scalar(epoch, east, ticket, marker) && same_providers() && !cells.cancel(ticket) &&
                       world.create(base::unrelated) == Handle{} && visible.matches(world) &&
                       store.snapshot(marker.id) == rows && level.capture() == resident(sample);
            """)

        self.assert_controls(check,
                             ("!store.activation(saved.child, marker.id)", "true"),
                             ("before.matches(world) && stale_absent()", "stale_absent()"),
                             ("cells.activate(cancelled)", "false"),
                             ("!cells.cancel(cancelled)", "false"),
                             ("level.activate_for_resume_with_scalar(epoch, east, cancelled, marker)", "false"),
                             ("!hidden() || !level.activate_for_resume_with_scalar(epoch, east, ticket, marker)",
                              "!hidden() || !cells.activate(ticket)"),
                             ("&& !cells.cancel(ticket)", ""),
                             ("world.create(base::unrelated) == Handle{}", "true"))

    def test_resident_continuation_has_exact_marker_and_new_handles(self):
        def check(source):
            require_order(body(source, "inline bool reenter("), """
                const std::vector<ComponentRow> west_only{ { west_child, survivor, StableId{ 91 } } };
            """, """
                const Handle root = world.find(east_root), child = world.find(east_child);
                auto rows = west_only;
                rows.push_back({ east_child, child, sample.value, sample.activation });
                auto events = before.events;
                events.push_back({ EventKind::Created, east_root, 0 });
                events.push_back({ EventKind::Created, east_child, east_root });
                if (!same_providers() || world.epoch() != epoch || !stale_absent() || !world.alive(root) || !world.alive(child) ||
                        world.find(west_child) != survivor || world.events() != events || world.parent(child) != root ||
                        world.world_position(root) != sample.root || world.world_position(child) != sample.child_world ||
                        !owns(cells, east_root, east_root, east) || !owns(cells, east_child, east_root, east) ||
                        store.find(root, marker.id) || store.activation(root, marker.id) ||
                        store.find(child, marker.id) != ComponentValue{ sample.value } ||
                        store.activation(child, marker.id) != sample.activation || store.snapshot(marker.id) != rows ||
                        level.capture() != resident(sample) || !level.capture_resume()) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("survivor, StableId{ 91 }", "survivor, StableId{ 93 }"),
                             ("east_child, child, sample.value, sample.activation", "east_child, saved.child, sample.value, sample.activation"),
                             ("world.events() != events", "false"),
                             ("world.world_position(child) != sample.child_world", "false"),
                             ("store.find(child, marker.id) != ComponentValue{ sample.value }", "false"),
                             ("store.activation(child, marker.id) != sample.activation", "false"),
                             ("store.snapshot(marker.id) != rows", "false"))

    def test_receiver_publishes_the_retained_proof_into_its_own_providers(self):
        def check(source):
            self.assertEqual(body(source, "inline bool restored("), compact("""
                TypeRegistry types;
                auto clock = FixedStep::from_completed(10, 2, 7);
                if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
                    return false;
                }
                LevelTransition level(types, *clock);
                const auto ticket = level.prepare_resume(saved.proof);
                if (!ticket || !base::hidden(level) || !level.publish(ticket) || level.publish(ticket) ||
                        !level.world() || !level.cells() || !level.components() || level.world()->epoch() != ticket ||
                        ticket == saved.west_owner.epoch || level.world()->alive(saved.west_owner)) {
                    return false;
                }
                return reenter(level, saved, sample) && clock->begun() == 7 && clock->completed() == 7;
            """))
            self.assertEqual(body(source, "inline bool run_cell_component_cases()"),
                             compact("return egp::native_world_test::cell_component_cases::run();"))

        self.assert_controls(check,
                             ("LevelTransition level(types, *clock);", "LevelTransition &level = builder;"),
                             ("level.prepare_resume(saved.proof)", "level.prepare_resume(build_resume())"),
                             ("!base::hidden(level)", "false"),
                             ("!level.publish(ticket) || level.publish(ticket)", "!level.publish(ticket)"),
                             ("ticket == saved.west_owner.epoch || level.world()->alive(saved.west_owner)", "false"),
                             ("reenter(level, saved, sample)", "reenter(builder, saved, sample)"),
                             ("clock->begun() == 7 && clock->completed() == 7", "true"),
                             ("return egp::native_world_test::cell_component_cases::run();", "return true;"))


    def test_same_type_dual_owners_survive_donor_teardown_and_rebind(self):
        root_row = "{ east_root, root, root_value, enabled }"
        child_row = "{ east_child, child, first.value, first.activation }"
        ordered = f"{root_row},\n\t\t{child_row},"
        call = "if (!restore_two_owners())"

        def check(source):
            require_order(body(source, "inline bool run()"), f"{call} {{ return false; }}",
                          "std::optional<Saved> disabled, enabled;")
            require_order(body(source, "inline bool restore_two_owners()"), """
                const StableId root_value = 95;
                const ComponentSwitch enabled{ true };
                auto expected = resident(first);
                auto &markers = expected.components.front().rows;
                markers.insert(markers.begin() + 1, ComponentRecord{ east_root, root_value, enabled });
                std::optional<Saved> saved;
                {
                    TypeRegistry types;
                    auto clock = FixedStep::from_completed(10, 2, 7);
            """, "LevelTransition donor(types, *clock);", "base::launch(donor, true)", """
                donor.components()->insert(root, marker.id, root_value, enabled) ||
                !source.apply_root_translations({ { east_root, root, first.root } })
            """, """
                donor.capture() != expected || !donor.deactivate_for_resume_with_scalar(east, marker) ||
                donor.capture() != base::expected(true) || source.find(west_child) != west_handle ||
                source.alive(root) || source.alive(child)
            """, """
                const auto proof = donor.capture_resume();
                if (!proof || proof->tick() != 7) { return false; }
                saved.emplace(Saved{ *proof, root, child, west_handle });
                }
                TypeRegistry receiving;
                auto fresh = FixedStep::from_completed(10, 2, 7);
            """, """
                LevelTransition receiver(receiving, *fresh);
                const auto epoch = receiver.prepare_resume(saved->proof);
            """, "!epoch || epoch == saved->root.epoch || !base::hidden(receiver) || !receiver.publish(epoch)",
                "receiver.capture() != base::expected(true)",
                "const auto west_handle = receiver.world()->find(west_child);",
                "const auto request = receiver.cells()->prepare(east);",
                "!receiver.activate_for_resume_with_scalar(epoch, east, request, marker)",
                f"""const std::vector<ComponentRow> ordered{{
                    {{ west_child, west_handle, StableId{{ 91 }}, enabled }},
                    {ordered}
                }};""",
                "world.epoch() == epoch && world.find(west_child) == west_handle && world.alive(west_handle)",
                "!world.alive(saved->west_owner) && !world.alive(saved->root) && !world.alive(saved->child)",
                "world.alive(root) && world.alive(child) && world.parent(child) == root",
                "world.world_position(root) == first.root && world.world_position(child) == first.child_world",
                "owns(*receiver.cells(), west_child, west_root, west) && owns(*receiver.cells(), east_root, east_root, east)",
                "owns(*receiver.cells(), east_child, east_root, east) && store.snapshot(marker.id) == ordered",
                "store.find(root, marker.id) == ComponentValue{ root_value } && store.activation(root, marker.id) == enabled",
                "store.find(child, marker.id) == ComponentValue{ first.value } && store.activation(child, marker.id) == first.activation",
                "receiver.capture() == expected && fresh->begun() == 7 && fresh->completed() == 7;")

        self.assert_controls(
            check,
            (call, "if (false)"),
            (ordered, ordered.replace("root_value, enabled", "first.value, enabled").replace(
                "first.value, first.activation", "root_value, first.activation"
            )),
            (ordered, ordered.replace("root_value, enabled", "root_value, first.activation").replace(
                "first.value, first.activation", "first.value, enabled"
            )),
            (f"{root_row},", ""),
            (f"{child_row},", ""),
            ("saved.emplace(Saved{ *proof, root, child, west_handle });\n\t}",
             "saved.emplace(Saved{ *proof, root, child, west_handle });"),
            ("receiver.prepare_resume(saved->proof)", "receiver.prepare_resume(*donor.capture_resume())"),
            ("world.find(west_child) == west_handle && world.alive(west_handle)", "world.alive(west_handle)"),
            ("!world.alive(saved->root) && !world.alive(saved->child)", "!world.alive(saved->child)"),
            ("store.snapshot(marker.id) == ordered", "true"),
            ("receiver.capture() == expected", "true"),
        )


if __name__ == "__main__":
    unittest.main()
