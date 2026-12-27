"""Caller SOURCE assertions only; never compiles or runs the voice fixture."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
CALL = 'egp::test::utility_voice_cases()'
EXPECTED = r'''
#include "utility_voice_cases.h"
#include <cstdio>
int main() {
 try {
  if (!egp::test::utility_voice_cases()) {
   std::fputs("utility_voice: FAIL\n", stderr); return 1;
  }
  if (std::puts("utility_voice: PASS") == EOF || std::fflush(stdout) != 0) { return 3; }
  return 0;
 } catch (...) { std::fputs("utility_voice: EXCEPTION\n", stderr); return 2; }
}
'''


def compact(text, lua=False):
    pattern = r'--[^\n]*' if lua else r'//[^\n]*|/\*.*?\*/'
    return re.sub(r'\s+', '', re.sub(pattern, '', text, flags=re.S))


def contract(source, cases, projects, graph):
    if compact(source) != compact(EXPECTED):
        raise ValueError('caller must observe one real result and exact exits/output')
    if compact(source).count(CALL) != 1:
        raise ValueError('one qualified invocation')
    if source.count('"utility_voice: PASS"') != 1:
        raise ValueError('one literal success marker')
    c = compact(cases)
    for rule in ('#include"core/egp_world/utility_voice.h"',
                 'namespaceegp::test{', 'inlineboolutility_voice_cases(){'):
        if rule not in c:
            raise ValueError('actual case linkage')
    if re.search(r'\bmain\s*\(', cases):
        raise ValueError('no extra case entry')
    for project in projects:
        text = compact(project, True)
        if any(x in text for x in ('utility_voice', 'utility-voice', 'egp_voice')):
            raise ValueError('voice must remain out of default projects')
    if not any(line.strip() == 'and not relative:find("^core/egp_world/")' for line in graph.splitlines()):
        raise ValueError('default World subtree exclusion')


class UtilityVoiceEntryTests(unittest.TestCase):
    mutations = 0

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'egp-validation/tests/native_world/utility_voice.cpp').read_text(encoding='utf-8-sig')
        cls.cases = (ROOT / 'egp-validation/tests/native_world/utility_voice_cases.h').read_text(encoding='utf-8-sig')
        cls.projects = [(ROOT / p).read_text(encoding='utf-8-sig') for p in (
            'xmake.lua', 'egp-engine/xmake.lua', 'egp-tools/xmake/validation/xmake.lua')]
        cls.graph = (ROOT / 'egp-engine/xmake/graph.lua').read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        print('VOICE_ENTRY_MUTANTS_REJECTED=' + str(cls.mutations), flush=True)

    def refused(self, old, new, field='source'):
        original = getattr(self, field)
        self.assertEqual(original.count(old), 1, old)
        args = dict(source=self.source, cases=self.cases, projects=self.projects, graph=self.graph)
        args[field] = original.replace(old, new, 1)
        with self.assertRaises(ValueError):
            contract(**args)
        type(self).mutations += 1

    def test_actual_exact_single_call(self):
        contract(self.source, self.cases, self.projects, self.graph)

    def test_no_omitted_redirected_duplicate_or_unconditional_invocation(self):
        for replacement in ('true', 'false', 'egp::test::other_cases()', '(' + CALL + ' && ' + CALL + ')'):
            self.refused(CALL, replacement)
        self.refused('if (!' + CALL + ')', 'if (' + CALL + ')')

    def test_false_and_exception_are_observed(self):
        for old, new in (
            ('return 1;', 'return 0;'), ('return 1;', ''),
            ('utility_voice: FAIL', 'utility_voice: PASS'),
            ('return 2;', 'return 0;'), ('return 2;', ''),
            ('utility_voice: EXCEPTION', 'utility_voice: PASS'),
            ('catch (...)', 'catch (int)'),
        ):
            self.refused(old, new)

    def test_output_errors_and_one_marker_no_data(self):
        for old, new in (
            ('== EOF', '!= EOF'), ('std::fflush(stdout) != 0', 'false'),
            ('return 3;', 'return 0;'), ('return 3;', ''),
            ('utility_voice: PASS', 'utility_voice: PASS PASS'),
            ('return 0;', 'std::puts("packet data"); return 0;'),
            ('return 0;', 'std::puts("utility_voice: PASS"); return 0;'),
        ):
            self.refused(old, new)

    def test_actual_case_not_a_replacement_entry(self):
        self.refused('#include "utility_voice_cases.h"', '#include "other_cases.h"')
        self.refused('#include "core/egp_world/utility_voice.h"', '#include "other.h"', 'cases')
        self.refused('namespace egp::test {', 'namespace different {', 'cases')
        self.refused('inline bool utility_voice_cases() {', 'inline bool other_cases() {', 'cases')

    def test_default_projects_and_exclusion_preserved(self):
        for n in range(len(self.projects)):
            changed = list(self.projects)
            changed[n] += '\nincludes("egp-validation/utility-voice/xmake.lua")'
            with self.assertRaises(ValueError):
                contract(self.source, self.cases, changed, self.graph)
            type(self).mutations += 1
        self.refused('and not relative:find("^core/egp_world/")', '', 'graph')


if __name__ == '__main__':
    unittest.main()
