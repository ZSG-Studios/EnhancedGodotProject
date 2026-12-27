"""Trusted C++ source controls only. No request-owner/runtime mock or execution."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def compact(text):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', text, flags=re.S))


def body(source, name):
    source = re.sub(r'//[^\n]*|/\*.*?\*/', '', source, flags=re.S)
    m = re.search(r'WorkerRequestOwner::' + name + r'\([^)]*\)[^{]*\{', source)
    if not m:
        raise ValueError('method missing: ' + name)
    depth = 1
    for i in range(m.end(), len(source)):
        depth += (source[i] == '{') - (source[i] == '}')
        if depth == 0:
            return compact(source[m.end():i])
    raise ValueError('unclosed method')


RULES = {
    'begin': (
        'if(cancelled_.load())returnfalse;',
        'autoprior=decision_.load();',
        'if(prior==Decision::pending||prior==Decision::cancelled)returnfalse;',
        'if(!decision_.compare_exchange_strong(prior,Decision::pending))returnfalse;',
        'if(cancelled_.load()){autopending=Decision::pending;decision_.compare_exchange_strong(pending,Decision::cancelled);}',
        'returndecision_.load()==Decision::pending;',
    ),
    'decide': (
        'if(cancelled_.load()){autopending=Decision::pending;decision_.compare_exchange_strong(pending,Decision::cancelled);}',
        'autopending=Decision::pending;',
        'if(decision_.compare_exchange_strong(pending,Decision::decided))returnproposed;',
        'returnOutcome::cancelled;',
    ),
    'settle': (
        'Terminalout;', 'out.operation=id;', 'out.request=request;',
        'out.result_observed=observed;', 'if(observed)out.diagnostic=raw;',
        'out.outcome=decide(proposed);',
        'if(observed&&out.outcome==Outcome::candidate&&raw.code==WorkerSession::Code::ok)out.candidate=raw.reply;',
        'returnout;',
    ),
    'initialize': (
        'if(initialized_)returninit_;', 'initialized_=true;',
        'if(!begin()){init_.outcome=Outcome::cancelled;retire();returninit_;}',
        'boolobserved=false;', 'Outcomeoutcome=Outcome::exceptional;',
        'raw=session_.start(bytes,size);', 'observed=true;',
        'outcome=raw.code==WorkerSession::Code::ok?Outcome::ready:classify(raw.code);',
        'catch(...){}', 'init_=settle(0,{},observed,raw,outcome);',
    ),
    'lookup': (
        'if(!id)return{Code::unknown,{}};',
        'if(terminals_[n].operation!=id)continue;',
        'if(terminals_[n].request!=request)return{Code::changed_request,{}};',
        'return{Code::duplicate,terminals_[n]};',
    ),
    'attempt': (
        'if(id)returnlookup(id,input);',
        'if(cancelled_.load())return{Code::cancelled,{}};',
        'if(life_!=Life::ready)return{Code::invalid_state,{}};',
        'if(used_==capacity)return{Code::capacity,{}};',
        'if(serial_==std::numeric_limits<std::uint64_t>::max())return{Code::exhausted,{}};',
        'id=++serial_;', 'constautoslot=used_++;', 'constRecordrequest=input;',
        'if(!begin()){Terminalcancelled;',
        'boolobserved=false;', 'Outcomeoutcome=Outcome::exceptional;',
        'raw=session_.exchange(request);', 'observed=true;',
        'outcome=classify(raw.code);', 'catch(...){}',
        'terminals_[slot]=settle(id,request,observed,raw,outcome);',
    ),
}


def contract(header, source):
    h, s = compact(header), compact(source)
    for text in (header, source):
        if not re.search(r'#ifndef\s+EGP_PRIVATE_GUEST_WORKER\s+#error', text):
            raise ValueError('private guard')
    for fragment in ('WorkerSessionsession_;', 'staticconstexprstd::size_tcapacity=8;',
                     'std::array<Terminal,capacity>terminals_{};', 'Terminalinit_{};',
                     'boolresult_observed=false;', 'Recordcandidate{};',
                     'WorkerSession::Resultdiagnostic{};',
                     'WorkerRequestOwner(constWorkerRequestOwner&)=delete;',
                     'WorkerRequestOwner(WorkerRequestOwner&&)=delete;'):
        if fragment not in h:
            raise ValueError('ownership/default declaration')
    for fragment in (
            'enumclassCallObservation{no_session_call,returned_result,call_exception};',
            'CallObservationcall=CallObservation::no_session_call;',
            'if(call==CallObservation::no_session_call)returnAttempted::no;',
            'if(call==CallObservation::returned_result)returndiagnostic.transport_attempted?Attempted::yes:Attempted::no;',
            'returnAttempted::unknown;'):
        if fragment not in h:
            raise ValueError('independent typed call accounting')
    settlement = body(source, 'settle')
    observation = 'out.call=observed?CallObservation::returned_result:CallObservation::call_exception;'
    if observation not in settlement or settlement.index(observation) > settlement.index('out.outcome=decide(proposed);'):
        raise ValueError('call observation independent of cancellation arbitration')
    # Defaults identify both pre-begin cancellation paths as NO member call.
    if 'if(!begin()){init_.outcome=Outcome::cancelled;retire();returninit_;}' not in body(source, 'initialize'):
        raise ValueError('init no-call branch')
    if 'cancelled.operation=id;cancelled.request=request;cancelled.outcome=Outcome::cancelled;terminals_[slot]=cancelled;' not in body(source, 'attempt'):
        raise ValueError('request no-call branch')
    if h.count('WorkerSessionsession_;') != 1 or ':session_(owner,generation,cadence){}' not in s:
        raise ValueError('one direct resident member')
    for name, rules in RULES.items():
        actual = body(source, name)
        cursor = 0
        for rule in rules:
            found = actual.find(rule, cursor)
            if found < 0:
                raise ValueError('missing/reordered ' + name + ': ' + rule)
            cursor = found + len(rule)
    if body(source, 'cancel') != ('cancelled_.store(true);autopending=Decision::pending;'
            'decision_.compare_exchange_strong(pending,Decision::cancelled);session_.cancel();'):
        raise ValueError('cancel must touch only atomics and member cancel')
    if body(source, 'retire') != ('if(life_==Life::closed)return;life_=Life::retiring;'
                                  'cancel();session_.stop();life_=Life::closed;'):
        raise ValueError('close admission before owner stop')
    for fragment in ('caseWorkerSession::Code::ok:returnOutcome::candidate;',
                     'caseWorkerSession::Code::rejected:returnOutcome::rejected;',
                     'caseWorkerSession::Code::cancelled:returnOutcome::cancelled;',
                     'default:returnOutcome::unavailable;'):
        if fragment not in body(source, 'classify'):
            raise ValueError('distinct transport result')
    for call in ('session_.start(', 'session_.exchange(', 'session_.stop('):
        if s.count(call) != 1:
            raise ValueError('single real call site')
    if any(token in s for token in ('WasmtimeScalar', 'scalar_oracle', 'std::thread',
                                   '.clear(', 'used_=0;', 'serial_=0;', 'cancelled_.store(false)')):
        raise ValueError('alternate runtime, reset or activation')
    if 'session_' in body(source, 'lookup'):
        raise ValueError('lookup must not execute')


class PrivateWorkerRequestOwnerTests(unittest.TestCase):
    mutants = 0

    @classmethod
    def setUpClass(cls):
        base = ROOT / 'egp-engine/core/egp_guest'
        cls.h = (base / 'worker_request_owner.h').read_text(encoding='utf-8-sig')
        cls.s = (base / 'worker_request_owner.cpp').read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        print('REQUEST_OWNER_MUTANTS_REJECTED=' + str(cls.mutants), flush=True)

    def test_actual_contract(self):
        contract(self.h, self.s)

    def test_every_ordered_guard_call_and_terminal_write(self):
        for name, rules in RULES.items():
            start = self.s.index('WorkerRequestOwner::' + name + '(')
            prefix, suffix = self.s[:start], compact(self.s[start:])
            for rule in rules:
                with self.subTest(method=name, rule=rule):
                    self.assertIn(rule, suffix)
                    with self.assertRaises(ValueError):
                        contract(self.h, prefix + suffix.replace(rule, '', 1))
                    type(self).mutants += 1

    def test_ownership_capacity_and_defaults(self):
        for old, new in [('WorkerSessionsession_;', 'staticWorkerSessionsession_;'),
                         ('capacity=8;', 'capacity=9;'),
                         ('Recordcandidate{};', 'Recordcandidate;'),
                         ('boolresult_observed=false;', 'boolresult_observed=true;')]:
            header = compact(self.h)
            self.assertEqual(header.count(old), 1)
            with self.assertRaises(ValueError):
                contract(header.replace(old, new, 1), self.s)
            type(self).mutants += 1

    def test_cancel_cannot_stop_or_reset(self):
        for old, new in [('cancelled_.store(true);', 'cancelled_.store(false);'),
                         ('session_.cancel();', 'session_.stop();')]:
            source = compact(self.s)
            self.assertEqual(source.count(old), 1)
            with self.assertRaises(ValueError):
                contract(self.h, source.replace(old, new, 1))
            type(self).mutants += 1

    def test_cancelled_no_call_and_exception_observation_stay_distinct(self):
        # Source paths only: no executable request owner or cancellation model.
        for name in ('initialize', 'attempt'):
            b = body(self.s, name)
            self.assertLess(b.index('if(!begin())'), b.index('raw=session_.'))
            self.assertIn('catch(...){}', b)
            self.assertIn('observed,raw,outcome)', b)
        settle = body(self.s, 'settle')
        self.assertLess(settle.index('out.call='), settle.index('out.outcome=decide(proposed);'))
        self.assertNotIn('out.call=', body(self.s, 'cancel'))
        self.assertIn('return{Code::duplicate,terminals_[n]};', body(self.s, 'lookup'))
        self.assertIn('if(initialized_)returninit_;', body(self.s, 'initialize'))

    def test_accounting_mutants_in_addition_to_original_54(self):
        for field, old, new in (
            ('h', 'CallObservationcall=CallObservation::no_session_call;', 'CallObservationcall=CallObservation::call_exception;'),
            ('h', 'returnAttempted::unknown;', 'returnAttempted::no;'),
            ('h', 'diagnostic.transport_attempted?Attempted::yes:Attempted::no', 'Attempted::yes'),
            ('h', 'if(call==CallObservation::no_session_call)returnAttempted::no;', 'if(call==CallObservation::no_session_call)returnAttempted::unknown;'),
            ('s', 'out.call=observed?CallObservation::returned_result:CallObservation::call_exception;', ''),
            ('s', 'out.call=observed?CallObservation::returned_result:CallObservation::call_exception;', 'out.call=observed?CallObservation::returned_result:CallObservation::no_session_call;'),
        ):
            original = compact(getattr(self, field))
            self.assertEqual(original.count(old), 1)
            changed = original.replace(old, new, 1)
            with self.assertRaises(ValueError):
                contract(changed if field == 'h' else self.h, self.s if field == 'h' else changed)
            type(self).mutants += 1

    def test_default_graph_stays_excluded(self):
        graph = (ROOT / 'egp-engine/xmake/graph.lua').read_text(encoding='utf-8-sig')
        self.assertTrue(any(line.strip() == 'and not relative:find("^core/egp_guest/")'
                            for line in graph.splitlines()))


if __name__ == '__main__':
    unittest.main()
