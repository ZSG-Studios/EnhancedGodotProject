"""Portable source controls for the SessionHost batch parity fixture."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact as compact_cpp, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/session_host_batch_cases.h"
ORIGIN = "constexpr Count origin = 900'000, boundary = origin + 66'667;"
REVALIDATE = '''
    return first->size() == 2 && second->size() == 2 &&
            exact({ first->front(), first->back(), second->front(), second->back() }, reference, true);
'''
PAUSE = '''
    if (pause) {
        if (!host.pause_solo_us(now) || host.outer_update_us(now + 250'000) ||
                host.latest_batch() != first || host.latest() != held || !live(host, 1, 2) ||
                !host.resume_solo_us(now + 500'000)) { return false; }
        now += 500'000;
    }
'''


def compact(text):
    return compact_cpp(re.sub(r"(?<=\d)'(?=\d)", '', text))


def ordered(source, *fragments):
    require_order(source, *(compact(fragment) for fragment in fragments))


class HostBatchCasesTests(unittest.TestCase):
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

    def test_real_cook_and_draft_routes_cover_both_hosts_and_pause(self):
        def verify(source):
            self.assertIn(compact('constexpr StableId root = 71, child = 83;'), source)
            self.assertEqual(body(source, 'bool run_session_host_batch_cases()'), compact(
                'return egp::native_world_test::host_batch::run();'))
            run = body(source, 'bool run()')
            ordered(run,
                    'auto draft = Draft::rehydrate(std::move(scene), { { key, root }, { leaf, child } }, {}, 100);',
                    'if (!draft) { return false; } const History history(std::move(*draft));',
                    'const CookSelection selected(history, history.revision(), entry, key.scene, key, root, { { key, root } });',
                    'const auto product = cook_entry(history, selected); Trace reference{};',
                    'if (!product || !ordinary(history.current(), reference) || !exact(reference, reference, false)) { return false; }',
                    'for (bool cooked : { false, true }) { if (!paired(history.current(), *product, reference, cooked, false, false) ||'
                    ' !paired(history.current(), *product, reference, cooked, true, false) ||'
                    ' !paired(history.current(), *product, reference, cooked, false, true)) { return false; } }',
                    'return failed_prefix(history.current());')
            self.assertNotIn('returntrue;', run)
            ordered(body(source, 'bool paired('),
                    '''if (raw) { SessionHost host; auto c = config(calls, 2); c.duration = 50'000;
                    if (!(cooked ? host.start_cooked_batch(product, std::move(c), origin)
                                 : host.start_batch(draft, key, std::move(c), origin)) ||
                            host.start_batch(draft, key, config(calls, 2), origin + 1) ||
                            !admissions(host, [&](unsigned) { return host.outer_update(origin + 200'001); }, calls, first, second)) { return false; }
                    } else { SessionHost60 host;
                    if (!(cooked ? host.start_cooked_batch(product, config(calls, 2))
                                 : host.start_batch(draft, key, config(calls, 2))) ||
                            host.outer_update_us(origin) || !host.begin_us(origin) || host.begin_us(origin + 1)) { return false; }''')

        self.check(verify,
                   ('{ leaf, child } }, {}, 100', '{ leaf, root } }, {}, 100'),
                   ('const auto product = cook_entry(history, selected);', 'const auto product = std::nullopt;'),
                   ('for (bool cooked : { false, true })', 'for (bool cooked : { false })'),
                   ('!paired(history.current(), *product, reference, cooked, true, false) ||', ''),
                   ('host.start_cooked_batch(product, std::move(c), origin)', 'host.start_cooked(product, std::move(c), origin)'),
                   ('host.start_cooked_batch(product, config(calls, 2))', 'host.start_batch(draft, key, config(calls, 2))'),
                   ('host.start_batch(draft, key, config(calls, 2), origin + 1) ||', ''),
                   ("host.outer_update(origin + 200'001)", "host.outer_update(origin + 200'000)"),
                   ('host.outer_update_us(origin) || !host.begin_us(origin)', '!host.begin_us(origin)'))

    def test_ordinary_reference_and_batch_counts_at_equal_time(self):
        def verify(source):
            self.assertIn(compact(ORIGIN), source)
            self.assertEqual(body(source, 'bool counters('), compact('''
                return value.scheduled == 4 && value.completed == tick && value.outstanding == 4 - tick && value.remainder == 1;
            '''))
            self.assertEqual(body(source, 'bool live('), compact('''
                const auto value = host.outcome(); const auto last = host.latest();
                return host.running() && host.last_update() == id && value && counters(*value, tick) && last &&
                        last->outcome.state_hash == value->state_hash && counters(last->outcome, tick);
            '''))
            self.assertEqual(body(source, 'bool ordinary('), compact('''
                std::atomic<unsigned> calls{ 0 }; SessionHost60 host;
                if (!host.start(draft, key, config(calls, 1)) || !host.begin_us(origin)) { return false; }
                for (Count id = 1; id <= 4; ++id) {
                    if (!host.outer_update_us(boundary) || !live(host, id, id) || calls.load() != id || host.latest_batch()) { return false; }
                    trace[id - 1] = host.latest();
                }
                return true;
            '''))
            self.assertEqual(body(source, 'bool admissions('), compact('''
                if (!host.running() || host.last_update() || host.latest() || host.latest_batch() || !update(1)) { return false; }
                first = host.latest_batch();
                if (!first || first->size() != 2 || first->back() != host.latest() || !live(host, 1, 2) ||
                        calls.load() != 2 || !update(2)) { return false; }
                second = host.latest_batch();
                if (!second || second == first || second->size() != 2 || second->back() != host.latest() ||
                        !live(host, 2, 4) || calls.load() != 4 || !update(3)) { return false; }
                const auto empty = host.latest_batch();
                if (!empty || !empty->empty() || host.latest() != second->back() || !live(host, 3, 4) || calls.load() != 4) { return false; }
                host.stop();
                return !host.running() && !host.latest_batch() && !host.latest() && !host.outcome() && host.last_update() == 3;
            '''))

        self.check(verify,
                   (ORIGIN, ORIGIN.replace("66'667", "66'666")),
                   ('value.outstanding == 4 - tick &&', ''),
                   ('id <= 4', 'id <= 3'),
                   ('!host.outer_update_us(boundary) || !live(host, id, id)', '!host.outer_update_us(boundary + id) || !live(host, id, id)'),
                   ('calls.load() != id || host.latest_batch()', 'calls.load() != id'),
                   ('first->back() != host.latest() ||', ''),
                   ('|| !update(2)', ''),
                   ('second == first ||', ''),
                   ('!empty || !empty->empty() ||', ''),
                   ('!live(host, 3, 4)', '!live(host, 2, 4)'))
        scheduled, remainder = divmod(66_667 * 3, 50_000)
        self.assertEqual((scheduled, remainder), (4, 1))
        self.assertEqual([scheduled - tick for tick in range(1, 5)], [3, 2, 1, 0])

    def test_reversal_and_pause_preserve_both_held_readers_until_equal_drain(self):
        def verify(source):
            ordered(body(source, 'bool paired('),
                    '''Count now = boundary; auto update = [&](unsigned id) {
                    if (id == 2) { const auto held = host.latest();
                        if (host.outer_update_us(now - 1) || host.latest_batch() != first || host.latest() != held || !live(host, 1, 2)) {
                            return false;
                        }''', PAUSE,
                    '''if (host.latest_batch() != first || host.latest() != held || !live(host, 1, 2) || calls.load() != 2) { return false; }
                    } return host.outer_update_us(now); };
                    if (!admissions(host, update, calls, first, second)) { return false; } }''' + REVALIDATE)

        self.check(verify,
                   ('host.outer_update_us(now - 1)', 'host.outer_update_us(now)'),
                   ('if (id == 2)', 'if (id == 3)'),
                   (PAUSE, PAUSE.replace("host.outer_update_us(now + 250'000) ||", '')),
                   (PAUSE, PAUSE.replace('host.latest() != held ||', '')),
                   ("host.resume_solo_us(now + 500'000)", "host.resume_solo_us(now + 250'000)"),
                   ("now += 500'000;", ''),
                   ('return host.outer_update_us(now);', 'return host.outer_update_us(now + 1);'),
                   ('} }' + REVALIDATE, '}' + REVALIDATE + '}'))

    def test_retained_samples_match_reference_values_after_destruction(self):
        def verify(source):
            self.assertIn(compact('using Batch = std::shared_ptr<const SessionBatch>;'), source)
            self.assertIn(compact('using Trace = std::array<std::shared_ptr<const SessionSample>, 4>;'), source)
            self.assertTrue(body(source, 'bool paired(').endswith(compact('}' + REVALIDATE)))
            self.assertEqual(body(source, 'bool exact('), compact('''
                std::vector<Event> journal{ { EventKind::Created, root, 0 }, { EventKind::Created, child, root } };
                for (Count i = 0; i < 4; ++i) {
                    const auto &sample = trace[i]; const StableId parent = i % 2 ? root : 0;
                    journal.push_back({ EventKind::Reparented, child, parent });
                    if (!sample || !sample->epoch || sample->epoch != trace.front()->epoch ||
                            (grouped && sample->epoch == reference.front()->epoch) ||
                            sample->update_id != (grouped ? i / 2 + 1 : i + 1) || !counters(sample->outcome, i + 1) ||
                            sample->records != Snapshot{ { root, 0, { 2, 0, 0 } }, { child, parent, { 0, 3, 0 } } } ||
                            sample->events != journal || sample->outcome.state_hash != reference[i]->outcome.state_hash) { return false; }
                }
                return true;
            '''))

        self.check(verify,
                   ('std::shared_ptr<const SessionBatch>', 'std::shared_ptr<SessionBatch>'),
                   ('grouped && sample->epoch == reference.front()->epoch', 'false'),
                   ('grouped ? i / 2 + 1 : i + 1', 'i + 1'),
                   ('sample->events != journal ||', ''),
                   ('sample->outcome.state_hash != reference[i]->outcome.state_hash', 'false'),
                   ('second->front(), second->back()', 'second->back(), second->front()'))

    def test_failed_second_dispatch_refuses_prefix_and_retry(self):
        def verify(source):
            ordered(body(source, 'RuntimeConfig config('),
                    'RuntimeConfig c; c.duration = 7; c.max_ticks_per_batch = cap;',
                    '[&calls, fail_at](const Snapshot &rows) { if (++calls == fail_at) { return Commands{ Destroy{ 999 } }; }',
                    'return Commands{ Reparent{ child, rows.at(1).parent ? 0 : root, Preserve::Local } };')
            self.assertEqual(body(source, 'bool failed_prefix('), compact('''
                std::atomic<unsigned> calls{ 0 }; SessionHost60 host;
                return host.start_batch(draft, key, config(calls, 2, 2)) && host.begin_us(origin) &&
                        !host.outer_update_us(boundary) && calls.load() == 2 && !host.running() &&
                        !host.latest_batch() && !host.latest() && !host.outcome() && !host.outer_update_us(boundary) &&
                        host.last_update() == 1 && calls.load() == 2;
            '''))

        self.check(verify,
                   ('Destroy{ 999 }', 'Destroy{ child }'),
                   ('config(calls, 2, 2)', 'config(calls, 2, 1)'),
                   ('&& calls.load() == 2 && !host.running()', '&& !host.running()'),
                   ('!host.latest_batch() && !host.latest() && !host.outcome() && !host.outer_update_us(boundary)',
                    '!host.latest() && !host.outcome() && !host.outer_update_us(boundary)'),
                   ('!host.outcome() && !host.outer_update_us(boundary) &&', '!host.outcome() &&'),
                   ('host.last_update() == 1 && calls.load() == 2', 'host.last_update() == 0 && calls.load() == 2'))


if __name__ == '__main__':
    unittest.main()
