"""Source controls for the joined save reconstruction clock fixtures."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


NATIVE = Path(__file__).resolve().parents[1] / 'native_world'
DURATION = 'save_duration_cases.h'
RECONSTRUCT = 'save_reconstruct_cases.h'
NEGATIVE = 'save_reconstruct_negative_cases.h'
RETAINED = '''
    return cut.image.expired() && cut.selected == selected && value.matches(selected) &&
            value.identity() == identity && value.generation() == generation && value.tail() == tail &&
            value.duration() == required && value.checkpoint() == checkpoint && value.outcomes() == outcomes &&
            value.active_cells() == cells && value.types() == types && policy && value.tag_policy() &&
            value.tag_policy()->capacity == policy->capacity && value.tag_policy()->declarations == policy->declarations &&
            replay::same_authored_dependencies(value.draft(), draft, true) && replay::keys(value.draft(), stage);
'''
PAUSED = '''
    const auto clock = FixedStep::from_completed(required, 2, 7);
    if (!clock || !retained()) { return false; }
    clock->pause();
    if (!unchanged(*clock, true, 0) || attempt(*clock) || !unchanged(*clock, true, 0) ||
            replay::at_cut(*clock, required, 7) || !retained()) { return false; }
    clock->resume();
    return unchanged(*clock, false, 0) && attempt(*clock) && unchanged(*clock, false, 0) && retained();
'''
DEBT = '''
    const auto clean = FixedStep::from_completed(required, 2, 7);
    const auto pending = FixedStep::from_completed(required, 2, 7);
    if (!clean || !pending || !retained() || !attempt(*clean) || !unchanged(*clean, false, 0) ||
            !retained() || !pending->advance(required) || !unchanged(*pending, false, 1)) { return false; }
    if (attempt(*pending) || !unchanged(*pending, false, 1) || replay::at_cut(*pending, required, 7) ||
            !unchanged(*clean, false, 0) || !retained()) { return false; }
    return attempt(*clean) && unchanged(*clean, false, 0) && unchanged(*pending, false, 1) && retained();
'''


class SaveReconstructClockCasesTests(unittest.TestCase):
    def check(self, name, verify, *changes):
        source = compact((NATIVE / name).read_text(encoding='utf-8'))
        verify(source)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                anchor = compact(original)
                self.assertEqual(source.count(anchor), 1)
                changed = source.replace(anchor, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def exact(self, source, signature, expected):
        self.assertEqual(body(source, signature), compact(expected), signature)

    def test_paused_and_indebted_refusal_preserve_clock_data_and_clean_retry(self):
        def verify(source):
            clocks = body(source, 'bool clock_refusals(')
            require_order(clocks,
                          'const auto selected = cut.selected; const auto &value = cut.value;',
                          'const auto identity = value.identity(); const auto generation = value.generation();'
                          ' const auto tail = value.tail(); const auto checkpoint = value.checkpoint();',
                          'const auto draft = value.draft(); const auto cells = value.active_cells();'
                          ' const auto outcomes = value.outcomes(); const auto types = value.types(); const auto policy = value.tag_policy();',
                          'const auto retained = [&] {' + RETAINED + '};',
                          'const auto attempt = [&](const FixedStep &clock) {'
                          'return replay::reconstruct_with(cut, selected, &base, stage, required, clock); };',
                          'const auto unchanged = [&](const FixedStep &clock, bool paused, Count debt) {'
                          'return clock.valid() && clock.paused() == paused && clock.duration() == required &&'
                          'clock.scheduled() == 7 + debt && clock.begun() == 7 && clock.completed() == 7 &&'
                          'clock.outstanding() == debt && clock.remainder() == 0; };',
                          'const auto paused_case = [&] {' + PAUSED + '};',
                          'const auto debt_case = [&] {' + DEBT + '};',
                          'const bool paused = paused_case(); const bool indebted = debt_case(); return paused && indebted;')
            self.assertNotIn('returntrue;', clocks)

        self.check(DURATION, verify,
                   ('clock->pause();', ''), ('clock->resume();', ''),
                   ('|| attempt(*clock) ||', '|| !attempt(*clock) ||'),
                   ('replay::at_cut(*clock, required, 7) ||', ''),
                   ('value.checkpoint() == checkpoint &&', ''),
                   ('value.types() == types &&', ''),
                   ('value.identity() == identity && value.generation() == generation &&', ''),
                   ('clock.scheduled() == 7 + debt', 'clock.scheduled() == 7'),
                   ('!pending->advance(required)', '!pending->advance(0)'),
                   ('if (attempt(*pending) ||', 'if (!attempt(*pending) ||'),
                   ('replay::at_cut(*pending, required, 7) ||', ''),
                   ('return attempt(*clean) && unchanged(*clean, false, 0) && unchanged(*pending, false, 1) && retained();',
                    'return unchanged(*clean, false, 0) && retained();'),
                   ('return paused && indebted;', 'return paused;'))

    def test_cut_requires_clean_clock_before_create_and_after_replay(self):
        def verify(source):
            self.exact(source, 'bool at_cut(', """
                return clock.valid() && !clock.paused() && clock.duration() == duration &&
                        clock.scheduled() == tick && clock.begun() == tick && clock.completed() == tick &&
                        !clock.outstanding() && !clock.remainder();
            """)
            require_order(body(source, 'bool reconstruct_with('),
                          '!at_cut(clock, required, value.checkpoint().tick)',
                          'auto slot = CellMoveSave::create(registry, clock, writer, 9, 23, *base, saved, policy);',
                          'auto reader = CellMovePublication::recover(registry, clock, writer, slot->selected_image(), policy);',
                          'return at_cut(clock, required, saved.tick);')

        self.check(RECONSTRUCT, verify,
                   ('&& !clock.paused()', ''), ('!clock.outstanding() &&', ''), ('&& !clock.remainder()', ''),
                   ('return at_cut(clock, required, saved.tick);', 'return true;'))

    def test_negative_wrapper_requires_crossed_refusal_and_matched_replay(self):
        def verify(source):
            self.exact(source, 'bool run_save_reconstruct_negative_cases()',
                       'return egp::native_world_test::save_reconstruct_negative_cases::run();')
            require_order(body(source, 'bool run()'),
                          '!replay::reconstruct(*t, t->selected, nullptr, Stage::T)',
                          '&& !replay::reconstruct(*t, s->selected, &base, Stage::T)',
                          '&& !replay::reconstruct(*t, t->selected, &base, Stage::S)',
                          '&& replay::reconstruct(*t, t->selected, &base, Stage::T) && dependencies(*t, base);')

        self.check(NEGATIVE, verify,
                   ('return egp::native_world_test::save_reconstruct_negative_cases::run();', 'return true;'),
                   ('&& !replay::reconstruct(*t, s->selected, &base, Stage::T)', ''),
                   ('&& replay::reconstruct(*t, t->selected, &base, Stage::T)', ''))


if __name__ == '__main__':
    unittest.main()
