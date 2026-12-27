"""Ordinary caller/project source controls only; no C++/Lua/guest execution."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
EXPECTED = r'''
#include "scalar_ordinary_cases.h"
#include <cstdio>
int main() {
 try {
  if (!egp::guest::scalar::test::scalar_ordinary_cases()) {
   std::fputs("native_guest_scalar_ordinary: FAIL\n", stderr); return 1;
  }
  if (std::puts("native_guest_scalar_ordinary: PASS") == EOF || std::fflush(stdout) != 0) { return 3; }
  return 0;
 } catch (...) { std::fputs("native_guest_scalar_ordinary: EXCEPTION\n", stderr); return 2; }
}
'''
RULES = (
 'set_project("egp-scalar-ordinary")', 'set_xmakever("3.0.0")',
 'set_allowedplats("windows","linux")', 'set_allowedmodes("debug","release")',
 'add_rules("mode.debug","mode.release")',
 'localroot=path.absolute(path.join(os.scriptdir(),"../.."))',
 'localengine=path.join(root,"egp-engine")', 'localguest=path.join(engine,"core/egp_guest")',
 'localcases=path.join(root,"egp-validation/tests/native_guest")',
 'localoutput=path.join(root,".egp-data/build/scalar-ordinary")',
 'localsources={path.join(cases,"scalar_ordinary.cpp"),path.join(guest,"scalar_transaction.cpp")}',
 'localheaders={path.join(cases,"scalar_ordinary_cases.h"),path.join(guest,"scalar_transaction.h")}',
 'set_config("builddir",output)',
 'set_objectdir(path.join(output,"$(plat)/$(arch)/$(mode)/objects/$(target)"))',
 'set_dependir(path.join(output,"$(plat)/$(arch)/$(mode)/dependencies/$(target)"))',
 'set_targetdir(path.join(output,"$(plat)/$(arch)/$(mode)/bin"))',
 'target("egp-scalar-ordinary")', 'set_kind("binary")', 'set_default(false)',
 'set_languages("cxx23")', 'set_exceptions("cxx")', 'set_policy("build.ccache",false)',
 'add_files(sources[1],sources[2])', 'add_headerfiles(headers[1],headers[2])',
 'add_includedirs(engine,cases)',
 'assert(os.host()==platand((plat=="windows"andarch=="x64")or(plat=="linux"andarch=="x86_64")),',
 'assert(is_mode("debug","release"),',
 'for_,sourceinipairs(sources)doassert(os.isfile(source),',
 'for_,headerinipairs(headers)doassert(os.isfile(header),',
)


def compact(text, lua=False):
    pattern = r'--[^\n]*' if lua else r'//[^\n]*|/\*.*?\*/'
    return re.sub(r'\s+', '', re.sub(pattern, '', text, flags=re.S))


def contract(caller, project, cases, root, engine, choice, graph):
    if compact(caller) != compact(EXPECTED):
        raise ValueError('exact direct call and failure/exception/output observations')
    c = compact(cases)
    for rule in ('#include"core/egp_guest/scalar_transaction.h"',
                 'namespaceegp::guest::scalar::test{', 'inlineboolscalar_ordinary_cases()noexcept{'):
        if rule not in c:
            raise ValueError('real ordinary case linkage')
    text = compact(project, True)
    for rule in RULES:
        if text.count(rule) != 1:
            raise ValueError('missing/duplicate exact project rule: ' + rule)
    for method in ('target', 'add_files', 'add_headerfiles', 'add_includedirs'):
        if len(re.findall(r'\b' + method + r'\(', text)) != 1:
            raise ValueError('mixed enrollment')
    for token in ('includes(', 'import(', 'add_deps(', 'add_links(', 'add_packages(',
                  'add_requires(', 'add_defines(', 'EGP_PRIVATE_GUEST_WORKER',
                  'os.exec', 'os.iorun', 'scalar_choice', 'worker_session', 'Wasmtime'):
        if token in text:
            raise ValueError('external/product/choice dependency')
    for default in (root, engine, choice):
        d = compact(default, True)
        if any(token in d for token in ('scalar_ordinary', 'scalar-ordinary', 'egp-scalar-ordinary')):
            raise ValueError('ordinary enrollment in old/default graph')
    if not any(line.strip() == 'and not relative:find("^core/egp_guest/")' for line in graph.splitlines()):
        raise ValueError('guest default exclusion')
    if 'native_guest_control.lua' in compact(root, True):
        raise ValueError('historical oracle root enrollment')


class PrivateScalarOrdinaryDriverTests(unittest.TestCase):
    mutants = 0

    @classmethod
    def setUpClass(cls):
        paths = dict(caller='egp-validation/tests/native_guest/scalar_ordinary.cpp',
                     project='egp-validation/scalar-ordinary/xmake.lua',
                     cases='egp-validation/tests/native_guest/scalar_ordinary_cases.h',
                     root='xmake.lua', engine='egp-engine/xmake.lua',
                     choice='egp-tools/xmake/native_guest_scalar_choice.lua',
                     graph='egp-engine/xmake/graph.lua')
        cls.inputs = {k: (ROOT / p).read_text(encoding='utf-8-sig') for k, p in paths.items()}

    @classmethod
    def tearDownClass(cls):
        print('ORDINARY_DRIVER_MUTANTS_REJECTED=' + str(cls.mutants), flush=True)

    def refuse(self, field, old, new, normalized=False):
        args = dict(self.inputs)
        original = compact(args[field], field == 'project') if normalized else args[field]
        self.assertEqual(original.count(old), 1, old)
        args[field] = original.replace(old, new, 1)
        with self.assertRaises(ValueError):
            contract(**args)
        type(self).mutants += 1

    def test_actual_caller_project_and_exclusions(self):
        contract(**self.inputs)

    def test_no_missing_redirected_or_duplicate_invocation(self):
        call = 'egp::guest::scalar::test::scalar_ordinary_cases()'
        for new in ('true', 'egp::guest::scalar::test::scalar_choice_cases()', '(' + call + '&&' + call + ')'):
            self.refuse('caller', call, new)
        self.refuse('cases', '#include "core/egp_guest/scalar_transaction.h"', '#include "other.h"')

    def test_observed_failure_and_output_exits(self):
        for old, new in (('return 1;', 'return 0;'), ('return 2;', 'return 0;'),
                         ('return 3;', 'return 0;'), ('catch (...)', 'catch (int)'),
                         ('== EOF', '!= EOF'), ('std::fflush(stdout) != 0', 'false'),
                         ('native_guest_scalar_ordinary: FAIL', 'native_guest_scalar_ordinary: PASS')):
            self.refuse('caller', old, new)

    def test_exact_nondefault_closure_and_guards(self):
        for rule in RULES:
            self.refuse('project', rule, '', True)

    def test_no_mixed_enrollment(self):
        for added in ('add_files("worker.cpp")', 'add_deps("egp-engine")',
                      'add_defines("EGP_PRIVATE_GUEST_WORKER")', 'includes("../../xmake.lua")'):
            args = dict(self.inputs)
            args['project'] += '\n' + added
            with self.assertRaises(ValueError):
                contract(**args)
            type(self).mutants += 1

    def test_old_default_choice_and_guest_exclusions(self):
        for field in ('root', 'engine', 'choice'):
            args = dict(self.inputs)
            args[field] += '\nincludes("egp-validation/scalar-ordinary/xmake.lua")'
            with self.assertRaises(ValueError):
                contract(**args)
            type(self).mutants += 1
        self.refuse('graph', 'and not relative:find("^core/egp_guest/")', '')
        args = dict(self.inputs)
        args['root'] += '\nincludes("egp-tools/xmake/native_guest_control.lua")'
        with self.assertRaises(ValueError):
            contract(**args)
        type(self).mutants += 1


if __name__ == '__main__':
    unittest.main()
