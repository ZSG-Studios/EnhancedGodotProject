"""Portable source controls for the scalar cell survivor fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "cell_component_survivor_cases.h"


class CellComponentSurvivorCasesTests(unittest.TestCase):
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

    def test_each_branch_runs_direct_and_restored_with_owned_proof(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool run_cell_component_survivor_cases()"), compact("""
                const bool refusal = egp::native_world_test::cell_component_survivor_cases::exercise(true);
                const bool success = egp::native_world_test::cell_component_survivor_cases::exercise(false);
                return refusal && success;
            """))
            require_order(
                body(source, "inline bool exercise("),
                "std::optional<positive::Saved> saved; { TypeRegistry types;",
                """const auto root = world.find(east_root);
                const auto child = world.find(east_child);
                const auto survivor = world.find(west_child);""",
                """!donor.components()->insert(survivor, resident.id, StableId{ 81 }, ComponentSwitch{ false }) ||
                !donor.components()->insert(root, marker.id, StableId{ 94 }) ||
                !world.apply_root_translations({ { east_root, root, positive::first.root } }) ||
                donor.capture() != expected_image(false) || !donor.deactivate_for_resume_with_scalar(east, marker)""",
                """const auto proof = donor.capture_resume();
                if (!proof || world.find(west_child) != survivor) { return false; }
                saved.emplace(positive::Saved{ *proof, root, child, survivor });
                if (!reenter(donor, *saved, check_refusal)) { return false; }
                }
                TypeRegistry types;""",
                """LevelTransition receiver(types, *clock);
                const auto publication = receiver.prepare_resume(saved->proof);
                return publication && receiver.publish(publication) && receiver.world() &&
                    receiver.world()->epoch() != saved->west_owner.epoch && !receiver.world()->alive(saved->west_owner) &&
                    reenter(receiver, *saved, check_refusal);""",
            )

        self.check_mutations(
            verify,
            ("::exercise(true);", "::exercise(false);"),
            ("return refusal && success;", "return refusal || success;"),
            ("insert(root, marker.id, StableId{ 94 })", "insert(child, marker.id, StableId{ 94 })"),
            ("saved.emplace(positive::Saved{ *proof, root, child, survivor });",
             "saved.emplace(positive::Saved{ *proof, child, root, survivor });"),
            ("if (!reenter(donor, *saved, check_refusal)) { return false; }", ""),
            ("receiver.world()->epoch() != saved->west_owner.epoch",
             "receiver.world()->epoch() == saved->west_owner.epoch"),
            ("&& !receiver.world()->alive(saved->west_owner)", ""),
            ("reenter(receiver, *saved, check_refusal)", "reenter(receiver, *saved, false)"),
        )

    def test_refusal_prunes_one_stale_key_and_success_prunes_zero(self):
        def verify(source):
            self.assertIn("inlineconstexprStableIdtemporary=201;", source)
            require_order(
                body(source, "inline bool reenter("),
                """if (!world || !store || !cells || level.capture() != expected_image(true)) { return false; }
                const auto epoch = world->epoch();
                const auto survivor = world->find(west_child);""",
                """const auto expired = world->create(temporary);
                if (!world->alive(expired) || !store->insert(expired, resident.id, StableId{ 82 }) ||
                    !world->destroy(expired)) { return false; }
                auto dormant = expected_image(true);
                auto full = expected_image(false);
                dormant.retired_ids.push_back(temporary);
                full.retired_ids.push_back(temporary);""",
                """const auto hidden = [&]() {
                    return intact() && before.matches(*world) && !cells->active(east) && !cells->member(east_root) &&
                        !cells->member(east_child) && level.capture() == dormant && store->snapshot(marker.id) == markers;
                };
                const auto ticket = cells->prepare(east);
                if (!ticket || !hidden()) { return false; }
                if (check_refusal) {
                    if (level.activate_for_resume_with_scalar(epoch, east, ticket, resident) || !hidden() ||
                        cells->activate(ticket) || !hidden() || store->prune_stale() != 1 || !hidden()) { return false; }
                }
                if (!level.activate_for_resume_with_scalar(epoch, east, ticket, marker) ||
                    !intact() || store->prune_stale() != 0) { return false; }""",
            )
            self.assertEqual(body(source, "inline bool reenter(").count("store->prune_stale()"), 2)

        self.check_mutations(
            verify,
            ("temporary = 201;", "temporary = 200;"),
            ("|| !world->destroy(expired)", ""),
            ("dormant.retired_ids.push_back(temporary);", ""),
            ("full.retired_ids.push_back(temporary);", ""),
            ("if (check_refusal) {", "if (true) {"),
            ("cells->activate(ticket) || !hidden() ||", ""),
            ("ticket, resident) || !hidden()", "ticket, marker) || !hidden()"),
            ("store->prune_stale() != 1", "store->prune_stale() != 0"),
            ("store->prune_stale() != 0", "store->prune_stale() != 1"),
            ("const auto ticket = cells->prepare(east);", "store->prune_stale(); const auto ticket = cells->prepare(east);"),
            ("!level.activate_for_resume_with_scalar(epoch, east, ticket, marker)",
             "!level.activate_for_resume_with_scalar(epoch, east, cells->prepare(east), marker)"),
        )

    def test_reentry_restores_two_east_rows_and_keeps_exact_west_handle_writable(self):
        def verify(source):
            require_order(
                body(source, "inline WorldCheckpoint expected_image("),
                """auto image = dormant ? base::expected(true) : positive::resident(positive::first);
                if (!dormant) {
                    auto &rows = image.components.front().rows;
                    rows.insert(rows.begin() + 1, ComponentRecord{ east_root, StableId{ 94 } });
                }""",
                """image.components.insert(image.components.begin(),
                    ComponentColumn{ resident, { { west_child, StableId{ 81 }, ComponentSwitch{ false } } } });
                return image;""",
            )
            require_order(
                body(source, "inline bool reenter("),
                """const std::vector<ComponentRow> west_column{ { west_child, survivor, StableId{ 81 }, ComponentSwitch{ false } } };
                std::vector<ComponentRow> markers{ { west_child, survivor, StableId{ 91 } } };""",
                """world->epoch() == epoch && world->alive(survivor) && world->find(west_child) == survivor &&
                owns(*cells, west_child, west_root, west) && store->snapshot(resident.id) == west_column &&
                store->find(survivor, resident.id) == ComponentValue{ StableId{ 81 } } &&
                store->activation(survivor, resident.id) == ComponentSwitch{ false } &&
                store->find(survivor, marker.id) == ComponentValue{ StableId{ 91 } } &&
                store->activation(survivor, marker.id) == ComponentSwitch{ true } &&
                !world->alive(expired) && !store->find(expired, resident.id) &&
                !world->alive(saved.root) && !world->alive(saved.child) &&
                !store->find(saved.root, marker.id) && !store->find(saved.child, marker.id);""",
                """const auto root = world->find(east_root);
                const auto child = world->find(east_child);
                markers.push_back({ east_root, root, StableId{ 94 } });
                markers.push_back({ east_child, child, positive::first.value, positive::first.activation });
                auto events = before.events;
                events.push_back({ EventKind::Created, east_root, 0 });
                events.push_back({ EventKind::Created, east_child, east_root });""",
                """if (!world->alive(root) || !world->alive(child) || world->parent(child) != root ||
                    world->world_position(child) != positive::first.child_world || world->events() != events ||
                    !owns(*cells, east_root, east_root, east) || !owns(*cells, east_child, east_root, east) ||
                    store->snapshot(marker.id) != markers || level.capture() != full || !level.capture_resume()) {
                    return false;
                }
                return store->set_enabled(survivor, resident.id, true) == SwitchResult::Changed &&
                    store->set_enabled(survivor, resident.id, true) == SwitchResult::Unchanged &&
                    store->activation(world->find(west_child), resident.id) == ComponentSwitch{ true } &&
                    store->snapshot(marker.id) == markers &&
                    store->set_enabled(survivor, resident.id, false) == SwitchResult::Changed &&
                    intact() && level.capture() == full && world->events() == events;""",
            )
            positive = compact(FIXTURE.with_name("cell_component_cases.h").read_text(encoding="utf-8"))
            self.assertIn(compact(
                "inline constexpr Sample first{ { 9, 1, 0 }, { 9, 4, 0 }, 92, ComponentSwitch{ false } };"
            ), positive)

        self.check_mutations(
            verify,
            ("world->find(west_child) == survivor", "world->find(west_child).slot == survivor.slot"),
            ("!world->alive(saved.root) && !world->alive(saved.child)", "!world->alive(saved.root)"),
            ("!world->alive(expired) && !store->find(expired, resident.id)", "!world->alive(expired)"),
            ("west_column{ { west_child, survivor, StableId{ 81 }, ComponentSwitch{ false } } }",
             "west_column{ { west_child, survivor, StableId{ 81 }, ComponentSwitch{ true } } }"),
            ("markers.push_back({ east_root, root, StableId{ 94 } });", ""),
            ("positive::first.value, positive::first.activation", "positive::first.value, ComponentSwitch{ true }"),
            ("|| !owns(*cells, east_child, east_root, east)", ""),
            ("|| world->events() != events", ""),
            ("set_enabled(survivor, resident.id, true) == SwitchResult::Unchanged",
             "set_enabled(survivor, resident.id, true) == SwitchResult::Changed"),
            ("store->activation(world->find(west_child), resident.id)",
             "store->activation(world->find(east_child), resident.id)"),
            ("store->set_enabled(survivor, resident.id, false) == SwitchResult::Changed &&", ""),
        )


if __name__ == "__main__":
    unittest.main()
