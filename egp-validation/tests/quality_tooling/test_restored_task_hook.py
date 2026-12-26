"""Portable source checks for the private restored-runtime behavior slot."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
HEADER = WORLD / "runtime_restore.h"
IMPLEMENTATION = WORLD / "runtime_restore.cpp"


class RestoredTaskHookTests(unittest.TestCase):
    def check_mutations(self, path, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(path=path.name, mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_only_the_trusted_installer_can_pass_an_owned_batch(self):
        def verify(source):
            definition = body(source, "class RestoredRuntime")
            public, separator, private = definition.partition("private:")
            self.assertEqual(separator, "private:")
            self.assertTrue(public.startswith("public:"))
            self.assertEqual(public.count("public:"), 1)
            self.assertNotRegex(public, r"attach_behavior|BehaviorBatch|RestoredSequence|CheckpointScene|Scheduler")
            self.assertNotRegex(private, r"public:|protected:")
            self.assertEqual(private.count("friendclass"), 1)
            require_order(
                private,
                "friend class RestoredSequence;",
                "[[nodiscard]] bool attach_behavior(std::unique_ptr<BehaviorBatch> batch);",
                "std::unique_ptr<BehaviorBatch> behavior;",
            )
            for signature, expected in (
                ("const FixedStep &clock() const", "return *timer;"),
                ("const World *world() const", "return running() ? &scene.world() : nullptr;"),
                ("const ComponentStore *components() const", "return running() ? &scene.components() : nullptr;"),
                ("const SparseTags *tags() const", "return running() ? scene.tags() : nullptr;"),
            ):
                self.assertEqual(body(public, signature), compact(expected))
            self.assertNotRegex(public, r"(?<!const)(?:World|FixedStep|ComponentStore|SparseTags)[*&]")
            self.assertNotRegex(source, r'#include"(?:(?:restored_)?sequence|behavior_sequence|behavior_player)')

        self.check_mutations(
            HEADER, verify,
            ("private:", "public:"),
            ("friend class RestoredSequence;", "friend class Standalone;"),
            ("friend class RestoredSequence;", "friend class RestoredSequence; friend class Standalone;"),
            ("bool attach_behavior(std::unique_ptr<BehaviorBatch> batch);",
             "bool attach_behavior(BehaviorBatch &batch);"),
            ("std::unique_ptr<BehaviorBatch> behavior;", "std::shared_ptr<BehaviorBatch> behavior;"),
            ("[[nodiscard]] bool advance(FixedStep::Count elapsed);",
             "[[nodiscard]] bool advance(FixedStep::Count elapsed); BehaviorBatch *batch() const;"),
            ("const FixedStep &clock() const", "FixedStep &clock() const"),
            ("const World *world() const", "World *world() const"),
            ("return running() ? &scene.world() : nullptr;", "return &scene.world();"),
            ("[[nodiscard]] bool advance(FixedStep::Count elapsed);",
             "[[nodiscard]] bool advance(FixedStep::Count elapsed); World *mutable_world();"),
            ('#include "world_runtime.h"', '#include "world_runtime.h"\n#include "behavior_sequence_state.h"'),
        )

    def test_attachment_requires_restored_services_and_a_single_ready_install(self):
        def verify(source):
            require_order(
                body(source, "std::unique_ptr<RestoredRuntime> RestoredRuntime::create("),
                "if (!runtime->scene.restore(saved, clock->completed())) { return nullptr; }",
                "const FixedStep *source = clock.get();",
                "runtime->graph = std::make_unique<SystemGraph>(registry, std::move(declarations));",
                "if (runtime->graph->status() != GraphStatus::Ready) { return nullptr; }",
                "runtime->pool = std::make_unique<Scheduler>(workers);",
                "if (runtime->pool->started() != workers || runtime->pool->joined() != 0) { return nullptr; }",
                "runtime->timer = std::move(clock); return runtime;",
            )
            self.assertEqual(body(source, "bool RestoredRuntime::attach_behavior("), compact("""
                if (!batch || !running() || behavior || dispatch != DispatchState::Ready ||
                    timer->begun() != timer->completed()) { return false; }
                behavior = std::move(batch);
                return true;
            """))
            advance = body(source, "bool RestoredRuntime::advance(")
            self.assertTrue(advance.startswith(compact("""
                if (!running() || dispatch == DispatchState::Binding) { return false; }
                dispatch = DispatchState::Started;
                if (!timer->advance(elapsed)) { return false; }
            """)))

        self.check_mutations(
            IMPLEMENTATION, verify,
            ("if (!runtime->scene.restore(saved, clock->completed())) { return nullptr; }", ""),
            ("runtime->timer = std::move(clock); return runtime;", "return runtime;"),
            ("if (!batch || !running() || behavior", "if (!running() || behavior"),
            ("if (!batch || !running() || behavior", "if (!batch || behavior"),
            ("|| behavior || dispatch != DispatchState::Ready", "|| dispatch != DispatchState::Ready"),
            ("!batch || !running() || behavior || dispatch != DispatchState::Ready",
             "!batch || !running() || behavior || dispatch == DispatchState::Binding"),
            ("dispatch != DispatchState::Ready || timer->begun() != timer->completed()) { return false; } behavior =",
             "dispatch != DispatchState::Ready) { return false; } behavior ="),
            ("behavior = std::move(batch); return true;", "behavior = std::move(batch); return false;"),
            ("dispatch = DispatchState::Started; if (!timer->advance(elapsed)) { return false; }",
             "if (!timer->advance(elapsed)) { return false; } dispatch = DispatchState::Started;"),
        )

    def test_dispatch_happens_only_after_restored_barriers_and_before_acknowledgment(self):
        def verify(source):
            advance = body(source, "bool RestoredRuntime::advance(")
            self.assertEqual(source.count("behavior->tick()"), 1)
            require_order(
                advance,
                """while (const auto tick = timer->begin_tick()) {
                    if (!graph->run(scene.world(), *pool)) { fail(); return false; }
                    scene.components().prune_stale();
                    if (auto *tags = scene.tags()) { tags->prune_stale(); }
                    if (physics && !physics->commit(scene.world(), tick)) { fail(); return false; }
                    if (behavior && !behavior->tick()) { fail(); return false; }
                    if (!timer->complete_tick(tick)) { fail(); return false; }
                }""",
                "} catch (...) { fail(); return false; }",
                "return true;",
            )

        self.check_mutations(
            IMPLEMENTATION, verify,
            ("if (!graph->run(scene.world(), *pool)) { fail(); return false; }", ""),
            ("tags->prune_stale();", ""),
            ("if (physics && !physics->commit(scene.world(), tick)) { fail(); return false; }", ""),
            ("if (behavior && !behavior->tick()) { fail(); return false; }", ""),
            ("if (behavior && !behavior->tick()) { fail(); return false; }",
             "if (behavior && !behavior->tick()) { return false; }"),
            ("if (behavior && !behavior->tick()) { fail(); return false; } if (!timer->complete_tick(tick)) { fail(); return false; }",
             "if (!timer->complete_tick(tick)) { fail(); return false; } if (behavior && !behavior->tick()) { fail(); return false; }"),
            ("} catch (...) { fail(); return false; }", "} catch (...) { return true; }"),
        )

    def test_teardown_joins_scheduler_before_batch_destruction_with_live_world(self):
        def verify_layout(source):
            require_order(
                body(source, "class RestoredRuntime"),
                """std::unique_ptr<FixedStep> timer;
                mutable CheckpointScene scene;
                std::unique_ptr<SystemGraph> graph;
                std::unique_ptr<BehaviorBatch> behavior;
                std::unique_ptr<PhysicsParticipant> physics;
                std::unique_ptr<Scheduler> pool;""",
            )

        self.check_mutations(
            HEADER, verify_layout,
            ("std::unique_ptr<PhysicsParticipant> physics; std::unique_ptr<Scheduler> pool;",
             "std::unique_ptr<Scheduler> pool; std::unique_ptr<PhysicsParticipant> physics;"),
            ("mutable CheckpointScene scene; std::unique_ptr<SystemGraph> graph; std::unique_ptr<BehaviorBatch> behavior;",
             "std::unique_ptr<BehaviorBatch> behavior; mutable CheckpointScene scene; std::unique_ptr<SystemGraph> graph;"),
        )

        def verify_failure(source):
            self.assertEqual(body(source, "void RestoredRuntime::fail()"), compact("""
                pool.reset(); physics.reset(); behavior.reset();
            """))
            self.assertEqual(body(source, "std::optional<WorldCheckpoint> RestoredRuntime::capture()"), compact("""
                if (!running() || timer->begun() != timer->completed()) { return std::nullopt; }
                return scene.capture(timer->completed());
            """))

        self.check_mutations(
            IMPLEMENTATION, verify_failure,
            ("pool.reset(); physics.reset(); behavior.reset();", "behavior.reset(); pool.reset(); physics.reset();"),
            ("behavior.reset();", ""),
            ("pool.reset();", ""),
            ("physics.reset(); behavior.reset();", "physics.reset(); timer.reset(); behavior.reset();"),
            ("if (!running() || timer->begun() != timer->completed()) { return std::nullopt; }",
             "if (timer->begun() != timer->completed()) { return std::nullopt; }"),
        )


if __name__ == "__main__":
    unittest.main()
