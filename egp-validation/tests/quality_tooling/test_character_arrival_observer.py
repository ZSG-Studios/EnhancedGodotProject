"""Portable source controls for the one-step CharacterArrival observer."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
ARRIVAL = WORLD / "character_arrival.cpp"
RUNTIME = WORLD / "runtime_restore.cpp"


class CharacterArrivalObserverTests(unittest.TestCase):
    def check(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_publish_job_records_actual_tick_input_in_preallocated_storage(self):
        def verify(source):
            stage = body(source, "bool CharacterReceiver::stage_arrival(")
            self.assertEqual(stage.count("declarations.push_back("), 1)
            require_order(stage, """
                auto *out = &arrival.observed;
                out->records.resize(image.records.size());
                auto publish = [clock, out](const Snapshot &view) {
                    const TickInput input{ clock->begun(), clock->duration(), view };
                    ++out->count;
                    if (input.snapshot.size() == out->records.size()) {
                        std::copy(input.snapshot.begin(), input.snapshot.end(), out->records.begin());
                        out->tick = input.tick;
                        out->delta = input.delta;
                    }
                    return Commands{};
                };
                std::vector<SystemDeclaration> declarations;
                declarations.push_back({ { egp::Phase::Publish, 1, std::move(publish) },
                    { parent_type_id, local_position_type_id }, {}, {} });
                next.graph = std::make_unique<SystemGraph>(types, std::move(declarations));
                if (next.graph->status() != GraphStatus::Ready || !world.alive(actor.handle) ||
                    arrival.destination->revision() != arrival.revision) { return false; }
            """)

        self.check(ARRIVAL, verify,
                   ("out->records.resize(image.records.size());", ""),
                   ("clock->begun(), clock->duration(), view", "clock->completed(), clock->duration(), view"),
                   ("clock->begun(), clock->duration(), view", "clock->begun(), 0, view"),
                   ("++out->count;", "out->count = 1;"),
                   ("input.snapshot.size() == out->records.size()", "true"),
                   ("input.snapshot.end(), out->records.begin()", "input.snapshot.begin(), out->records.begin()"),
                   ("out->tick = input.tick;", "out->tick = 1;"),
                   ("out->delta = input.delta;", "out->delta = 0;"),
                   ("egp::Phase::Publish, 1", "egp::Phase::Prepare, 1"),
                   ("next.graph = std::make_unique<SystemGraph>(types, std::move(declarations));",
                    "declarations.push_back(declarations.front()); next.graph = std::make_unique<SystemGraph>(types, std::move(declarations));"),
                   ("|| !world.alive(actor.handle) ||", "||"))

    def test_role_and_views_require_current_revision_and_live_actor(self):
        def verify(source):
            require_order(body(source, "bool mapped("), """
                const auto &roles = draft.scene().roles;
                if (!roles || actor.role.role != documents::SceneNodeRole::behavior_player ||
                    draft.activation_snapshot() != image.records || image.tags || !image.retired_ids.empty()) {
                    return false;
                }
                const auto selected = documents::capture_authoring_reference(draft, actor.role.key);
                if (!selected || selected->id != actor.id || !actor.role.behavior_tree ||
                    std::none_of(roles->nodes.begin(), roles->nodes.end(), [&](const documents::SceneNodeBinding &node) {
                        return !(node.key < actor.role.key) && !(actor.role.key < node.key) && node.role == actor.role.role &&
                            node.identity == actor.role.identity && node.behavior_tree == actor.role.behavior_tree;
                    }) ||
                    std::none_of(roles->trees.begin(), roles->trees.end(), [&](const documents::SceneTree &tree) {
                        return tree.identity == *actor.role.behavior_tree && tree.root_task == actor.task;
                    })) { return false; }
            """)
            views = {
                "bool CharacterArrival::current()":
                    "return (!attempted || complete) && destination->revision() == revision && runtime->running();",
                "CharacterArrival::actor()":
                    "if (!alive(binding.handle)) { return std::nullopt; } return binding;",
                "CharacterArrival::capture()":
                    "return current() ? runtime->capture() : std::nullopt;",
                "CharacterArrival::find(":
                    "return current() ? runtime->world()->find(id) : Handle{};",
                "CharacterArrival::alive(":
                    "return current() && runtime->world()->alive(handle);",
                "CharacterArrival::rows(":
                    "return current() ? runtime->components()->snapshot(type) : std::vector<ComponentRow>{};",
            }
            for signature, expected in views.items():
                self.assertEqual(body(source, signature), compact(expected))

        self.check(ARRIVAL, verify,
                   ("actor.role.role != documents::SceneNodeRole::behavior_player || ", ""),
                   ("selected->id != actor.id || ", ""),
                   ("node.identity == actor.role.identity && ", ""),
                   ("&& tree.root_task == actor.task", ""),
                   ("destination->revision() == revision && runtime->running()", "runtime->running()"),
                   ("(!attempted || complete) && ", ""),
                   ("if (!alive(binding.handle)) { return std::nullopt; }", ""),
                   ("current() && runtime->world()->alive(handle)", "runtime->world()->alive(handle)"))

    def test_one_admitted_advance_requires_all_observations_before_exposing_result(self):
        def verify(source):
            self.assertEqual(body(source, "bool CharacterArrival::step_one()"), compact("""
                if (attempted || !current()) { return false; }
                attempted = true;
                const auto &clock = runtime->clock();
                const auto expected = clock.completed() + 1;
                complete = runtime->advance(clock.duration()) && observed.count == 1 && observed.tick == expected &&
                    observed.delta == clock.duration() && clock.completed() == expected &&
                    clock.begun() == expected && clock.scheduled() == expected && !clock.remainder();
                return complete;
            """))
            self.assertEqual(body(source, "CharacterArrival::observation()"), compact("""
                if (!complete || !current()) { return std::nullopt; }
                return observed;
            """))

        self.check(ARRIVAL, verify,
                   ("attempted || !current()", "!current()"),
                   ("attempted || !current()", "attempted"),
                   ("attempted = true;", ""),
                   ("runtime->advance(clock.duration()) && ", ""),
                   ("runtime->advance(clock.duration()) && observed.count",
                    "runtime->advance(clock.duration()) && runtime->advance(clock.duration()) && observed.count"),
                   ("observed.count == 1", "observed.count >= 1"),
                   ("observed.tick == expected && ", ""),
                   ("observed.delta == clock.duration() && ", ""),
                   ("clock.completed() == expected && ", ""),
                   ("clock.begun() == expected && ", ""),
                   ("clock.scheduled() == expected && ", ""),
                   ("&& !clock.remainder()", ""),
                   ("if (!complete || !current()) { return std::nullopt; }", ""),
                   ("!complete || !current()", "!complete"))

    def test_runtime_failed_dispatch_does_not_report_a_successful_advance(self):
        def verify(source):
            require_order(body(source, "bool RestoredRuntime::advance("),
                          "if (!timer->advance(elapsed)) { return false; }",
                          "while (const auto tick = timer->begin_tick()) {", """
                if (!graph->run(scene.world(), *pool) || (completion && scene.world().epoch() != epoch)) {
                    fail();
                    return false;
                }
            """, "if (!timer->complete_tick(tick)) { fail(); return false; }", "return true;")

        self.check(RUNTIME, verify,
                   ("if (!timer->advance(elapsed)) { return false; }", "timer->advance(elapsed);"),
                   ("if (!graph->run(scene.world(), *pool) || (completion && scene.world().epoch() != epoch)) { fail(); return false; }",
                    "graph->run(scene.world(), *pool);"),
                   ("if (!timer->complete_tick(tick)) { fail(); return false; }", "timer->complete_tick(tick);"))


if __name__ == "__main__":
    unittest.main()
