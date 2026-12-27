"""Source controls for the Standalone completed-tick fixture."""

from pathlib import Path
import unittest


from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_multitick_cases.h"


POINT = 'struct Point'
PROBE = 'bool observe(const World &world, const FixedStep &clock, Count tick) override'
EXERCISE = 'inline bool exercise(const Scene &scene, StableId root, StableId child, Path path, Trace &result)'
VERIFY = 'inline bool verify()'
ENTRY = 'inline bool run_session_multitick_cases()'
ADVANCE = 'bool WorldRuntime::advance_impl(FixedStep::Count elapsed, CompletedTickSink *sink)'
DRAIN = 'std::optional<std::vector<TimerDelivery>> RuntimeTimers::take_due() const'


EXPECTED = {
    POINT: """
        Count scheduled, completed, outstanding, remainder;
        std::uint64_t hash;
        Snapshot rows;
        std::vector<Event> journal;
        bool operator==(const Point &) const = default;
    """,
    PROBE: """
        if (std::this_thread::get_id() != coordinator || !epoch || world.epoch() != epoch ||
                tick != points.size() + 1 || clock.begun() != tick || clock.completed() != tick) {
            valid = false;
            return false;
        }
        points.push_back({ clock.scheduled(), tick, clock.outstanding(), clock.remainder(),
                world.state_hash(), world.snapshot(), world.events() });
        if (refuse) {
            refused = true;
            return false;
        }
        return true;
    """,
    EXERCISE: """
        const bool reference = path == Path::Reference;
        const bool fail_graph = path == Path::GraphFailure;
        const bool refuse = path == Path::SinkFailure;
        std::atomic<unsigned> jobs{ 0 };
        Probe probe;
        probe.refuse = refuse;
        RuntimeConfig config;
        config.duration = 10;
        config.max_ticks_per_batch = reference ? 1 : 2;
        config.workers = 1;
        config.systems = { { { Phase::Simulate, 1, [root, child, fail_graph, &jobs](const Snapshot &rows) {
            const auto call = ++jobs;
            if (fail_graph && call == 2) {
                return Commands{ Destroy{ 999 } };
            }
            const StableId parent = rows.at(1).parent ? 0 : root;
            return Commands{ Reparent{ child, parent, Preserve::Local } };
        } }, {}, {}, {} } };

        Standalone session;
        if (!session.start(scene.draft, scene.root, std::move(config)) || !session.world()) {
            return false;
        }
        probe.epoch = session.world()->epoch();
        std::optional<RuntimeTimers> timers;
        if (path != Path::Plain) {
            timers = RuntimeTimers::attach_bounded(session, 2);
            const Count second = fail_graph || refuse ? 2 : 3;
            if (!timers || timers->schedule(root, child, 1, 11, 1) != 1 ||
                    timers->schedule(root, child, 1, 33, second) != 2 ||
                    timers->schedule(root, child, 1, 22, 2) != 0) {
                return false;
            }
        }
        const auto alias = timers;
        const TimerDelivery first{ 1, { 1, root, child, 1, 11 } };
        const TimerDelivery third{ 3, { 2, root, child, 1, 33 } };
        if (fail_graph || refuse) {
            if (session.advance_observed(35, probe) || session.running() || session.world() || session.outcome() ||
                    !probe.valid || probe.refused != refuse || probe.points.size() != 1 ||
                    jobs.load() != (refuse ? 1u : 2u) || !alias || alias->take_due() != Due{ first } ||
                    timers->take_due() || session.advance_observed(0, probe) || probe.points.size() != 1 ||
                    !probe.valid || jobs.load() != (refuse ? 1u : 2u)) {
                return false;
            }
        } else {
            for (Count batch = 0; batch < 3; ++batch) {
                const Count elapsed = batch == 0 ? 35 : 0;
                const Count expected = reference ? batch + 1 : (batch == 0 ? 2 : 3);
                if (!(reference ? session.advance(elapsed) : session.advance_observed(elapsed, probe))) {
                    return false;
                }
                const auto outcome = session.outcome();
                const auto *world = session.world();
                if (!outcome || !world || world->epoch() != probe.epoch || jobs.load() != expected) {
                    return false;
                }
                const Point end{ outcome->scheduled, outcome->completed, outcome->outstanding, outcome->remainder,
                    outcome->state_hash, world->snapshot(), world->events() };
                if (reference) {
                    probe.points.push_back(end);
                }
                if (!probe.valid || probe.refused || probe.points.size() != expected || probe.points.back() != end) {
                    return false;
                }
            }
            if (alias && (alias->take_due() != Due{ first, third } || timers->take_due() != Due{})) {
                return false;
            }
            session.stop();
            if (session.running() || session.world() || session.outcome() || (alias && alias->take_due())) {
                return false;
            }
        }
        result = std::move(probe.points);
        return true;
    """,
    VERIFY: """
        const Scene scene;
        const auto root = scene.draft.id(scene.root);
        const auto child = scene.draft.id(scene.leaf);
        if (!root || !child || *root >= *child || *root == 999 || *child == 999) {
            return false;
        }
        Trace reference, timed, plain, graph, sink;
        if (!exercise(scene, *root, *child, Path::Reference, reference) || reference.size() != 3 ||
                !exercise(scene, *root, *child, Path::Timed, timed) || timed != reference ||
                !exercise(scene, *root, *child, Path::Plain, plain) || plain != reference ||
                !exercise(scene, *root, *child, Path::GraphFailure, graph) || graph != Trace{ reference.front() } ||
                !exercise(scene, *root, *child, Path::SinkFailure, sink) || sink != graph) {
            return false;
        }
        std::vector<Event> journal{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root } };
        for (Count tick = 1; tick <= 3; ++tick) {
            const StableId parent = tick == 2 ? *root : 0;
            journal.push_back({ EventKind::Reparented, *child, parent });
            const Snapshot rows{ { *root, 0, { 2, 0, 0 } }, { *child, parent, { 0, 3, 0 } } };
            const auto &point = reference[tick - 1];
            if (point.scheduled != 3 || point.completed != tick || point.outstanding != 3 - tick ||
                    point.remainder != 5 || point.rows != rows || point.journal != journal) {
                return false;
            }
        }
        return reference[0].hash != reference[1].hash && reference[0].hash == reference[2].hash;
    """,
    ENTRY: """
        return egp::native_world_test::multitick::verify();
    """,
    ADVANCE: """
            if (!running() || (dispatch != DispatchState::Ready && dispatch != DispatchState::Started)) {
                return false;
            }
            dispatch = DispatchState::Started;
            if (!timer->advance(elapsed)) {
                return false;
            }
        #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            try {
        #endif
                const auto epoch = completion ? scene->epoch() : 0;
                while (const auto tick = timer->begin_tick()) {
                    if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) {
                        stop();
                        return false;
                    }
                    store->prune_stale();
                    if (tags) {
                        tags->store().prune_stale();
                    }
                    if (physics) {
                        dispatch = DispatchState::Callback;
                        if (!physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested) {
                            services.stop();
                            return false;
                        }
                        dispatch = DispatchState::Started;
                    }
                    if (behavior) {
                        dispatch = DispatchState::Callback;
                        if (!behavior->tick() || dispatch == DispatchState::StopRequested) {
                            services.stop();
                            return false;
                        }
                        dispatch = DispatchState::Started;
                    }
                    if (!timer->complete_tick(tick)) {
                        stop();
                        return false;
                    }
                    if (completion) {
                        dispatch = DispatchState::Callback;
                        if (!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
                            services.stop();
                            return false;
                        }
                        dispatch = DispatchState::Started;
                    }
                    if (sink) {
                        dispatch = DispatchState::Callback;
                        if (!sink->observe(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
                            services.stop();
                            return false;
                        }
                        dispatch = DispatchState::Started;
                    }
                }
        #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            } catch (...) {
                services.stop();
                return false;
            }
        #endif
            return true;
    """,
    DRAIN: """
        const auto state = view.lock();
        if (!deliveries || (state ? !state->at_barrier() : deliveries->empty())) {
            return std::nullopt;
        }
        std::vector<TimerDelivery> result;
        for (const auto &batch : *deliveries) {
            for (const auto &event : batch.events) {
                result.push_back({ batch.tick, event });
            }
        }
        deliveries->clear();
        if (state) {
            state->unread = 0;
        }
        return result;
    """,
}


class MultitickSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact((FIXTURE).read_text(encoding="utf-8"))
        cls.standalone = compact((WORLD / "standalone.h").read_text(encoding="utf-8"))
        cls.runtime_header = compact((WORLD / "world_runtime.h").read_text(encoding="utf-8"))
        cls.runtime = compact((WORLD / "world_runtime.cpp").read_text(encoding="utf-8"))
        cls.timers = compact((WORLD / "runtime_timers.cpp").read_text(encoding="utf-8"))

    def check_body(self, source, signature, *mutations):
        expected = compact(EXPECTED[signature])
        actual = body(source, signature)
        self.assertEqual(actual, expected)
        for old, new in mutations:
            with self.subTest(signature=signature, old=old, new=new):
                anchor = compact(old)
                self.assertEqual(actual.count(anchor), 1)
                mutant = actual.replace(anchor, compact(new), 1)
                with self.assertRaises(AssertionError):
                    self.assertEqual(mutant, expected)

    def test_observer_copies_completed_state_at_the_coordinator_barrier(self):
        self.assertIn(compact("virtual bool observe(const World &world, const FixedStep &clock, FixedStep::Count tick) = 0;"),
                      self.runtime_header)
        self.assertIn(compact("const std::thread::id coordinator = std::this_thread::get_id();"), self.fixture)
        self.check_body(self.fixture, POINT, ("Snapshot rows;", "const Snapshot &rows;"),
                        ("std::vector<Event> journal;", "const std::vector<Event> &journal;"))
        self.check_body(
            self.fixture, PROBE,
            ("std::this_thread::get_id() != coordinator ||", ""),
            ("|| !epoch || world.epoch() != epoch", ""),
            ("tick != points.size() + 1 ||", ""),
            ("|| clock.begun() != tick", ""),
            ("|| clock.completed() != tick", ""),
            ("world.state_hash(), world.snapshot(), world.events()", "0, {}, {}"),
            ("refused = true; return false;", "refused = true; return true;"),
        )

    def test_projected_loop_observes_once_after_ack_and_timer_publication(self):
        self.assertEqual(body(self.standalone, "bool advance_observed(FixedStep::Count elapsed, CompletedTickSink &sink)"),
                         compact("return runtime.advance_observed(elapsed, sink);"))
        self.assertEqual(body(self.runtime, "bool WorldRuntime::advance(FixedStep::Count elapsed)"),
                         compact("return advance_impl(elapsed, nullptr);"))
        self.assertEqual(body(self.runtime, "bool WorldRuntime::advance_observed(FixedStep::Count elapsed, CompletedTickSink &sink)"),
                         compact("return advance_impl(elapsed, &sink);"))
        self.check_body(
            self.runtime, ADVANCE,
            ("if (!timer->advance(elapsed))", "if (!timer->advance(0))"),
            ("while (const auto tick = timer->begin_tick())",
             "if (const auto tick = timer->begin_tick())"),
            ("if (!timer->complete_tick(tick))", "if (sink) { sink->observe(*scene, *timer, tick); } if (!timer->complete_tick(tick))"),
            ("if (completion) { dispatch = DispatchState::Callback;",
             "if (completion) { if (sink) { sink->observe(*scene, *timer, tick); } dispatch = DispatchState::Callback;"),
            ("if (sink) {", "if (sink && completion) {"),
            ("if (!sink->observe(*scene, *timer, tick) || dispatch == DispatchState::StopRequested)",
             "if (!sink->observe(*scene, *timer, tick))"),
            ("} catch (...) { services.stop(); return false; }", "} catch (...) { return true; }"),
        )

    def test_batch_caps_notifications_timer_alias_and_partial_failures(self):
        self.check_body(
            self.fixture, EXERCISE,
            ("config.max_ticks_per_batch = reference ? 1 : 2;", "config.max_ticks_per_batch = 1;"),
            ("config.max_ticks_per_batch = reference ? 1 : 2;", "config.max_ticks_per_batch = 2;"),
            ("if (fail_graph && call == 2)", "if (fail_graph && call == 1)"),
            ("probe.refuse = refuse;", "probe.refuse = false;"),
            ("if (path != Path::Plain)", "if (true)"),
            ("RuntimeTimers::attach_bounded(session, 2)", "RuntimeTimers::attach_bounded(session, 1)"),
            ("fail_graph || refuse ? 2 : 3", "fail_graph || refuse ? 3 : 2"),
            ("timers->schedule(root, child, 1, 11, 1)", "timers->schedule(root, child, 1, 11, 2)"),
            ("timers->schedule(root, child, 1, 22, 2) != 0", "false"),
            ("const auto alias = timers;", "const auto &alias = timers;"),
            ("alias->take_due() != Due{ first, third }", "alias->take_due() != Due{ third, first }"),
            ("timers->take_due() != Due{}", "false"),
            ("alias->take_due() != Due{ first }", "alias->take_due() != Due{}"),
            ("session.advance_observed(35, probe) ||", "!session.advance_observed(35, probe) ||"),
            ("|| session.running() || session.world() || session.outcome() ||", "|| false ||"),
            ("!probe.valid || probe.refused != refuse ||", "!probe.valid ||"),
            ("timers->take_due() || session.advance_observed(0, probe)", "session.advance(0)"),
            ("session.advance_observed(0, probe) || probe.points.size() != 1",
             "probe.points.size() != 1"),
            ("reference ? batch + 1 : (batch == 0 ? 2 : 3)", "batch + 1"),
            ("reference ? session.advance(elapsed) : session.advance_observed(elapsed, probe)",
             "session.advance(elapsed)"),
            ("const auto outcome = session.outcome();", "while (session.running()) { session.advance(0); } const auto outcome = session.outcome();"),
            ("probe.points.back() != end", "false"),
            ("result = std::move(probe.points);", "result.clear();"),
        )
        self.check_body(
            self.timers, DRAIN,
            ("for (const auto &batch : *deliveries)", "for (const auto &batch : reversed(*deliveries))"),
            ("deliveries->clear();", ""),
            ("state ? !state->at_barrier() : deliveries->empty()", "!state || !state->at_barrier()"),
            ("state->unread = 0;", ""),
        )

    def test_owned_three_tick_trace_and_failure_prefixes(self):
        self.check_body(
            self.fixture, VERIFY,
            ("reference.size() != 3", "reference.size() != 2"),
            ("timed != reference", "timed.size() != reference.size()"),
            ("plain != reference", "plain.size() != reference.size()"),
            ("graph != Trace{ reference.front() }", "graph.empty()"),
            ("sink != graph", "sink.empty()"),
            ("tick <= 3", "tick < 3"),
            ("point.scheduled != 3", "point.scheduled != tick"),
            ("point.outstanding != 3 - tick", "point.outstanding != 0"),
            ("point.remainder != 5", "point.remainder != 0"),
            ("|| point.rows != rows || point.journal != journal", ""),
            ("reference[0].hash == reference[2].hash", "true"),
        )
        self.check_body(self.fixture, ENTRY,
                        ("return egp::native_world_test::multitick::verify();", "return true;"))


if __name__ == "__main__":
    unittest.main()
