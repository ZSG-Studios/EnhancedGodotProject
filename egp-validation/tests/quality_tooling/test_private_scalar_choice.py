"""Choice fixture expectations and inactive C++ source assertions.

Python fixture checks are a specification control, NOT compiled producer tests.
Run FixtureVectors independently while producer release/review is pending.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
REQUEST = (48, 2, 31, 1, 1, 7, -9000, -1, 0, 0, 0, 0)
ECHO = (48, 2, 31, 1, 1, 7, -1, -9000, 1, 0, 0, 0)
DENIED_REQUEST = (48, 2, 32, 1, 1, 4, 0, 0, 1, 0, 0, 0)
DENIED_REPLY = (48, 2, 32, 1, 1, 4, 0, 0, 1, 1, 1, 0)


def expected_reply(request):
    """Finite canonical fixture data only, never called by product code."""
    length, version, owner, generation, sequence, rights, x, dx, event, steps, hits, reserved = request
    return (length, version, owner, generation, sequence, rights, dx, x,
            steps + 1, hits + event, event, reserved)


def fixture_accept(request, reply, *, choice=False, selected=True):
    """Compare invented vectors to their documented ordinary/choice meaning."""
    if not selected or len(reply) != 12:
        return False
    if choice:
        chosen = reply[6]
        if chosen not in (-1, 0, 1) or (not request[5] & 1 and chosen != 0):
            return False
        echo = (*reply[:6], request[7], *reply[7:])
        return echo == expected_reply(request)
    return reply == expected_reply(request)


def compact(source):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', source, flags=re.S))


def source_contract(header):
    text = compact(header)
    fragments = (
        'enumclassSelection{unavailable,fixture_movement_choice};',
        'if(selection!=Selection::fixture_movement_choice)returnout;',
        'detail::signed_lane(detail::word(actual_reply,24))',
        'if(chosen<-1||chosen>1){out.code=Code::invalid_choice;returnout;}',
        'constauto&request=original.request();',
        'if((detail::word(request,20)&movement)==0&&chosen!=0){out.code=Code::invalid_choice;returnout;}',
        'Recordecho=actual_reply;',
        'for(std::size_tb=0;b<4;++b)echo[24+b]=request[28+b];',
        'constautochecked=scalar::stage(current,original,echo);',
        'if(checked.status!=scalar::Status::staged){out.code=Code::scalar_refused;out.validation=checked.status;returnout;}',
        'out.value=checked;',
        'out.value.after.committed_movement=static_cast<std::int32_t>(chosen);',
        'out.validation=scalar::Status::staged;',
        'out.code=Code::staged;',
    )
    positions = []
    for fragment in fragments:
        if fragment not in text:
            raise ValueError('missing choice source rule: ' + fragment)
        positions.append(text.index(fragment))
    if positions != sorted(positions):
        raise ValueError('choice validation/output ordering')
    for signature in ('constSnapshot&current', 'constPrepared&original', 'constRecord&actual_reply'):
        if signature not in text:
            raise ValueError('read-only inputs')
    if any(token in text for token in ('World::', 'apply_root', 'WorkerSession', 'std::thread', 'const_cast')):
        raise ValueError('effect outside pure choice contract')


class FixtureVectors(unittest.TestCase):
    def test_three_movement_choices_keep_ordinary_echo_strict(self):
        self.assertEqual(expected_reply(REQUEST), ECHO)
        for chosen in (-1, 0, 1):
            reply = (*ECHO[:6], chosen, *ECHO[7:])
            with self.subTest(chosen=chosen):
                self.assertTrue(fixture_accept(REQUEST, reply, choice=True))
                self.assertEqual(fixture_accept(REQUEST, reply), chosen == -1)
                self.assertFalse(fixture_accept(REQUEST, reply, choice=True, selected=False))

    def test_all_other_eleven_lanes_independently_match(self):
        for index in range(12):
            if index == 6:
                continue
            bad = list(ECHO)
            bad[index] += 1
            with self.subTest(offset=index * 4):
                self.assertFalse(fixture_accept(REQUEST, tuple(bad), choice=True))

    def test_no_movement_grant_and_zero_rights(self):
        self.assertEqual(expected_reply(DENIED_REQUEST), DENIED_REPLY)
        for chosen in (-1, 0, 1):
            reply = (*DENIED_REPLY[:6], chosen, *DENIED_REPLY[7:])
            self.assertEqual(fixture_accept(DENIED_REQUEST, reply, choice=True), chosen == 0)
        zero = (48, 2, 32, 1, 1, 0, 0, 0, 0, 0, 0, 0)
        self.assertTrue(fixture_accept(zero, (48, 2, 32, 1, 1, 0, 0, 0, 1, 0, 0, 0), choice=True))

    def test_refusal_preserves_fixture_inputs(self):
        request, reply = list(REQUEST), list(ECHO)
        before = (request.copy(), reply.copy())
        reply[6] = 2
        changed = reply.copy()
        self.assertFalse(fixture_accept(request, reply, choice=True))
        self.assertEqual(request, before[0])
        self.assertEqual(reply, changed)
        for chosen in (-2147483648, -2, 2, 2147483647):
            bad = (*ECHO[:6], chosen, *ECHO[7:])
            self.assertFalse(fixture_accept(REQUEST, bad, choice=True))


class ProducerSource(unittest.TestCase):
    """Run only after the source owner releases this header identity for review."""
    def test_released_source_contract(self):
        source_contract((ROOT / 'egp-engine/core/egp_guest/scalar_choice.h').read_text(encoding='utf-8-sig'))

    def test_local_copy_and_terminal_return_mutants(self):
        source = compact((ROOT / 'egp-engine/core/egp_guest/scalar_choice.h').read_text(encoding='utf-8-sig'))
        for old, new in (
            ('chosen<-1||chosen>1', 'chosen<-2||chosen>2'),
            ('echo[24+b]=request[28+b]', 'echo[24+b]=request[24+b]'),
            ('scalar::stage(current,original,echo)', 'scalar::stage(current,original,actual_reply)'),
            ('out.validation=checked.status;returnout;', 'out.validation=checked.status;'),
        ):
            with self.subTest(old=old):
                self.assertEqual(source.count(old), 1)
                with self.assertRaises(ValueError):
                    source_contract(source.replace(old, new, 1))


if __name__ == '__main__':
    unittest.main()
