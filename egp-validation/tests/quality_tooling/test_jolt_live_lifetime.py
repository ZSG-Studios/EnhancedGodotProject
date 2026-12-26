"""Portable checks of the live fixture's C++ assertions. No native physics runs."""

import unittest

import test_native_world_graph as graph
from test_world_driver_contracts import tokens, without_comments


LIVE = graph.FIXTURES / "jolt_live_cases.h"


def compact(code):
    return " " + " ".join(tokens(code)) + " "


class JoltLiveLifetimeTests(unittest.TestCase):
    def ordered(self, body, *parts):
        start = 0
        for part in parts:
            fragment = compact(part)
            index = body.find(fragment, start)
            self.assertNotEqual(index, -1, f"missing or reordered: {part}")
            start = index + len(fragment) - 1

    def verify(self, check, mutations):
        code = graph.source(LIVE)

        def inspect(text):
            body = graph.NativeWorldGraphTests().function(without_comments(text), "exercise")
            check(compact(body))

        inspect(code)
        for before, after in mutations:
            with self.subTest(changed=before):
                self.assertEqual(code.count(before), 1, before)
                with self.assertRaises(AssertionError):
                    inspect(code.replace(before, after))

    def test_callable_propagates_exercise_result(self):
        code = without_comments(graph.source(LIVE))
        entry = graph.NativeWorldGraphTests().function(code, "run_jolt_live_cases")
        expected = tokens("return egp::native_world_test::jolt_step_cases::check("
                          "egp::native_world_test::jolt_live_cases::exercise<Fixture>(),")
        actual = tokens(entry)
        self.assertEqual(actual[:-3], expected)
        self.assertTrue(actual[-3].startswith('"'))
        self.assertEqual(actual[-2:], [")", ";"])

    def batch(self, body):
        self.assertEqual(body.count(compact("runtime.advance(")), 3)
        self.assertEqual(body.count(compact("steps.matches(2)")), 3)
        self.assertNotIn(compact("return true;"), body)
        self.assertNotIn(compact(".Update("), body)
        self.ordered(
            body,
            "Fixture fixture; auto &owner = fixture.physics;",
            "jolt_lifetime_cases::Steps steps(owner);",
            "jolt_restored_cases::Shutdown<Fixture> shutdown{ fixture };",
            "WorldRuntime runtime;",
            "config.workers = 2; config.duration = 10; config.max_ticks_per_batch = 2; config.scene = initial;",
            "if (!runtime.start(std::move(config))",
            "shutdown.id = jolt_restored_cases::add_root(owner);",
            "std::make_unique<JoltParticipant>(owner, fixture.scratch, fixture.jobs, 640,",
            "std::vector<JoltBinding>{ { root, shutdown.id } }",
            "if (!runtime.attach_physics(std::move(participant)) || !steps.matches(0) || active->last_frame() ||",
            "!runtime.advance(20) || !runtime.running() || !steps.matches(2) ||",
            "if (!runtime.advance(0) || !steps.matches(2) || inputs.size() != 2 ||",
            "!runtime.world() || runtime.world()->snapshot() != second) { return false; }",
        )

    def test_one_batch_two_steps_and_no_debt_step(self):
        self.verify(self.batch, (
            ("!steps.matches(0)", "false"),
            ("!runtime.advance(20)", "!runtime.advance(10)"),
            ("!runtime.running() || !steps.matches(2)", "!runtime.running()"),
            ("!runtime.advance(0)", "!runtime.advance(10)"),
            ("config.max_ticks_per_batch = 2", "config.max_ticks_per_batch = 1"),
            ("!runtime.advance(20)", "!runtime.advance(20) || !runtime.advance(20)"),
        ))

    def poses(self, body):
        self.ordered(
            body,
            "const Snapshot initial{ { 10, 0, { 2, 0, 0 } }, { 11, 10, { 0, 3, 0 } } };",
            "auto first = initial; first.front().local.x += 1.0 / 64;",
            "auto second = initial; second.front().local.x += 2.0 / 64;",
            "inputs.push_back(view);",
            "inputs != std::vector<Snapshot>{ initial, first } ||",
            "const auto *frame = active->last_frame();",
            "const auto body = jolt_step_cases::sample(owner.system(), shutdown.id);",
            "if (!world || !clock || clock->completed() != 2 || clock->begun() != 2 ||",
            "clock->outstanding() || clock->remainder() || owner.GetNumBodies() != 1 ||",
            "!body || body->position != second.front().local || body->velocity != Vec3{ 1, 0, 0 } ||",
            "!frame || frame->epoch != world->epoch() || frame->tick != 2 || frame->poses.size() != 1 ||",
            "frame->poses.front().id != 10 || frame->poses.front().position != body->position ||",
            "world->find(10) != root || world->find(11) != child || world->snapshot() != second ||",
            "world->world_position(child) != Vec3{ second.front().local.x, 3, 0 }) { return false; }",
        )

    def test_both_commits_have_independent_pose_checks(self):
        self.verify(self.poses, (
            ("{ initial, first }", "{ initial, initial }"),
            ("second.front().local.x += 2.0", "second.front().local.x += 1.0"),
            ("clock->completed() != 2", "false"),
            ("body->position != second.front().local", "false"),
            ("frame->tick != 2", "false"),
            ("frame->poses.front().position != body->position", "false"),
            ("world->snapshot() != second", "false"),
            ("world->world_position(child)", "world->world_position(root)"),
        ))

    def shutdown(self, body):
        self.ordered(
            body,
            "std::weak_ptr<int> graph; std::vector<std::weak_ptr<int>> workers;",
            "[&, token = std::make_shared<int>(0)](const Snapshot &view) {",
            "thread_local auto worker = std::make_shared<int>(0);",
            "graph = token; workers.emplace_back(worker); inputs.push_back(view);",
            "graph.expired() || workers.size() != 2 || workers[0].expired() || workers[1].expired()) { return false; }",
        )
        # Require an uninterrupted return chain. No fallback cleanup, extra
        # participant borrow or early success may replace the stop assertions.
        stop = compact("runtime.stop();")
        self.assertEqual(body.count(stop.rstrip()), 2)
        self.assertNotIn(compact("fixture.clear()"), body)
        self.assertEqual(body[body.index(stop):], compact("""
            runtime.stop();
            runtime.stop();
            return !runtime.running() && !runtime.world() && !runtime.clock() && !runtime.components() &&
                !runtime.registry() && !runtime.tag_state() && graph.expired() &&
                workers[0].expired() && workers[1].expired() && !runtime.advance(10) &&
                inputs.size() == 2 && steps.matches(2) && !owner.GetNumBodies() &&
                !jolt_restored_cases::exists(owner, shutdown.id);
        """))

    def test_worker_exit_retirement_and_post_stop_refusal(self):
        self.verify(self.shutdown, (
            ("thread_local auto worker", "auto worker"),
            ("workers.emplace_back(worker);", "workers.emplace_back(token);"),
            ("workers.size() != 2", "false"),
            ("&& graph.expired()", "&& true"),
            ("workers[0].expired() &&", "true &&"),
            ("workers[1].expired() &&", "true &&"),
            ("!runtime.advance(10)", "true"),
            ("inputs.size() == 2 && steps.matches(2)", "true"),
            ("!owner.GetNumBodies()", "true"),
            ("!jolt_restored_cases::exists(owner, shutdown.id)", "true"),
            ("return !runtime.running()", "fixture.clear(); return !runtime.running()"),
        ))


if __name__ == "__main__":
    unittest.main()
