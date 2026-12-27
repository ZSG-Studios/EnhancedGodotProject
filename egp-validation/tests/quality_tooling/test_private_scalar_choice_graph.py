"""Inert Lua declaration source controls; no Lua/xmake/native execution."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def clean(text):
    return re.sub(r'--[^\n]*', '', text)


def compact(text):
    return re.sub(r'\s+', '', clean(text))


def need(ok, why):
    if not ok:
        raise ValueError(why)


def table(source, name):
    match = re.search(r'local\s+' + name + r'\s*=\s*\{([^{}]*)\}', clean(source))
    need(match is not None, 'explicit ' + name)
    entries = re.findall(r'path\.join\((cases|guest),\s*"([^"]+)"\)', match[1])
    residue = re.sub(r'path\.join\((cases|guest),\s*"[^"]+"\)', '', match[1])
    need(not residue.replace(',', '').strip(), 'no implicit/dynamic table entries')
    return entries


def contract(source, root, engine):
    text = compact(source)
    need(table(source, 'sources') == [('cases', 'scalar_choice.cpp'),
                                    ('guest', 'scalar_transaction.cpp')], 'two exact translation units')
    need(table(source, 'headers') == [('cases', 'scalar_choice_cases.h'),
                                    ('guest', 'scalar_choice.h'),
                                    ('guest', 'scalar_transaction.h')], 'three exact headers')
    for rule in ('target("egp-guest-scalar-choice")', 'set_kind("binary")',
                 'set_default(false)', 'set_languages("cxx23")', 'set_exceptions("cxx")',
                 'set_policy("build.ccache",false)', 'add_files(sources[1],sources[2])',
                 'add_headerfiles(headers[1],headers[2],headers[3])',
                 'add_includedirs(engine,cases)',
                 'localengine=path.join(root,"egp-engine")',
                 'localguest=path.join(engine,"core/egp_guest")',
                 'localcases=path.join(root,"egp-validation/tests/native_guest")',
                 'localoutput=path.join(root,".egp-data/build/native-guest-scalar-choice")',
                 'assert(os.host()==platand((plat=="windows"andarch=="x64")or(plat=="linux"andarch=="x86_64")),',
                 'assert(is_mode("debug","release"),',
                 'for_,sourceinipairs(sources)doassert(os.isfile(source),',
                 'for_,headerinipairs(headers)doassert(os.isfile(header),'):
        need(rule in text, rule)
    for method, leaf in [('set_objectdir', 'objects'), ('set_dependir', 'dependencies'), ('set_targetdir', 'bin')]:
        need(method+'(path.join(output,"$(plat)/$(arch)/$(mode)/'+leaf+'"))' in text, 'isolated outputs')
    for call in ('target', 'add_files', 'add_headerfiles', 'add_includedirs'):
        need(len(re.findall(r'\b'+call+r'\(', clean(source))) == 1, 'no additional '+call)
    for forbidden in ('add_deps(', 'add_links(', 'add_packages(', 'add_requires(',
                      'add_defines(', 'includes(', 'import(', 'os.exec', 'os.iorun',
                      'EGP_PRIVATE_GUEST_WORKER', 'set_exceptions("no")'):
        need(forbidden not in text, 'no product/worker activation: '+forbidden)
    route = compact(root)
    gate = compact('''
local scalar_choice_only = os.getenv("EGP_NATIVE_SCALAR_CHOICE_ONLY")
if scalar_choice_only ~= nil then
    if scalar_choice_only ~= "1" then
        raise("EGP_NATIVE_SCALAR_CHOICE_ONLY must be 1 when set")
    end
    if os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") == "1"
        or os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1"
        or os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then
        raise("Select one isolated graph")
    end
    includes("egp-tools/xmake/native_guest_scalar_choice.lua")
    return
end
''')
    need(route.count(gate) == 1, 'exact opt-in/conflict/refusal/return gate')
    need(route.count('native_guest_scalar_choice.lua') == 1, 'one confined include')
    before, after = route.split(gate)
    need('includes(' not in before, 'conflicts rejected before any includes')
    need(after.startswith('ifos.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY")=="1"then'),
         'existing isolated branches preserved after gate')
    need('native_guest_scalar_choice' not in clean(engine), 'no engine hook')
    for default in (root, engine):
        need('egp-guest-scalar-choice' not in clean(default), 'no default target definition')
        need(not re.search(r'includes\([^\n]*\*', clean(default)), 'no wildcard default hook')


class PrivateScalarChoiceGraphTests(unittest.TestCase):
    mutations = 0

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'egp-tools/xmake/native_guest_scalar_choice.lua').read_text(encoding='utf-8-sig')
        cls.root = (ROOT / 'xmake.lua').read_text(encoding='utf-8-sig')
        cls.engine = (ROOT / 'egp-engine/xmake.lua').read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        print('GRAPH_MUTANTS_REJECTED=' + str(cls.mutations), flush=True)

    def refused(self, old, new, field='source'):
        original = getattr(self, field)
        self.assertEqual(original.count(old), 1)
        args = dict(source=self.source, root=self.root, engine=self.engine)
        args[field] = original.replace(old, new, 1)
        with self.assertRaises(ValueError):
            contract(**args)
        type(self).mutations += 1

    def test_actual_isolated_declaration(self):
        contract(self.source, self.root, self.engine)

    def test_two_direct_translation_units_only(self):
        for name in ('scalar_choice.cpp', 'scalar_transaction.cpp'):
            self.refused('"'+name+'"', '"wrong.cpp"')
        self.refused('add_files(sources[1], sources[2])', 'add_files(sources[1], sources[2], "worker.cpp")')

    def test_three_explicit_headers(self):
        for name in ('scalar_choice_cases.h', 'scalar_choice.h', 'scalar_transaction.h'):
            self.refused('"'+name+'"', '"wrong.h"')

    def test_nondefault_normal_cpp_and_no_product(self):
        for old, new in [('set_default(false)', 'set_default(true)'),
                         ('set_languages("cxx23")', 'set_languages("cxx17")'),
                         ('set_exceptions("cxx")', 'set_exceptions("no")'),
                         ('set_kind("binary")', 'set_kind("shared")')]:
            self.refused(old, new)

    def test_no_worker_or_runtime_link(self):
        for extra in ('add_defines("EGP_PRIVATE_GUEST_WORKER")', 'add_deps("egp-engine")'):
            with self.assertRaises(ValueError):
                contract(self.source + '\n' + extra, self.root, self.engine)
            type(self).mutations += 1

    def test_output_and_native_guard_are_not_bypassed(self):
        self.refused('$(plat)/$(arch)/$(mode)/objects', 'objects')
        self.refused('os.host() == plat', 'true')

    def test_selector_absence_invalid_and_mixed_source_mutants(self):
        # Exact gate assertions protect these branches; no Lua/environment run.
        for old, new in (
            ('if scalar_choice_only ~= nil then', 'if true then'),
            ('if scalar_choice_only ~= "1" then', 'if false then'),
            ('os.getenv("EGP_NATIVE_JOLT_SMOKE_ONLY") == "1"\n        or', 'false\n        or'),
            ('or os.getenv("EGP_NATIVE_PROFILES_ONLY") == "1"', 'or false'),
            ('or os.getenv("EGP_NATIVE_WORLD_ONLY") == "1" then', 'or false then'),
            ('raise("EGP_NATIVE_SCALAR_CHOICE_ONLY must be 1 when set")', ''),
        ):
            with self.subTest(old=old):
                self.refused(old, new, field='root')

    def test_selector_cannot_fall_through_or_include_before_validation(self):
        self.refused('includes("egp-tools/xmake/native_guest_scalar_choice.lua")\n    return',
                     'includes("egp-tools/xmake/native_guest_scalar_choice.lua")', field='root')
        with self.assertRaises(ValueError):
            contract(self.source, 'includes("product.lua")\n' + self.root, self.engine)
        type(self).mutations += 1

    def test_default_root_cannot_include_fragment(self):
        with self.assertRaises(ValueError):
            contract(self.source, self.root + '\nincludes("egp-tools/xmake/native_guest_scalar_choice.lua")', self.engine)
        type(self).mutations += 1


if __name__ == '__main__':
    unittest.main()
