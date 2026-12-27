"""Trusted ordinary fixture SOURCE controls only; never executes C++ or a guest."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def compact(source):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', source, flags=re.S))


PAIR = (
    'const Snapshot initial{7, 3, 10, 5, 4, 1, 0};',
    'const Intent intent{7, 750, -1, 1};',
    'const auto request = record({48, 2, 7, 3, 11, 5, 0, static_cast<std::uint32_t>(-1), 1, 4, 1, 0});',
    'const auto expected_reply = record({48, 2, 7, 3, 11, 5, static_cast<std::uint32_t>(-1), 0, 5, 2, 1, 0});',
    'const Snapshot expected_after{7, 3, 11, 5, 5, 2, -1};',
)
ENCODING = (
    'for (std::size_t i = 0; i < words.size(); ++i)',
    'for (unsigned b = 0; b < 4; ++b)',
    'result[4 * i + b] = static_cast<std::uint8_t>(words[i] >> (8 * b));',
    'return result;',
)
OBSERVATIONS = (
    'const auto prepared = ::egp::guest::scalar::prepare(initial, intent);',
    'if (prepared.status != Status::prepared) return false;',
    'const auto first = ::egp::guest::scalar::stage(initial, prepared.transaction, expected_reply);',
    'if (first.status != Status::staged || !same(first.before, initial) || !same(first.after, expected_after)) return false;',
    'if (prepared.transaction.request() != request) return false;',
)
OBSERVATIONS += (
    'return same(initial, Snapshot{7, 3, 10, 5, 4, 1, 0}) && prepared.transaction.request() == request && expected_reply == record({48, 2, 7, 3, 11, 5, static_cast<std::uint32_t>(-1), 0, 5, 2, 1, 0}) && intent.requested == 7 && intent.x_mm == 750 && intent.dx == -1 && intent.touch_begin == 1;',
)
DUPLICATE = (
    'const auto duplicate = ::egp::guest::scalar::stage(initial, prepared.transaction, expected_reply);',
    'if (duplicate.status != Status::staged || !same(duplicate.before, first.before) || !same(duplicate.after, first.after) || !same(initial, first.before)) return false;',
    'if (!refused(expected_after, prepared.transaction, expected_reply, Status::stale_snapshot)) return false;',
)
REFUSAL = (
    'const Snapshot before = current;',
    'const Record original_request = prepared.request(), original_bytes = expected_bytes;',
    'const auto result = ::egp::guest::scalar::stage(current, prepared, expected_bytes);',
    'return result.status == reason && same(result.before, Snapshot{}) && same(result.after, Snapshot{}) && same(current, before) && prepared.request() == original_request && expected_bytes == original_bytes;',
    'for (std::size_t word = 0; word < 12; ++word)',
    'Record changed = expected_reply;',
    'changed[4 * word] ^= 1;',
    'if (!refused(initial, prepared.transaction, changed, Status::reply_mismatch)) return false;',
    'if (!refused(initial, Prepared{}, expected_reply, Status::invalid_preparation)) return false;',
)
STALE = (
    'for (unsigned field = 0; field < 7; ++field)',
    'Snapshot stale = initial;',
    'if (!refused(stale, prepared.transaction, expected_reply, Status::stale_snapshot)) return false;',
) + tuple('case %d: %s break;' % (i, s) for i, s in enumerate((
    '++stale.owner;', '++stale.generation;', '++stale.sequence;', 'stale.grants = 7;',
    '++stale.steps;', '++stale.hits;', 'stale.committed_movement = 1;')))
FIELDS = ('owner', 'generation', 'sequence', 'grants', 'steps', 'hits', 'committed_movement')


def contract(source):
    text = compact(source)
    for rule in PAIR + ENCODING + OBSERVATIONS + DUPLICATE + REFUSAL + STALE:
        if compact(rule) not in text:
            raise ValueError('missing/changed observation: ' + rule)
    for field in FIELDS:
        if 'a.' + field + '==b.' + field not in text:
            raise ValueError('partial Snapshot comparison')
    for required in ('#include"core/egp_guest/scalar_transaction.h"',
                     'namespaceegp::guest::scalar::test{',
                     'inlineboolscalar_ordinary_cases()noexcept{'):
        if required not in text:
            raise ValueError('fixture linkage')
    if re.search(r'\bmain\s*\(|WorkerSession|WasmtimeScalar|choice::|EGP_PRIVATE_GUEST_WORKER', text):
        raise ValueError('fixture must remain pure ordinary source')


class PrivateScalarOrdinaryCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'egp-validation/tests/native_guest/scalar_ordinary_cases.h').read_text(encoding='utf-8-sig')

    def mutations(self, rules):
        source = compact(self.source)
        for rule in rules:
            old = compact(rule)
            with self.subTest(rule=rule):
                self.assertEqual(source.count(old), 1)
                with self.assertRaises(ValueError):
                    contract(source.replace(old, '', 1))

    def test_actual_source_and_exact_pair(self):
        contract(self.source)
        self.mutations(PAIR)

    def test_encoding_and_all_snapshot_lanes(self):
        self.mutations(ENCODING)
        self.mutations(tuple('a.' + f + ' == b.' + f for f in FIELDS))

    def test_absent_or_changed_observations_refused(self):
        self.mutations(OBSERVATIONS)
        for old, new in (('first.status != Status::staged', 'first.status == Status::staged'),
                         ('prepared.transaction.request() != request', 'false'),
                         ('5, 2, -1', '5, 2, 1')):
            with self.subTest(old=old):
                self.assertIn(old, self.source)
                with self.assertRaises(ValueError):
                    contract(self.source.replace(old, new))

    def test_duplicate_is_pure_and_after_value_is_stale(self):
        self.mutations(DUPLICATE)

    def test_all_reply_words_and_refusal_are_observed(self):
        self.mutations(REFUSAL)

    def test_all_seven_stale_inputs_are_observed(self):
        self.mutations(STALE)


if __name__ == '__main__':
    unittest.main()
