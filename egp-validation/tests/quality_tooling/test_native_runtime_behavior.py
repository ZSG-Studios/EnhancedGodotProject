"""Portable source and mutation controls for the native runtime behavior hook."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
ADVANCE = "bool WorldRuntime::advance_impl("
TICK_LOOP = "while (const auto tick = timer->begin_tick())"
EPOCH = "const auto epoch = completion ? scene->epoch() : 0;"
GRAPH = """
    if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) {
        stop();
        return false;
    }
"""
PRUNE = "store->prune_stale(); if (tags) { tags->store().prune_stale(); }"
PHYSICS = """
    if (physics) {
        dispatch = DispatchState::Callback;
        if (!physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested) {
            services.stop();
            return false;
        }
        dispatch = DispatchState::Started;
    }
"""
BEHAVIOR = """
    if (behavior) {
        dispatch = DispatchState::Callback;
        if (!behavior->tick() || dispatch == DispatchState::StopRequested) {
            services.stop();
            return false;
        }
        dispatch = DispatchState::Started;
    }
"""
ACK = "if (!timer->complete_tick(tick)) { stop(); return false; }"
COMPLETION = """
    if (completion) {
        dispatch = DispatchState::Callback;
        if (!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
            services.stop();
            return false;
        }
        dispatch = DispatchState::Started;
    }
"""
OBSERVATION = """
    if (sink) {
        dispatch = DispatchState::Callback;
        if (!sink->observe(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
            services.stop();
            return false;
        }
        dispatch = DispatchState::Started;
    }
"""
CLEANUP = "pool.reset(); physics.reset(); behavior.reset(); completion.reset();"
COOKED_ARGUMENTS = "const documents::CookedScene &product, RuntimeConfig config"
COOKED_START = f"bool Standalone::start_cooked({COOKED_ARGUMENTS})"
COOKED_PRIVATE = (
    f"bool Standalone::start_cooked({COOKED_ARGUMENTS}, PlayerOps ops, "
    "const terrain::GeneratorBinding *destination)"
)
COOKED_DISPATCH = (
    "const bool started = destination ? runtime.start_bound(std::move(config), *destination) : "
    "runtime.start(std::move(config));"
)
WORLD_SELECTION = (
    "auto candidate = pending->binding ? std::make_unique<World>(*pending->binding) : std::make_unique<World>();"
)


def source(name):
    return compact((WORLD / name).read_text(encoding="utf-8"))


class NativeRuntimeBehaviorTests(unittest.TestCase):
    def reject_changes(self, original, check, changes):
        check(original)
        for label, old, new in changes:
            with self.subTest(mutation=label):
                before, after = compact(old), compact(new)
                self.assertEqual(original.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    check(original.replace(before, after, 1))

    def check_attachment(self, runtime):
        self.assertEqual(
            body(runtime, "bool WorldRuntime::attach_behavior("),
            compact("""
                if (!batch || !running() || behavior || dispatch != DispatchState::Ready ||
                        timer->begun() != timer->completed()) {
                    return false;
                }
                behavior = std::move(batch);
                return true;
            """),
        )

    def test_optional_batch_attaches_once_at_a_quiescent_boundary(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_attachment, (
            ("allow a second batch", "|| behavior ||", "||"),
            ("allow attachment after advance", "behavior || dispatch != DispatchState::Ready || timer->begun()",
             "behavior || timer->begun()"),
            ("allow an open tick", "behavior || dispatch != DispatchState::Ready || timer->begun() != timer->completed()",
             "behavior || dispatch != DispatchState::Ready"),
        ))
        runtime_header = source("world_runtime.h")
        require_order(
            runtime_header, "private:", "friend class Standalone;",
            "bool attach_behavior(std::unique_ptr<BehaviorBatch> batch);",
        )
        require_order(
            body(runtime_header, "class BehaviorBatch"),
            "virtual ~BehaviorBatch() = default;", "virtual bool tick() = 0;",
        )

    def check_cooked_start(self, standalone):
        self.assertEqual(
            body(standalone, COOKED_START),
            compact("return start_cooked(product, std::move(config), {});"),
        )
        cooked = body(standalone, COOKED_PRIVATE)
        require_order(
            cooked,
            "if (running() || !config.scene.empty() || !product.get()) { return false; }",
            "auto candidate = product;",
            "if (!found_root) { return false; }",
            "config.scene = data.scene;",
            COOKED_DISPATCH,
            "if (!started) { return false; }",
            "if (!live || !live->alive(live->find(node.id))) { stop(); return false; }",
            "if (ops.bind)",
            "if (!attach_players(candidate, ops)) { stop(); return false; }",
            "catch (...) { stop(); return false; }",
            "cooked.emplace(std::move(candidate));",
            "return true;",
        )
        self.assertEqual(cooked.count("runtime.start("), 1)
        self.assertEqual(cooked.count("runtime.start_bound("), 1)
        self.assertEqual(cooked.count("destination"), 2)
        for sequence_dependency in (
            'standalone_sequence.h', 'Standalone::start_sequences(', 'attach_sequences(',
            'start_cooked_with_sequences', 'capture_sequences(', 'BehaviorSequence', 'SequenceLimits',
        ):
            self.assertNotIn(sequence_dependency, standalone)

    def test_cooked_start_selects_one_runtime_route_before_attachment(self):
        self.reject_changes(source("standalone.cpp"), self.check_cooked_start, (
            ("drop the explicit binding", COOKED_DISPATCH, "const bool started = runtime.start(std::move(config));"),
            ("try plain startup after bound refusal", "if (!started) { return false; }",
             "if (!started && !runtime.start(std::move(config))) { return false; }"),
            ("ignore startup refusal", "if (!started) { return false; }", ""),
            ("select startup before populating the scene", "config.scene = data.scene;" + COOKED_DISPATCH,
             COOKED_DISPATCH + "config.scene = data.scene;"),
            ("retain the caller binding", "cooked.emplace(std::move(candidate));",
             "saved_binding = destination; cooked.emplace(std::move(candidate));"),
            ("link to the optional sequence implementation", "if (ops.bind)",
             "attach_sequences(limits); if (ops.bind)"),
            ("import optional sequence header", '#include "standalone.h"',
             '#include "standalone.h"\n#include "standalone_sequence.h"'),
        ))

        def check_header(header):
            public, separator, private = body(header, "class Standalone").partition("private:")
            self.assertEqual(separator, "private:")
            self.assertIn(compact(
                f"bool start_cooked({COOKED_ARGUMENTS}, PlayerOps ops, "
                "const terrain::GeneratorBinding *destination = nullptr);"
            ), private)
            self.assertNotIn("PlayerOpsops", public)
            self.assertEqual(
                body(public, "bool start_cooked_with_players("),
                compact("return start_cooked(product, std::move(config), { &Player::bind, &Player::tick });"),
            )
            self.assertNotIn('standalone_sequence.h', header)

        self.reject_changes(source("standalone.h"), check_header, (
            ("remove the plain default", "*destination = nullptr);", "*destination);"),
            ("import the optional header", "class Standalone", '#include "standalone_sequence.h"\nclass Standalone'),
        ))

    def check_runtime_start(self, runtime):
        self.assertEqual(
            body(runtime, "bool WorldRuntime::start(RuntimeConfig config)"),
            compact("return start_impl({ std::move(config), std::nullopt });"),
        )
        self.assertEqual(
            body(runtime, "bool WorldRuntime::start_bound(RuntimeConfig config, terrain::GeneratorBinding binding)"),
            compact("return start_impl({ std::move(config), std::move(binding) });"),
        )
        self.assertEqual(body(runtime, "bool WorldRuntime::start_impl(Startup startup)"), compact("""
            if (services.state() != Lifecycle::State::Ready) { return false; }
            pending.emplace(std::move(startup));
            const bool started = services.start();
            pending.reset();
            return started;
        """))
        self.assertEqual(body(runtime, "bool WorldRuntime::initialize_world()"), compact(WORLD_SELECTION + """
            if (!candidate->epoch() || !candidate->spawn_batch(pending->config.scene)) { return false; }
            scene = std::move(candidate);
            return true;
        """))
        for dependency in ("standalone_sequence.h", "BehaviorSequence", "attach_sequences("):
            self.assertNotIn(dependency, runtime)

    def test_runtime_uses_the_selected_world_path_once(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_runtime_start, (
            ("drop the binding in the typed entry", "std::move(config), std::move(binding)",
             "std::move(config), std::nullopt"),
            ("make legacy startup use a binding", "std::move(config), std::nullopt",
             "std::move(config), current_binding()"),
            ("publish a duplicate startup attempt", "pending.emplace(std::move(startup));",
             "pending.emplace(std::move(startup)); services.start();"),
            ("construct a plain World on the bound path", WORLD_SELECTION,
             "auto candidate = std::make_unique<World>();"),
            ("swallow startup refusal", "pending.reset(); return started;", "pending.reset(); return true;"),
        ))

    def check_tick(self, runtime):
        advance = body(runtime, ADVANCE)
        loop = body(advance, TICK_LOOP)
        self.assertEqual(loop, compact(GRAPH + PRUNE + PHYSICS + BEHAVIOR + ACK + COMPLETION + OBSERVATION))
        self.assertEqual(advance.count("behavior->tick()"), 1)
        self.assertEqual(advance.count("timer->begin_tick("), 1)
        self.assertEqual(advance.count("physics->commit("), 1)
        self.assertEqual(advance.count("timer->complete_tick("), 1)
        self.assertEqual(advance.count("completion->completed("), 1)
        self.assertEqual(advance.count("sink->observe("), 1)
        require_order(
            advance,
            "if (!running() || (dispatch != DispatchState::Ready && dispatch != DispatchState::Started)) { return false; }",
            "dispatch = DispatchState::Started;",
            "if (!timer->advance(elapsed)) { return false; }",
            EPOCH, TICK_LOOP, "catch (...) { services.stop(); return false; }", "return true;",
        )

    def test_behavior_runs_once_after_prerequisites_and_before_ack(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_tick, (
            ("before scheduler", GRAPH + PRUNE + PHYSICS + BEHAVIOR, BEHAVIOR + GRAPH + PRUNE + PHYSICS),
            ("before pruning", PRUNE + PHYSICS + BEHAVIOR, BEHAVIOR + PRUNE + PHYSICS),
            ("before physics", PHYSICS + BEHAVIOR, BEHAVIOR + PHYSICS),
            ("after acknowledgement", BEHAVIOR + ACK, ACK + BEHAVIOR),
            ("consume failed tick", BEHAVIOR, BEHAVIOR.replace("services.stop();", "timer->complete_tick(tick); services.stop();")),
            ("swallow thrown callback", "catch (...) { services.stop(); return false; }",
             "catch (...) { return true; }"),
            ("ignore requested stop", BEHAVIOR, BEHAVIOR.replace(" || dispatch == DispatchState::StopRequested", "")),
        ))

    def test_completion_is_opt_in_and_runs_once_after_each_acknowledgement(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_tick, (
            ("read epoch on default path", EPOCH, "const auto epoch = scene->epoch();"),
            ("omit the opted-in epoch fence", GRAPH, GRAPH.replace(" || (completion && scene->epoch() != epoch)", "")),
            ("apply epoch fence on default path", GRAPH, GRAPH.replace("completion && ", "")),
            ("poll before acknowledgement", ACK + COMPLETION, COMPLETION + ACK),
            ("dispatch after the batch", COMPLETION + OBSERVATION + "}", OBSERVATION + "}" + COMPLETION),
            ("dispatch twice", COMPLETION, COMPLETION + COMPLETION),
            ("call completion on default path", COMPLETION, COMPLETION.replace("if (completion)", "if (true)")),
            ("ignore the callback refusal", "!completion->completed(*scene, *timer, tick) ||", ""),
            ("ignore a completion stop request", COMPLETION,
             COMPLETION.replace(" || dispatch == DispatchState::StopRequested", "")),
            ("skip callback dispatch state", COMPLETION,
             COMPLETION.replace("dispatch = DispatchState::Callback;", "")),
        ))

    def test_observation_requires_acknowledgement_and_successful_completion(self):
        runtime = source("world_runtime.cpp")
        self.reject_changes(runtime, self.check_tick, (
            ("observe before acknowledgement", ACK + COMPLETION + OBSERVATION, OBSERVATION + ACK + COMPLETION),
            ("observe before optional completion", COMPLETION + OBSERVATION, OBSERVATION + COMPLETION),
            ("observe after batch", OBSERVATION + "}", "}" + OBSERVATION),
            ("observe without opted-in sink", OBSERVATION, OBSERVATION.replace("if (sink)", "if (true)")),
            ("ignore observer refusal", OBSERVATION,
             OBSERVATION.replace("!sink->observe(*scene, *timer, tick) ||", "")),
            ("ignore observer stop request", OBSERVATION,
             OBSERVATION.replace(" || dispatch == DispatchState::StopRequested", "")),
            ("observe on wrong clock", OBSERVATION, OBSERVATION.replace("*timer, tick", "other_clock, tick")),
            ("observe without callback state", OBSERVATION,
             OBSERVATION.replace("dispatch = DispatchState::Callback;", "")),
            ("observe twice", OBSERVATION, OBSERVATION + OBSERVATION),
            ("skip observation", OBSERVATION, ""),
        ))

    def test_default_runtime_owns_an_empty_optional_completion_slot(self):
        def verify(header):
            require_order(
                body(header, "class RuntimeCompletion"),
                "virtual ~RuntimeCompletion() = default;",
                "virtual bool bind(const World &, const FixedStep &) = 0;",
                "virtual bool completed(const World &, const FixedStep &, FixedStep::Count tick) = 0;",
            )
            public, separator, private = body(header, "class WorldRuntime").partition("private:")
            self.assertEqual(separator, "private:")
            self.assertNotIn("RuntimeCompletion", public)
            require_order(
                private, "friend class RuntimeTimers;",
                "std::unique_ptr<FixedStep> timer;",
                "std::unique_ptr<RuntimeCompletion> completion;",
                "std::unique_ptr<PhysicsParticipant> physics;",
                "std::unique_ptr<BehaviorBatch> behavior;",
                "std::unique_ptr<Scheduler> pool;",
                "Lifecycle services;",
            )
            self.assertNotIn('#include"runtime_timers.h"', header)

        self.reject_changes(source("world_runtime.h"), verify, (
            ("create an eager participant", "std::unique_ptr<RuntimeCompletion> completion;",
             "std::unique_ptr<RuntimeCompletion> completion = make_completion();"),
            ("remove the owned completion slot",
             "std::unique_ptr<RuntimeCompletion> completion; std::unique_ptr<PhysicsParticipant> physics;",
             "std::unique_ptr<PhysicsParticipant> physics;"),
            ("import the concrete timer", "class RuntimeTimers; class Standalone;",
             '#include "runtime_timers.h" class RuntimeTimers; class Standalone;'),
        ))
        self.assertNotIn("completion", body(source("world_runtime.cpp"), "bool WorldRuntime::start("))

    def check_stop(self, runtime):
        self.assertEqual(
            body(runtime, "void WorldRuntime::stop()"),
            compact("""
                if (dispatch == DispatchState::Callback || dispatch == DispatchState::StopRequested) {
                    dispatch = DispatchState::StopRequested;
                    return;
                }
                services.stop();
            """),
        )

    def test_stop_waits_for_callback_return(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_stop, (
            ("unwind in a callback", "dispatch = DispatchState::StopRequested; return;",
             "dispatch = DispatchState::StopRequested; services.stop(); return;"),
        ))

    def check_teardown(self, runtime):
        require_order(
            runtime,
            '{ "world", { "schema" }, [this] { return initialize_world(); }, [this] { scene.reset(); } }',
            '{ "clock", { "graph" }, [this] { return initialize_clock(); }, [this] { timer.reset(); } }',
            '{ "scheduler", { "clock" }, [this] { return initialize_scheduler(); }, '
            f"[this] {{ {CLEANUP} }} }}",
        )
        self.assertEqual(runtime.count("behavior.reset();"), 1)
        self.assertEqual(runtime.count("completion.reset();"), 1)

    def test_runtime_releases_batch_before_its_borrowed_services(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_teardown, (
            ("release after clock",
             'timer.reset(); } }, { "scheduler", { "clock" }, [this] { return initialize_scheduler(); }, '
             f"[this] {{ {CLEANUP} }} }}",
             'timer.reset(); behavior.reset(); } }, { "scheduler", { "clock" }, '
             '[this] { return initialize_scheduler(); }, [this] { pool.reset(); physics.reset(); completion.reset(); } }'),
            ("release workers after the batch", CLEANUP,
             "behavior.reset(); pool.reset(); physics.reset(); completion.reset();"),
            ("release completion before behavior", CLEANUP,
             "pool.reset(); physics.reset(); completion.reset(); behavior.reset();"),
            ("omit explicit completion cleanup", CLEANUP,
             "pool.reset(); physics.reset(); behavior.reset();"),
        ))
        require_order(
            source("world_runtime.h"), "std::unique_ptr<BehaviorBatch> behavior;", "Lifecycle services;",
        )
        lifecycle = source("lifecycle.cpp")
        self.assertEqual(body(lifecycle, "Lifecycle::~Lifecycle()"), "stop();")
        require_order(body(lifecycle, "void Lifecycle::stop()"), "current == State::Running", "unwind(false);")
        require_order(
            body(lifecycle, "void Lifecycle::unwind("),
            "while (completed != 0)", "const std::size_t index = order[--completed];",
            "services[index].shutdown();",
        )

    def check_player_observer(self, standalone):
        players = body(standalone, "struct Standalone::Players final : BehaviorBatch")
        self.assertEqual(body(players, "~Players()"), "observer=nullptr;")
        require_order(
            body(players, "bool tick() override"),
            "switch (std::invoke(ops.step, *it->second))", "case BehaviorTick::Rejected: return false;",
            "case BehaviorTick::Retired: it = owners.erase(it); break;",
            "case BehaviorTick::Succeeded: ++it; break;", "return true;",
        )
        require_order(
            body(standalone, "bool Standalone::attach_players("),
            "auto batch = std::make_unique<Players>(players, ops);",
            "auto owner = ops.bind(*live, *clock, product, live->find(id), node->binding.key);",
            "if (!owner) { return false; }",
            "batch->owners.emplace(id, std::move(owner));", "const auto *view = batch.get();",
            "if (!runtime.attach_behavior(std::move(batch))) { return false; }",
            "players = view;", "return true;",
        )
        require_order(
            body(standalone, "std::optional<BehaviorObservation> Standalone::player("),
            "if (!running() || !players) { return std::nullopt; }", "players->owners.find(id)",
        )

    def test_standalone_observer_outlives_its_runtime_owned_batch(self):
        self.reject_changes(source("standalone.cpp"), self.check_player_observer, (
            ("leave dangling observer", "~Players() override { observer = nullptr; }", "~Players() override {}"),
            ("publish before attachment", "if (!runtime.attach_behavior(std::move(batch))) { return false; } players = view;",
             "players = view; if (!runtime.attach_behavior(std::move(batch))) { return false; }"),
        ))
        require_order(
            source("standalone.h"), "const Players *players = nullptr;",
            "std::optional<documents::CookedScene> cooked;", "WorldRuntime runtime;",
        )


if __name__ == "__main__":
    unittest.main()
