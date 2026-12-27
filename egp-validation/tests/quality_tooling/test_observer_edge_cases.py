"""Portable source checks on retained observer cases.

Read the matched fixtures and providers from the checkout containing this
module, independent of the process working directory.
"""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "egp-validation/tests/native_world"
WORLD = ROOT / "egp-engine/core/egp_world"


def compact(value):
    return re.sub(r"\s+", "", re.sub(r"//[^\n]*|/\*.*?\*/", "", value, flags=re.S))


def body(value, name):
    start = value.index("{", value.index(compact(name)))
    depth = 0
    for index in range(start, len(value)):
        depth += (value[index] == "{") - (value[index] == "}")
        if not depth:
            return value[start + 1:index]
    raise AssertionError("unclosed " + name)


def ordered(value, *fragments):
    end = 0
    for fragment in fragments:
        token = compact(fragment)
        offset = value.find(token, end)
        assert offset >= 0, fragment
        end = offset + len(token)


def routes(source):
    run = body(source, "inline bool run_session_observer_edge_cases()")
    ordered(run, "if (!root || !child || *root == *child) { return false; }",
            "const bool plain = edges::observed(scene, *root, *child, Route::PlainRestore);",
            "const bool timed = edges::observed(scene, *root, *child, Route::TimedRestore);",
            "const bool rejected = edges::observed(scene, *root, *child, Route::RejectCommit);",
            "const bool stopped = edges::dedicated_stop(scene);",
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND)",
            "const bool thrown = edges::observed(scene, *root, *child, Route::ThrowObserver);",
            "return plain && timed && rejected && stopped && thrown;",
            "#else", "return plain && timed && rejected && stopped;", "#endif")
    assert run.count("edges::observed(") == 4
    assert run.count("edges::dedicated_stop(") == 1


def worker_and_epoch(source):
    for owner in ("struct Trace", "struct Probe final"):
        ordered(body(source, owner), "const std::thread::id owner = std::this_thread::get_id();")
    observed = body(source, "inline bool observed(")
    ordered(observed, "const bool restore = plain || route == Route::TimedRestore;",
            "std::atomic<unsigned> jobs{ 0 };", "config.duration = 10;",
            "config.max_ticks_per_batch = restore ? 2 : 3;",
            "config.systems = { { { Phase::Simulate, 1, [restore, &jobs](const Snapshot &rows)")
    worker = body(observed, "[restore, &jobs](const Snapshot &rows)")
    assert worker == compact("const auto ordinal = ++jobs; return restore && ordinal == 2 ? Commands{ Restore{ rows } } : Commands{};")
    assert "config.workers" not in observed
    ordered(observed, "Trace trace;", "config.systems =", "Standalone session;",
            "Probe probe(route, *session.world());", "session.advance_observed(30, probe)")
    ordered(observed, "const auto old = session.world()->find(child);",
            "if (!session.world()->alive(old) || !probe.initial_epoch)",
            "session.advance_observed(30, probe)", "if (plain) {",
            "if (!world || world->alive(old) || !world->alive(world->find(child)) || trace.released)",
            "session.stop();")
    probe = body(source, "bool observe(const World &world, const FixedStep &clock, Count tick)")
    ordered(probe, "route == Route::PlainRestore && tick == 2",
            "journal.push_back({ EventKind::Restored, 0, 0 });",
            "owner != std::this_thread::get_id() || tick != observed + 1",
            "clock.begun() != tick || clock.completed() != tick || clock.scheduled() != 3",
            "!world.epoch() || (world.epoch() != initial_epoch) != replaced",
            "world.snapshot() != expected || world.state_hash() != hash || world.events() != journal",
            "valid = false; return false;", "++observed;",
            "#if defined(__cpp_exceptions) || defined(_CPPUNWIND)",
            "if (route == Route::ThrowObserver && tick == 2) { threw = true; throw route; }",
            "#endif", "return true;")
    assert probe.count("EventKind::Restored") == 1


def prefix_and_delivery(source):
    observed = body(source, "inline bool observed(")
    ordered(observed,
            "if (!plain) { timers = RuntimeTimers::attach_bounded(session, 3);",
            "timers->schedule(root, child, 1, 11, 1) != 1",
            "timers->schedule(root, child, 1, 22, 2) != 2",
            "timers->schedule(root, child, 1, 33, 3) != 3",
            "const auto alias = timers;",
            "const bool advanced = session.advance_observed(30, probe);",
            "advanced != plain || !probe.valid || probe.threw != throwing || jobs.load() != 2",
            "probe.observed != (plain || throwing ? 2u : 1u) || !trace.valid",
            "trace.commits != (route == Route::TimedRestore ? 1u : 2u)",
            "const Count completed = plain || throwing ? 2 : 1;",
            "!trace.released || trace.begun_at_release != 2 || trace.completed_at_release != completed",
            "session.running() || session.world() || session.outcome() || session.advance_observed(0, probe)",
            "jobs.load() != 2 || !probe.valid || probe.observed != completed",
            "if (plain) { return true; }",
            "std::vector<TimerDelivery> expected{ { 1, { 1, root, child, 1, 11 } } };",
            "if (throwing) { expected.push_back({ 2, { 2, root, child, 1, 22 } }); }",
            "return alias && alias->take_due() == expected && !timers->take_due();")
    assert observed.count("take_due(") == 2
    assert observed.count("session.advance_observed(") == 2


def stop_witness(source):
    commit = body(source, "bool commit(World &, Count tick)")
    assert commit == compact("""
        if (trace.owner != std::this_thread::get_id() || tick != trace.commits + 1 ||
                clock->begun() != tick || clock->completed() != tick - 1) {
            trace.valid = false;
            return false;
        }
        ++trace.commits;
        if (tick == 2 && dedicated) {
            dedicated->request_stop();
            trace.requested = true;
        }
        return route != Route::RejectCommit || tick != 2;
    """)
    ordered(body(source, "~Participant()"), "if (clock) {",
            "trace.begun_at_release = clock->begun();",
            "trace.completed_at_release = clock->completed();", "}", "trace.released = true;")
    stop = body(source, "inline bool dedicated_stop(")
    ordered(stop, "provider_live = true;", "released_in_order = provider_live && trace.released;",
            "provider_live = false;", "config.duration = 10;", "config.max_ticks_per_batch = 3;",
            "host.start_with_physics(", "std::make_unique<Participant>(trace, Route::DedicatedStop, &host)",
            "return host.advance(30) && trace.valid && trace.requested && trace.commits == 3 &&",
            "trace.begun_at_release == 3 && trace.completed_at_release == 3 && released_in_order &&",
            "!provider_live && !host.running() && host.clean_exit() && !host.advance(0);")
    assert stop.count("host.advance(") == 2
    assert "advance_observed" not in stop and "RuntimeTimers" not in stop


def tick_order(source):
    advance = body(source, "bool WorldRuntime::advance_impl(")
    loop = body(advance, "while (const auto tick = timer->begin_tick())")
    ordered(advance, "dispatch != DispatchState::Ready && dispatch != DispatchState::Started",
            "if (!timer->advance(elapsed))", "try {", "const auto epoch = completion ? scene->epoch() : 0;",
            "while (const auto tick = timer->begin_tick())", "} catch (...) { services.stop(); return false; }")
    ordered(loop, "if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) { stop(); return false; }",
            "if (physics) {", "!physics->commit(*scene, tick)", "if (behavior) {", "!behavior->tick()",
            "if (!timer->complete_tick(tick)) { stop(); return false; }",
            "if (completion) {", "!completion->completed(*scene, *timer, tick)",
            "if (sink) {", "!sink->observe(*scene, *timer, tick)")
    for branch, callback in (
        ("physics", "physics->commit(*scene, tick)"),
        ("behavior", "behavior->tick()"),
        ("completion", "completion->completed(*scene, *timer, tick)"),
        ("sink", "sink->observe(*scene, *timer, tick)"),
    ):
        assert body(loop, f"if ({branch})") == compact(
            f"""dispatch = DispatchState::Callback;
            if (!{callback} || dispatch == DispatchState::StopRequested) {{
                services.stop(); return false;
            }}
            dispatch = DispatchState::Started;""")
    assert loop.count("sink->observe(") == 1
    ordered(body(source, "void WorldRuntime::stop()"),
            "if (dispatch == DispatchState::Callback || dispatch == DispatchState::StopRequested) {",
            "dispatch = DispatchState::StopRequested; return;", "}", "services.stop();")


def provider_order(timers, dedicated, dedicated_header):
    ordered(body(timers, "bool completed(const World &world, const FixedStep &clock, FixedStep::Count tick)"),
            "clock.completed() != tick", "auto events = state->queue->poll();", "if (!events) { return false; }",
            "due.push_back({ tick, std::move(*events) });", "state->last = tick;")
    ordered(timers, "RuntimeTimers::RuntimeTimers(const Completion &owner)",
            "view(owner.state), deliveries(owner.state->due)")
    ordered(body(timers, "RuntimeTimers::take_due() const"),
            "view.lock()", "deliveries->empty()", "for (const auto &batch : *deliveries)",
            "result.push_back({ batch.tick, event });", "deliveries->clear();", "return result;")
    assert body(dedicated_header, "void request_stop()") == "requested.store(true);"
    ordered(body(dedicated, "bool DedicatedRuntime::advance("),
            "if (requested.load()) { stop(); return false; }",
            "const bool advanced = session.advance(elapsed);",
            "else if (requested.load()) { stop(); }", "return advanced;")
    assert body(dedicated, "void DedicatedRuntime::stop()") == "session.stop();providers.stop();"


def sink_refusal(source):
    probe = body(source, "struct Probe final : CompletedTickSink")
    ordered(probe, "const std::thread::id coordinator = std::this_thread::get_id();")
    observe = body(probe, "bool observe(")
    ordered(observe, "std::this_thread::get_id() != coordinator",
            "clock.begun() != tick || clock.completed() != tick",
            "points.push_back(", "if (refuse) { refused = true; return false; }")
    exercise = body(source, "inline bool exercise(")
    ordered(exercise, "const bool refuse = path == Path::SinkFailure;",
            "Probe probe;", "probe.refuse = refuse;",
            "if (fail_graph || refuse) {",
            "if (session.advance_observed(35, probe) || session.running() || session.world() || session.outcome() ||",
            "!probe.valid || probe.refused != refuse || probe.points.size() != 1",
            "jobs.load() != (refuse ? 1u : 2u) || !alias || alias->take_due() != Due{ first }",
            "timers->take_due() || session.advance_observed(0, probe) || probe.points.size() != 1",
            "!probe.valid || jobs.load() != (refuse ? 1u : 2u)) { return false; }")
    ordered(body(source, "inline bool verify()"),
            "!exercise(scene, *root, *child, Path::GraphFailure, graph) || graph != Trace{ reference.front() } ||",
            "!exercise(scene, *root, *child, Path::SinkFailure, sink) || sink != graph) { return false; }")
    ordered(body(source, "inline bool run_session_multitick_cases()"), "return egp::native_world_test::multitick::verify();")


class ObserverEdgeCasesTests(unittest.TestCase):
    @staticmethod
    def read(path):
        return compact(path.read_text(encoding="utf-8"))

    def mutations(self, check, source, mutations):
        check(source)
        for before, after in mutations:
            with self.subTest(before=before, after=after):
                before, after = compact(before), compact(after)
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises((AssertionError, ValueError)):
                    check(source.replace(before, after, 1))

    def test_routes_are_independent(self):
        self.mutations(routes, self.read(FIXTURES / "session_observer_edge_cases.h"), (
            ("const bool timed = edges::observed(", "const bool timed = plain && edges::observed("),
            ("return plain && timed && rejected && stopped && thrown;", "return plain && timed && rejected && stopped;"),
            ("return plain && timed && rejected && stopped;", "return plain && timed && rejected;"),
            ("edges::observed(scene, *root, *child, Route::PlainRestore)", "edges::observed(scene, *root, *child, Route::TimedRestore)"),
        ))

    def test_worker_caller_and_epoch(self):
        self.assertIn("std::size_tworkers=1;", self.read(WORLD / "world_runtime.h"))
        self.mutations(worker_and_epoch, self.read(FIXTURES / "session_observer_edge_cases.h"), (
            ("const auto ordinal = ++jobs;", "session.advance(0); const auto ordinal = ++jobs;"),
            ("restore && ordinal == 2 ? Commands{ Restore{ rows } }", "restore && ordinal == 1 ? Commands{ Restore{ rows } }"),
            ("Commands{ Restore{ rows } }", "Commands{ Restore{ {} } }"),
            ("world->alive(old) || !world->alive(world->find(child))", "!world->alive(world->find(child))"),
            ("(world.epoch() != initial_epoch) != replaced ||", ""),
            ("world.events() != journal", "false"),
            ("world.snapshot() != expected || world.state_hash() != hash ||", ""),
            ("clock.completed() != tick || clock.scheduled()", "clock.completed() != tick - 1 || clock.scheduled()"),
            ("threw = true; throw route;", "threw = true; return false;"),
            ("const std::thread::id owner = std::this_thread::get_id();\n\tRoute route;",
             "const std::thread::id owner{}; Route route;"),
        ))

    def test_committed_prefix_and_timer_delivery(self):
        self.mutations(prefix_and_delivery, self.read(FIXTURES / "session_observer_edge_cases.h"), (
            ("trace.commits != (route == Route::TimedRestore ? 1u : 2u)", "trace.commits != 2"),
            ("probe.observed != (plain || throwing ? 2u : 1u)", "probe.observed != 1"),
            ("trace.completed_at_release != completed", "trace.completed_at_release != 2"),
            ("session.outcome() || session.advance_observed(0, probe) ||", ""),
            ("if (throwing) { expected.push_back", "if (!throwing) { expected.push_back"),
            ("{ 2, { 2, root, child, 1, 22 } }", "{ 3, { 3, root, child, 1, 33 } }"),
            ("alias->take_due() == expected && !timers->take_due()", "alias->take_due() == expected"),
        ))

    def test_permitted_stop_releases_in_order(self):
        self.mutations(stop_witness, self.read(FIXTURES / "session_observer_edge_cases.h"), (
            ("dedicated->request_stop();", "dedicated->stop();"),
            ("dedicated->request_stop();", "dedicated->advance(0);"),
            ("clock->completed() != tick - 1", "clock->completed() != tick"),
            ("return route != Route::RejectCommit || tick != 2;", "return true;"),
            ("trace.commits == 3 &&", "trace.commits == 2 &&"),
            ("released_in_order = provider_live && trace.released;", "released_in_order = provider_live;"),
            ("&& host.clean_exit() && !host.advance(0)", "&& !host.advance(0)"),
        ))

    def test_runtime_cannot_observe_before_commit_and_completion(self):
        self.mutations(tick_order, self.read(WORLD / "world_runtime.cpp"), (
            ("(completion && scene->epoch() != epoch)", "(scene->epoch() != epoch)"),
            ("(completion && scene->epoch() != epoch)", "false"),
            ("if (!timer->complete_tick(tick))", "if (!tick)"),
            ("!completion->completed(*scene, *timer, tick)", "false"),
            ("!sink->observe(*scene, *timer, tick)", "!sink->observe(*scene, *timer, 0)"),
            ("!sink->observe(*scene, *timer, tick) || dispatch == DispatchState::StopRequested",
             "!sink->observe(*scene, *timer, tick)"),
            ("dispatch = DispatchState::StopRequested; return;", "services.stop(); return;"),
        ))

    def test_direct_sink_refusal_has_the_acknowledged_prefix(self):
        self.mutations(sink_refusal, self.read(FIXTURES / "session_multitick_cases.h"), (
            ("std::this_thread::get_id() != coordinator ||", ""),
            ("probe.refuse = refuse;", "probe.refuse = false;"),
            ("path == Path::SinkFailure", "path == Path::GraphFailure"),
            ("!exercise(scene, *root, *child, Path::SinkFailure, sink) || sink != graph", "false"),
            ("if (refuse) { refused = true; return false; }", "if (refuse) { refused = true; return true; }"),
            ("(refuse ? 1u : 2u) || !alias", "(refuse ? 2u : 1u) || !alias"),
            ("alias->take_due() != Due{ first }", "false"),
            ("timers->take_due() || session.advance_observed(0, probe)", "false"),
        ))

    def test_timer_and_dedicated_provider_order(self):
        provider_order(self.read(WORLD / "runtime_timers.cpp"),
                       self.read(WORLD / "dedicated_runtime.cpp"),
                       self.read(WORLD / "dedicated_runtime.h"))


if __name__ == "__main__":
    unittest.main()
