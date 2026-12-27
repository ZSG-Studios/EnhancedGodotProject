"""Portable source controls for the character replacement slot matrix."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


CASES = Path(__file__).resolve().parents[1] / "native_world/character_replacement_slots_cases.h"


class CharacterReplacementSlotsTests(unittest.TestCase):
    def check(self, verify, *mutations):
        source = compact(CASES.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_five_allocation_branches_are_independent_and_required(self):
        branches = (
            ("empty", 2, False, False, ((2, 1), (1, 2), (3, 1), (4, 1))),
            ("populated", 2, True, False, ((3, 2), (1, 2), (2, 2), (4, 1))),
            ("exhausted", 2, True, True, ((3, 2), (2, 2), (4, 1), (5, 1))),
            ("single", 1, False, False, ((2, 1), (3, 1), (4, 1), (5, 1))),
            ("retired_spares", 1, True, False, ((4, 1), (5, 1), (6, 1), (7, 1))),
        )
        calls = []
        for name, limit, spares, reused, expected in branches:
            pairs = ", ".join(f"{{ {slot}, {generation} }}" for slot, generation in expected)
            setup = f"{limit}, {str(spares).lower()}, {str(reused).lower()}"
            calls.append(f"const bool {name} = exercise({setup}, {{ {{ {pairs} }} }});")
        outcome = "return " + " && ".join(row[0] for row in branches) + ";"

        def verify(source):
            expected = ("using egp::native_world_test::character_replacement_slots_cases::exercise;",
                        *calls, outcome)
            self.assertEqual(body(source, "bool run_character_replacement_slots_cases()"),
                             compact(" ".join(expected)))

        self.check(verify, *((call, "") for call in calls),
                   (calls[2], calls[2].replace("true, true", "true, false")),
                   (calls[4], calls[4].replace("exercise(1", "exercise(2")),
                   (calls[1], calls[1].replace("{ 3, 2 }", "{ 3, 1 }")),
                   (calls[3], calls[3].replace("{ 3, 1 }, { 4, 1 }", "{ 4, 1 }, { 3, 1 }")),
                   (outcome, "return empty && populated && single && retired_spares;"))

    def test_setup_exercises_reused_and_retired_slots_before_replacement(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                TypeRegistry types;
                if (types.register_type({ 41, "character.link", 1, ValueKind::StableId }) != RegistrationResult::Added ||
                    types.register_type({ 42, "character.offset", 1, ValueKind::Vec3 }) != RegistrationResult::Added ||
                    types.register_type({ 43, "character.number", 1, ValueKind::StableId }) != RegistrationResult::Added ||
                    !types.freeze()) { return false; }
            """, """
                World world(limit);
                ComponentStore store(world, types);
                const auto epoch = world.epoch();
                const Handle player = world.create(10);
                if (reused_character && !world.destroy(world.create(19))) { return false; }
                const Handle old = world.create(20, {}, player);
                const Vec3 offset{ 1, 2, 3 };
                if (player != Handle{ epoch, 0, 1 } || old != Handle{ epoch, 1, reused_character ? 2u : 1u } ||
                    !store.insert(player, 41, StableId{ 20 }) || !store.insert(old, 42, offset) ||
                    !store.insert(old, 43, StableId{ 20 }, ComponentSwitch{ false })) { return false; }
                if (spares) {
                    const Handle first = world.create(21);
                    const Handle second = world.create(22);
                    if (first != Handle{ epoch, 2, 1 } || second != Handle{ epoch, 3, 1 } ||
                        !world.destroy(first) || !world.destroy(second)) { return false; }
                }
            """, """
                const LeafReplacement request{ player, old, 30, 41, { 42, 43 }, { 43 }, LeafParticipants::WorldAndComponentsOnly };
            """, "const Handle fresh = StructuralCommit::replace_leaf(world, store, request);")

        self.check(verify,
                   ("World world(limit);", "World world(2);"),
                   ("reused_character && !world.destroy(world.create(19))", "false"),
                   ("reused_character ? 2u : 1u", "1u"),
                   ("const Handle old = world.create(20, {}, player);", "const Handle old = world.create(20);"),
                   ("!world.destroy(first) || !world.destroy(second)", "!world.destroy(second) || !world.destroy(first)"),
                   ("store.insert(old, 43, StableId{ 20 }, ComponentSwitch{ false })",
                    "store.insert(old, 43, StableId{ 20 }, ComponentSwitch{ true })"),
                   ("{ 42, 43 }, { 43 }, LeafParticipants", "{ 42, 43 }, {}, LeafParticipants"))

    def test_replacement_preserves_full_event_prefix_and_appends_in_commit_order(self):
        copy = "auto expected_events = world.events();"
        created = "expected_events.push_back({ EventKind::Created, 30, 10 });"
        destroyed = "expected_events.push_back({ EventKind::Destroyed, 20, 10 });"
        replace = "const Handle fresh = StructuralCommit::replace_leaf(world, store, request);"
        compare = "if (world.events() != expected_events) { return false; }"
        ownership = "const auto ownership_intact = [&]() {"

        def verify(source):
            exercise = body(source, "bool exercise(")
            self.assertEqual(exercise.count(compact("world.events()")), 2)
            self.assertEqual(exercise.count(compact(replace)), 1)
            self.assertIn(compact(f"""
                const LeafReplacement request{{ player, old, 30, 41, {{ 42, 43 }}, {{ 43 }},
                    LeafParticipants::WorldAndComponentsOnly }};
                {copy}
                {created}
                {destroyed}
                {replace}
                {compare}
                {ownership}
            """), exercise)

        self.check(verify,
                   (copy, "std::vector<Event> expected_events;"),
                   (copy, f"{copy} expected_events.erase(expected_events.begin());"),
                   (copy, "auto &expected_events = world.events();"),
                   (f"{created} {destroyed}", f"{destroyed} {created}"),
                   (destroyed, f"""{destroyed}
                    std::sort(expected_events.begin(), expected_events.end(),
                        [](const Event &a, const Event &b) {{ return a.id < b.id; }});
                """),
                   (destroyed, f"{destroyed} expected_events.push_back({{ EventKind::Created, 40, 10 }});"),
                   (created, created.replace("30, 10", "30, 0")),
                   (compare, ""),
                   (compare, "if (world.events().size() != expected_events.size()) { return false; }"),
                   (f"{replace} {compare}", f"{compare} {replace}"),
                   (f"{compare} {ownership}", f"{ownership} {compare}"),
                   (f"{copy} {created} {destroyed} {replace}", f"{replace} {copy} {created} {destroyed}"))

    def test_replacement_and_each_spawn_preserve_live_ownership(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                const auto ownership_intact = [&]() {
                    return world.epoch() == epoch && world.find(30) == fresh && !world.alive(old) && world.id(old) == 0 &&
                        world.find(20) == Handle{} && !store.find(old, 42) && !store.activation(old, 43) &&
                        store.snapshot(41) == std::vector<ComponentRow>{ { 10, player, StableId{ 30 } } } &&
                        store.snapshot(42) == std::vector<ComponentRow>{ { 30, fresh, offset } } &&
                        store.snapshot(43) == std::vector<ComponentRow>{ { 30, fresh, StableId{ 20 }, ComponentSwitch{ false } } } &&
                        store.prune_stale() == 0;
                };
                if (fresh != Handle{ epoch, expected[0].index, expected[0].generation } || !ownership_intact()) { return false; }
                for (std::size_t i = 1; i < expected.size(); ++i) {
                    const Handle next = world.create(39 + i);
                    if (next != Handle{ epoch, expected[i].index, expected[i].generation } || world.id(next) != 39 + i ||
                        store.find(next, 42) || store.activation(next, 43) || world.destroy(old) ||
                        store.insert(old, 42, offset) || !ownership_intact()) { return false; }
                }
            """)

        self.check(verify,
                   ("expected[0].generation", "1"),
                   ("expected[i].generation", "expected[0].generation"),
                   ("world.id(next) != 39 + i || ", ""),
                   ("{ 10, player, StableId{ 30 } }", "{ 10, player, StableId{ 20 } }"),
                   ("{ 30, fresh, StableId{ 20 }, ComponentSwitch{ false } }",
                    "{ 30, fresh, StableId{ 30 }, ComponentSwitch{ true } }"),
                   ("world.destroy(old) || ", ""),
                   ("store.insert(old, 42, offset) || !ownership_intact()", "store.insert(old, 42, offset)"),
                   ("store.prune_stale() == 0; };", "true; };"),
                   ("expected[0].generation } || !ownership_intact()", "expected[0].generation }"))

    def test_checkpoint_keeps_reservations_and_prunes_all_three_bindings(self):
        def verify(source):
            require_order(body(source, "bool exercise("), """
                if (!world.restore_checkpoint(world.snapshot(), world.retired_ids()) || world.epoch() == epoch) {
                    return false;
                }
                const Handle restored_player = world.find(10);
                const Handle restored_character = world.find(30);
                return restored_player == Handle{ world.epoch(), player.slot, player.generation } &&
                    world.alive(restored_character) && !world.alive(player) && !world.alive(fresh) && !world.alive(old) &&
                    !world.destroy(fresh) && world.create(20) == Handle{} && !store.find(restored_player, 41) &&
                    !store.find(restored_character, 42) && !store.activation(restored_character, 43) &&
                    store.prune_stale() == 3 && store.prune_stale() == 0;
            """)

        self.check(verify,
                   ("world.restore_checkpoint(world.snapshot(), world.retired_ids())",
                    "world.restore_checkpoint(world.snapshot(), {})"),
                   ("|| world.epoch() == epoch", ""),
                   ("world.epoch(), player.slot, player.generation", "epoch, player.slot, player.generation"),
                   ("!world.destroy(fresh) && ", ""),
                   ("world.create(20) == Handle{} && ", ""),
                   ("!store.activation(restored_character, 43) && ", ""),
                   ("store.prune_stale() == 3", "store.prune_stale() == 2"),
                   ("store.prune_stale() == 3 && store.prune_stale() == 0", "store.prune_stale() == 3"))


if __name__ == "__main__":
    unittest.main()
