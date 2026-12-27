"""Portable source controls for the SessionHost60 admission fixture."""

from collections import Counter
from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact as compact_cpp, require_order as require_cpp_order


FIXTURE = Path(__file__).resolve().parents[1] / 'native_world/session_host_60_cases.h'
RATES = "static_assert(SessionHost60::units_per_second == 3'000'000 && SessionHost60::duration == 50'000);"
COUNTS = '''
    return value.scheduled == scheduled && value.completed == completed &&
            value.outstanding == scheduled - completed && value.remainder == remainder;
'''
BEGIN = '''
    return host.start(scene.draft, scene.key, std::move(config)) && !host.outer_update_us(origin) &&
            host.begin_us(origin) && !host.begin_us(origin + 1) && at(0, 0, 0, 0);
'''
FANOUT = '''
    namespace cases = egp::native_world_test::session_host_60_cases;
    const cases::Scene scene;
    if (!scene.root || scene.root >= scene.child || scene.root == 999 || scene.child == 999) { return false; }
    const bool seconds = cases::compare_seconds(scene);
    const bool split = cases::boundaries(scene);
    const bool maximum_age = cases::horizon(scene);
    const bool solo = cases::pause(scene);
    const bool first_failure = cases::rejected(scene, false);
    const bool retained = cases::rejected(scene, true);
    return seconds && split && maximum_age && solo && first_failure && retained;
'''


def compact(text):
    # C++ digit separators are numeric syntax, not character literal quotes.
    return compact_cpp(re.sub(r"(?<=\d)'(?=\d)", "", text))


def require_order(source, *fragments):
    require_cpp_order(source, *(compact(fragment) for fragment in fragments))


class SessionHost60CasesTests(unittest.TestCase):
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

    def test_rate_origin_and_all_witnesses_are_required(self):
        def verify(source):
            self.assertIn(compact(RATES), source)
            self.assertIn(compact('#include "core/egp_world/session_host_60.h"'), source)
            self.assertEqual(body(source, 'bool run_session_host_60_cases()'), compact(FANOUT))
            self.assertEqual(body(source, 'bool counts('), compact(COUNTS))
            self.assertEqual(body(source, 'bool at('), compact('''
                const auto value = host.outcome(); const auto sample = host.latest();
                return host.running() && host.last_update() == id && jobs.load() == completed && value &&
                        counts(*value, scheduled, completed, remainder) &&
                        (completed ? sample && sample->epoch && sample->update_id == id &&
                                counts(sample->outcome, scheduled, completed, remainder) &&
                                sample->outcome.state_hash == value->state_hash : !sample);
            '''))
            launch = body(source, 'bool launch(')
            self.assertTrue(launch.startswith(compact('RuntimeConfig config; config.duration = 7; config.max_ticks_per_batch = 1;')))
            self.assertTrue(launch.endswith(compact(BEGIN)))

        self.check(verify,
                   (RATES, ''),
                   ('config.duration = 7;', "config.duration = 50'000;"),
                   ('&& !host.outer_update_us(origin)', ''),
                   ('&& !host.begin_us(origin + 1)', ''),
                   ('&& jobs.load() == completed', ''),
                   ('value.outstanding == scheduled - completed &&', ''),
                   ('&& maximum_age && solo', '&& solo'),
                   ('cases::rejected(scene, false)', 'cases::rejected(scene, true)'),
                   ('const bool seconds =', 'return true; const bool seconds ='))

    def test_partitioned_boundaries_and_repeated_time_at_uint64_end(self):
        def verify(source):
            self.assertIn(compact('using Trace = std::array<Sample, 60>;'), source)
            self.assertIn(compact('using Sample = std::shared_ptr<const SessionSample>;'), source)
            self.assertIn(compact('constexpr Count maximum = (std::numeric_limits<Count>::max)();'), source)
            second = body(source, 'bool second(')
            require_order(second,
                          "Run run; constexpr Count origin = maximum - 1'000'000; if (!run.launch(scene, origin)) { return false; }",
                          'std::vector<Event> journal{ { EventKind::Created, scene.root, 0 }, { EventKind::Created, scene.child, scene.root } };',
                          "for (Count tick = 1; tick <= 60; ++tick) { const Count age = partitioned ? (tick * 50'000 + 2) / 3 : 1'000'000;"
                          ' const Count remainder = partitioned ? tick % 3 : 0;',
                          'if (!run.host.outer_update_us(origin + age) || !run.at(tick, partitioned ? tick : 60, tick, remainder)) { return false; }',
                          'const auto sample = run.host.latest(); const StableId parent = tick % 2 ? 0 : scene.root;',
                          'journal.push_back({ EventKind::Reparented, scene.child, parent });',
                          'if (sample->events != journal || sample->records != Snapshot{ { scene.root, 0, { 2, 0, 0 } },'
                          ' { scene.child, parent, { 0, 3, 0 } } }) { return false; }',
                          'trace[tick - 1] = sample; }',
                          'if (run.host.outer_update_us(0) || !run.at(60, 60, 60, 0) || run.host.latest() != trace.back()) { return false; }',
                          'run.host.stop(); return !run.host.running() && !run.host.outcome() && !run.host.latest() && run.host.last_update() == 60;')
            self.assertNotIn('returntrue;', second)
            self.assertEqual(body(source, 'bool compare_seconds('), compact('''
                Trace uneven{}, jump{};
                if (!second(scene, true, uneven) || !second(scene, false, jump)) { return false; }
                for (Count i = 0; i < 60; ++i) {
                    const auto &a = *uneven[i]; const auto &b = *jump[i];
                    if (a.update_id != i + 1 || b.update_id != i + 1 || a.epoch != uneven.front()->epoch ||
                            b.epoch != jump.front()->epoch || a.epoch == b.epoch || a.records != b.records ||
                            a.events != b.events || a.outcome.state_hash != b.outcome.state_hash ||
                            !counts(a.outcome, i + 1, i + 1, (i + 1) % 3) || !counts(b.outcome, 60, i + 1, 0)) { return false; }
                }
                return true;
            '''))

        self.check(verify,
                   ("maximum - 1'000'000", '0'),
                   ("tick * 50'000 + 2", "tick * 50'000"),
                   ("/ 3 : 1'000'000", '/ 3 : tick'),
                   ('partitioned ? tick : 60', 'tick'),
                   ('trace[tick - 1] = sample;', ''),
                   ('run.host.outer_update_us(0) ||', ''),
                   ('!second(scene, false, jump)', '!second(scene, true, jump)'),
                   ('a.epoch == b.epoch ||', ''),
                   ('a.events != b.events ||', ''),
                   ('a.outcome.state_hash != b.outcome.state_hash ||', ''))

        ages = [(tick * 50_000 + 2) // 3 for tick in range(61)]
        self.assertEqual(ages[-1], 1_000_000)
        self.assertEqual(Counter(b - a for a, b in zip(ages, ages[1:])), {16_667: 40, 16_666: 20})
        for tick, age in enumerate(ages[1:], 1):
            self.assertEqual(divmod(age * 3, 50_000), (tick, tick % 3))

    def test_long_origin_reversal_and_scaled_overflow_keep_clock_and_sample(self):
        def verify(source):
            self.assertEqual(body(source, 'bool boundaries('), compact('''
                constexpr Count origin = 18'000'000'000'000'000'000ULL;
                Run run; auto &host = run.host;
                if (!run.launch(scene, origin) || host.outer_update_us(origin - 1) ||
                        !host.outer_update_us(origin + 16'666) || !run.at(1, 0, 0, 49'998) ||
                        !host.outer_update_us(origin + 16'667) || !run.at(2, 1, 1, 1) ||
                        !host.outer_update_us(origin + 66'667) || !run.at(3, 4, 2, 1)) { return false; }
                const auto held = host.latest();
                return !host.outer_update_us(origin + 66'666) && host.latest() == held && run.at(3, 4, 2, 1) &&
                        host.outer_update_us(origin + 66'667) && run.at(4, 4, 3, 1) &&
                        host.outer_update_us(origin + 66'667) && run.at(5, 4, 4, 1) && counts(held->outcome, 4, 2, 1);
            '''))
            self.assertEqual(body(source, 'bool horizon('), compact('''
                constexpr Count age = maximum / 3;
                constexpr Count scheduled = 368'934'881'474'191ULL;
                Run run; auto &host = run.host;
                if (!run.launch(scene, 0) || !host.outer_update_us(age) || !run.at(1, scheduled, 1, 1'615)) { return false; }
                const auto held = host.latest();
                return !host.outer_update_us(age + 1) && !host.pause_solo_us(age + 1) &&
                        host.latest() == held && run.at(1, scheduled, 1, 1'615) &&
                        host.outer_update_us(age) && run.at(2, scheduled, 2, 1'615);
            '''))

        self.check(verify,
                   ("18'000'000'000'000'000'000ULL", '0'),
                   ("origin + 16'666", "origin + 16'665"),
                   ("!host.outer_update_us(origin + 66'666) &&", ''),
                   ('run.at(5, 4, 4, 1)', 'run.at(3, 4, 4, 1)'),
                   ('maximum / 3', 'maximum / 4'),
                   ('!host.outer_update_us(age + 1) &&', ''),
                   ('!host.pause_solo_us(age + 1) &&', ''),
                   ('run.at(2, scheduled, 2,', 'run.at(1, scheduled, 2,'))

        maximum = (1 << 64) - 1
        age = maximum // 3
        self.assertEqual(divmod(age * 3, 50_000), (368_934_881_474_191, 1_615))
        self.assertGreater((age + 1) * 3, maximum)

    def test_solo_pause_excludes_wall_time_but_keeps_active_gap_and_debt(self):
        def verify(source):
            self.assertEqual(body(source, 'bool pause('), compact('''
                Run run; auto &host = run.host;
                if (!run.launch(scene, 0) || !host.outer_update_us(40'000) || !run.at(1, 2, 1, 20'000)) { return false; }
                const auto held = host.latest();
                if (!host.pause_solo_us(40'000) || host.pause_solo_us(50'000) || host.outer_update_us(40'000) ||
                        host.outer_update_us(9'000'000) || host.resume_solo_us(8'999'999) ||
                        !host.resume_solo_us(9'040'000) || host.resume_solo_us(9'050'000) ||
                        host.latest() != held || !run.at(1, 2, 1, 20'000) ||
                        !host.outer_update_us(9'040'000) || !run.at(2, 2, 2, 20'000) ||
                        !host.outer_update_us(9'050'000) || !run.at(3, 3, 3, 0)) { return false; }
                host.stop(); Run gap;
                return gap.launch(scene, 0) && gap.host.outer_update_us(10'000) && gap.at(1, 0, 0, 30'000) &&
                        gap.host.pause_solo_us(15'000) && gap.host.resume_solo_us(115'000) && gap.at(1, 0, 0, 30'000) &&
                        gap.host.outer_update_us(116'667) && gap.at(2, 1, 1, 1);
            '''))

        self.check(verify,
                   ("host.outer_update_us(9'000'000) ||", ''),
                   ("host.resume_solo_us(8'999'999) ||", ''),
                   ("host.resume_solo_us(9'050'000) ||", ''),
                   ("!host.outer_update_us(9'040'000)", "!host.outer_update_us(9'040'001)"),
                   ("gap.host.pause_solo_us(15'000)", "gap.host.pause_solo_us(10'000)"),
                   ('&& gap.at(2, 1, 1, 1)', ''))

    def test_failed_dispatch_cannot_be_masked_and_retained_witness_outlives_owner(self):
        def verify(source):
            launch = body(source, 'bool launch(')
            require_order(launch,
                          '[counter = &jobs, fail_at, parent = scene.root, id = scene.child](const Snapshot &rows) {',
                          'if (++(*counter) == fail_at) { return Commands{ Destroy{ 999 } }; }',
                          'const StableId next = rows.at(1).parent ? 0 : parent; return Commands{ Reparent{ id, next, Preserve::Local } };', BEGIN)
            self.assertEqual(body(source, 'bool rejected('), compact('''
                const unsigned failed = prior ? 2u : 1u;
                Sample held; std::uint64_t hash = 0;
                { Run run; auto &host = run.host;
                    if (!run.launch(scene, 0, failed)) { return false; }
                    if (prior) {
                        if (!host.outer_update_us(16'667) || !run.at(1, 1, 1, 1)) { return false; }
                        held = host.latest(); hash = held->outcome.state_hash;
                    }
                    const Count age = prior ? 33'334 : 16'667;
                    if (host.outer_update_us(age) || host.running() || host.outcome() || host.latest() ||
                            host.last_update() != failed || host.outer_update_us(age) || host.outer_update_us(age + 20'000) ||
                            host.begin_us(age) || host.last_update() != failed || run.jobs.load() != failed) { return false; }
                }
                return !prior || (held && held->epoch && held->update_id == 1 && counts(held->outcome, 1, 1, 1) &&
                        held->outcome.state_hash == hash &&
                        held->records == Snapshot{ { scene.root, 0, { 2, 0, 0 } }, { scene.child, 0, { 0, 3, 0 } } } &&
                        held->events == std::vector<Event>{ { EventKind::Created, scene.root, 0 },
                                { EventKind::Created, scene.child, scene.root }, { EventKind::Reparented, scene.child, 0 } });
            '''))

        self.check(verify,
                   ('Destroy{ 999 }', 'Destroy{ id }'),
                   ('++(*counter) == fail_at', 'false'),
                   ('prior ? 2u : 1u', '1u'),
                   ('run.launch(scene, 0, failed)', 'run.launch(scene, 0)'),
                   ('if (host.outer_update_us(age) ||', 'if ('),
                   ('host.last_update() != failed || run.jobs.load() != failed', 'false'),
                   ('hash = held->outcome.state_hash;', 'hash = 0;'),
                   ('} return !prior || (held', 'return !prior || (held'),
                   ('held->outcome.state_hash == hash &&', ''),
                   ('&& held->update_id == 1', ''))


if __name__ == '__main__':
    unittest.main()
