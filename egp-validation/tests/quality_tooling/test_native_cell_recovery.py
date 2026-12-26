"""Portable source controls for the cell-recovery checkpoint proof."""

import re
import unittest

import test_native_world_graph as world_graph


FIXTURE = world_graph.FIXTURES / "cell_recovery_cases.h"
HELPER = world_graph.FIXTURES / "cell_cases.h"
PROVIDERS = {
    world_graph.WORLD / f"{stem}.cpp"
    for stem in ("documents", "world", "cell_lifecycle", "checkpoint", "level_transition",
                 "fixed_step", "type_registry", "component_snapshot", "component_store")
}


class NativeCellRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.graph = world_graph.NativeWorldGraphTests()
        self.code = self.graph.function(world_graph.cpp(FIXTURE), "run_cell_recovery_cases")

    def assert_trace(self, body):
        milestones = (
            "const auto load = original.prepare(east);",
            "if (!check(load && original.activate(load) && original.deactivate(east),",
            "const std::vector<Event> donor_events{ { EventKind::Created, 12, 0 }, { EventKind::Created, 13, 12 }, "
            "{ EventKind::Destroyed, 13, 12 }, { EventKind::Destroyed, 12, 0 }, };",
            "if (!check(source.world().events() == donor_events,",
            "const auto saved = source.capture(0);",
            "CheckpointScene recovered(registry);",
            "if (!check(saved && saved->records.empty() && saved->retired_ids == std::vector<StableId>{ east_root, east_child } && "
            "recovered.restore(*saved, 0) && draft.move(root, east, west) && draft.id(root) == east_root,",
            "CellLifecycle moved(recovered.world(), draft);",
            "const Observation before(recovered.world());",
            "if (!check(before.events == std::vector<Event>{ { EventKind::Restored, 0, 0 } },",
            "const auto ticket = moved.prepare(west);",
            "if (!check(ticket && !moved.activate(ticket) && !moved.active(west) && !moved.member(west_root) && "
            "!moved.member(east_child) && before.matches(recovered.world()) && recovered.capture(0) == saved && "
            "!moved.activate(ticket) && !moved.active(west) && !moved.member(west_root) && !moved.member(east_child) && "
            "before.matches(recovered.world()) && recovered.capture(0) == saved && "
            "moved.cancel(ticket) && !moved.activate(ticket) && before.matches(recovered.world()) && recovered.capture(0) == saved,",
            "LevelTransition levels(registry, clock);",
            "const auto fresh = levels.prepare(draft, { west });",
            "const std::vector<Event> fresh_events{ { EventKind::Created, 10, 0 }, { EventKind::Created, 12, 0 }, "
            "{ EventKind::Created, 11, 10 }, { EventKind::Created, 13, 12 }, };",
            "return check(fresh && levels.publish(fresh) && levels.cells() && levels.world() && "
            "levels.world()->events() == fresh_events && levels.world()->snapshot().size() == 4 && !levels.cells()->active(east) && "
            "owns(*levels.cells(), west_root, west_root, west) && owns(*levels.cells(), west_child, west_root, west) && "
            "owns(*levels.cells(), east_root, east_root, west) && owns(*levels.cells(), east_child, east_root, west) && "
            "before.matches(recovered.world()) && recovered.capture(0) == saved,",
        )
        remaining = " ".join(body.split())
        for milestone in milestones:
            _, matched, remaining = remaining.partition(milestone)
            self.assertTrue(matched, f"missing or misordered recovery proof: {milestone}")
        guarded_checks = re.findall(r'if \(!check\([^"]*"[^"]*"\)\)\s*\{\s*return false;\s*\}', body)
        self.assertEqual(len(guarded_checks), 5, "recovery checks must return failure")

    def test_live_fixture_proves_rejection_and_fresh_acceptance(self):
        self.assert_trace(self.code)
        helper = world_graph.cpp(HELPER)
        self.assertIn(
            "records != world.snapshot() || events != world.events() || epoch != world.epoch() || hash != world.state_hash()",
            " ".join(helper.split()),
        )
        owners = self.graph.function(helper, "owns")
        self.assertIn("member->owner == instance && member->placed_root == root && member->cell == cell", owners)

    def assert_trace_mutations(self, mutations):
        source = " ".join(self.code.split())
        for old, new in mutations:
            with self.subTest(removed=old):
                self.assertEqual(source.count(old), 1)
                with self.assertRaisesRegex(AssertionError, "missing or misordered recovery proof"):
                    self.assert_trace(source.replace(old, new, 1))

    def test_missing_recovery_guards_are_rejected(self):
        self.assert_trace_mutations((
            ("recovered.restore(*saved, 0) && ", ""),
            ("draft.move(root, east, west)", "draft.move(root, east, east)"),
            ("ticket && !moved.activate(ticket)", "ticket && moved.activate(ticket)"),
            ("before.matches(recovered.world()) && recovered.capture(0) == saved && !moved.activate(ticket)",
             "true && !moved.activate(ticket)"),
            ("moved.cancel(ticket) && !moved.activate(ticket)", "moved.cancel(ticket)"),
            ("fresh && levels.publish(fresh)", "fresh"),
            ("owns(*levels.cells(), east_child, east_root, west) &&", ""),
        ))

        guard = '"late retired IDs reject the whole mixed batch and cancellation preserves every reservation"))'
        guarded = re.search(re.escape(guard) + r"\s*\{\s*return false;\s*\}", self.code)
        self.assertIsNotNone(guarded)
        with self.assertRaisesRegex(AssertionError, "recovery checks must return failure"):
            self.assert_trace(self.code.replace(guarded[0], guarded[0].replace("return false;", ""), 1))

    def test_wrong_journals_and_omitted_comparisons_are_rejected(self):
        self.assert_trace_mutations((
            ("{ EventKind::Destroyed, 13, 12 }, { EventKind::Destroyed, 12, 0 },",
             "{ EventKind::Destroyed, 12, 0 }, { EventKind::Destroyed, 13, 12 },"),
            ("{ EventKind::Destroyed, 13, 12 }", "{ EventKind::Destroyed, 13, 0 }"),
            ("source.world().events() == donor_events", "true"),
            ("{ EventKind::Restored, 0, 0 }", "{ EventKind::Created, 0, 0 }"),
            ("before.events == std::vector<Event>{ { EventKind::Restored, 0, 0 } }", "true"),
            ("{ EventKind::Created, 11, 10 }, { EventKind::Created, 13, 12 },",
             "{ EventKind::Created, 11, 10 },"),
            ("{ EventKind::Created, 10, 0 }, { EventKind::Created, 12, 0 },",
             "{ EventKind::Created, 12, 0 }, { EventKind::Created, 10, 0 },"),
            ("levels.world()->events() == fresh_events && ", ""),
        ))

    def test_retry_must_fail_and_preserve_state_before_cancel(self):
        self.assert_trace_mutations((
            ("== saved && !moved.activate(ticket) && !moved.active(west)",
             "== saved && !moved.active(west)"),
            ("== saved && !moved.activate(ticket) && !moved.active(west)",
             "== saved && moved.activate(ticket) && !moved.active(west)"),
            ("== saved && !moved.activate(ticket) && !moved.active(west)",
             "== saved && moved.cancel(ticket) && !moved.activate(ticket) && !moved.active(west)"),
            ("!moved.member(east_child) && before.matches(recovered.world()) && recovered.capture(0) == saved && moved.cancel(ticket)",
             "!moved.member(east_child) && moved.cancel(ticket)"),
        ))

    def test_transition_contains_providers_for_recovery(self):
        body = self.graph.targets("transition", ["egp-world-transition"])["egp-world-transition"]
        sources = {
            world_graph.LUA_ROOTS[base] / path
            for base, path in re.findall(world_graph.LUA_ENTRY, body)
            if path.endswith(".cpp")
        }
        self.assertFalse(PROVIDERS - sources)
        headers = self.graph.headers([*sources, FIXTURE])
        self.assertIn(HELPER, headers)
        self.assertIn(world_graph.WORLD / "level_transition.h", headers)


if __name__ == "__main__":
    unittest.main()
