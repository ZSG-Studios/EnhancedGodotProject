"""Portable source checks for the authored player travel case and its donor."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / "native_world"
TRAVEL = NATIVE / "player_travel_cases.h"
DONOR = NATIVE / "persistent_transfer_fixture.h"
CASE = "inline bool player_role_follows_explicit_mapping()"


class PlayerTravelTests(unittest.TestCase):
    def check_steps(self, path, signature, steps, *changes):
        source = body(compact(path.read_text(encoding="utf-8")), signature)
        require_order(source, *steps)
        # Mutate the actual function, including deletion of each required observation.
        omissions = [(step, "") for step in steps]
        for old, new in omissions + list(changes):
            with self.subTest(function=signature, omitted=old, replacement=new):
                needle = compact(old)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(new), 1)
                with self.assertRaises(AssertionError):
                    require_order(changed, *steps)

    def test_published_actor_is_edited_before_travel(self):
        source = compact(DONOR.read_text(encoding="utf-8"))
        for key, placement in (("left", 10), ("right", 20)):
            self.assertEqual(body(source, f"inline Key {key}(Instance host)"),
                             compact("return { host, { Placement{ %d } }, Object{ 3 } };" % placement))
        self.check_steps(DONOR, "inline ComponentSnapshot expected_components(", [
            "{ 20, StableId{ 303 }, ComponentSwitch{ payload == Payload::Seed } }",
            "{ 70, payload == Payload::Seed ? StableId{ 202 } : StableId{ 212 } }",
            "if (payload != Payload::Carried) { result.front().rows.push_back({ 90, StableId{ 909 } }); }",
            "return result;",
        ])
        self.check_steps(DONOR, "inline std::optional<Donor> publish_donor(", [
            "const auto refs = bindings(history);",
            "{ excluded_id, StableId{ 909 } }, { left_id, StableId{ 202 } }, "
            "{ root_id, StableId{ 101 } }, { right_id, StableId{ 303 } }",
            "const auto ticket = publisher.prepare({ cell }, seeds);",
            "if (!ticket || !publisher.publish(ticket)) { return {}; }",
            "const auto live = publisher.resolve(history, levels, ticket);",
            "if (!live || !matches(*live, *refs, Layout::Donor, Payload::Seed)) { return {}; }",
            "const auto &world = *levels.world(); auto &store = *levels.components();",
            "const auto child = world.find(left_id);",
            "if (!store.remove(child, marker.id) || !store.insert(child, marker.id, StableId{ 212 }) || "
            "store.set_enabled(world.find(right_id), marker.id, false) != SwitchResult::Changed || "
            "!matches(*live, *refs, Layout::Donor, Payload::Live)) { return {}; }",
            "return Donor{ ticket, *refs, { world.find(root_id), child, world.find(right_id), "
            "world.find(excluded_id) }, *image };",
        ], ("StableId{ 202 }", "StableId{ 212 }"), ("world.find(left_id)", "world.find(right_id)"))
        self.check_steps(DONOR, "inline bool matches(", [
            "image->records != expected_rows(layout) || image->components != expected_components(payload)",
            "world->alive(handle) && world->parent(handle) == (placed == id ? Handle{} : world->find(placed))",
            "view && resolve_authoring_reference(publication.host, ref, *view) == ReferenceDecision::Resolved",
            "owns(refs.left, 70, 40, 0)",
        ])

    def test_role_graphs_and_changed_ids(self):
        self.check_steps(TRAVEL, "inline std::unique_ptr<History> role_history(", [
            "f::make_history(arrival ? f::Layout::Destination : f::Layout::Donor)",
            "auto scene = base->current().scene(); const auto host = scene.instance;",
            'const SceneTreeId tree{ arrival ? "arrival" : "departure" };',
            'const SceneSequenceId task{ arrival ? "arrive_task" : "depart_task" };',
            'scene.roles = SceneRoles{ { { f::root(host), "traveller", SceneNodeRole::scene_root, {} }, '
            '{ arrival ? f::right(host) : f::left(host), "traveller_actor", SceneNodeRole::behavior_player, tree }, }, '
            '{ { tree, task, {}, {} } }, { { task, {}, {} } }, };',
            "auto draft = Draft::rehydrate(std::move(scene), "
            "{ { f::root(host), arrival ? 140 : 40 }, { f::left(host), arrival ? 170 : 70 }, "
            "{ f::right(host), arrival ? 120 : 20 }, { f::excluded(host), 90 } },",
            "return std::make_unique<History>(std::move(*draft));",
        ], ('"arrival"', '"departure"'), ('"arrive_task"', '"depart_task"'),
           ("arrival ? 120 : 20", "20"), ("arrival ? f::right(host) : f::left(host)", "f::left(host)"))

    def test_live_role_resolves_to_enabled_actor(self):
        self.check_steps(TRAVEL, "inline bool live_actor(", [
            "const auto &draft = live.host.current(); const auto &roles = draft.scene().roles;",
            "const auto *world = live.levels.world(); const auto *store = live.levels.components();",
            "if (!world || !store || world->epoch() != live.ticket || !roles || roles->nodes.size() != 2 || "
            "roles->trees.size() != 1 || roles->sequences.size() != 1) { return false; }",
            "const auto &root = roles->nodes[0]; const auto &actor = roles->nodes[1]; "
            "const auto &tree = roles->trees.front(); const auto &task = roles->sequences.front();",
            "const auto host = arrival ? f::destination : f::source;",
            "const auto ref = capture_authoring_reference(draft, key); "
            "if (!ref || ref->id != id || key < expected || expected < key) { return {}; }",
            "const auto view = observe_authoring_availability(live, *ref); "
            "if (!view || resolve_authoring_reference(live.host, *ref, *view) != ReferenceDecision::Resolved) "
            "{ return {}; } return world->find(ref->id);",
            'if (root.role != SceneNodeRole::scene_root || root.behavior_tree || root.identity != "traveller" || '
            'actor.role != SceneNodeRole::behavior_player || actor.identity != "traveller_actor" || '
            'actor.behavior_tree != tree.identity || tree.identity.value != (arrival ? "arrival" : "departure") || '
            'tree.root_task != task.identity || task.identity.value != (arrival ? "arrive_task" : "depart_task")) '
            '{ return false; }',
            "const auto parent = resolve_handle(root.key, f::root(host), arrival ? 140 : 40); "
            "const auto player = resolve_handle(actor.key, arrival ? f::right(host) : f::left(host), arrival ? 120 : 70);",
            "return world->alive(parent) && world->parent(parent) == Handle{} && world->alive(player) && "
            "world->parent(player) == parent && store->find(player, f::marker.id) == ComponentValue{ StableId{ 212 } } && "
            "store->activation(player, f::marker.id) == ComponentSwitch{ true };",
        ], ("StableId{ 212 }", "StableId{ 303 }"), ("actor.behavior_tree != tree.identity", "false"))

    def test_transfer_uses_explicit_opposite_siblings(self):
        self.check_steps(TRAVEL, CASE, [
            "LevelTransition levels(types, clock); auto from = role_history(false); auto to = role_history(true);",
            "AuthoringPublisher publisher(*from, levels); const auto donor = f::publish_donor(publisher, *from, levels);",
            "const auto departure = publisher.resolve(*from, levels, donor->ticket); "
            "if (!departure || !live_actor(*departure, false)) { return false; }",
            *[f"const auto {key} = capture_authoring_reference(to->current(), f::{key}(f::destination));"
              for key in ("root", "left", "right")],
            "const PersistentSelection selection{ { donor->refs.root, *root }, "
            "{ { donor->refs.left, *right }, { donor->refs.right, *left } }, { f::marker.id } };",
            "PersistentTransfer transfer(publisher, *from, *to, levels); "
            "const auto ticket = transfer.prepare(donor->ticket, selection, { f::cell });",
            "if (!ticket || ticket == donor->ticket || transfer.resolve(ticket) || "
            "!f::unchanged(*donor, publisher, *from, levels) || !transfer.publish(ticket) || "
            "publisher.resolve(*from, levels, donor->ticket)) { return false; }",
            "const auto arrival = transfer.resolve(ticket); if (!arrival || &arrival->host != to.get() || "
            "arrival->ticket != ticket || !live_actor(*arrival, true)) { return false; }",
        ], ("{ donor->refs.left, *right }, { donor->refs.right, *left }",
            "{ donor->refs.left, *left }, { donor->refs.right, *right }"))

    def test_exact_arrival_excludes_unrelated_marker_and_old_handles(self):
        self.check_steps(TRAVEL, CASE, [
            "const auto image = levels.capture();",
            "const Snapshot rows{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } }, "
            "{ 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } };",
            "const ComponentSnapshot carried{ { f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, "
            "{ 170, StableId{ 303 }, ComponentSwitch{ false } } } }, "
            "{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } }, };",
            "if (!image || image->records != rows || image->components != carried || "
            "!image->retired_ids.empty() || image->tags) { return false; }",
            "for (const auto old : donor->handles) { if (levels.world()->alive(old)) { return false; } } return true;",
        ], ("{ 120, StableId{ 212 } }", "{ 90, StableId{ 909 } }, { 120, StableId{ 212 } }"),
           ("ComponentSwitch{ false }", "ComponentSwitch{ true }"), ("levels.world()->alive(old)", "false"))

    def test_wrapper_propagates_failure(self):
        expected = compact(r"""
            if (!egp::native_world_test::player_travel_cases::player_role_follows_explicit_mapping()) {
                std::cerr << "native_world player travel: explicit sibling transfer or arrival role mismatch\n";
                return false;
            }
            return true;
        """)
        source = compact(TRAVEL.read_text(encoding="utf-8"))
        self.assertEqual(body(source, "inline bool run_player_travel_cases()"), expected)
        self.assertEqual(body(source, CASE).count("returntrue;"), 1)
        self.assertNotIn("returntrue;", body(source, "inline bool live_actor("))


if __name__ == "__main__":
    unittest.main()
