"""Static regression for direct C++ choice cases; never compiles or runs C++."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def compact(text):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', text, flags=re.S))


def body(source, name):
    text = re.sub(r'//[^\n]*|/\*.*?\*/', '', source, flags=re.S)
    match = re.search(r'\b' + name + r'\([^)]*\)\s*noexcept\s*\{', text)
    if not match:
        raise ValueError('missing function: ' + name)
    depth = 1
    for end in range(match.end(), len(text)):
        depth += (text[end] == '{') - (text[end] == '}')
        if depth == 0:
            return compact(text[match.end():end])
    raise ValueError('unclosed function')


def require(ok, why):
    if not ok:
        raise ValueError(why)


RULES = (
    'constSnapshotinitial{31,1,0,7,0,0,0};',
    'constIntentintent{7,-9000,-1,0};',
    'constautoprepared=prepare(initial,intent);if(prepared.status!=Status::prepared)returnfalse;',
    'if(prepared.transaction.request()!=request)returnfalse;',
    '::egp::guest::scalar::stage(initial,prepared.transaction,echo)',
    'if(ordinary.status!=Status::staged||!same(ordinary.before,initial)||!same(ordinary.after,expected))returnfalse;',
    'for(conststd::int32_tchosen:{-1,0,1})',
    'if(!accepted(initial,prepared.transaction,reply,expected))returnfalse;',
    '::egp::guest::scalar::stage(initial,prepared.transaction,reply)',
    'elseif(strict.status!=Status::reply_mismatch||!same(strict.before,Snapshot{})||!same(strict.after,Snapshot{}))returnfalse;',
    'if(!refused(choice::Selection::unavailable,initial,prepared.transaction,reply,choice::Code::not_selected))returnfalse;',
    'for(std::size_tword=0;word<12;++word){if(word==6)continue;',
    'reply[4*word]^=1;',
    'if(!refused(selected,initial,prepared.transaction,reply,choice::Code::scalar_refused))returnfalse;',
    'std::numeric_limits<std::int32_t>::min(),-2,2,std::numeric_limits<std::int32_t>::max()',
    'if(!refused(selected,initial,prepared.transaction,reply,choice::Code::invalid_choice))returnfalse;',
    'record({48,2,32,1,1,4,0,0,1,1,1,0})',
    'if(!accepted(denied,denied_prepared.transaction,denied_reply,denied_after))returnfalse;',
    'record({48,2,32,1,1,0,0,0,1,0,0,0}),zero_after))returnfalse;',
    'for(unsignedfield=0;field<7;++field)',
    'if(!refused(selected,stale,prepared.transaction,echo,choice::Code::scalar_refused))returnfalse;',
    'if(!refused(selected,initial,Prepared{},idle,choice::Code::scalar_refused))returnfalse;',
    'if(prepare(limit,intent).status!=Status::counter_limit)returnfalse;',
)


def contract(source):
    text = compact(source)
    require('#include"core/egp_guest/scalar_choice.h"' in text, 'real producer include')
    for forbidden in ('scalar_oracle', 'WasmtimeScalar', 'WorkerSession', 'intmain(', 'apply_root', 'std::thread'):
        require(forbidden not in text, 'not isolated: ' + forbidden)
    require(body(source, 'same') == 'returna.owner==b.owner&&a.generation==b.generation&&a.sequence==b.sequence&&a.grants==b.grants&&a.steps==b.steps&&a.hits==b.hits&&a.committed_movement==b.committed_movement;',
            'actual full snapshot comparison')
    r = body(source, 'refused')
    require('constautoactual=choice::stage(selection,current,prepared,reply);' in r, 'real refusal call')
    require('returnactual.code==expected&&same(current,before)&&prepared.request()==original_request&&reply==original_reply&&actual.value.status==Status::invalid_preparation&&same(actual.value.before,Snapshot{})&&same(actual.value.after,Snapshot{});' in r, 'full no-effect refusal')
    a = body(source, 'accepted')
    require('choice::stage(choice::Selection::fixture_movement_choice,current,prepared,reply)' in a, 'real acceptance call')
    require('returnactual.code==choice::Code::staged&&actual.validation==Status::staged&&actual.value.status==Status::staged&&same(actual.value.before,before)&&same(actual.value.after,expected)&&same(current,before)&&prepared.request()==original_request&&reply==original_reply;' in a, 'full accepted delta/input assertions')
    main = body(source, 'scalar_choice_cases')
    for f in RULES:
        require(f in main, 'missing direct case rule: ' + f)
    for field in ('++stale.owner;', '++stale.generation;', '++stale.sequence;', 'stale.grants=5;',
                  '++stale.steps;', '++stale.hits;', 'stale.committed_movement=1;'):
        require(field in main, 'each stale field')
    require(main.count('if(prepare(limit,intent).status!=Status::counter_limit)returnfalse;') == 2,
            'both unsigned exhaustion gates')
    require('static_cast<std::uint32_t>(-9000),static_cast<std::uint32_t>(-1),0,0,0,0' in main,
            'literal signed request')
    require('static_cast<std::uint32_t>(-1),static_cast<std::uint32_t>(-9000),1,0,0,0' in main,
            'literal signed echo')


class PrivateScalarChoiceCasesTests(unittest.TestCase):
    mutations = 0

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'egp-validation/tests/native_guest/scalar_choice_cases.h').read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        print('SOURCE_CASE_MUTANTS_REJECTED=' + str(cls.mutations))

    def refused_mutant(self, old, new):
        source = compact(self.source)
        self.assertEqual(source.count(old), 1, 'exact mutation site: ' + old)
        with self.assertRaises(ValueError):
            contract(source.replace(old, new, 1))
        type(self).mutations += 1

    def test_actual_direct_cases(self):
        contract(self.source)

    def test_each_unique_direct_case_rule(self):
        source = compact(self.source)
        for f in RULES:
            with self.subTest(fragment=f):
                self.assertIn(f, source)
                with self.assertRaises(ValueError):
                    contract(source.replace(f, '', 1))
                type(self).mutations += 1

    def test_calls_no_effect_checks_and_lane_mutants(self):
        for old, new in (
            ('choice::stage(selection,current,prepared,reply)', 'choice::Result{}'),
            ('choice::stage(choice::Selection::fixture_movement_choice,current,prepared,reply)', 'choice::Result{}'),
            ('actual.code==expected&&', 'true||'),
            ('actual.value.status==Status::invalid_preparation&&', ''),
            ('same(actual.value.after,Snapshot{})', 'true'),
            ('same(actual.value.after,expected)', 'true'),
            ('if(word==6)continue;', 'if(word==7)continue;'),
            ('record({48,2,32,1,1,0,0,0,1,0,0,0})', 'record({48,2,32,1,1,0,0,0,0,1,0,0})'),
        ):
            with self.subTest(old=old):
                self.refused_mutant(old, new)

    def test_all_stale_field_mutants(self):
        for f in ('++stale.owner;', '++stale.generation;', '++stale.sequence;', 'stale.grants=5;',
                  '++stale.steps;', '++stale.hits;', 'stale.committed_movement=1;'):
            with self.subTest(field=f):
                self.refused_mutant(f, '')

    def test_snapshot_comparison_cannot_be_replaced(self):
        for field in ('owner', 'generation', 'sequence', 'grants', 'steps', 'hits', 'committed_movement'):
            with self.subTest(field=field):
                self.refused_mutant('a.' + field + '==b.' + field, 'true')

    def test_unregistered_header_and_default_exclusion(self):
        graph = (ROOT / 'egp-engine/xmake/graph.lua').read_text(encoding='utf-8-sig')
        self.assertTrue(any(line.strip() == 'and not relative:find("^core/egp_guest/")' for line in graph.splitlines()))
        for path in ('xmake.lua', 'egp-engine/xmake.lua'):
            text = (ROOT / path).read_text(encoding='utf-8-sig')
            self.assertNotIn('scalar_choice_cases', text)
        self.assertNotIn('scalar_oracle', compact(self.source))


if __name__ == '__main__':
    unittest.main()
