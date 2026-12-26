"""Portable source and mutation controls for the native runtime behavior hook."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
ADVANCE = "bool WorldRuntime::advance("
TICK_LOOP = "while (const auto tick = timer->begin_tick())"
GRAPH = "if (!graph->run(*scene, *pool)) { stop(); return false; }"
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

        standalone = source("standalone.cpp")
        self.assertEqual(
            body(standalone, "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config)"),
            compact("return start_cooked(product, std::move(config), {});"),
        )
        require_order(
            body(standalone, "bool Standalone::start_cooked(const documents::CookedScene &product, RuntimeConfig config, PlayerOps ops)"),
            "if (!runtime.start(std::move(config))) { return false; }",
            "if (ops.bind)",
            "if (!attach_players(candidate, ops)) { stop(); return false; }",
            "catch (...) { stop(); return false; }",
            "cooked.emplace(std::move(candidate));",
        )

    def check_tick(self, runtime):
        advance = body(runtime, ADVANCE)
        loop = body(advance, TICK_LOOP)
        self.assertEqual(loop, compact(GRAPH + PRUNE + PHYSICS + BEHAVIOR + ACK))
        self.assertEqual(advance.count("behavior->tick()"), 1)
        self.assertEqual(advance.count("timer->complete_tick("), 1)
        require_order(
            advance,
            "if (!running() || (dispatch != DispatchState::Ready && dispatch != DispatchState::Started)) { return false; }",
            "dispatch = DispatchState::Started;",
            "if (!timer->advance(elapsed)) { return false; }",
            TICK_LOOP, "catch (...) { services.stop(); return false; }", "return true;",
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
            '[this] { pool.reset(); physics.reset(); behavior.reset(); } }',
        )
        self.assertEqual(runtime.count("behavior.reset();"), 1)

    def test_runtime_releases_batch_before_its_borrowed_services(self):
        self.reject_changes(source("world_runtime.cpp"), self.check_teardown, (
            ("release after clock",
             'timer.reset(); } }, { "scheduler", { "clock" }, [this] { return initialize_scheduler(); }, '
             '[this] { pool.reset(); physics.reset(); behavior.reset(); } }',
             'timer.reset(); behavior.reset(); } }, { "scheduler", { "clock" }, '
             '[this] { return initialize_scheduler(); }, [this] { pool.reset(); physics.reset(); } }'),
            ("release workers after the batch", "pool.reset(); physics.reset(); behavior.reset();",
             "behavior.reset(); pool.reset(); physics.reset();"),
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
