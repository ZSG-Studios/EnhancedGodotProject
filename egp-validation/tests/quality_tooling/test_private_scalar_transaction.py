"""Portable C++ SOURCE-contract assertions and mutants, never C++/guest execution.

Checks actual producer expressions/order. No replacement gameplay oracle, compiler,
worker, broker commit or guest output is executed by this module.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def compact(text):
    return re.sub(r"\s+", "", re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S))


def body(text, name):
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
    match = re.search(r"\b" + re.escape(name) + r"\([^)]*\)\s*noexcept\s*\{", text)
    if not match:
        raise ValueError("function absent: " + name)
    depth = 1
    for end in range(match.end(), len(text)):
        depth += (text[end] == "{") - (text[end] == "}")
        if depth == 0:
            return compact(text[match.end():end])
    raise ValueError("unclosed function")


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


REQUEST = ('48', '2', 's.owner', 's.generation', 's.sequence+1', 'rights',
           'static_cast<std::uint32_t>(x)', 'static_cast<std::uint32_t>(dx)',
           'touch', 's.steps', 's.hits', '0')
REPLY = ('48', '2', 'current.owner', 'current.generation', 'current.sequence+1',
         'request[5]', 'request[7]', 'request[6]', 'current.steps+1',
         'current.hits+request[8]', 'request[8]', '0')


def wire_fields(source, function):
    matches = re.findall(r'encode\(\{([^{}]+)\}\)', body(source, function))
    need(len(matches) == 1, 'single ordinary encoded record')
    return tuple(matches[0].split(','))


def contract(header, source):
    h, s = compact(header), compact(source)
    p, a = body(source, 'prepare'), body(source, 'stage')
    need('usingRecord=std::array<std::uint8_t,48>;' in h, '48 byte record')
    need('known_rights=movement|position|begin_touch;' in h and
         'movement=1,position=2,begin_touch=4;' in h, 'three exact grants')
    need(wire_fields(source, 'prepare') == REQUEST, 'twelve request fields')
    need(wire_fields(source, 'stage') == REPLY, 'twelve reply fields')
    need('out[4*i+b]=static_cast<std::uint8_t>(words[i]>>(8*b));' in body(source, 'encode'), 'little endian encode')
    need('words[i]|=std::uint32_t(record[4*i+b])<<(8*b);' in body(source, 'decode'), 'little endian decode')
    need(body(source, 'signed_lane') == 'returnvalue<0x80000000u?std::int64_t(value):std::int64_t(value)-(std::int64_t(1)<<32);', 'defined signed conversion')
    for field in ['owner', 'generation', 'sequence', 'grants', 'steps', 'hits', 'committed_movement']:
        need('a.' + field + '==b.' + field in body(source, 'equal'), 'retained state: ' + field)
    fields = ('owner', 'generation', 'sequence', 'grants', 'steps', 'hits', 'committed_movement')
    need(body(source, 'equal') == 'return' + '&&'.join('a.' + f + '==b.' + f for f in fields) + ';',
         'every retained snapshot field must conjunctively match')
    need('if(!equal(current,prepared.original_)){out.status=Status::stale_snapshot;returnout;}' in a,
         'stale snapshot must terminate before staging')
    need('if(actual_reply!=expected){out.status=Status::reply_mismatch;returnout;}' in a,
         'any of twelve reply mismatches must terminate before staging')
    for fragment in ['!s.owner||!s.generation||s.hits>s.steps',
                     's.committed_movement<-1||s.committed_movement>1',
                     '((s.grants|intent.requested)&~known_rights)!=0',
                     's.sequence==limit||s.steps==limit',
                     'std::uint64_t(s.hits)+touch>limit']:
        need(fragment in p, 'state/overflow precondition')
    need('numeric_limits<std::uint32_t>::max()' in p, 'nonwrapping limit')
    need('constautorights=s.grants&intent.requested;' in p, 'independent grants intersection')
    for fragment in ['(rights&position)?intent.x_mm:std::int32_t(0)',
                     '(rights&movement)?intent.dx:std::int32_t(0)',
                     '(rights&begin_touch)?intent.touch_begin:std::uint32_t(0)']:
        need(fragment in p and p.index(fragment) < p.index('if(x<-9000'), 'mask before validate')
    need('x<-9000||x>9000||dx<-1||dx>1||touch>1' in p, 'exact domains')
    need(p.index('out.transaction.original_=s;') > p.index('std::uint64_t(s.hits)+touch>limit'), 'no partial preparation')
    need(p.index('out.transaction.valid_=true;') > p.index('out.transaction.request_=encode('), 'validity last')
    for fragment in ['if(!prepared.valid_)returnout;',
                     'if(!equal(current,prepared.original_))',
                     'prepare(current,prepared.intent_)',
                     'checked.transaction.request_!=prepared.request_',
                     'signed_lane(reply[6]),observed_x=signed_lane(reply[7])',
                     'dx<-1||dx>1||observed_x<-9000||observed_x>9000',
                     'if(actual_reply!=expected)']:
        need(fragment in a, 'acceptance binding')
    for fragment in ['out.before=current;', 'out.after=current;', '++out.after.sequence;',
                     '++out.after.steps;', 'out.after.hits+=request[8];',
                     'out.after.committed_movement=static_cast<std::int32_t>(dx);',
                     'out.status=Status::staged;']:
        need(fragment in a and a.index(fragment) > a.index('if(actual_reply!=expected)'), 'no partial staged output')
    need('Preparationout;' in p and 'Stagedout;' in a and 'Snapshotbefore{},after{};' in h, 'zero failure outputs')
    need('boolvalid_=false;' in h and 'private:boolvalid_' in h, 'default invalid private preparation')
    need('constSnapshot&' in h and not re.search(r'(?:\+\+|--)current\.|current\.\w+=(?!=)', a), 'read-only current')
    need(not any(token in s for token in ['apply_root', 'World::', 'std::thread', 'std::ifstream', 'system(', 'exchange(']), 'no effects or runtime')


class PrivateScalarTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'egp-engine/core/egp_guest'
        cls.h = (base / 'scalar_transaction.h').read_text(encoding='utf-8-sig')
        cls.s = (base / 'scalar_transaction.cpp').read_text(encoding='utf-8-sig')

    def refused(self, source, header=None):
        with self.assertRaises(ValueError):
            contract(self.h if header is None else header, source)

    def test_actual_source_contract(self):
        contract(self.h, self.s)

    def test_all_twelve_request_and_reply_field_mutants(self):
        for function, expected in [('prepare', REQUEST), ('stage', REPLY)]:
            original = ','.join(expected)
            for i in range(12):
                with self.subTest(function=function, offset=4*i):
                    changed = list(expected)
                    changed[i] = '(' + changed[i] + '+1)'
                    source = compact(self.s)
                    self.assertIn(original, source)
                    self.refused(source.replace(original, ','.join(changed), 1))

    def test_signed_and_endian_mutants(self):
        for old, new in [('<<(8*b)', '>>(8*b)'), ('-(std::int64_t(1)<<32)', '+(std::int64_t(1)<<32)'),
                         ('signed_lane(reply[6])', 'signed_lane(reply[7])'), ('observed_x>9000', 'observed_x>9001')]:
            with self.subTest(old=old):
                source = compact(self.s)
                self.assertIn(old, source)
                self.refused(source.replace(old, new, 1))

    def test_masking_unknown_rights_and_zero_grant_mutants(self):
        for old, new in [('s.grants&intent.requested', 's.grants|intent.requested'),
                         ('s.grants|intent.requested', 'intent.requested'),
                         ('(rights&position)?intent.x_mm:std::int32_t(0)', 'intent.x_mm'),
                         ('(rights&movement)?intent.dx:std::int32_t(0)', 'intent.dx'),
                         ('(rights&begin_touch)?intent.touch_begin:std::uint32_t(0)', 'intent.touch_begin')]:
            with self.subTest(old=old):
                self.refused(compact(self.s).replace(old, new, 1))

    def test_each_changed_snapshot_field_is_checked(self):
        for field in ['owner', 'generation', 'sequence', 'grants', 'steps', 'hits', 'committed_movement']:
            with self.subTest(field=field):
                self.refused(compact(self.s).replace('a.'+field+'==b.'+field, 'true', 1))
        self.refused(compact(self.s).replace('prepared.original_', 'current', 1))
        self.refused(compact(self.s).replace('prepared.intent_', 'Intent{}', 1))
        self.refused(compact(self.s).replace('checked.transaction.request_!=prepared.request_', 'false', 1))

    def test_overflow_and_counter_mutants(self):
        for old, new in [('s.sequence==limit', 'false'), ('s.steps==limit', 'false'),
                         ('s.hits>s.steps', 'false'), ('std::uint64_t(s.hits)+touch>limit', 'false'),
                         ('out.after.hits+=request[8]', '++out.after.hits')]:
            with self.subTest(old=old):
                self.refused(compact(self.s).replace(old, new, 1))

    def test_no_partial_output_and_invalid_preparation_mutants(self):
        self.refused(compact(self.s).replace('if(!prepared.valid_)returnout;', '', 1))
        self.refused(compact(self.s).replace('Stagedout;', 'Stagedout;out.after=current;', 1))
        self.refused(compact(self.s).replace('out.transaction.original_=s;', '', 1))
        self.refused(self.s, compact(self.h).replace('boolvalid_=false;', 'boolvalid_=true;'))

    def test_effective_rejection_and_conjunctive_snapshot_mutants(self):
        for old, new in [
            ('a.owner==b.owner&&a.generation==b.generation', 'a.owner==b.owner||a.generation==b.generation'),
            ('returna.owner==b.owner', 'returntrue||a.owner==b.owner'),
            ('out.status=Status::stale_snapshot;returnout;', 'out.status=Status::stale_snapshot;'),
            ('out.status=Status::reply_mismatch;returnout;}out.before=current;',
             'out.status=Status::reply_mismatch;}out.before=current;'),
        ]:
            with self.subTest(old=old):
                source = compact(self.s)
                self.assertEqual(source.count(old), 1)
                self.refused(source.replace(old, new, 1))

    def test_actual_staging_assignments_do_not_apply_world_or_ledger(self):
        a = body(self.s, 'stage')
        self.assertNotIn('++current.', a)
        self.assertIn('out.before=current;out.after=current;', a)
        self.assertIn('out.status=Status::staged;returnout;', a)
        # Re-staging is pure; there is no false claim of a live replay cache.
        self.assertNotIn('consumed_', a)
        self.assertNotIn('apply_root', a)


if __name__ == '__main__':
    unittest.main()
