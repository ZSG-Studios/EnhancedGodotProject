"""Portable source controls for the independent absolute-time SessionHost fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_host_cases.h"
EXERCISE = "bool exercise(std::size_t workers, Trace &trace)"
START = "if (!host.start(draft, key, std::move(config), 100)) { return false; }"
LIVE = """
    const auto at = [&](std::uint64_t id, const StandaloneOutcome &expected, const Sample &sample) {
        const auto current = host.outcome();
        return host.running() && host.last_update() == id && current && same(*current, expected) &&
                host.latest() == sample && calls[0] == expected.completed && calls[1] == expected.completed;
    };
"""
BASELINE = """
    const StandaloneOutcome cold{ 0, 0, 0, 0, initial_hash };
    if (!at(0, cold, {}) || host.outer_update(99) || !at(0, cold, {}) ||
            !host.outer_update(104) || !at(1, { 0, 0, 0, 4, initial_hash }, {})) { return false; }
"""
DRAW_AND_REFUSAL = """
    const auto idle = host.latest();
    const auto modal = host.latest();
    if (idle != sample || modal != idle || !at(id, expected, sample) ||
            host.outer_update(134) || !at(id, expected, sample)) { return false; }
"""
NO_DEBT = """
    const auto &last = trace.back();
    if (!host.outer_update(135) || !at(5, last->outcome, last) ||
            !host.outer_update(139) || !at(6, { 3, 3, 0, 9, last->outcome.state_hash }, last)) { return false; }
"""
STOP = """
    host.stop(); host.stop();
    if (host.running() || host.latest() || host.outcome() || host.outer_update(149) || host.last_update() != 6) { return false; }
"""


class SessionHostCasesTests(unittest.TestCase):
    def check(self, verify, *changes):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                original = compact(original)
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_real_worker_jobs_and_independent_one_two_worker_traces(self):
        def verify(source):
            exercise = body(source, EXERCISE)
            require_order(exercise,
                          'const auto root = draft.id(key); const auto child = draft.id(leaf);',
                          'const auto coordinator = std::this_thread::get_id();',
                          'config.workers = workers; config.duration = 10; config.max_ticks_per_batch = 1;',
                          '{ Phase::Prepare, 1, [&](const Snapshot &) { threads[0] = std::this_thread::get_id(); ++calls[0]; return Commands{}; }',
                          '{ Phase::Prepare, 2, [&](const Snapshot &) { threads[1] = std::this_thread::get_id(); ++calls[1]; return Commands{}; }',
                          '{ Phase::Simulate, 3, [parent = *root, id = *child](const Snapshot &rows) {'
                          ' const StableId next = rows.at(1).parent ? 0 : parent; return Commands{ Reparent{ id, next, Preserve::Local } }; }',
                          'if (!sample || sample->update_id != id || !sample->epoch || sample->epoch != trace[0]->epoch ||'
                          'threads[0] == coordinator || threads[1] == coordinator || threads[0] == std::thread::id{} ||'
                          'threads[1] == std::thread::id{} || (threads[0] == threads[1]) != (workers == 1)) { return false; }')
            self.assertEqual(body(source, 'bool run_session_host_cases()'), compact('''
                namespace cases = egp::native_world_test::session_host_cases;
                cases::Trace serial{}, parallel{};
                if (!cases::exercise(1, serial) || !cases::exercise(2, parallel)) { return false; }
                for (std::size_t i = 0; i < serial.size(); ++i) {
                    if (serial[i]->update_id != parallel[i]->update_id || serial[i]->epoch == parallel[i]->epoch ||
                            !cases::same(serial[i]->outcome, parallel[i]->outcome) ||
                            serial[i]->records != parallel[i]->records || serial[i]->events != parallel[i]->events) { return false; }
                }
                return true;
            '''))

        self.check(verify,
                   ('config.workers = workers;', 'config.workers = 1;'),
                   ('threads[1] = std::this_thread::get_id();', 'threads[1] = threads[0];'),
                   ('++calls[1];', ''),
                   ('threads[1] == coordinator ||', ''),
                   ('(threads[0] == threads[1]) != (workers == 1)', 'false'),
                   ('rows.at(1).parent ? 0 : parent', 'parent'),
                   ('cases::exercise(2, parallel)', 'cases::exercise(1, parallel)'),
                   ('serial[i]->epoch == parallel[i]->epoch ||', ''),
                   ('|| serial[i]->events != parallel[i]->events', ''))

    def test_absolute_baseline_and_reversal_leave_id_and_live_state_intact(self):
        def verify(source):
            require_order(body(source, EXERCISE), START,
                          'const auto initial = host.outcome(); if (!initial) { return false; } initial_hash = initial->state_hash;',
                          LIVE, BASELINE, DRAW_AND_REFUSAL)
            self.assertEqual(body(source, 'bool same('), compact('''
                return a.scheduled == b.scheduled && a.completed == b.completed && a.outstanding == b.outstanding &&
                        a.remainder == b.remainder && a.state_hash == b.state_hash;
            '''))

        self.check(verify,
                   ('std::move(config), 100', 'std::move(config), 0'),
                   ('host.outer_update(99) || !at(0, cold, {}) ||', ''),
                   ('host.last_update() == id &&', ''),
                   ('host.outer_update(104)', 'host.outer_update(4)'),
                   ('|| !at(1, { 0, 0, 0, 4, initial_hash }, {})', ''),
                   ('host.outer_update(134) || !at(id, expected, sample)', 'host.outer_update(134)'),
                   ('host.outer_update(134)', 'host.outer_update(135)'),
                   ('&& a.state_hash == b.state_hash', ''))

    def test_equal_timestamps_drain_debt_once_and_redraw_never_advances(self):
        def verify(source):
            self.assertIn(compact('using Trace = std::array<Sample, 3>;'), source)
            exercise = body(source, EXERCISE)
            require_order(exercise, LIVE,
                          'for (std::size_t i = 0; i < trace.size(); ++i) { if (!host.outer_update(135)) { return false; }'
                          ' trace[i] = host.latest(); const auto &sample = trace[i]; const auto id = i + 2;',
                          'const StandaloneOutcome expected{ 3, i + 1, 2 - i, 5, sample->outcome.state_hash };',
                          'if (!same(sample->outcome, expected) || !at(id, expected, sample)) { return false; }',
                          DRAW_AND_REFUSAL + '}' + NO_DEBT, STOP)
            self.assertEqual(exercise.count('host.outer_update('), 7)
            self.assertNotIn('returntrue;', exercise)

        self.check(verify,
                   ('using Trace = std::array<Sample, 3>;', 'using Trace = std::array<Sample, 2>;'),
                   ('if (!host.outer_update(135))', 'if (!host.outer_update(135 + i))'),
                   ('const auto id = i + 2;', 'const auto id = 2;'),
                   ('{ 3, i + 1, 2 - i, 5, sample->outcome.state_hash }', '{ 3, i + 1, 0, 5, sample->outcome.state_hash }'),
                   ('const auto modal = host.latest();', 'host.outer_update(135); const auto modal = host.latest();'),
                   ('modal != idle || !at(id, expected, sample) ||', 'modal != idle ||'),
                   ('!host.outer_update(135) || !at(5, last->outcome, last) ||', ''),
                   ('!at(5, last->outcome, last)', '!at(4, last->outcome, last)'),
                   ('{ 3, 3, 0, 9, last->outcome.state_hash }', '{ 3, 3, 0, 5, last->outcome.state_hash }'),
                   ('host.stop(); host.stop();', 'host.stop();'))

    def test_all_immutable_publications_are_compared_after_host_destruction(self):
        retained = '''
            std::vector<Event> journal{ { EventKind::Created, *root, 0 }, { EventKind::Created, *child, *root } };
            for (std::size_t i = 0; i < trace.size(); ++i) {
                const StableId parent = i == 1 ? *root : 0;
                journal.push_back({ EventKind::Reparented, *child, parent });
                const Snapshot rows{ { *root, 0, { 2, 0, 0 } }, { *child, parent, { 0, 3, 0 } } };
                const auto &sample = *trace[i];
                if (sample.update_id != i + 2 || sample.records != rows || sample.events != journal ||
                        !same(sample.outcome, { 3, i + 1, 2 - i, 5, i == 1 ? initial_hash : trace[0]->outcome.state_hash })) {
                    return false;
                }
            }
            return trace[0]->outcome.state_hash != initial_hash;
        '''

        def verify(source):
            self.assertIn(compact('using Sample = std::shared_ptr<const SessionSample>;'), source)
            exercise = body(source, EXERCISE)
            require_order(exercise, 'std::uint64_t initial_hash = 0; { SessionHost host;', STOP + '}' + retained)
            self.assertTrue(exercise.endswith(compact(retained)))

        self.check(verify,
                   ('std::shared_ptr<const SessionSample>', 'std::shared_ptr<SessionSample>'),
                   (STOP + '}' + retained, STOP + retained + '}'),
                   ('const auto &sample = *trace[i];', 'const auto &sample = *trace.back();'),
                   ('|| sample.records != rows', ''),
                   ('|| sample.events != journal', ''),
                   ('i == 1 ? initial_hash : trace[0]->outcome.state_hash', 'sample.outcome.state_hash'),
                   ('return trace[0]->outcome.state_hash != initial_hash;', 'return true;'))


if __name__ == '__main__':
    unittest.main()
