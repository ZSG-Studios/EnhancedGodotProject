"""Source controls for the enrolled Session Pump batch fixture."""

import hashlib
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact
import test_native_world_graph as graph


ROOT = Path(__file__).resolve().parents[3]
WORLD = ROOT / graph.WORLD
FIXTURE = ROOT / graph.FIXTURES / "session_batch_cases.h"
DRIVER = graph.FIXTURES / "session_pump_main.cpp"
INCLUDE = f'includes("{graph.graph("session_pump").as_posix()}")'
RESULTS = (
    "session_pump", "session_pump_failure", "session_host", "session_host_60",
    "session_batch", "session_host_terminal", "session_host_batch",
)
SOURCES = tuple(graph.WORLD / f"{name}.cpp" for name in (
    "session_pump", "session_host", "session_host_60", "standalone", "documents",
    "world_runtime", "tag_snapshot", "sparse_tags", "fixed_step", "lifecycle",
    "system_graph", "type_registry", "component_store", "presentation", "change_set",
    "transform", "query", "runtime_timers", "timers", "runtime_restore", "checkpoint",
    "component_snapshot", "document_history",
)) + (DRIVER,)
HEADERS = tuple(graph.WORLD / f"{name}.h" for name in (
    "session_pump", "session_host", "session_host_60", "standalone", "behavior_player",
    "cooked_scene", "document_history", "documents", "field_migration", "world_runtime",
    "physics_participant", "runtime_tag_policy", "tag_snapshot", "sparse_tags", "fixed_step",
    "lifecycle", "system_graph", "type_registry", "component_store", "component_state",
    "presentation", "change_set", "transform", "query", "session_batch_timers",
    "runtime_timers", "timers", "step_timeline", "runtime_restore", "tick_schedule",
    "checkpoint", "component_snapshot", "scene_operations",
)) + tuple(graph.FIXTURES / f"{name}_cases.h" for name in RESULTS)
ARCHIVE = (graph.WORLD / "world.cpp", graph.WORLD / "scheduler.cpp")
IMPLICIT = {graph.WORLD / f"{name}.h" for name in ("world", "scheduler", "terrain_identity")}


def pinned(path, expected):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    blob = hashlib.sha1(f"blob {len(data)}".encode() + bytes(1) + data).hexdigest()
    if blob != expected:
        raise AssertionError(f"Input drift: {path.name}: {blob} != {expected}")
    return data.decode("utf-8")


CONFIG = 'RuntimeConfig config(std::atomic<unsigned> &jobs, Count limit, unsigned fail_at = 0) const'
CLOSED = 'inline bool closed(const SessionPump &pump, Count id)'
SAME = 'inline bool same(const StandaloneOutcome &a, const StandaloneOutcome &b)'
REFERENCE = 'inline bool reference(const Scene &scene, SessionBatch &ticks)'
PARITY = 'inline bool parity(const Scene &scene, const SessionBatch &ticks, bool timed)'
ACCOUNTING = 'inline bool accounting(const Scene &scene)'
FAILURE = 'inline bool failure(const Scene &scene, bool prior)'
EMPTY = 'inline bool initial_empty(const Scene &scene)'
ENTRY = 'inline bool run_session_batch_cases()'


EXPECTED = {
    CONFIG: """
        RuntimeConfig value;
        value.duration = 10;
        value.max_ticks_per_batch = limit;
        value.systems = { { { Phase::Simulate, 1, [parent = root, id = child, fail_at, &jobs](const Snapshot &rows) {
            if (++jobs == fail_at) {
                return Commands{ Destroy{ 999 } };
            }
            const StableId next = rows.at(1).parent ? 0 : parent;
            return Commands{ Reparent{ id, next, Preserve::Local } };
        } }, {}, {}, {} } };
        return value;
    """,
    CLOSED: """
        return !pump.running() && !pump.latest_batch() && !pump.latest() && !pump.outcome() && pump.last_update() == id;
    """,
    SAME: """
        return a.scheduled == b.scheduled && a.completed == b.completed && a.outstanding == b.outstanding &&
                a.remainder == b.remainder && a.state_hash == b.state_hash;
    """,
    REFERENCE: """
        std::atomic<unsigned> jobs{ 0 };
        SessionPump pump;
        if (!pump.start(scene.draft, scene.key, scene.config(jobs, 1)) || SessionBatchTimers::attach_bounded(pump, 2)) {
            return false;
        }
        std::vector<Event> events{ { EventKind::Created, scene.root, 0 }, { EventKind::Created, scene.child, scene.root } };
        for (Count tick = 1; tick <= 3; ++tick) {
            if (!pump.pump(40 + tick, tick == 1 ? 35 : 0) || pump.latest_batch()) {
                return false;
            }
            const auto sample = pump.latest();
            const StableId parent = tick == 2 ? scene.root : 0;
            events.push_back({ EventKind::Reparented, scene.child, parent });
            const Snapshot rows{ { scene.root, 0, { 2, 0, 0 } }, { scene.child, parent, { 0, 3, 0 } } };
            if (!sample || sample->update_id != 40 + tick || sample->records != rows || sample->events != events ||
                    !same(sample->outcome, { 3, tick, 3 - tick, 5, sample->outcome.state_hash })) {
                return false;
            }
            ticks.push_back(sample);
        }
        return jobs.load() == 3 && ticks[0]->outcome.state_hash != ticks[1]->outcome.state_hash &&
                ticks[0]->outcome.state_hash == ticks[2]->outcome.state_hash;
    """,
    PARITY: """
        std::atomic<unsigned> jobs{ 0 };
        Batch first, second, empty;
        {
            SessionPump pump;
            if (!pump.start_batch(scene.draft, scene.key, scene.config(jobs, 2)) || pump.latest() || pump.latest_batch()) {
                return false;
            }
            std::optional<RuntimeTimers> timers;
            if (timed) {
                if (pump.pump(0, 35) || pump.last_update() || pump.latest_batch() || SessionBatchTimers::attach_bounded(pump, 0)) {
                    return false;
                }
                timers = SessionBatchTimers::attach_bounded(pump, 2);
                if (!timers || SessionBatchTimers::attach_bounded(pump, 2) ||
                        timers->schedule(scene.root, scene.child, 1, 11, 1) != 1 ||
                        timers->schedule(scene.root, scene.child, 1, 33, 3) != 2) {
                    return false;
                }
            }
            const auto alias = timers;
            if (!pump.pump(41, 35)) {
                return false;
            }
            first = pump.latest_batch();
            const auto owing = [&] {
                const auto now = pump.outcome();
                return pump.running() && pump.last_update() == 41 && jobs.load() == 2 && now &&
                        same(*now, ticks[1]->outcome) && pump.latest_batch() == first && pump.latest() == first->back();
            };
            if (!first || first->size() != 2 || !first->front() || !first->back() || !owing() ||
                    pump.pump(41, 0) || pump.pump(40, 10) || pump.pump(0, 10) || !owing() ||
                    SessionBatchTimers::attach_bounded(pump, 2) || !pump.pump(42, 0)) {
                return false;
            }
            second = pump.latest_batch();
            if (!second || second->size() != 1 || !second->front() || pump.latest() != second->front() ||
                    pump.last_update() != 42 || jobs.load() != 3 || !pump.pump(43, 0)) {
                return false;
            }
            empty = pump.latest_batch();
            const auto end = pump.outcome();
            if (!empty || !empty->empty() || empty != pump.latest_batch() || pump.latest() != second->front() ||
                    pump.last_update() != 43 || !end || !same(*end, ticks[2]->outcome) || jobs.load() != 3) {
                return false;
            }
            const Due expected{ { 1, { 1, scene.root, scene.child, 1, 11 } }, { 3, { 2, scene.root, scene.child, 1, 33 } } };
            if (timed && (alias->take_due() != expected || timers->take_due() != Due{})) {
                return false;
            }
            pump.stop();
            pump.stop();
            if (!closed(pump, 43) || pump.pump(44, 10) || SessionBatchTimers::attach_bounded(pump, 2) ||
                    (timed && alias->take_due())) {
                return false;
            }
        }
        if (first->size() != 2 || second->size() != 1 || !empty->empty() || jobs.load() != 3) {
            return false;
        }
        for (Count i = 0; i < 3; ++i) {
            const auto &sample = i < 2 ? (*first)[i] : second->front();
            if (!sample || !sample->epoch || sample->epoch != first->front()->epoch || sample->update_id != (i < 2 ? 41u : 42u) ||
                    !same(sample->outcome, ticks[i]->outcome) || sample->records != ticks[i]->records || sample->events != ticks[i]->events) {
                return false;
            }
        }
        return true;
    """,
    ACCOUNTING: """
        std::atomic<unsigned> jobs{ 0 };
        auto config = scene.config(jobs, 2);
        config.duration = 1;
        SessionPump pump;
        if (!pump.start_batch(scene.draft, scene.key, std::move(config)) || !pump.pump(41, 3)) {
            return false;
        }
        const auto first = pump.latest_batch();
        const auto last = pump.latest();
        const auto preserved = [&] {
            const auto now = pump.outcome();
            return pump.running() && pump.last_update() == 42 && jobs.load() == 2 && pump.latest_batch() == first &&
                    pump.latest() == last && now && same(*now, last->outcome);
        };
        if (!first || first->size() != 2 || !last || first->back() != last ||
                !same(last->outcome, { 3, 2, 1, 0, last->outcome.state_hash }) ||
                pump.pump(42, (std::numeric_limits<Count>::max)()) || !preserved() || pump.pump(42, 0) || !preserved() ||
                !pump.pump(43, 0)) {
            return false;
        }
        const auto next = pump.latest_batch();
        if (!next || next == first || next->size() != 1 || !next->front() || next->front() != pump.latest() ||
                next->front()->update_id != 43 || !same(next->front()->outcome, { 3, 3, 0, 0, next->front()->outcome.state_hash }) ||
                jobs.load() != 3 || first->back() != last || last->update_id != 41) {
            return false;
        }
        if (!pump.pump(44, 0) || pump.latest() != next->front()) {
            return false;
        }
        const auto empty = pump.latest_batch();
        if (!empty || !empty->empty() || !pump.pump(45, 1)) {
            return false;
        }
        const auto fourth = pump.latest_batch();
        return fourth && fourth->size() == 1 && fourth->front() && pump.latest() == fourth->front() &&
                fourth->front()->update_id == 45 && same(fourth->front()->outcome, { 4, 4, 0, 0, last->outcome.state_hash }) &&
                empty->empty() && next->front()->outcome.completed == 3 && jobs.load() == 4;
    """,
    FAILURE: """
        std::atomic<unsigned> jobs{ 0 };
        SessionPump pump;
        const unsigned failed = prior ? 3 : 2;
        if (!pump.start_batch(scene.draft, scene.key, scene.config(jobs, 2, failed))) {
            return false;
        }
        const auto timers = SessionBatchTimers::attach_bounded(pump, 2);
        if (!timers || timers->schedule(scene.root, scene.child, 1, 11, failed - 1) != 1 ||
                timers->schedule(scene.root, scene.child, 1, 22, failed) != 2) {
            return false;
        }
        const auto alias = *timers;
        Batch held;
        if (prior) {
            if (!pump.pump(40, 10)) {
                return false;
            }
            held = pump.latest_batch();
            if (!held || held->size() != 1 || !held->front() || pump.latest() != held->front()) {
                return false;
            }
        }
        const Due prefix{ { failed - 1, { 1, scene.root, scene.child, 1, 11 } } };
        if (pump.pump(41, 35) || jobs.load() != failed || !closed(pump, 41) ||
                pump.pump(42, 0) || !closed(pump, 41) || jobs.load() != failed ||
                alias.take_due() != prefix || timers->take_due()) {
            return false;
        }
        return !prior || (held->size() == 1 && held->front()->update_id == 40 && held->front()->outcome.completed == 1 &&
                held->front()->records == Snapshot{ { scene.root, 0, { 2, 0, 0 } }, { scene.child, 0, { 0, 3, 0 } } } &&
                held->front()->events == std::vector<Event>{ { EventKind::Created, scene.root, 0 },
                        { EventKind::Created, scene.child, scene.root }, { EventKind::Reparented, scene.child, 0 } });
    """,
    EMPTY: """
        std::atomic<unsigned> jobs{ 0 };
        SessionPump pump;
        if (!pump.start_batch(scene.draft, scene.key, scene.config(jobs, 2)) || pump.latest_batch() ||
                !pump.pump(1, 0)) {
            return false;
        }
        const auto empty = pump.latest_batch();
        return pump.running() && empty && empty->empty() && !pump.latest() && pump.last_update() == 1 &&
                !SessionBatchTimers::attach_bounded(pump, 2) && jobs.load() == 0;
    """,
    ENTRY: """
        namespace cases = egp::native_world_test::session_batch_cases;
        const cases::Scene scene;
        cases::SessionBatch ticks;
        if (!scene.root || scene.root >= scene.child || scene.root == 999 || scene.child == 999 ||
                !cases::reference(scene, ticks)) {
            return false;
        }
        const bool empty = cases::initial_empty(scene);
        const bool plain = cases::parity(scene, ticks, false);
        const bool timed = cases::parity(scene, ticks, true);
        const bool overflow = cases::accounting(scene);
        const bool failed = cases::failure(scene, false);
        const bool retained = cases::failure(scene, true);
        return empty && plain && timed && overflow && failed && retained;
    """,
}


class SessionBatchCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = compact(pinned(FIXTURE, "342eae8762dc0f593e3d48212fcae59cca34aaa5"))
        cls.header = compact(pinned(WORLD / "session_pump.h", "81584d7bc64bdeb04f7950285fa5c93995f57b8e"))
        cls.pump = compact(pinned(WORLD / "session_pump.cpp", "08094e144f0ec2d23862af9a14af866c00232235"))
        cls.attachment = compact(pinned(WORLD / "session_batch_timers.h", "ec0f6065ea1e019a33bdc13e9dfdbebd2df6138b"))
        for name, blob in (
            ("standalone.h", "7e565e050cf4b6b69088bfc2fd29bca5cd521d01"),
            ("world_runtime.h", "5f7658568d8c0396dca7dccdbedd2cff1c3a8434"),
            ("world_runtime.cpp", "99815812b4653d886c294f92a3cb8b87ee705eff"),
        ):
            pinned(WORLD / name, blob)
        pinned(WORLD / "runtime_timers.h", "caa979a3ad2994ca92e997d89c649f1d05344205")
        pinned(WORLD / "runtime_timers.cpp", "bffae4c02a38e2ce9f7642de0a63587c8fbd9183")

    def verify_body(self, signature, actual):
        self.assertEqual(actual, compact(EXPECTED[signature]))

    def check(self, signature, *mutations):
        actual = body(self.fixture, signature)
        self.verify_body(signature, actual)
        for original, replacement in mutations:
            with self.subTest(signature=signature, original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(actual.count(needle), 1)
                mutant = actual.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, actual)
                with self.assertRaises(AssertionError):
                    self.verify_body(signature, mutant)

    def test_reference_compares_all_fields_and_only_runs_cap_one(self):
        self.check(CONFIG, ("value.max_ticks_per_batch = limit;", "value.max_ticks_per_batch = 1;"),
                   ("++jobs == fail_at", "jobs == fail_at"),
                   ("Destroy{ 999 }", "Destroy{ id }"),
                   ("Reparent{ id, next, Preserve::Local }", "Reparent{ id, next, Preserve::World }"))
        self.check(SAME, ("a.state_hash == b.state_hash", "true"),
                   ("a.outstanding == b.outstanding &&", ""))
        self.check(REFERENCE,
                   ("scene.config(jobs, 1)", "scene.config(jobs, 2)"),
                   ("tick == 1 ? 35 : 0", "tick == 1 ? 35 : 10"),
                   ("|| pump.latest_batch()", ""),
                   ("sample->records != rows || sample->events != events", "false"),
                   ("{ 3, tick, 3 - tick, 5, sample->outcome.state_hash }",
                    "{ 3, tick, 0, 5, sample->outcome.state_hash }"),
                   ("ticks[0]->outcome.state_hash == ticks[2]->outcome.state_hash", "true"))

    def test_empty_stale_and_debt_are_distinct_and_retained_values_survive(self):
        self.check(EMPTY, ("pump.pump(1, 0)", "pump.pump(0, 0)"),
                   ("empty && empty->empty() && !pump.latest()", "empty && !pump.latest()"),
                   ("&& jobs.load() == 0", ""))
        self.check(PARITY,
                   ("scene.config(jobs, 2)", "scene.config(jobs, 1)"),
                   ("SessionBatchTimers::attach_bounded(pump, 0)", "false"),
                   ("if (timed) {", "if (true) {"),
                   ("const auto alias = timers;", "const auto &alias = timers;"),
                   ("timers->schedule(scene.root, scene.child, 1, 33, 3)", "timers->schedule(scene.root, scene.child, 1, 33, 2)"),
                   ("pump.pump(41, 0) || pump.pump(40, 10) || pump.pump(0, 10) || !owing()", "false"),
                   ("pump.pump(41, 0) ||", ""),
                   ("pump.pump(40, 10) ||", ""),
                   ("pump.pump(0, 10) ||", ""),
                   ("pump.latest_batch() == first && pump.latest() == first->back()", "true"),
                   ("!pump.pump(42, 0)", "!pump.pump(42, 10)"),
                   ("!pump.pump(43, 0)", "!pump.pump(43, 10)"),
                   ("!empty->empty() || empty != pump.latest_batch()", "false"),
                   ("alias->take_due() != expected || timers->take_due() != Due{}",
                    "timers->take_due() != expected || alias->take_due() != Due{}"),
                   ("timers->take_due() != Due{}", "false"),
                   ("{ 3, { 2, scene.root, scene.child, 1, 33 } }", "{ 2, { 2, scene.root, scene.child, 1, 33 } }"),
                   ("(timed && alias->take_due())", "false"),
                   ("sample->epoch != first->front()->epoch", "false"),
                   ("sample->records != ticks[i]->records || sample->events != ticks[i]->events", "false"),
                   ("if (first->size() != 2", "return true; if (first->size() != 2"))

    def test_overflow_consumes_id_and_recovery_drains_original_debt(self):
        self.check(ACCOUNTING,
                   ("pump.last_update() == 42", "pump.last_update() == 41"),
                   ("pump.latest_batch() == first && pump.latest() == last", "true"),
                   ("pump.pump(42, (std::numeric_limits<Count>::max)())", "pump.pump(42, 0)"),
                   ("|| !preserved() || pump.pump(42, 0) || !preserved()", ""),
                   ("!pump.pump(43, 0)", "!pump.pump(43, 1)"),
                   ("next->front()->update_id != 43", "false"),
                   ("if (!pump.pump(44, 0) || pump.latest() != next->front())", "if (false)"),
                   ("!empty->empty() || !pump.pump(45, 1)", "!empty->empty()"),
                   ("{ 4, 4, 0, 0, last->outcome.state_hash }", "{ 4, 4, 0, 0, fourth->front()->outcome.state_hash }"))

    def test_failed_calls_hide_publication_but_drain_only_the_committed_timer_prefix(self):
        self.check(CLOSED, ("&& !pump.latest_batch() && !pump.latest()", ""),
                   ("pump.last_update() == id", "true"))
        self.check(FAILURE,
                   ("const unsigned failed = prior ? 3 : 2;", "const unsigned failed = 2;"),
                   ("const auto alias = *timers;", "const auto &alias = *timers;"),
                   ("timers->schedule(scene.root, scene.child, 1, 22, failed)", "timers->schedule(scene.root, scene.child, 1, 22, failed - 1)"),
                   ("if (!pump.pump(40, 10))", "if (false)"),
                   ("pump.pump(41, 35)", "false"),
                   ("pump.pump(42, 0) || !closed(pump, 41) || jobs.load() != failed", "false"),
                   ("alias.take_due() != prefix || timers->take_due()", "alias.take_due() != prefix"),
                   ("const Due prefix{ { failed - 1", "const Due prefix{ { failed"),
                   ("held->front()->update_id == 40", "true"),
                   ("held->front()->records == Snapshot", "pump.latest()->records == Snapshot"),
                   ("held->front()->events == std::vector<Event>", "pump.latest()->events == std::vector<Event>"))
        self.check(ENTRY,
                   ("cases::parity(scene, ticks, false)", "true"),
                   ("cases::parity(scene, ticks, true)", "cases::parity(scene, ticks, false)"),
                   ("cases::failure(scene, false)", "true"),
                   ("cases::failure(scene, true)", "cases::failure(scene, false)"),
                   ("return empty && plain && timed && overflow && failed && retained;", "return true;"))

    def test_batch_provider_and_attachment_use_the_canonical_paths(self):
        self.assertIn(compact("using SessionBatch = std::vector<std::shared_ptr<const SessionSample>>;"), self.header)
        self.assertIn(compact("if (batch_limit) { return advance_batch(elapsed); }"), self.pump)
        self.assertIn(compact("if (!pump.running() || !pump.batch_limit || pump.last != 0)"), self.attachment)
        self.assertIn(compact("return RuntimeTimers::attach_bounded(pump.session, capacity);"), self.attachment)

    def assert_driver(self, code):
        self.assertEqual(re.findall(graph.CPP_INCLUDE, code, re.M), [f"{name}_cases.h" for name in RESULTS])
        calls = "".join(f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);' for name in RESULTS)
        passed = " && ".join(f"{name}_passed" for name in RESULTS)
        self.assertEqual(body(compact(code), "int main()"),
                         compact(f"{calls} return {passed} ? EXIT_SUCCESS : EXIT_FAILURE;"))

    def assert_manifest(self, target, archive):
        checker = graph.NativeWorldGraphTests()
        self.assertEqual(tuple(checker.entries(target, "add_files", SOURCES)), SOURCES)
        self.assertEqual(tuple(checker.entries(target, "add_headerfiles", HEADERS)), HEADERS)
        self.assertEqual(tuple(checker.entries(archive, "add_files", ARCHIVE)), ARCHIVE)
        self.assertEqual(re.findall(r'\badd_deps\s*\("([^"]+)"\)', target), ["egp-world"])
        self.assertIn('set_kind("static")', archive)
        self.assertEqual((len(SOURCES), len(ARCHIVE), len(HEADERS)), (24, 2, 40))

    def assert_registration(self, root):
        self.assertEqual(root.count(INCLUDE), 1)
        branch = re.search(r'^if os\.getenv\("EGP_NATIVE_WORLD_ONLY"\) == "1" then\n(.*?)^end\b', root, re.M | re.S)
        self.assertIsNotNone(branch)
        self.assertIn('includes("egp-tools/xmake/native_world_transition.lua")\n    ' + INCLUDE
                      + '\n    includes("egp-tools/xmake/native_world_editor_input.lua")', branch[1])

    def assert_omissions_rejected(self, source, verify, entries):
        for entry in entries:
            with self.subTest(omission=entry):
                self.assertEqual(source.count(entry), 1)
                with self.assertRaises(AssertionError):
                    verify(source.replace(entry, "", 1))

    def test_batch_fixture_is_a_required_result_in_the_enrolled_target(self):
        checker = graph.NativeWorldGraphTests()
        driver = graph.source(DRIVER)
        target = checker.targets("session_pump", ["egp-world-session-pump"])["egp-world-session-pump"]
        archive = checker.targets("", ["egp-world", "egp-world-headless"])["egp-world"]
        root = graph.lua(Path("xmake.lua"))
        self.assert_driver(driver)
        self.assert_manifest(target, archive)
        self.assert_registration(root)
        reached = checker.headers(SOURCES + ARCHIVE)
        self.assertEqual(reached, set(HEADERS) | IMPLICIT)
        self.assertEqual(len(reached), 43)
        self.assert_omissions_rejected(root, self.assert_registration, (INCLUDE,))
        self.assert_omissions_rejected(target, lambda code: self.assert_manifest(code, archive), (
            'path.join(world, "runtime_timers.cpp"),',
            'path.join(world, "runtime_timers.h"),',
            'path.join(world, "session_batch_timers.h"),',
            *(f'path.join(fixtures, "{name}_cases.h")' for name in RESULTS[-3:]),
        ))
        self.assert_omissions_rejected(driver, self.assert_driver, (
            *(f'#include "{name}_cases.h"' for name in RESULTS[-3:]),
            *(f'const bool {name}_passed = run_suite("{name}", ::run_{name}_cases);' for name in RESULTS[-3:]),
            *(f" && {name}_passed" for name in RESULTS[-3:]),
        ))


if __name__ == "__main__":
    unittest.main()
