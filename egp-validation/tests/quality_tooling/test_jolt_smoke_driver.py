"""Offline source controls for the real standalone Jolt smoke fixture."""

from pathlib import Path
import re
import unittest

from test_native_world_graph import source
from test_world_driver_contracts import tokens, without_comments


SMOKE = Path("egp-validation/tests/native_world/jolt_smoke.cpp")
STEP_CASES = SMOKE.with_name("jolt_step_cases.h")
LIFETIME = SMOKE.with_name("jolt_lifetime_cases.h")
RESTORED = SMOKE.with_name("jolt_restored_cases.h")
LIVE = SMOKE.with_name("jolt_live_cases.h")
ADAPTER = Path("egp-engine/core/egp_world/jolt_step.cpp")
OWNER = ADAPTER.with_suffix(".h")


class JoltSmokeDriverTests(unittest.TestCase):
    def block(self, code, signature):
        parts = tokens(without_comments(code))
        opener = tokens(signature) + ["{"]
        matches = [
            i + len(opener)
            for i in range(len(parts))
            if parts[i:i + len(opener)] == opener and (i == 0 or parts[i - 1] != "~")
        ]
        self.assertEqual(len(matches), 1, signature)
        start = matches[0]
        depth = 1
        for i in range(start, len(parts)):
            depth += (parts[i] == "{") - (parts[i] == "}")
            if depth == 0:
                return " " + " ".join(parts[start:i]) + " "
        self.fail(f"unterminated body for {signature}")

    def assert_ordered(self, body, *statements):
        end = 0
        for statement in statements:
            fragment = " " + " ".join(tokens(statement)) + " "
            start = body.find(fragment, end)
            self.assertNotEqual(start, -1, f"required ordered source: {statement}")
            end = start + len(fragment) - 1

    def assert_provider(self, code):
        self.assert_ordered(self.block(code, "Registration()"),
                            "JPH::Factory::sInstance = &factory;", "JPH::RegisterTypes();")
        self.assert_ordered(
            self.block(code, "struct Fixture"),
            "Layers layers;",
            "JPH::ObjectVsBroadPhaseLayerFilter broad_filter;",
            "JPH::ObjectLayerPairFilter pair_filter;",
            "JPH::TempAllocatorImpl scratch{ 10 * 1024 * 1024 };",
            "JPH::JobSystemSingleThreaded jobs{ JPH::cMaxPhysicsJobs };",
            "Contacts contacts;",
            "egp::JoltStepOwner physics{ 16, 0, 64, 32, layers, broad_filter, pair_filter };",
        )
        self.assert_ordered(self.block(code, "Fixture()"), "physics.SetContactListener(&contacts);")
        self.assertFalse({"PhysicsSystem", "Init", "Update"} & set(tokens(without_comments(code))))
        self.assert_ordered(self.block(code, "JPH::BodyID sphere(float x, float velocity)"),
                            "new JPH::SphereShape(0.5f)",
                            "body.mLinearVelocity = JPH::Vec3(velocity, 0, 0);",
                            "body.mLinearDamping = body.mAngularDamping = 0;",
                            "return physics.GetBodyInterface().CreateAndAddBody(body, JPH::EActivation::Activate);")
        self.assert_ordered(self.block(code, "bool free_motion()"),
                            "Fixture fixture;", "fixture.physics.SetGravity(JPH::Vec3::sZero());",
                            "fixture.ids[0] = fixture.sphere(-2, 0);",
                            "fixture.ids[1] = fixture.sphere(2, 1);",
                            "return run_jolt_step_cases(fixture.physics, fixture.scratch, fixture.jobs, "
                            "fixture.ids[0], fixture.ids[1]) && fixture.clear();")

    def assert_collision(self, code):
        body = self.block(code, "bool fall(Fixture &fixture)")
        self.assert_ordered(
            body,
            "fixture.ids[0] = bodies.CreateAndAddBody(floor, JPH::EActivation::DontActivate);",
            "fixture.ids[1] = fixture.sphere(0, 0);",
            "const auto &read_bodies = physics.system().GetBodyInterface();",
            "egp::JoltStep step(world, clock, 60, physics, fixture.scratch, fixture.jobs);",
            "for (egp::FixedStep::Count tick = 1; tick <= 120; ++tick)",
            "if (!clock.advance(1) || clock.begin_tick() != tick) { return false; }",
            "const auto frame = step.run_and_commit(world, mapping);",
            "world.world_position(owner) != frame->poses.front().position) { return false; }",
            "step.run_and_commit(world, mapping) || step.failed() || "
            "read_bodies.GetPosition(fixture.ids[1]).GetY() != y || "
            "read_bodies.GetLinearVelocity(fixture.ids[1]).GetY() != vy)) { return false; }",
            "tick == 60 && !fixture.contacts.touched",
            "tick == 120 && (std::abs(y - 0.5) > 0.05 || std::abs(vy) > 0.05)",
            "!clock.complete_tick(tick)) { return false; }",
        )
        self.assertEqual(body.count(" step . run_and_commit ("), 2, "one step and one deliberate retry site")

    def assert_cleanup(self, code):
        includes = re.findall(r'(?m)^#include "([^"]+)"', without_comments(code))
        self.assertEqual(includes, [header.name for header in (STEP_CASES, LIFETIME, RESTORED, LIVE)])
        self.assert_ordered(self.block(code, "bool clear()"),
                            "ids.rbegin()", "bodies.RemoveBody(*it);", "bodies.DestroyBody(*it);",
                            "if (lock.Succeeded()) { clean = false; }",
                            "*it = JPH::BodyID{};", "return clean && physics.GetNumBodies() == 0;")
        self.assert_ordered(self.block(code, "~Fixture()"), "physics.SetContactListener(nullptr);", "clear();")
        self.assert_ordered(self.block(code, "~Registration()"),
                            "JPH::UnregisterTypes();", "JPH::Factory::sInstance = nullptr;")
        expected = r"""
            if (!JPH::VerifyJoltVersionID() || JPH::Factory::sInstance != nullptr) {
                std::cerr << "jolt_smoke registration precondition failed\n";
                return 1;
            }
            JPH::RegisterDefaultAllocator();
            {
                Registration registration;
                const bool free_motion_passed = free_motion();
                if (!free_motion_passed) {
                    std::cerr << "jolt_smoke free motion failed\n";
                }
                bool collision_passed;
                {
                    Fixture collision;
                    collision_passed = fall(collision) && collision.clear();
                    if (!collision_passed) {
                        std::cerr << "jolt_smoke floor collision or cleanup failed\n";
                    }
                }
                const bool lifetime_passed = run_jolt_lifetime_cases<Fixture>();
                if (!lifetime_passed) {
                    std::cerr << "jolt_smoke lifetime failed\n";
                }
                const bool restored_passed = run_jolt_restored_cases<Fixture>();
                if (restored_passed) {
                    std::cout << "jolt_smoke restored passed\n";
                } else {
                    std::cerr << "jolt_smoke restored failed\n";
                }
                const bool live_passed = run_jolt_live_cases<Fixture>();
                if (live_passed) {
                    std::cout << "jolt_smoke live passed\n";
                } else {
                    std::cerr << "jolt_smoke live failed\n";
                }
                if (!free_motion_passed || !collision_passed || !lifetime_passed || !restored_passed || !live_passed) {
                    return 1;
                }
            }
            std::cout << "jolt_smoke passed\n";
            return 0;
        """
        self.assertEqual(self.block(code, "int main()"), " " + " ".join(tokens(expected)) + " ",
                         "smoke dispatch, teardown, markers and exit")

    def assert_exclusive_lifetime(self, code):
        listener = self.block(code, "class Steps final : public JPH::PhysicsStepListener")
        self.assert_ordered(listener, "JoltStepOwner &physics;", "physics.AddStepListener(this);",
                            "physics.RemoveStepListener(this);", "context.mPhysicsSystem == &physics.system()")
        attempt = self.block(
            code,
            "inline Outcome attempt(World &world, FixedStep &clock, JoltStep &step, Steps &steps, "
            "const JPH::PhysicsSystem &physics, JoltBinding current, const JoltBinding *retired, "
            "std::stop_token stop, JoltStep *rival = nullptr)",
        )
        self.assert_ordered(
            attempt,
            "if (stop.stop_requested()) { return Outcome::cancelled; }",
            "const auto tick = clock.begin_tick();",
            "if (rival) { if (!rival->failed() || rival->run(bindings) || rival->run_and_commit(world, bindings)",
            "!steps.matches(tick - 1)",
            "const auto frame = step.run_and_commit(world, bindings);",
            "!clock.complete_tick(tick) || clock.complete_tick(tick)",
        )
        self.assert_ordered(
            self.block(code, "bool run_jolt_lifetime_cases()"),
            "!check(abandoned_tick<Fixture>()",
            "Steps steps(physics);",
            "JoltStep step(world, clock, 640, physics, fixture.scratch, fixture.jobs);",
            "JoltStep refused(world, clock, 640, physics, fixture.scratch, fixture.jobs);",
            "!step.failed() && refused.failed()",
            "rival.emplace(world, clock, 640, physics, fixture.scratch, fixture.jobs);",
            "rival->failed() && !step.failed()",
            "attempt(world, clock, step, steps, physics.system(), first, nullptr, {}, &*rival)",
            "clock.completed() == 1",
            "rival.reset();",
            "clock.pause();",
            "clock.resume();",
            "attempt(world, clock, step, steps, physics.system(), second, &first, {})",
            "fixture.clear() && steps.matches(2) && clock.completed() == 2",
        )
        self.assert_ordered(
            self.block(code, "bool abandoned_tick()"),
            "step.run_and_commit(world, bindings)",
            "clock.completed() != 0",
            "auto matched = FixedStep::from_completed(10, 1, 1);",
            "JoltStep refused(world, *matched, 640, physics, fixture.scratch, fixture.jobs);",
            "if (!refused.failed()",
            "refused.run(bindings) || refused.run_and_commit(world, bindings) || !refused.failed()",
        )

    def test_exclusive_owner_lifetime_source(self):
        owner = self.block(source(OWNER), "class JoltStepOwner final")
        self.assert_ordered(
            owner, "friend class JoltStep;", "JPH::PhysicsSystem physics;",
            "public :", "const JPH::PhysicsSystem &system() const & { return physics; }",
            "const JPH::PhysicsSystem &system() const && = delete;",
        )
        self.assertEqual(owner.count(" system ("), 2, "no extra mutable system accessor")
        adapter = source(ADAPTER)
        self.assert_ordered(
            self.block(
                adapter,
                "JoltStepOwner::JoltStepOwner(JPH::uint max_bodies, JPH::uint body_mutexes, "
                "JPH::uint max_pairs, JPH::uint max_contacts, JPH::BroadPhaseLayerInterface &layers, "
                "JPH::ObjectVsBroadPhaseLayerFilter &broad_filter, JPH::ObjectLayerPairFilter &pair_filter)",
            ),
            "physics.Init(max_bodies, body_mutexes, max_pairs, max_contacts, layers, broad_filter, pair_filter);",
        )
        self.assert_ordered(
            self.block(adapter, "JoltStep::~JoltStep()"),
            "if (!admitted) { return; }",
            "if (clock.begun() != clock.completed() || clock.completed() != *owner.claimed_tick)",
            "owner.faulted = true;",
            "owner.active.clear(std::memory_order_release);",
        )
        self.assert_exclusive_lifetime(source(LIFETIME))

    def test_real_provider_and_cleanup_source(self):
        code = source(SMOKE)
        self.assert_provider(code)
        self.assert_cleanup(code)

    def test_bounded_step_and_commit_source(self):
        self.assert_collision(source(SMOKE))
        cases = without_comments(source(STEP_CASES))
        self.assert_ordered(
            " " + " ".join(tokens(cases)) + " ",
            "bool run_jolt_step_cases(egp::JoltStepOwner &physics, JPH::TempAllocator &allocator,"
            "JPH::JobSystem &jobs, JPH::BodyID rest_body, JPH::BodyID moving_body)",
            "sample(physics.system(), rest_body)",
            "egp::JoltStep step(world, clock, units_per_second, physics, allocator, jobs);",
            "!step.run_and_commit(world, duplicate_owner) && !step.failed()",
            "const auto frame = step.run_and_commit(world, bindings);",
            "clock.completed() == 0 && !step.run_and_commit(world, bindings) && "
            "!step.failed() && clock.complete_tick(1) && clock.completed() == 1",
        )
        adapter = self.block(
            source(ADAPTER),
            "std::optional<JoltFrame> JoltStep::step(std::span<const JoltBinding> bindings, World *target)",
        )
        self.assert_ordered(adapter, "if (failed()) { return std::nullopt; }",
                            "clock.completed() != last_tick", "tick <= last_tick", "return std::nullopt;",
                            "owner.claimed_tick = tick;", "owner.faulted = true;",
                            "owner.physics.Update(seconds, 1, &allocator, &jobs)",
                            "replace_physics_frame(*target, tick, owners, projection)", "owner.faulted = false;")
        self.assertEqual(adapter.count(" owner . physics . Update ("), 1, "one real solver update site")

    def test_source_controls_reject_bypassed_work_and_cleanup(self):
        code = source(SMOKE)
        for check, original, replacement in (
            (self.assert_provider, "egp::JoltStepOwner physics{ 16, 0, 64, 32, layers, broad_filter, pair_filter };",
             "// egp::JoltStepOwner physics{ 16, 0, 64, 32, layers, broad_filter, pair_filter };"),
            (self.assert_provider, "return run_jolt_step_cases(", "return true || run_jolt_step_cases("),
            (self.assert_collision, "clock.begin_tick() != tick", "false"),
            (self.assert_collision, "const auto frame = step.run_and_commit(world, mapping);", "const auto frame = cached;"),
            (self.assert_collision, "step.run_and_commit(world, mapping) || step.failed()", "step.failed()"),
            (self.assert_collision, "!clock.complete_tick(tick)", "false"),
            (self.assert_cleanup, "bodies.RemoveBody(*it);", "bodies.DestroyBody(*it);"),
            (self.assert_cleanup, "physics.SetContactListener(nullptr);", ""),
            (self.assert_cleanup, "JPH::UnregisterTypes();", "/* JPH::UnregisterTypes(); */"),
            (self.assert_cleanup, "fall(collision) && collision.clear()", "fall(collision)"),
            (self.assert_cleanup, "run_jolt_lifetime_cases<Fixture>()", "true"),
            (self.assert_cleanup, "if (!lifetime_passed)", "if (false)"),
        ):
            with self.subTest(altered=original):
                self.assertIn(original, code)
                with self.assertRaises(AssertionError):
                    check(code.replace(original, replacement, 1))


    def test_joined_smoke_rejects_skipped_restored_dispatch_or_result(self):
        code = source(SMOKE)
        self.assert_cleanup(code)
        call = "run_jolt_restored_cases<Fixture>()"
        lifetime = "run_jolt_lifetime_cases<Fixture>()"
        for before, after in (
            (f'#include "{RESTORED.name}"', ""),
            (call, "true"),
            (call, f"lifetime_passed && {call}"),
            (call, f"({call}, {call})"),
            (" || !restored_passed", ""),
            ("jolt_smoke restored failed", "jolt_smoke restored passed"),
        ):
            with self.subTest(altered=before):
                self.assertIn(before, code)
                with self.assertRaises(AssertionError):
                    self.assert_cleanup(code.replace(before, after, 1))

        swapped = code.replace(lifetime, "LIFETIME_CALL", 1).replace(call, lifetime, 1)
        swapped = swapped.replace("LIFETIME_CALL", call, 1)
        self.assertNotEqual(swapped, code)
        with self.assertRaises(AssertionError):
            self.assert_cleanup(swapped)

    def assert_restored_traces(self, code):
        expected = """
            using egp::native_world_test::jolt_restored_cases::exercise;
            using egp::native_world_test::jolt_step_cases::check;
            const bool serial = check(exercise<Fixture>(1, false), "restored Jolt handoff with one worker");
            const bool parallel = check(exercise<Fixture>(2, false), "restored Jolt handoff with two workers");
            const bool removed = check(exercise<Fixture>(2, true), "removed root must stop before the restored step");
            return serial && parallel && removed;
        """
        self.assertEqual(
            self.block(code, "template <class Fixture> bool run_jolt_restored_cases()"),
            " " + " ".join(tokens(expected)) + " ",
            "restored wrapper must evaluate all three traces independently and require every result",
        )

    def test_restored_traces_require_all_three_results(self):
        fixture = source(RESTORED)
        self.assert_restored_traces(fixture)
        for before, after in (
            ("exercise<Fixture>(2, true)", "true"),
            ("check(exercise<Fixture>(2, false)", "serial && check(exercise<Fixture>(2, false)"),
            ("serial && parallel && removed", "serial && parallel"),
        ):
            with self.subTest(altered=before):
                self.assertIn(before, fixture)
                with self.assertRaises(AssertionError):
                    self.assert_restored_traces(fixture.replace(before, after, 1))

    def test_smoke_rejects_missing_or_ignored_live_case(self):
        driver = source(SMOKE)
        self.assert_cleanup(driver)
        live = "run_jolt_live_cases<Fixture>()"
        restored = "run_jolt_restored_cases<Fixture>()"
        for before, after in (
            (f'#include "{LIVE.name}"', ""),
            (live, "true"),
            (live, f"restored_passed && {live}"),
            (live, f"({live}, {live})"),
            (" || !live_passed", ""),
            ("jolt_smoke live failed", "jolt_smoke live passed"),
        ):
            with self.subTest(altered=before, replacement=after):
                self.assertIn(before, driver)
                with self.assertRaises(AssertionError):
                    self.assert_cleanup(driver.replace(before, after, 1))

        reordered = driver.replace(restored, "RESTORED_CALL", 1).replace(live, restored, 1)
        reordered = reordered.replace("RESTORED_CALL", live, 1)
        self.assertNotEqual(reordered, driver)
        with self.assertRaises(AssertionError):
            self.assert_cleanup(reordered)

    def test_live_wrapper_returns_the_real_fixture_result(self):
        live = source(LIVE)
        expected = """
            return egp::native_world_test::jolt_step_cases::check(
                egp::native_world_test::jolt_live_cases::exercise<Fixture>(), "live Jolt two-tick batch and shutdown");
        """
        self.assertEqual(
            self.block(live, "template <class Fixture> bool run_jolt_live_cases()"),
            " " + " ".join(tokens(expected)) + " ",
        )

    def test_source_controls_reject_bypassed_duplicate_admission_checks(self):
        cases = source(LIFETIME)
        for before, after in (
            ("!step.failed() && refused.failed()", "!step.failed()"),
            ("rival->failed() && !step.failed()", "!step.failed()"),
            ("rival->run(bindings) || rival->run_and_commit(world, bindings)", "false"),
        ):
            with self.subTest(altered=before):
                self.assertIn(before, cases)
                with self.assertRaises(AssertionError):
                    self.assert_exclusive_lifetime(cases.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
