"""Static trusted caller controls, never native caller/cases/worker execution.

The deliberately tiny caller is checked as an exact normalized control-flow
skeleton. This is lexical source protection, not exception/stdio runtime proof.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
CALL = 'egp::guest::scalar::test::scalar_choice_cases()'
EXPECTED = r'''
#include "scalar_choice_cases.h"
#include <cstdio>
int main() {
    try {
        if (!egp::guest::scalar::test::scalar_choice_cases()) {
            std::fputs("native_guest_scalar_choice: FAIL\n", stderr);
            return 1;
        }
        if (std::puts("native_guest_scalar_choice: PASS") == EOF ||
                std::fflush(stdout) != 0) {
            return 3;
        }
        return 0;
    } catch (...) {
        std::fputs("native_guest_scalar_choice: EXCEPTION\n", stderr);
        return 2;
    }
}
'''


def compact(source):
    return re.sub(r'\s+', '', re.sub(r'//[^\n]*|/\*.*?\*/', '', source, flags=re.S))


def contract(source, cases, graph):
    text = compact(source)
    if text != compact(EXPECTED):
        raise ValueError('single-call/failure/exception/output skeleton changed')
    if text.count(CALL) != 1:
        raise ValueError('one fully qualified case call')
    case_text = compact(cases)
    for fragment in ('#include"core/egp_guest/scalar_choice.h"',
                     'namespaceegp::guest::scalar::test{',
                     'inlineboolscalar_choice_cases()noexcept{'):
        if fragment not in case_text:
            raise ValueError('case include/namespace/signature changed')
    if re.search(r'\bmain\s*\(', cases):
        raise ValueError('cases must not define an entrypoint')
    if not any(line.strip() == 'and not relative:find("^core/egp_guest/")'
               for line in graph.splitlines()):
        raise ValueError('inactive guest graph exclusion changed')


class PrivateScalarChoiceDriverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'egp-validation/tests/native_guest'
        cls.source = (base / 'scalar_choice.cpp').read_text(encoding='utf-8-sig')
        cls.cases = (base / 'scalar_choice_cases.h').read_text(encoding='utf-8-sig')
        cls.graph = (ROOT / 'egp-engine/xmake/graph.lua').read_text(encoding='utf-8-sig')

    def refused(self, old, new, *, field='source'):
        original = getattr(self, field)
        self.assertEqual(original.count(old), 1, old)
        args = dict(source=self.source, cases=self.cases, graph=self.graph)
        args[field] = original.replace(old, new, 1)
        with self.assertRaises(ValueError):
            contract(**args)

    def test_exact_caller_and_case_contract(self):
        contract(self.source, self.cases, self.graph)

    def test_ordinary_failure_cannot_print_or_return_success(self):
        for old, new in (
            ('if (!' + CALL + ')', 'if (' + CALL + ')'),
            ('return 1;', 'return 0;'),
            ('return 1;', ''),
            ('native_guest_scalar_choice: FAIL', 'native_guest_scalar_choice: PASS'),
        ):
            with self.subTest(old=old, new=new):
                self.refused(old, new)

    def test_exception_cannot_print_or_return_success(self):
        for old, new in (
            ('return 2;', 'return 0;'),
            ('native_guest_scalar_choice: EXCEPTION', 'native_guest_scalar_choice: PASS'),
            ('catch (...)', 'catch (int)'),
        ):
            with self.subTest(old=old):
                self.refused(old, new)

    def test_output_failure_refuses_success(self):
        for old, new in (
            ('== EOF', '!= EOF'),
            ('std::fflush(stdout) != 0', 'false'),
            ('return 3;', 'return 0;'),
        ):
            with self.subTest(old=old):
                self.refused(old, new)

    def test_single_direct_invocation_no_unconditional_success(self):
        self.refused(CALL, 'true')
        self.refused(CALL, '(' + CALL + ' && ' + CALL + ')')

    def test_case_linkage_is_explicit_and_separate(self):
        for old, new in (
            ('namespace egp::guest::scalar::test {', 'namespace different {'),
            ('inline bool scalar_choice_cases() noexcept {', 'inline bool other_cases() noexcept {'),
            ('#include "core/egp_guest/scalar_choice.h"', '#include "other.h"'),
        ):
            with self.subTest(old=old):
                self.refused(old, new, field='cases')

    def test_default_exclusion_is_not_removed(self):
        self.refused('and not relative:find("^core/egp_guest/")', '', field='graph')


if __name__ == '__main__':
    unittest.main()
