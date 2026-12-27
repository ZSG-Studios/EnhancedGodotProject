"""Portable source checks for the private restored-runtime participants."""

from pathlib import Path
import re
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
            self.assertNotRegex(public, r"attach_behavior|BehaviorBatch|RestoredSequence|CheckpointScene|Scheduler|"
                                r"RuntimeCompletion|RuntimeTimers|CharacterReceiver|create_impl|completion|(?<!\w)friend")
            self.assertNotRegex(private, r"public:|protected:")
            self.assertEqual(
                re.findall(r"(?<!\w)friend[^;{]*(?:;|\{)", private),
                ["friendclassRestoredSequence;", "friendclassRuntimeTimers;", "friendclassCharacterReceiver;"],
            )
            require_order(
                private,
                "friend class RestoredSequence;",
                "friend class RuntimeTimers;",
                "friend class CharacterReceiver;",
                """[[nodiscard]] static std::unique_ptr<RestoredRuntime> create_impl(TypeRegistry &registry,
                    const WorldCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
                    std::vector<TickSystem> systems, std::optional<TagPolicy> policy,
                    std::unique_ptr<RuntimeCompletion> participant);""",
                "[[nodiscard]] bool attach_behavior(std::unique_ptr<BehaviorBatch> batch);",
                "std::unique_ptr<RuntimeCompletion> completion;",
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
            self.assertNotRegex(source, r'#include"(?:(?:restored_)?sequence|behavior_sequence|behavior_player|runtime_timers|timers)')

        self.check_mutations(
            HEADER, verify,
            ("private:", "public:"),
            ("friend class RestoredSequence;", "friend class Standalone;"),
            ("friend class RuntimeTimers;", "friend class Standalone;"),
            ("friend class CharacterReceiver;", ""),
            ("friend class CharacterReceiver;", "friend class Standalone;"),
            ("friend class CharacterReceiver;", "friend class CharacterReceiver; friend struct Standalone;"),
            ("friend class CharacterReceiver;", "friend class CharacterReceiver; friend void escape(RestoredRuntime &);"),
            ("private: friend class RestoredSequence; friend class RuntimeTimers; friend class CharacterReceiver;",
             "friend class CharacterReceiver; private: friend class RestoredSequence; friend class RuntimeTimers;"),
            ("friend class RuntimeTimers; friend class CharacterReceiver;",
             "friend class CharacterReceiver; friend class RuntimeTimers;"),
            ("std::unique_ptr<RuntimeCompletion> participant);",
             "std::unique_ptr<RuntimeCompletion> participant); friend class CharacterReceiver;"),
            ("[[nodiscard]] bool advance(FixedStep::Count elapsed);",
             "[[nodiscard]] bool advance(FixedStep::Count elapsed); CharacterReceiver *receiver();"),
            ("std::unique_ptr<RuntimeCompletion> participant);", "RuntimeCompletion &participant);"),
            ("[[nodiscard]] bool advance(FixedStep::Count elapsed);",
             "[[nodiscard]] bool advance(FixedStep::Count elapsed); RuntimeCompletion *completion_slot();"),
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
            self.assertEqual(body(source, "RestoredRuntime::from_checkpoint("), compact("""
                auto clock = FixedStep::from_completed(duration, max_ticks_per_batch, saved.tick);
                return create(registry, saved, clock, workers, std::move(systems), std::move(policy));
            """))
            self.assertEqual(body(source, "RestoredRuntime::create("), compact("""
                return create_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), nullptr);
            """))
            self.assertNotRegex(source, r'#include"(?:(?:runtime_)?timers)|TimerQueue|RuntimeTimers::')
            factory = body(source, "RestoredRuntime::create_impl(")
            self.assertEqual(factory.count("std::move(clock)"), 1)
            require_order(
                factory,
                """if (!registry.frozen() || !clock || !clock->valid() || clock->begun() != clock->completed() ||
                    clock->completed() != saved.tick || !workers || systems.size() > SystemGraph::max_systems ||
                    saved.tags.has_value() != policy.has_value()) { return nullptr; }""",
                "if (!runtime->scene.restore(saved, clock->completed())) { return nullptr; }",
                """if (participant) {
                    runtime->completion = std::move(participant);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                    try {
#endif
                    if (!runtime->completion->bind(runtime->scene.world(), *clock)) { return nullptr; }
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
                    } catch (...) { return nullptr; }
#endif
                }""",
                "const FixedStep *source = clock.get();",
                """auto produce = [source, callback = std::move(system.produce)](const Snapshot &view) {
                    return callback(TickInput{ source->begun(), source->duration(), view });
                };""",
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
                if (!running() || dispatch == DispatchState::Binding || dispatch == DispatchState::Completing) {
                    return false;
                }
                dispatch = DispatchState::Started;
                if (!timer->advance(elapsed)) { return false; }
            """)))

        self.check_mutations(
            IMPLEMENTATION, verify,
            ("if (!runtime->scene.restore(saved, clock->completed())) { return nullptr; }", ""),
            ("runtime->timer = std::move(clock); return runtime;", "return runtime;"),
            ("return create(registry, saved, clock, workers, std::move(systems), std::move(policy));",
             "return create_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), nullptr);"),
            ("std::move(policy), nullptr);", "std::move(policy), make_completion());"),
            ("return create_impl(registry, saved, clock, workers,",
             "return create_impl(registry, saved, other_clock, workers,"),
            ("if (participant) {", "if (participant) { runtime->timer = std::move(clock);"),
            ("if (participant) {", "{"),
            ("runtime->completion->bind(runtime->scene.world(), *clock)", "runtime->completion->bind(other, *clock)"),
            ("if (!runtime->completion->bind(runtime->scene.world(), *clock)) { return nullptr; }",
             "runtime->completion->bind(runtime->scene.world(), *clock);"),
            ("} catch (...) { return nullptr; }", "} catch (...) {}"),
            ("const FixedStep *source = clock.get();", "const FixedStep *source = runtime->timer.get();"),
            ("|| dispatch == DispatchState::Completing", ""),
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

    def test_dispatch_keeps_behavior_before_ack_and_completion_after_ack(self):
        def verify(source):
            advance = body(source, "bool RestoredRuntime::advance(")
            self.assertEqual(source.count("behavior->tick()"), 1)
            self.assertEqual(source.count("completion->completed("), 1)
            require_order(
                advance,
                """const auto epoch = completion ? scene.world().epoch() : 0;
                while (const auto tick = timer->begin_tick()) {
                    if (!graph->run(scene.world(), *pool) || (completion && scene.world().epoch() != epoch)) {
                        fail(); return false;
                    }
                    scene.components().prune_stale();
                    if (auto *tags = scene.tags()) { tags->prune_stale(); }
                    if (physics && !physics->commit(scene.world(), tick)) { fail(); return false; }
                    if (behavior && !behavior->tick()) { fail(); return false; }
                    if (!timer->complete_tick(tick)) { fail(); return false; }
                    if (completion) {
                        dispatch = DispatchState::Completing;
                        if (!completion->completed(scene.world(), *timer, tick)) { fail(); return false; }
                        dispatch = DispatchState::Started;
                    }
                }""",
                "} catch (...) { fail(); return false; }",
                "return true;",
            )

        self.check_mutations(
            IMPLEMENTATION, verify,
            ("!graph->run(scene.world(), *pool)", "false"),
            ("|| (completion && scene.world().epoch() != epoch)", ""),
            ("completion && scene.world().epoch() != epoch", "scene.world().epoch() != epoch"),
            ("if (completion) { dispatch = DispatchState::Completing;", "{ dispatch = DispatchState::Completing;"),
            ("dispatch = DispatchState::Completing;", ""),
            ("if (!completion->completed(scene.world(), *timer, tick)) { fail(); return false; }",
             "completion->completed(scene.world(), *timer, tick);"),
            ("""if (!timer->complete_tick(tick)) { fail(); return false; }
                if (completion) {
                    dispatch = DispatchState::Completing;
                    if (!completion->completed(scene.world(), *timer, tick)) { fail(); return false; }
                    dispatch = DispatchState::Started;
                }""",
             """if (completion) {
                    dispatch = DispatchState::Completing;
                    if (!completion->completed(scene.world(), *timer, tick)) { fail(); return false; }
                    dispatch = DispatchState::Started;
                }
                if (!timer->complete_tick(tick)) { fail(); return false; }"""),
            ("""if (completion) {
                    dispatch = DispatchState::Completing;
                    if (!completion->completed(scene.world(), *timer, tick)) { fail(); return false; }
                    dispatch = DispatchState::Started;
                }
            }""",
             """}
            if (completion) {
                dispatch = DispatchState::Completing;
                if (!completion->completed(scene.world(), *timer, timer->completed())) { fail(); return false; }
                dispatch = DispatchState::Started;
            }"""),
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
                std::unique_ptr<RuntimeCompletion> completion;
                std::unique_ptr<BehaviorBatch> behavior;
                std::unique_ptr<PhysicsParticipant> physics;
                std::unique_ptr<Scheduler> pool;""",
            )

        self.check_mutations(
            HEADER, verify_layout,
            ("std::unique_ptr<PhysicsParticipant> physics; std::unique_ptr<Scheduler> pool;",
             "std::unique_ptr<Scheduler> pool; std::unique_ptr<PhysicsParticipant> physics;"),
            ("""mutable CheckpointScene scene; std::unique_ptr<SystemGraph> graph;
                std::unique_ptr<RuntimeCompletion> completion; std::unique_ptr<BehaviorBatch> behavior;""",
             """std::unique_ptr<BehaviorBatch> behavior; mutable CheckpointScene scene;
                std::unique_ptr<SystemGraph> graph; std::unique_ptr<RuntimeCompletion> completion;"""),
            ("std::unique_ptr<RuntimeCompletion> completion; std::unique_ptr<BehaviorBatch> behavior;",
             "std::unique_ptr<BehaviorBatch> behavior; std::unique_ptr<RuntimeCompletion> completion;"),
        )

        def verify_failure(source):
            self.assertEqual(body(source, "void RestoredRuntime::fail()"), compact("""
                pool.reset(); physics.reset(); behavior.reset(); completion.reset();
            """))
            self.assertEqual(body(source, "std::optional<WorldCheckpoint> RestoredRuntime::capture()"), compact("""
                if (!running() || timer->begun() != timer->completed()) { return std::nullopt; }
                return scene.capture(timer->completed());
            """))

        self.check_mutations(
            IMPLEMENTATION, verify_failure,
            ("pool.reset(); physics.reset(); behavior.reset();", "behavior.reset(); pool.reset(); physics.reset();"),
            ("behavior.reset();", ""),
            ("completion.reset();", ""),
            ("behavior.reset(); completion.reset();", "completion.reset(); behavior.reset();"),
            ("pool.reset();", ""),
            ("physics.reset(); behavior.reset();", "physics.reset(); timer.reset(); behavior.reset();"),
            ("if (!running() || timer->begun() != timer->completed()) { return std::nullopt; }",
             "if (timer->begun() != timer->completed()) { return std::nullopt; }"),
        )


if __name__ == "__main__":
    unittest.main()
