"""Portable source controls for the scheduled SessionHost terminal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_host_terminal_cases.h"
EXERCISE = 'bool exercise(std::size_t workers, bool fail, Held &held)'
THROWER = '''
    { { Phase::Simulate, 1, [&](const Snapshot &rows) -> Commands {
        producers[0].record(rows, initial, detached);
        if (fail && producers[0].calls == 2) { reached_throw = true; throw ProducerFailure{}; }
        return {};
    } }, {}, {}, {} }
'''
PEER = '''
    { { Phase::Simulate, 2, [&](const Snapshot &rows) {
        producers[1].record(rows, initial, detached);
        const StableId parent = producers[1].calls == 1 ? 0 : *root;
        return Commands{ Reparent{ *child, parent, Preserve::Local } };
    } }, {}, {}, {} }
'''
PUBLISH = '''
    { { Phase::Publish, 3, [&](const Snapshot &rows) {
        ++publishes;
        published_rows = published_rows && rows == (publishes == 1 ? detached : initial);
        return Commands{};
    } }, {}, {}, {} }
'''
FIRST = '''
    const auto before = host.outcome();
    if (!before || !host.outer_update(125) || host.last_update() != 1 || !workers_seen(1) ||
            publishes != 1 || !published_rows || reached_throw) { return false; }
'''
SECOND = '''
    if (!retained() || host.outer_update(125) != !fail || host.last_update() != 2 ||
            !workers_seen(2) || reached_throw != fail || !published_rows || publishes != (fail ? 1u : 2u)) {
        return false;
    }
'''
CLOSED = '''
    if (!closed() || host.outer_update(125) || host.outer_update(135) || host.start(draft, key, {}, 135) || !closed()) {
        return false;
    }
    host.stop(); host.stop();
    if (!closed() || !retained()) { return false; }
'''
AFTER_DESTRUCTION = 'return retained() && workers_seen(2) && publishes == (fail ? 1u : 2u) && published_rows;'


class SessionHostTerminalCasesTests(unittest.TestCase):
    def check(self, verify, *changes):
        source = compact(FIXTURE.read_text(encoding='utf-8'))
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                changed = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_equal_time_dispatch_waits_for_both_independent_producers(self):
        def verify(source):
            exercise = body(source, EXERCISE)
            jobs = body(exercise, 'config.systems =')
            for job in (THROWER, PEER, PUBLISH):
                self.assertEqual(jobs.count(compact(job)), 1)
            self.assertEqual(jobs.count('Phase::'), 3)
            self.assertEqual(body(source, 'void record('), compact('''
                ++calls; const auto current = std::this_thread::get_id();
                if (calls == 1) { worker = current; }
                valid = valid && current == worker && rows == (calls == 1 ? initial : detached);
            '''))
            require_order(exercise,
                          'config.workers = workers; config.duration = 10; config.max_ticks_per_batch = 1;',
                          'const auto workers_seen = [&](unsigned count) { for (const auto &producer : producers) { '
                          'if (!producer.valid || producer.calls != count || producer.worker == owner || producer.worker == std::thread::id{}) { '
                          'return false; } } return (producers[0].worker == producers[1].worker) == (workers == 1); };',
                          'if (!host.start(draft, key, std::move(config), 100)) { return false; }', FIRST, SECOND)
            self.assertNotIn('returntrue;', exercise)

        self.check(verify,
                   ('fail && producers[0].calls == 2', 'producers[0].calls == 2'),
                   ('throw ProducerFailure{};', ''),
                   (PEER, PEER.replace('}, {}, {}, {} }', '}, {}, {}, { 1 } }')),
                   ('producers[1].record(rows, initial, detached);', ''),
                   ('++publishes;', ''),
                   ('producer.worker == owner ||', ''),
                   ('== (workers == 1)', '== true'),
                   ('host.last_update() != 1 ||', ''),
                   ('host.outer_update(125) != !fail', 'host.outer_update(135) != !fail'),
                   ('!workers_seen(2) ||', ''),
                   ('reached_throw != fail ||', ''),
                   ('publishes != (fail ? 1u : 2u)', 'publishes < 1'))
        source = compact(FIXTURE.read_text(encoding='utf-8'))
        first, peer = compact(THROWER), compact(PEER)
        reordered = source.replace(first, '@first@', 1).replace(peer, first, 1).replace('@first@', peer, 1)
        self.assertNotEqual(reordered, source)
        verify(reordered)

    def test_terminal_state_precedes_stop_and_retained_frame_survives_destruction(self):
        def verify(source):
            held = body(source, 'struct Held')
            self.assertEqual(held, compact('std::shared_ptr<const SessionSample> sample; std::shared_ptr<const PresentationFrame> frame;'))
            exercise = body(source, EXERCISE)
            require_order(exercise,
                          'const auto retained = [&] { if (!held.sample || !held.frame) { return false; }',
                          'return sample.epoch && sample.update_id == 1 && sample.records == detached && sample.events == first_events &&'
                          'result.scheduled == 2 && result.completed == 1 && result.outstanding == 1 && result.remainder == 5 &&'
                          'result.state_hash == hash && frame.epoch == sample.epoch && frame.tick == 1 && frame.alpha == 1.0 &&'
                          'frame.delta.reset() && pose != frame.transforms.end() && pose->second.origin == Vec3{ 0, 3, 0 };',
                          '{ SessionHost host;', FIRST,
                          'held.sample = host.latest(); const auto first = host.outcome(); '
                          'if (!first || !held.sample || first->state_hash == before->state_hash) { return false; }',
                          'hash = first->state_hash; { const std::vector<LocalBasis> bases; '
                          'held.frame = extract_presentation({ held.sample->records, bases, held.sample->epoch, held.sample->outcome.completed }); }',
                          SECOND,
                          'const auto closed = [&] { return !host.running() && !host.latest() && !host.outcome() && host.last_update() == 2; };'
                          'if (fail) { if (!closed()) { return false; } } else {',
                          'events.push_back({ EventKind::Reparented, *child, *root });',
                          'if (!host.running() || !live || !second || second->update_id != 2 || second->epoch != held.sample->epoch ||'
                          'second->records != initial || second->events != events || second->outcome.state_hash != before->state_hash ||'
                          'live->state_hash != before->state_hash || live->scheduled != 2 || live->completed != 2 ||'
                          'live->outstanding != 0 || live->remainder != 5) { return false; } host.stop(); }',
                          CLOSED + '}' + AFTER_DESTRUCTION)
            self.assertTrue(exercise.endswith(compact(AFTER_DESTRUCTION)))

        self.check(verify,
                   ('std::shared_ptr<const PresentationFrame>', 'std::shared_ptr<PresentationFrame>'),
                   ('hash = first->state_hash;', 'hash = 0;'),
                   ('frame.tick == 1 &&', ''),
                   ('sample.events == first_events &&', ''),
                   ('if (fail) { if (!closed())', 'if (fail) { host.stop(); if (!closed())'),
                   ('host.outer_update(135) ||', ''),
                   ('host.start(draft, key, {}, 135) ||', ''),
                   ('second->records != initial ||', ''),
                   ('live->outstanding != 0 ||', ''),
                   (CLOSED + '}' + AFTER_DESTRUCTION, CLOSED + AFTER_DESTRUCTION + '}'))

    def test_both_worker_counts_and_control_twins_are_required_with_exceptions(self):
        def verify(source):
            guard = '#if defined(__cpp_exceptions) || defined(_CPPUNWIND)'
            self.assertIn(compact(guard + ' namespace egp::native_world_test::host_terminal {'), source)
            self.assertEqual(body(source, 'bool run_session_host_terminal_cases()'), compact(guard + '''
                namespace cases = egp::native_world_test::host_terminal;
                std::array<cases::Held, 4> traces{};
                const bool serial = cases::exercise(1, false, traces[0]);
                const bool serial_failure = cases::exercise(1, true, traces[1]);
                const bool parallel = cases::exercise(2, false, traces[2]);
                const bool parallel_failure = cases::exercise(2, true, traces[3]);
                if (!serial || !serial_failure || !parallel || !parallel_failure) { return false; }
                const auto &first = *traces[0].sample;
                for (const auto &trace : traces) {
                    if (trace.sample->records != first.records || trace.sample->events != first.events ||
                            trace.sample->outcome.state_hash != first.outcome.state_hash) { return false; }
                }
                return true;
                #else
                return false;
                #endif
            '''))

        self.check(verify,
                   ('cases::exercise(2, false, traces[2])', 'cases::exercise(1, false, traces[2])'),
                   ('cases::exercise(2, true, traces[3])', 'cases::exercise(2, false, traces[3])'),
                   ('|| !parallel_failure', ''),
                   ('trace.sample->events != first.events ||', ''),
                   ('#else return false; #endif', '#else return true; #endif'))


if __name__ == '__main__':
    unittest.main()
