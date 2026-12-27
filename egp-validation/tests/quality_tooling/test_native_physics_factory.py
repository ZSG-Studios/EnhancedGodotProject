"""Source contracts for the neutral Standalone and DedicatedRuntime factory routes."""

import unittest

from test_native_world_graph import FIXTURES, WORLD, source
from test_world_driver_contracts import tokens, without_comments


def compact(code):
    return " ".join(tokens(without_comments(code)))


ARGS = "const documents::Draft &draft, const documents::Key &root, RuntimeConfig config"
FACTORY_ARGS = ARGS + ", const PhysicsFactory &make"
ELAPSED = "FixedStep::Count elapsed"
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


class NativePhysicsFactoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.standalone_header = source(WORLD / "standalone.h")
        cls.dedicated_header = source(WORLD / "dedicated_runtime.h")
        cls.standalone = source(WORLD / "standalone.cpp")
        cls.dedicated = source(WORLD / "dedicated_runtime.cpp")
        cls.runtime = source(WORLD / "world_runtime.cpp")
        cls.runtime_header = source(WORLD / "world_runtime.h")

    def body(self, code, signature):
        parts = tokens(without_comments(code))
        opener = tokens(signature) + ["{"]
        starts = [
            index + len(opener) for index in range(len(parts))
            if parts[index:index + len(opener)] == opener
        ]
        self.assertEqual(len(starts), 1, signature)
        depth = 1
        for end in range(starts[0], len(parts)):
            depth += (parts[end] == "{") - (parts[end] == "}")
            if depth == 0:
                return " ".join(parts[starts[0]:end])
        self.fail(f"Unterminated body for {signature}")

    def ordered(self, body, *fragments):
        cursor = 0
        for fragment in fragments:
            needle = compact(fragment)
            index = body.find(needle, cursor)
            self.assertGreaterEqual(index, 0, f"Missing ordered source: {fragment}")
            cursor = index + len(needle)

    def assert_standalone_start(self, code):
        legacy = self.body(code, f"Standalone::start({ARGS})")
        self.ordered(
            legacy,
            "if (running() || !config.scene.empty()) { return false; }",
            "const auto id = draft.id(root);",
            "const auto member = draft.member(*id);",
            "if (!member || member->placed_root != *id) { return false; }",
            "auto scene = draft.activation_snapshot();",
            "config.scene = std::move(*scene); return runtime.start(std::move(config));",
        )
        self.assertNotIn(compact("runtime.attach_physics("), legacy)
        required = self.body(code, f"Standalone::start_with_physics({FACTORY_ARGS})")
        self.ordered(
            required,
            "if (running()) { return false; }",
            "if (!make) { stop(); return false; }",
            "if (!start(draft, root, std::move(config))) { return false; }",
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND) try { #endif",
            "if (runtime.attach_physics(make(*runtime.world()))) { return true; }",
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND) } catch (...) { } #endif",
            "stop(); return false;",
        )
        self.assertEqual(required.count(compact("make(")), 1)
        self.assertEqual(required.count(compact("runtime.attach_physics(")), 1)
        for route in (legacy, required):
            self.assertNotIn(compact("advance("), route)

    def assert_dedicated_start(self, code):
        self.assertEqual(self.body(code, f"DedicatedRuntime::start({ARGS})"),
                         compact("return start_impl(draft, root, std::move(config), nullptr);"))
        self.assertEqual(self.body(code, f"DedicatedRuntime::start_with_physics({FACTORY_ARGS})"),
                         compact("return start_impl(draft, root, std::move(config), &make);"))
        start = self.body(code, f"DedicatedRuntime::start_impl({ARGS}, const PhysicsFactory *make)")
        self.ordered(
            start,
            "if (providers.state() != Lifecycle::State::Ready) { return false; }",
            "if (requested.load() || (make && !*make) || !providers.start()) { stop(); return false; }",
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND) try { #endif",
            "bool ready = false; if (!requested.load()) { if (make) {",
            "const PhysicsFactory guarded = [this, make](const World &world) -> std::unique_ptr<PhysicsParticipant> { "
            "if (requested.load()) { return nullptr; } auto candidate = (*make)(world); "
            "if (requested.load()) { return nullptr; } return candidate; };",
            "ready = session.start_with_physics(draft, root, std::move(config), guarded); "
            "} else { ready = session.start(draft, root, std::move(config)); } }",
            "if (ready && !requested.load()) { started = true; return true; }",
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND) } catch (...) { } #endif",
            "stop(); return false;",
        )
        self.assertEqual(start.count(compact("providers.start(")), 1)
        self.assertEqual(start.count(compact("(*make)(world)")), 1)
        self.assertNotIn(compact("advance("), start)

    def assert_single_tick_and_stop(self, standalone_header, dedicated, runtime):
        self.assertEqual(self.body(standalone_header, f"advance({ELAPSED})"),
                         compact("return runtime.advance(elapsed);"))
        self.assertEqual(self.body(standalone_header, f"advance_observed({ELAPSED}, CompletedTickSink &sink)"),
                         compact("return runtime.advance_observed(elapsed, sink);"))
        self.assertEqual(self.body(runtime, f"WorldRuntime::advance({ELAPSED})"),
                         compact("return advance_impl(elapsed, nullptr);"))
        self.assertEqual(self.body(runtime, f"WorldRuntime::advance_observed({ELAPSED}, CompletedTickSink &sink)"),
                         compact("return advance_impl(elapsed, &sink);"))
        self.assertEqual(self.body(standalone_header, "stop() noexcept"), compact("runtime.stop();"))
        self.assertEqual(self.body(dedicated, f"DedicatedRuntime::advance({ELAPSED})"), compact("""
            if (!running()) { return false; }
            if (requested.load()) { stop(); return false; }
            const bool advanced = session.advance(elapsed);
            if (!session.running()) { started = false; stop(); }
            else if (requested.load()) { stop(); }
            return advanced;
        """))
        self.assertEqual(self.body(dedicated, "DedicatedRuntime::stop() noexcept"),
                         compact("session.stop(); providers.stop();"))
        attach = self.body(runtime, "WorldRuntime::attach_physics(std::unique_ptr<PhysicsParticipant> participant)")
        self.ordered(
            attach,
            "if (!participant || !running() || physics || dispatch != DispatchState::Ready "
            "|| timer->begun() != timer->completed()) { return false; }",
            "physics = std::move(participant); dispatch = DispatchState::Callback;",
            "if (physics->bind(*scene, *timer) && dispatch != DispatchState::StopRequested) { "
            "dispatch = DispatchState::Ready; return true; }",
            "services.stop(); return false;",
        )
        self.assertNotIn(compact("physics->commit("), attach)
        tick = self.body(runtime, f"WorldRuntime::advance_impl({ELAPSED}, CompletedTickSink *sink)")
        self.ordered(
            tick,
            "if (!running() || (dispatch != DispatchState::Ready && dispatch != DispatchState::Started)) "
            "{ return false; }",
            "dispatch = DispatchState::Started; if (!timer->advance(elapsed)) { return false; }",
            f"""
            const auto epoch = completion ? scene->epoch() : 0;
            while (const auto tick = timer->begin_tick()) {{
                if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) {{
                    stop(); return false;
                }}
                store->prune_stale();
                if (tags) {{ tags->store().prune_stale(); }}
                if (physics) {{
                    dispatch = DispatchState::Callback;
                    if (!physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested) {{
                        services.stop(); return false;
                    }}
                    dispatch = DispatchState::Started;
                }}
                if (behavior) {{
                    dispatch = DispatchState::Callback;
                    if (!behavior->tick() || dispatch == DispatchState::StopRequested) {{
                        services.stop(); return false;
                    }}
                    dispatch = DispatchState::Started;
                }}
                {ACK}
                {COMPLETION}
                {OBSERVATION}
            }}
            """,
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND) "
            "} catch (...) { services.stop(); return false; } #endif",
        )
        for call in ("timer->begin_tick(", "graph->run(", "physics->commit(", "behavior->tick(",
                     "timer->complete_tick(", "completion->completed(", "sink->observe("):
            self.assertEqual(tick.count(compact(call)), 1)
        self.ordered(
            compact(runtime),
            '{ "clock", { "graph" }, [this] { return initialize_clock(); }, [this] { timer.reset(); } }',
            '{ "scheduler", { "clock" }, [this] { return initialize_scheduler(); }, [this] { '
            'pool.reset(); physics.reset(); behavior.reset(); completion.reset(); } }',
        )

    def assert_private_completion(self, header):
        declaration = self.body(header, "class WorldRuntime")
        public, private = declaration.split(compact("private:"), 1)
        self.assertNotIn("completion", public)
        self.assertNotIn("RuntimeCompletion", public)
        self.ordered(
            private, "friend class RuntimeTimers;",
            "std::unique_ptr<World> scene;", "std::unique_ptr<FixedStep> timer;",
            "std::unique_ptr<RuntimeCompletion> completion;", "std::unique_ptr<PhysicsParticipant> physics;",
            "std::unique_ptr<BehaviorBatch> behavior;", "std::unique_ptr<Scheduler> pool;", "Lifecycle services;",
        )

    def test_typed_headers_and_fixture_callsites(self):
        participant = compact(source(WORLD / "physics_participant.h"))
        self.assertIn(compact("virtual bool bind(const World &world, const FixedStep &clock) = 0;"), participant)
        self.assertIn(compact("virtual bool commit(World &world, FixedStep::Count tick) = 0;"), participant)
        self.assertIn(compact('#include "physics_participant.h"'), compact(self.standalone_header))
        self.assertIn(compact('#include "standalone.h"'), compact(self.dedicated_header))
        self.assertIn(compact("using PhysicsFactory = std::function<std::unique_ptr<PhysicsParticipant>(const World &)>;"),
                      compact(self.standalone_header))
        for header in (self.standalone_header, self.dedicated_header):
            self.assertIn(compact(f"[[nodiscard]] bool start({ARGS});"), compact(header))
            self.assertIn(compact(f"[[nodiscard]] bool start_with_physics({FACTORY_ARGS});"), compact(header))
        for driver, name, wrapper in (("session", "standalone_physics", "session"),
                                      ("dedicated_lifecycle", "dedicated_physics", "runtime")):
            fixture = source(FIXTURES / f"{name}_cases.h")
            entry = source(FIXTURES / f"{driver}.cpp")
            with self.subTest(driver=driver):
                self.assertIn(compact(f'#include "{name}_cases.h"'), compact(entry))
                self.assertEqual(compact(entry).count(compact(f"::run_{name}_cases")), 1)
                self.assertIn(compact(f"{wrapper}.start_with_physics("), compact(fixture))
                self.body(fixture, f"run_{name}_cases()")

    def test_standalone_attaches_synchronously_to_the_started_world(self):
        self.assert_standalone_start(self.standalone)

    def test_dedicated_checks_cancellation_at_each_acquisition_boundary(self):
        self.assert_dedicated_start(self.dedicated)

    def test_wrappers_forward_one_batch_and_release_session_before_providers(self):
        self.assert_single_tick_and_stop(self.standalone_header, self.dedicated, self.runtime)
        self.assert_private_completion(self.runtime_header)

    def test_rejects_factory_lifecycle_mutations(self):
        cases = (
            (self.assert_standalone_start, self.standalone, "if (running()) {", "if (false) {"),
            (self.assert_standalone_start, self.standalone, "runtime.attach_physics(make(*runtime.world()))", "make(*runtime.world())"),
            (self.assert_dedicated_start, self.dedicated, "(make && !*make) || !providers.start()", "!providers.start()"),
            (self.assert_dedicated_start, self.dedicated, "if (!requested.load()) {", "if (true) {"),
            (self.assert_dedicated_start, self.dedicated, "auto candidate = (*make)(world);", "return (*make)(world);"),
            (self.assert_dedicated_start, self.dedicated, "if (ready && !requested.load())", "if (ready)"),
            (self.assert_dedicated_start, self.dedicated, "std::move(config), nullptr", "std::move(config), &make"),
        )
        for check, code, before, after in cases:
            with self.subTest(before=before):
                self.assertEqual(code.count(before), 1)
                with self.assertRaises(AssertionError):
                    check(code.replace(before, after, 1))

    def test_rejects_duplicate_tick_and_reversed_shutdown(self):
        advance = "const bool advanced = session.advance(elapsed);"
        self.assertEqual(self.dedicated.count(advance), 1)
        duplicate = self.dedicated.replace(advance, "session.advance(elapsed); " + advance, 1)
        with self.assertRaises(AssertionError):
            self.assert_single_tick_and_stop(self.standalone_header, duplicate, self.runtime)

        session_stop, providers_stop = "session.stop();", "providers.stop();"
        self.assertEqual(self.dedicated.count(session_stop), 1)
        self.assertEqual(self.dedicated.count(providers_stop), 1)
        reversed_stop = self.dedicated.replace(session_stop, "").replace(
            providers_stop, f"{providers_stop} {session_stop}"
        )
        with self.assertRaises(AssertionError):
            self.assert_single_tick_and_stop(self.standalone_header, reversed_stop, self.runtime)

    def test_rejects_runtime_owner_order_and_identity_mutations(self):
        runtime = compact(self.runtime)
        for before, after in (
            ("completion ? scene->epoch() : 0", "scene->epoch()"),
            (" || (completion && scene->epoch() != epoch)", ""),
            ("!graph->run(*scene, *pool) ||", "false ||"),
            ("physics->bind(*scene, *timer)", "physics->bind(other_world, *timer)"),
            ("physics->commit(*scene, tick)", "physics->commit(other_world, tick)"),
            ("physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested",
             "physics->commit(*scene, tick)"),
            ("pool.reset(); physics.reset();", "physics.reset(); pool.reset();"),
            ("behavior.reset(); completion.reset();", "completion.reset(); behavior.reset();"),
            (ACK + COMPLETION, COMPLETION + ACK),
            ("completion->completed(*scene, *timer, tick)", "completion->completed(*scene, other_clock, tick)"),
            ("!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested",
             "!completion->completed(*scene, *timer, tick)"),
            (COMPLETION + OBSERVATION + "}", OBSERVATION + "}" + COMPLETION),
            (ACK + COMPLETION + OBSERVATION, OBSERVATION + ACK + COMPLETION),
            (COMPLETION + OBSERVATION, OBSERVATION + COMPLETION),
            ("return advance_impl(elapsed, nullptr);", "return advance_impl(elapsed, &sink);"),
            ("return advance_impl(elapsed, &sink);", "return advance_impl(elapsed, nullptr);"),
            ("return advance_impl(elapsed, &sink);", "advance_impl(elapsed, &sink); return true;"),
        ):
            with self.subTest(before=before):
                needle = compact(before)
                self.assertEqual(runtime.count(needle), 1)
                changed = runtime.replace(needle, compact(after), 1)
                with self.assertRaises(AssertionError):
                    self.assert_single_tick_and_stop(self.standalone_header, self.dedicated, changed)

        forwarding = "return runtime.advance_observed(elapsed, sink);"
        self.assertEqual(self.standalone_header.count(forwarding), 1)
        for after in ("return runtime.advance(elapsed);",
                      "runtime.advance_observed(elapsed, sink); return true;"):
            with self.subTest(forwarding=after), self.assertRaises(AssertionError):
                self.assert_single_tick_and_stop(
                    self.standalone_header.replace(forwarding, after, 1), self.dedicated, self.runtime)

        header = compact(self.runtime_header)
        member = compact("std::unique_ptr<RuntimeCompletion> completion;")
        self.assertEqual(header.count(member), 1)
        exposed = header.replace(member, "").replace(compact("private:"), f"{member} {compact('private:')}", 1)
        with self.assertRaises(AssertionError):
            self.assert_private_completion(exposed)


if __name__ == "__main__":
    unittest.main()
