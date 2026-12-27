"""Inert C++ SOURCE assertions; never executes a Book, worker or authority model.

These directed mutants check source invariants, not native behavioral acceptance.
No runtime registration, compiler, host/environment access or operational fixture.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def compact(text):
    return re.sub(r"\s+", "", re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S))


def body(source, name):
    source = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
    match = re.search(re.escape(name) + r"\([^)]*\)\s*(?:const\s*)?noexcept\s*\{", source)
    if not match:
        raise ValueError("missing function " + name)
    depth = 1
    for i in range(match.end(), len(source)):
        depth += (source[i] == '{') - (source[i] == '}')
        if depth == 0:
            return compact(source[match.end():i])
    raise ValueError("unclosed function " + name)


def require(fragment, source):
    if fragment not in compact(source):
        raise ValueError("missing source contract: " + fragment)


# Exact rejecting branch snippets deliberately include returns, so a predicate
# surviving after its return is removed cannot count as a successful control.
RULES = {
    'Book::admit': (
        'if(life_!=Life::live||cancelled_)return{Code::retiring,id};',
        'if(!(ctx.identity==identity_)||!ctx.authority||!ctx.tick||s.owner!=identity_.key.owner||s.generation!=identity_.key.worker.value)return{Code::invalid,id};',
        'if(now>=ctx.deadline)return{Code::expired,id};',
        'if(id.value){constauto*e=find(id);if(!e)return{Code::unknown,id};',
        'if(!(e->context==ctx)||!same(e->snapshot,s)||!same(e->intent,intent))return{Code::stale,id};',
        'return{e->outcome==Outcome::pending?Code::pending_duplicate:Code::terminal_duplicate,id};',
        'if(entries_[n].outcome==Outcome::candidate)return{Code::terminal,{}};',
        'if(pending())return{Code::busy,{}};',
        'if(used_==capacity)return{Code::capacity,{}};',
        'constautop=scalar::prepare(s,intent);if(p.status!=scalar::Status::prepared)return{Code::invalid,{}};',
        'id=ids_.operation();if(!id.value)return{Code::exhausted,{}};',
        'entries_[used_++]={id,ctx,s,intent,p.transaction,Outcome::pending,{}};',
    ),
    'Book::evaluate': (
        'constauto*e=find(id);if(!e)return{Code::unknown,{}};',
        'if(e->outcome!=Outcome::pending)return{Code::terminal,{}};',
        'if(life_!=Life::live||cancelled_)return{Code::retiring,{}};',
        'if(now>=e->context.deadline)return{Code::expired,{}};',
        'if(!(e->context==ctx)||!same(e->snapshot,s))return{Code::stale,{}};',
        'autovalue=scalar::stage(s,e->prepared,reply);',
        'if(value.status!=scalar::Status::staged)return{Code::invalid,{}};',
        'return{Code::admitted,value};',
    ),
    'Book::finish': (
        'if(outcome!=Outcome::rejected&&outcome!=Outcome::stale&&outcome!=Outcome::cancelled&&outcome!=Outcome::unavailable)returnCode::invalid;',
        'if(!(e.id==id))continue;',
        'if(e.outcome!=Outcome::pending)returnCode::terminal;',
        'e.outcome=outcome;',
        'if(life_==Life::retiring&&!pending())life_=Life::retired;',
    ),
    'Book::expire': (
        'if(!(e.id==id))continue;',
        'if(e.outcome!=Outcome::pending)returnCode::terminal;',
        'if(life_!=Life::live||cancelled_)returnCode::retiring;',
        'if(now<e.context.deadline)returnCode::invalid;',
        'e.outcome=Outcome::expired;',
        'returnCode::expired;',
        'returnCode::unknown;',
    ),
    'Book::retain_candidate': (
        'constautoresult=evaluate(id,ctx,s,reply,now);',
        'if(result.code!=Code::admitted)returnresult.code;',
        'if(!(entries_[n].id==id))continue;',
        'entries_[n].candidate=result.candidate;entries_[n].outcome=Outcome::candidate;',
    ),
}


def contract(header, source):
    h, s = compact(header), compact(source)
    require('enumclassOutcome{pending,candidate,rejected,stale,cancelled,unavailable,expired};', h)
    require('Codeexpire(Operation,std::uint64_tnow)noexcept;', h)
    for name in ('Domain', 'Operation', 'Generation', 'Key', 'Target', 'Identity', 'Context'):
        require('booloperator==(const'+name+'&)const=default;', h)
    for fragment in ('Domain domain{};', 'Generation worker{};', 'egp::StableId stable=0;',
                     'egp::Handle handle{};', 'std::uint64_t world_lifetime=0;',
                     'Digest package{},module{},worker{},schema{};',
                     'Digest read_set{};', 'Context context{};', 'scalar::Snapshot snapshot{};',
                     'scalar::Intent intent{};', 'scalar::Prepared prepared{};',
                     'static constexpr std::size_t capacity=8;',
                     'std::array<Entry,capacity> entries_{};', 'Ids ids_{};',
                     'Book(const Book&)=delete;', 'Ids(const Ids&)=delete;'):
        require(compact(fragment), h)
    for name, counter, width in [('operation', 'operation_', '64'), ('generation', 'generation_', '32')]:
        expected = ('if('+counter+'==std::numeric_limits<std::uint'+width+
                    '_t>::max())return{};return{++'+counter+'};')
        if body(source, 'Ids::'+name) != expected:
            raise ValueError('nonwrapping '+name)
    for name, fragments in RULES.items():
        b = body(source, name)
        for f in fragments:
            require(f, b)
        if [b.index(f) for f in fragments] != sorted(b.index(f) for f in fragments):
            raise ValueError('validation before writes: '+name)
    require('returna.owner==b.owner&&a.generation==b.generation&&a.sequence==b.sequence&&a.grants==b.grants&&a.steps==b.steps&&a.hits==b.hits&&a.committed_movement==b.committed_movement;', s)
    require('returna.requested==b.requested&&a.x_mm==b.x_mm&&a.dx==b.dx&&a.touch_begin==b.touch_begin;', s)
    require('if(i.key.domain.value&&i.key.owner&&i.key.worker.value&&i.target.world_lifetime&&i.target.stable&&i.target.handle.epoch&&i.target.handle.generation)life_=Life::live;', s)
    if 'handle.slot' in s:
        raise ValueError('slot zero must not be rejected')
    expected_cancel = ('cancelled_=true;retire();for(std::size_tn=0;n<used_;++n)'
                       'if(entries_[n].outcome==Outcome::pending)entries_[n].outcome=Outcome::cancelled;'
                       'if(life_==Life::retiring)life_=Life::retired;')
    if body(source, 'Book::cancel') != expected_cancel:
        raise ValueError('sticky cancellation preserves terminals')
    if body(source, 'Book::retire') != 'if(life_==Life::live)life_=pending()?Life::retiring:Life::retired;':
        raise ValueError('retirement closes admission before settlement')
    for token in ('staticBook', 'staticIds', 'entries_.clear(', 'used_=0;', 'ids_='):
        if token in s:
            raise ValueError('shared state or namespace reset')
    for token in ('WorkerSession', 'World::', 'apply_root', 'std::thread', 'system(', 'exchange(', 'std::ifstream'):
        if token in s:
            raise ValueError('effects outside value bookkeeping')


class PrivateScalarBindingTests(unittest.TestCase):
    mutation_checks = 0

    @classmethod
    def tearDownClass(cls):
        print('SOURCE_MUTANTS_REJECTED=' + str(cls.mutation_checks), flush=True)
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'egp-engine/core/egp_guest'
        cls.h = (base / 'scalar_binding.h').read_text(encoding='utf-8')
        cls.s = (base / 'scalar_binding.cpp').read_text(encoding='utf-8')

    def mutant(self, old, new, header=False):
        source = compact(self.h if header else self.s)
        self.assertEqual(source.count(old), 1, old)
        changed = source.replace(old, new, 1)
        with self.assertRaises(ValueError):
            contract(changed if header else self.h, self.s if header else changed)
        type(self).mutation_checks += 1

    def test_actual_contract(self):
        contract(self.h, self.s)

    def test_each_rejecting_branch_and_retained_write(self):
        for fragments in RULES.values():
            for f in fragments:
                with self.subTest(fragment=f):
                    # Select function locally: some snippets legitimately repeat.
                    name = next(n for n, fs in RULES.items() if fs is fragments)
                    start = self.s.index(name)
                    prefix, tail = self.s[:start], self.s[start:]
                    clean = compact(tail)
                    self.assertIn(f, clean)
                    with self.assertRaises(ValueError):
                        contract(self.h, prefix + clean.replace(f, '', 1))
                    type(self).mutation_checks += 1

    def test_full_typed_identity_fields(self):
        for old in ('egp::Handlehandle{};', 'egp::StableIdstable=0;', 'Generationworker{};',
                    'Domaindomain{};', 'Digestread_set{};'):
            with self.subTest(field=old):
                self.mutant(old, '', header=True)
        self.mutant('booloperator==(constTarget&)const=default;',
                    'booloperator==(constTarget&)const{return true;}', header=True)

    def test_nonwrapping_allocators_and_capacity(self):
        for old in ('operation_==std::numeric_limits<std::uint64_t>::max()',
                    'generation_==std::numeric_limits<std::uint32_t>::max()'):
            self.mutant(old, 'false')
        self.mutant('capacity=8;', 'capacity=0;', header=True)
        self.mutant('Idsids_{};', 'staticIdsids_;', header=True)

    def test_every_snapshot_and_intent_lane(self):
        for field in ('owner', 'generation', 'sequence', 'grants', 'steps', 'hits',
                      'committed_movement', 'requested', 'x_mm', 'dx', 'touch_begin'):
            with self.subTest(field=field):
                self.mutant('a.'+field+'==b.'+field, 'true')

    def test_cancel_retire_and_slot_zero(self):
        self.mutant('cancelled_=true;', 'cancelled_=false;')
        self.mutant('life_=pending()?Life::retiring:Life::retired;', 'life_=Life::live;')
        self.mutant('i.target.handle.epoch&&', 'i.target.handle.slot&&i.target.handle.epoch&&')

    def test_expiry_timing_terminal_and_retirement_mutants(self):
        self.mutant('now<e.context.deadline', 'now<=e.context.deadline')
        self.mutant('e.outcome=Outcome::expired;', 'e.outcome=Outcome::unavailable;')
        self.mutant('Codeexpire(Operation,std::uint64_tnow)noexcept;', '', header=True)
        self.mutant('unavailable,expired};', 'unavailable};', header=True)
        # Change terminal guard only inside expiry; finish has a similar guard.
        start = self.s.index('Code Book::expire')
        prefix, suffix = self.s[:start], compact(self.s[start:])
        for old, new in [
            ('if(e.outcome!=Outcome::pending)returnCode::terminal;', ''),
            ('if(life_!=Life::live||cancelled_)returnCode::retiring;', ''),
            ('if(now<e.context.deadline)returnCode::invalid;', ''),
            ('if(e.outcome!=Outcome::pending)returnCode::terminal;'
             'if(life_!=Life::live||cancelled_)returnCode::retiring;',
             'if(life_!=Life::live||cancelled_)returnCode::retiring;'
             'if(e.outcome!=Outcome::pending)returnCode::terminal;'),
        ]:
            with self.subTest(old=old):
                self.assertEqual(suffix.count(old), 1)
                with self.assertRaises(ValueError):
                    contract(self.h, prefix + suffix.replace(old, new, 1))
                type(self).mutation_checks += 1

    def test_expiry_no_late_candidate_or_ledger_publication(self):
        expire = body(self.s, 'Book::expire')
        self.assertEqual(expire.count('e.outcome='), 1)
        self.assertNotIn('sequence', expire)
        self.assertNotIn('candidate=', expire)
        self.assertNotIn('life_=', expire)
        evaluate = body(self.s, 'Book::evaluate')
        self.assertLess(evaluate.index('e->outcome!=Outcome::pending'),
                        evaluate.index('scalar::stage'))
        self.assertLess(evaluate.index('now>=e->context.deadline'),
                        evaluate.index('scalar::stage'))
        self.assertNotIn('Outcome::expired', body(self.s, 'Book::finish'))
        self.assertIn('Outcome::pending', body(self.s, 'Book::pending'))
        # Source-level ordering, not concurrent execution/race qualification.
        self.assertTrue(expire.index('Outcome::pending') < expire.index('Life::live') <
                        expire.index('now<e.context.deadline') < expire.index('e.outcome='))

    def test_default_exclusion_is_retained(self):
        graph = (ROOT / 'egp-engine/xmake/graph.lua').read_text(encoding='utf-8')
        # Lua globs contain /*; never run the C++ comment stripper on Lua.
        self.assertTrue(any(line.strip() == 'and not relative:find("^core/egp_guest/")'
                            for line in graph.splitlines()))


if __name__ == '__main__':
    unittest.main()
