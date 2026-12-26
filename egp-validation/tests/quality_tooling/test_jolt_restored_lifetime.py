"""Portable C++ source contracts only. No Jolt update or native execution."""

import unittest

from test_native_world_graph import FIXTURES, WORLD, source
from test_world_driver_contracts import tokens, without_comments


TRACE = FIXTURES / "jolt_restored_cases.h"
PARTICIPANT = WORLD / "jolt_participant.cpp"
LISTENER = FIXTURES / "jolt_lifetime_cases.h"


def normalized(code):
    return " " + " ".join(tokens(without_comments(code))) + " "


class RestoredJoltLifetimeTests(unittest.TestCase):
    def ordered(self, body, *parts):
        cursor = 0
        for part in parts:
            fragment = normalized(part)
            index = body.find(fragment, cursor)
            self.assertNotEqual(index, -1, f"missing or reordered: {part}")
            cursor = index + len(fragment) - 1

    def check_transfer(self, code):
        body = normalized(code)
        self.assertEqual(body.count(normalized("Fixture fixture;")), 1)
        self.assertEqual(body.count(normalized("Steps steps(owner);")), 1)
        self.assertEqual(body.count(normalized("shutdown.id = add_root(owner);")), 2)
        self.assertNotIn(normalized(".Update("), body)
        self.ordered(
            body,
            "body.mUserData = 10;",
            "Fixture fixture; auto &owner = fixture.physics;",
            "jolt_lifetime_cases::Steps steps(owner); Shutdown<Fixture> shutdown{ fixture };",
            "const FixedStep *identity = clock.get();",
            "!cells.cancel(cancelled) || cells.activate(cancelled)",
            "owner.GetNumBodies() || !steps.matches(0)) { return false; }",
            "shutdown.id = add_root(owner); retired = { world.find(10), shutdown.id };",
            "JoltParticipant source(owner, fixture.scratch, fixture.jobs, 640, roots, { retired });",
            "!source.bind(world, *clock)",
            "!pool.run(world, { read })",
            "!source.commit(world, 1) || !steps.matches(1) ||",
            "!moved(world, owner, retired.body, source.last_frame(), 1) || !clock->complete_tick(1)",
            "clock->pause(); pool.stop();",
            "!cells.deactivate(west) || cells.active(west) || world.alive(retired.owner) ||",
            "!exists(owner, retired.body) || !source.retire_removed(west) || source.last_frame() ||",
            "exists(owner, retired.body) || owner.GetNumBodies() || !steps.matches(1)) { return false; }",
            "saved = levels.capture();",
            "} } CheckpointScene donor(registry);",
            "!donor.restore(*saved, clock->completed())",
            "!levels.cancel(cancelled) || levels.publish(cancelled) || levels.capture() != saved ||",
            "owner.GetNumBodies() || !steps.matches(1)) { return false; }",
            "levels.publish(cancelled) || !levels.publish(ticket)",
            "RestoredRuntime::create(registry, *target, clock, workers,",
            "clock || &runtime->clock() != identity",
            "current.epoch == published.epoch || current.epoch == retired.owner.epoch",
            "shutdown.id = add_root(owner); const auto body = shutdown.id;",
            "if (body.IsInvalid() || body == retired.body || exists(owner, retired.body)) { return false; }",
            "for (const JoltBinding stale : { JoltBinding{ retired.owner, body }, JoltBinding{ current, retired.body } }) {",
            "JoltParticipant rejected(owner, fixture.scratch, fixture.jobs, 640, roots, { stale });",
            "if (rejected.bind(world, runtime->clock()) || rejected.last_frame() || !steps.matches(1)) { return false; } }",
            "std::make_unique<JoltParticipant>(owner, fixture.scratch, fixture.jobs, 640, roots,",
            "std::vector<JoltBinding>{ { current, body } })",
            "!runtime->attach_physics(std::move(participant)) || !runtime->advance(100) || !paused(runtime->clock())",
            "owner.GetNumBodies() != 1 || !steps.matches(1)) { return false; }",
            "runtime->resume(); const bool advanced = runtime->advance(0);",
        )

    def check_cleanup(self, code):
        body = normalized(code)
        self.ordered(
            body,
            "~Shutdown() { if (exists(fixture.physics, id)) { fixture.ids[0] = id; } }",
            "Commands{ Destroy{ 11 }, Destroy{ 10 } }",
            "Phase::Publish", "after.push_back(input.snapshot);",
            "after != std::vector<Snapshot>{ remove_root ? east_only : expected.records }) { return false; }",
            "if (remove_root) {",
            "if (advanced || runtime->running() || runtime->capture() || runtime->world() || runtime->advance(0) ||",
            "runtime->clock().begun() != 2 || runtime->clock().completed() != 1 || !steps.matches(1) ||",
            "!unchanged || unchanged->position != Vec3{ 2, 0, 0 }) { return false; }",
            "runtime.reset(); if (owner.GetNumBodies() != 1 || exists(owner, retired.body)) { return false; }",
            "{ JPH::BodyLockRead survivor(owner.GetBodyLockInterface(), body);",
            "if (!survivor.SucceededAndIsInBroadPhase() || survivor.GetBody().GetUserData() != 10) { return false; } }",
            "fixture.ids[0] = body; return fixture.clear() && !exists(owner, body) && !exists(owner, retired.body) && steps.matches(1); }",
            "if (!advanced || !runtime->running() || !steps.matches(2) || !moved(world, owner, body, active->last_frame(), 2) ||",
            "!runtime->advance(0) || !steps.matches(2) ||",
            "runtime.reset(); return !exists(owner, body) && !owner.GetNumBodies() && steps.matches(2);",
        )
        failure = body.split(normalized("const bool advanced = runtime->advance(0);"))[1].split(
            normalized("expected.tick = 2;"))[0]
        self.assertNotIn(normalized("active->"), failure)
        self.assertNotIn(normalized("world."), failure)
        self.assertEqual(body.count(normalized("fixture.clear()")), 1)

    def check_participant(self, code):
        body = normalized(code)
        self.ordered(
            body,
            "if (!verified(world, std::nullopt)) { return false; }",
            "step.emplace(world, clock, units, owner, allocator, jobs);",
            "JPH::BodyLockRead lock(owner.GetBodyLockInterface(), binding.body);",
            "if (!lock.SucceededAndIsInBroadPhase()) { return false; }",
            "body.GetUserData() != root.id",
            "if (world.alive(binding.owner) || world.find(root.id) != Handle{}) { return false; }",
            "world.find(root.id) != binding.owner",
            "bool JoltParticipant::commit", "stopped = true;",
            "!verified(world, std::nullopt)) { return false; }",
            "step->run_and_commit(world, bindings)", "committed = tick; stopped = false;",
            "return step && !step->failed() && timer->begun() == committed && timer->completed() == committed;",
            "if (!barrier() || !verified(*bound, cell)) { return false; }",
            "bodies.RemoveBody(id); bodies.DestroyBody(id); --remaining;",
            "JPH::BodyLockRead lock(owner.GetBodyLockInterface(), id); if (lock.Succeeded()) { return false; }",
            "if (owner.GetNumBodies() != remaining) { return false; }",
            "return verified(*bound, std::nullopt);",
            "JoltParticipant::retire_removed", "frame.reset();",
            "stopped = true; if (!retire(cell)) { return false; } stopped = false;",
            "JoltParticipant::~JoltParticipant() { if (step && !stopped) { stopped = true;",
            "if (!retire(std::nullopt)) { return; }",
        )

    def verify_mutations(self, path, check, mutations):
        code = source(path)
        check(code)
        for original, replacement in mutations:
            with self.subTest(original=original):
                self.assertEqual(code.count(original), 1, original)
                changed = code.replace(original, replacement)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_transfer_and_independent_stale_bindings(self):
        self.verify_mutations(TRACE, self.check_transfer, (
            ("!source.retire_removed(west)", "false"),
            ("&runtime->clock() != identity", "false"),
            ("body == retired.body", "false"),
            ("JoltBinding{ retired.owner, body }", "JoltBinding{ current, body }"),
            ("JoltBinding{ current, retired.body }", "JoltBinding{ retired.owner, retired.body }"),
            ("rejected.bind(world, runtime->clock())", "false"),
            ("!steps.matches(0)", "false"),
        ))

    def test_abandoned_and_completed_shutdown(self):
        self.verify_mutations(TRACE, self.check_cleanup, (
            ("Destroy{ 11 }, Destroy{ 10 }", "Destroy{ 10 }"),
            ("runtime->clock().completed() != 1", "false"),
            ("survivor.GetBody().GetUserData() != 10", "false"),
            ("fixture.ids[0] = body;", "active->last_frame(); fixture.ids[0] = body;"),
            ("!exists(owner, retired.body) && steps.matches(1)", "steps.matches(1)"),
            ("!runtime->advance(0) || !steps.matches(2)", "false"),
            ("!owner.GetNumBodies() && steps.matches(2)", "steps.matches(2)"),
        ))

    def test_participant_retirement_guards(self):
        self.verify_mutations(PARTICIPANT, self.check_participant, (
            ("!barrier()", "false"),
            ("!lock.SucceededAndIsInBroadPhase()", "false"),
            ("bodies.DestroyBody(id);", "/* bodies.DestroyBody(id); */"),
            ("if (lock.Succeeded())", "if (false)"),
            ("owner.GetNumBodies() != remaining", "false"),
            ("if (step && !stopped)", "if (step)"),
        ))

    def test_counter_reads_real_listener_context(self):
        self.ordered(
            normalized(source(LISTENER)), "physics.AddStepListener(this);",
            "~Steps() override { physics.RemoveStepListener(this); }",
            "void OnStep(const JPH::PhysicsStepListenerContext &context) override { ++count;",
            "valid = valid && context.mPhysicsSystem == &physics.system() && context.mIsFirstStep &&",
            "context.mIsLastStep && context.mDeltaTime == 1.0f / 64;",
            "return valid && count == expected;",
        )


if __name__ == "__main__":
    unittest.main()
