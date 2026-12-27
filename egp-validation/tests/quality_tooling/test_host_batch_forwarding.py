"""Portable controls for SessionHost and SessionHost60 batch forwarding."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact as compact_cpp, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
BATCH_READER = 'std::shared_ptr<const SessionBatch> latest_batch() const'
START_ROUTES = {
    'start': 'draft, root, std::move(config)',
    'start_cooked': 'product, std::move(config)',
    'start_batch': 'draft, root, std::move(config)',
    'start_cooked_batch': 'product, std::move(config)',
}
DIRECT_UPDATE = '''
    if (!session.running() || now < previous) { return false; }
    const auto last = session.last_update();
    if (last == (std::numeric_limits<std::uint64_t>::max)()) { return false; }
    const auto next = last + 1;
    const auto elapsed = now - previous;
    previous = now;
    return session.pump(next, elapsed);
'''
SCALED_UPDATE = '''
    const auto next = timestamp(raw);
    if (!next) { return false; }
    if (paused) { watermark = raw; return false; }
    const auto before = host.last_update();
    if (before == (std::numeric_limits<std::uint64_t>::max)()) { return false; }
    const bool advanced = host.outer_update(*next);
    if (host.last_update() == before + 1) { watermark = raw; stamp = *next; }
    return advanced;
'''


def compact(text):
    return compact_cpp(re.sub(r"(?<=\d)'(?=\d)", '', text))


def read(name):
    return compact((WORLD / name).read_text(encoding='utf-8'))


class HostBatchForwardingTests(unittest.TestCase):
    def check(self, source, verify, *changes):
        verify(source)
        for before, after in changes:
            with self.subTest(before=before, after=after):
                anchor = compact(before)
                self.assertEqual(source.count(anchor), 1)
                changed = source.replace(anchor, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_explicit_draft_and_cooked_launches_preserve_the_same_owner(self):
        def check_direct(source):
            for method, args in START_ROUTES.items():
                self.assertEqual(body(source, f'bool SessionHost::{method}('), compact(f'''
                    if (!session.{method}({args})) {{ return false; }}
                    previous = baseline;
                    return true;
                '''))

        def check_scaled(source):
            for method, args in START_ROUTES.items():
                self.assertEqual(body(source, f'bool SessionHost60::{method}('), compact(f'''
                    config.duration = duration;
                    return host.{method}({args}, 0);
                '''))

        self.check(read('session_host.cpp'), check_direct,
                   ('!session.start_batch(draft, root, std::move(config))', '!session.start(draft, root, std::move(config))'),
                   ('!session.start_cooked_batch(product, std::move(config))', '!session.start_cooked(product, std::move(config))'),
                   ('!session.start(draft, root, std::move(config))', '!session.start_batch(draft, root, std::move(config))'),
                   ('if (!session.start_cooked_batch(product, std::move(config))) { return false; } previous = baseline;',
                    'previous = baseline; if (!session.start_cooked_batch(product, std::move(config))) { return false; }'))
        self.check(read('session_host_60.cpp'), check_scaled,
                   ('host.start_batch(draft, root, std::move(config), 0)', 'host.start(draft, root, std::move(config), 0)'),
                   ('host.start_cooked_batch(product, std::move(config), 0)', 'host.start_cooked(product, std::move(config), 0)'),
                   ('host.start_cooked(product, std::move(config), 0)', 'host.start_cooked_batch(product, std::move(config), 0)'),
                   ('config.duration = duration; return host.start_batch', 'config.max_ticks_per_batch = 1; return host.start_batch'),
                   ('host.start_cooked_batch(product, std::move(config), 0)', 'host.start_cooked_batch(product, std::move(config), duration)'))

    def test_admission_refusal_never_dispatches_or_delivers(self):
        def check_direct(source):
            self.assertEqual(body(source, 'bool SessionHost::outer_update('), compact(DIRECT_UPDATE))
            self.assertEqual(source.count('session.pump('), 1)

        def check_scaled(source):
            self.assertEqual(body(source, 'bool SessionHost60::outer_update_us('), compact(SCALED_UPDATE))
            self.assertEqual(source.count('host.outer_update('), 1)
            self.assertEqual(body(source, 'SessionHost60::begin_us('), compact('''
                if (!host.running() || watermark) { return false; }
                watermark = raw; return true;
            '''))
            self.assertEqual(body(source, 'SessionHost60::timestamp('), compact('''
                if (!host.running() || !watermark || raw < *watermark) { return std::nullopt; }
                if (paused) { return stamp; }
                constexpr FixedStep::Count units_per_us = 3;
                static_assert(units_per_us * 1'000'000 == units_per_second && duration * 60 == units_per_second);
                const auto delta = raw - *watermark;
                if (delta > ((std::numeric_limits<FixedStep::Count>::max)() - stamp) / units_per_us) { return std::nullopt; }
                return stamp + delta * units_per_us;
            '''))

        self.check(read('session_host.cpp'), check_direct,
                   ('|| now < previous', ''),
                   ('if (last == (std::numeric_limits<std::uint64_t>::max)()) { return false; }', ''),
                   ('return session.pump(next, elapsed);', 'session.pump(next, elapsed); return session.pump(next, elapsed);'),
                   ('if (!session.running() || now < previous) { return false; }',
                    'if (!session.running() || now < previous) { return session.pump(0, 0); }'))
        self.check(read('session_host_60.cpp'), check_scaled,
                   ('if (!next) { return false; } if (paused)', 'if (!next) { return host.outer_update(stamp); } if (paused)'),
                   ('if (paused) { watermark = raw; return false; }', 'if (paused) { watermark = raw; return host.outer_update(stamp); }'),
                   ('if (host.last_update() == before + 1)', 'if (advanced)'),
                   ('|| raw < *watermark', ''),
                   ('if (!host.running() || watermark)', 'if (!host.running())'),
                   ('/ units_per_us) { return std::nullopt; }', '/ units_per_us) { return stamp; }'))

    def test_const_shared_observation_and_one_clock_chain(self):
        def verify(header, owner, previous, delegate):
            cls = body(header, f'class {owner}')
            self.assertEqual(cls.partition('private:')[2], compact(previous))
            self.assertEqual(body(cls, BATCH_READER), compact(f'return {delegate}.latest_batch();'))
            sample = 'std::shared_ptr<const SessionSample> latest() const'
            self.assertEqual(body(cls, sample), compact(f'return {delegate}.latest();'))
            self.assertEqual(body(cls, 'void stop() noexcept'), compact(f'{delegate}.stop();'))

        direct = 'FixedStep::Count previous = 0; SessionPump session;'
        scaled = '''
            [[nodiscard]] std::optional<FixedStep::Count> timestamp(std::uint64_t raw) const;
            std::optional<std::uint64_t> watermark;
            FixedStep::Count stamp = 0;
            bool paused = false;
            SessionHost host;
        '''
        self.check(read('session_host.h'), lambda header: verify(header, 'SessionHost', direct, 'session'),
                   ('SessionPump session;', 'SessionPump session; FixedStep duplicate;'),
                   (BATCH_READER, 'const SessionBatch &latest_batch() const'),
                   ('return session.latest_batch();', 'session.pump(0, 0); return session.latest_batch();'))
        self.check(read('session_host_60.h'), lambda header: verify(header, 'SessionHost60', scaled, 'host'),
                   ('SessionHost host;', 'SessionHost host; SessionPump second;'),
                   (BATCH_READER, 'std::shared_ptr<SessionBatch> latest_batch() const'),
                   ('return host.latest_batch();', 'return {};'))

    def test_mode_belongs_to_one_pump_launch_and_batch_pointer_is_owned(self):
        def check_header(header):
            self.assertIn(compact('using SessionBatch = std::vector<std::shared_ptr<const SessionSample>>;'), header)
            self.assertIn(compact('bool start_once(FixedStep::Count capacity, Launch launch, bool batched = false);'), header)
            self.assertIn(compact('FixedStep::Count batch_limit = 0; std::shared_ptr<const SessionBatch> batch; Standalone session;'), header)
            self.assertEqual(body(header, BATCH_READER), compact('return batch;'))
            self.assertEqual(header.count('Standalonesession;'), 1)

        def check_source(source):
            self.assertEqual(source.count('batch_limit='), 1)
            require_order(body(source, 'bool SessionPump::start_once('),
                          'if (state != State::Ready) { return false; } state = State::Busy;',
                          'const bool allowed = batched ? capacity > 0 && capacity <= SessionBatch{}.max_size() : capacity == 1;',
                          'if (allowed && launch()) { batch_limit = batched ? capacity : 0; state = State::Running; return true; }')
            require_order(body(source, 'bool SessionPump::pump('),
                          'if (state != State::Running || update_id <= last) { return false; }',
                          'state = State::Busy; last = update_id;',
                          'if (batch_limit) { return advance_batch(elapsed); }', 'if (!session.advance(elapsed))')
            self.assertEqual(body(source, 'void SessionPump::close() noexcept'), compact(
                'state = State::Closed; batch.reset(); sample.reset(); session.stop();'))
            require_order(body(source, 'bool SessionPump::advance_batch('),
                          'if (!session.advance_observed(elapsed, collector)) { if (session.running()) { state = State::Running; } else { close(); } return false; }',
                          'if (!current || current->completed != collector.previous) { close(); return false; }',
                          'batch = std::make_shared<const SessionBatch>(std::move(collector.pending));',
                          'if (!batch->empty()) { sample = batch->back(); }')

        self.check(read('session_pump.h'), check_header,
                   ('bool batched = false', 'bool batched = true'),
                   ('std::shared_ptr<const SessionBatch> batch;', 'const SessionBatch *batch;'))
        self.check(read('session_pump.cpp'), check_source,
                   ('batch_limit = batched ? capacity : 0;', 'batch_limit = capacity;'),
                   ('last = update_id;', 'last = update_id; batch_limit = 0;'),
                   ('batch.reset();', ''),
                   ('if (!batch->empty()) { sample = batch->back(); }', 'sample = batch->back();'))


if __name__ == '__main__':
    unittest.main()
