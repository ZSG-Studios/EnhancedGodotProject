"""Source controls for direct and restored moved-root cell re-entry."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURES = Path(__file__).resolve().parents[1] / "native_world"


class CellPoseCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact((FIXTURES / "cell_pose_cases.h").read_text(encoding="utf-8"))
        cls.resume = compact((FIXTURES / "cell_resume_cases.h").read_text(encoding="utf-8"))

    def require_proofs(self, source, signature, *proofs, replacements=()):
        """Check the actual function, then mutate each required proof in isolation."""
        original = body(source, signature) if signature else source

        def verify(candidate):
            require_order(body(candidate, signature) if signature else candidate, *proofs)

        verify(source)
        self.assertEqual(source.count(original), 1)
        for proof, replacement in (*((proof, "") for proof in proofs), *replacements):
            with self.subTest(function=signature, changed=proof, replacement=replacement):
                needle = compact(proof)
                self.assertEqual(original.count(needle), 1)
                mutant = source.replace(original, original.replace(needle, compact(replacement), 1), 1)
                self.assertNotEqual(source, mutant)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_pose_and_payload_oracles_are_distinct_and_preserve_tombstone(self):
        self.require_proofs(
            self.source, None,
            '#include "cell_resume_cases.h"',
            "inline constexpr Pose first{ { 9, 1, 0 }, { 9, 4, 0 } };",
            "inline constexpr Pose second{ { -4, 6, 2 }, { -4, 9, 2 } };",
        )
        self.require_proofs(
            self.resume, "inline WorldCheckpoint expected(",
            "{ { marker, { { west_child, StableId{ 91 } } } } }, { unrelated }",
            "image.retired_ids = { east_root, east_child, unrelated };",
        )
        self.require_proofs(
            self.resume, None, "inline constexpr StableId unrelated = 200;",
        )
        self.require_proofs(
            self.source, "inline WorldCheckpoint expected(",
            "auto image = base::expected(!pose);",
            "image.components.front().rows.front().activation = ComponentSwitch{ false };",
            "if (pose) { image.records[2].local = pose->root; }",
            "return image;",
        )

    def test_strict_moved_root_refusal_precedes_qualified_unload(self):
        self.require_proofs(
            self.source, "inline std::optional<Departed> unload(",
            "world.apply_root_translations({ { east_root, root, pose.root } })",
            "world.world_position(child) != pose.child_world",
            "world.local_position(child) != Vec3{ 0, 3, 0 }",
            "*image != expected(&pose) || level.deactivate_for_resume(east)",
            "!moved.matches(world) || level.capture() != image || !level.cells()->active(east)",
            "!level.deactivate_for_resume_with_pose(east)",
            "events.push_back({ EventKind::Destroyed, east_child, east_root });",
            "events.push_back({ EventKind::Destroyed, east_root, 0 });",
            "world.events() != events || world.find(west_child) != west_owner || !dormant(level, old)",
        )
        self.require_proofs(
            self.source, "inline bool dormant(",
            "!world.alive(old.root) && !world.alive(old.child) && !cells.active(east)",
            "!cells.member(east_root) && !cells.member(east_child) && cells.active(west)",
            "level.capture() == expected(nullptr) && level.capture_resume().has_value()",
        )

    def test_reentry_cancels_stale_tickets_and_preserves_exact_live_state(self):
        self.require_proofs(
            self.source, "inline bool reenter(",
            "const auto cancelled = cells.prepare(east);",
            """
            const auto still_hidden = [&]() {
                return before.matches(world) && level.capture() == expected(nullptr) &&
                    !cells.active(east) && !cells.member(east_root) && !cells.member(east_child) &&
                    cells.active(west) && owns(cells, west_root, west_root, west) && owns(cells, west_child, west_root, west);
            };
            """,
            "!cancelled || !still_hidden() || cells.prepare(east) || !still_hidden() ||",
            "level.capture_resume() || !cells.cancel(cancelled) || cells.activate(cancelled)",
            "const auto next = cells.prepare(east);",
            "next == cancelled || cells.activate(cancelled) || !before.matches(world) || !cells.activate(next)",
            "events.push_back({ EventKind::Created, east_root, 0 });",
            "events.push_back({ EventKind::Created, east_child, east_root });",
            "world.events() != events || world.epoch() != before.epoch || !world.alive(root) || !world.alive(child)",
            "world.alive(old.root) || world.alive(old.child) || root == old.root || child == old.child",
            "world.parent(root) != Handle{} || world.parent(child) != root || world.world_position(root) != pose.root",
            "world.local_position(child) != Vec3{ 0, 3, 0 } || world.world_position(child) != pose.child_world",
            "!owns(cells, east_root, east_root, east) || !owns(cells, east_child, east_root, east)",
            "world.find(west_child) != west_owner || !owns(cells, west_child, west_root, west)",
            "level.components()->activation(west_owner, base::marker.id) != ComponentSwitch{ false }",
            "level.capture() != old.resident || !level.capture_resume()",
            "return !cells.activate(next) && !cells.cancel(next) && !cells.activate(cancelled) && !cells.prepare(east)",
            "world.create(base::unrelated) == Handle{} && visible.matches(world) && level.capture() == old.resident",
            replacements=(
                ("!cancelled || !still_hidden() || cells.prepare(east)", "!cancelled || cells.prepare(east)"),
                ("cells.prepare(east) || !still_hidden() ||", "cells.prepare(east) ||"),
                ("|| cells.prepare(east) || !still_hidden()", "|| !still_hidden()"),
                ("!still_hidden() || cells.prepare(east)", "cells.prepare(east) || !still_hidden()"),
                ("before.matches(world) && level.capture() == expected(nullptr)",
                 "before.matches(world) && level.capture() == old.resident"),
            ),
        )

    def test_donor_teardown_and_restore_replay_both_poses_then_raw_unload(self):
        self.require_proofs(
            self.source, "inline bool run()",
            "auto clock = FixedStep::from_completed(10, 2, 7);",
            "LevelTransition donor(types, *clock);",
            "donor.components()->set_enabled(west_before, base::marker.id, false) != SwitchResult::Changed",
            "old = unload(donor, first);",
            "if (!old || !proof || proof->tick() != 7)",
            "saved.emplace(*proof);",
            """
            if (!reenter(donor, *old, first) || !repeat(donor)) { return false; }
            }
            auto fresh = FixedStep::from_completed(10, 2, saved->tick());
            """,
            "base::hidden(restored) || !restored.cancel(cancelled) || restored.publish(cancelled)",
            "ticket == cancelled || !base::hidden(restored) || !restored.publish(ticket)",
            "restored.publish(ticket) || !restored.world() || !restored.cells() || !restored.components()",
            "restored.world()->epoch() != ticket || ticket == west_before.epoch || restored.world()->alive(west_before)",
            "restored.world()->events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } }",
            "saved.reset();",
            "return reenter(restored, *old, first) && repeat(restored)",
            "fresh->begun() == 7 && fresh->completed() == 7 && clock->completed() == 7",
        )
        self.require_proofs(
            self.source, "inline bool repeat(",
            "const auto again = unload(level, second);",
            "const auto saved_second = level.capture_resume();",
            "!again || !saved_second || saved_second->tick() != 7",
            "!reenter(level, *again, second) || !level.cells()->deactivate(east)",
            "level.capture_resume() || level.capture() != expected(nullptr)",
            "const Pose authored{ { 2, 0, 0 }, { 2, 3, 0 } };",
            "level.cells()->activate(ticket) && level.capture() == expected(&authored)",
            "level.world()->world_position(level.world()->find(east_child)) == authored.child_world",
            "const Observation raw(*level.world());",
            "TypeRegistry types;",
            "auto clock = FixedStep::from_completed(10, 2, 7);",
            "types.register_type(base::marker) != RegistrationResult::Added || !types.freeze()",
            "LevelTransition fork(types, *clock);",
            "const auto pending = fork.prepare_resume(*saved_second);",
            "!pending || !base::hidden(fork) || fork.prepare_resume(*saved_second) || !base::hidden(fork)",
            "!fork.publish(pending) || fork.publish(pending) || !fork.world() || !fork.cells() || !fork.components()",
            "fork.world()->epoch() != pending || pending == raw.epoch || fork.world()->alive(level.world()->find(west_child))",
            "return reenter(fork, *again, second) && fork.capture() == expected(&second)",
            "fork.world()->world_position(fork.world()->find(east_root)) != first.root",
            "clock->begun() == 7 && clock->completed() == 7",
            "raw.matches(*level.world()) && level.capture() == expected(&authored)",
            replacements=(
                ("const auto again = unload(level, second);", "const auto again = unload(level, first);"),
                ("const auto saved_second = level.capture_resume();", "const auto saved_second = level.capture();"),
                ("const auto pending = fork.prepare_resume(*saved_second);",
                 "const auto pending = fork.prepare_resume(*level.capture_resume());"),
                ("!pending || !base::hidden(fork) || fork.prepare_resume(*saved_second)",
                 "!pending || fork.prepare_resume(*saved_second) || !base::hidden(fork)"),
                ("return reenter(fork, *again, second) && fork.capture() == expected(&second)",
                 "return reenter(fork, *again, first) && fork.capture() == expected(&first)"),
                ("raw.matches(*level.world()) && level.capture() == expected(&authored)",
                 "raw.matches(*fork.world()) && fork.capture() == expected(&second)"),
            ),
        )

    def test_changed_child_and_disabled_east_refuse_without_mutation(self):
        self.require_proofs(
            self.source, "inline bool run()",
            "!changed_child(types, *clock) || !disabled_east(types, *clock)",
        )
        self.require_proofs(
            self.source, "inline bool changed_child(",
            "world.reparent(child, {}, Preserve::World)",
            "world.reparent(child, root, Preserve::Local)",
            "world.parent(child) != root || world.local_position(child) != Vec3{ 2, 3, 0 }",
            "return image && !level.deactivate_for_resume_with_pose(east) && before.matches(world)",
            "level.capture() == image && owns(*level.cells(), east_child, east_root, east)",
        )
        self.require_proofs(
            self.source, "inline bool disabled_east(",
            "base::launch(level, true)",
            "world.apply_root_translations({ { east_root, world.find(east_root), first.root } })",
            "return image && !level.deactivate_for_resume_with_pose(east) && before.matches(world)",
            "level.capture() == image && owns(*level.cells(), east_child, east_root, east)",
            "level.components()->activation(child, base::marker.id) == ComponentSwitch{ false }",
            "level.components()->find(child, base::marker.id) == ComponentValue{ StableId{ 92 } }",
        )
        self.require_proofs(
            self.source, "inline bool run_cell_pose_cases()",
            "return egp::native_world_test::cell_pose_cases::run();",
        )


if __name__ == "__main__":
    unittest.main()
