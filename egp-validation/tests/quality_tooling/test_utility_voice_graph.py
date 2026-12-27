"""Standalone voice graph SOURCE controls; never evaluates Lua or recipes."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
RULES = (
 'set_project("egp-utility-voice")', 'set_xmakever("3.0.0")',
 'set_allowedplats("windows","linux")', 'set_allowedmodes("debug","release")',
 'add_rules("mode.debug","mode.release")',
 'localroot=path.normalize(path.absolute(path.join(os.scriptdir(),"../..")))',
 'localvendor=path.join(root,"egp-tools/xmake/dependencies")',
 'localopus=path.join(root,"egp-gde/gde-opus/opus")',
 'localoutput=path.join(root,".egp-data/build/utility-voice")',
 'localsources={path.join(cases,"utility_voice.cpp"),path.join(world,"utility_voice.cpp"),path.join(world,"lifecycle.cpp")}',
 'localheaders={path.join(cases,"utility_voice_cases.h"),path.join(world,"utility_voice.h"),path.join(world,"lifecycle.h")}',
 'localopus_headers={"opus.h","opus_defines.h","opus_types.h"}',
 'set_default(path.join(output,"vendor-data"))', 'set_config("builddir",output)',
 'set_objectdir(path.join(output,"$(plat)/$(arch)/$(mode)/objects/$(target)"))',
 'set_dependir(path.join(output,"$(plat)/$(arch)/$(mode)/dependencies/$(target)"))',
 'set_targetdir(path.join(output,"$(plat)/$(arch)/$(mode)/bin"))',
 'assert(os.host()==platand((plat=="windows"andarch=="x64")or(plat=="linux"andarch=="x86_64")),',
 'assert(is_mode("debug","release"),',
 'localshared_options', 'ifnotshared_optionsthen',
 'target:data_set("egp.workspace.root",root)', 'localopt=adapter.options(target)',
 'opt.root=root', 'opt.xmake=os.programfile()', 'opt.warnings=adapter.warning_flags(opt.plat)',
 'shared_options=opt', 'returnshared_options',
 'assert(shared_options.root==rootandshared_options.plat==target:plat()andshared_options.arch==target:arch()andshared_options.mode==(is_mode("debug")and"debug"or"release"),',
 'target("egp-utility-voice-opus")set_kind("phony")set_default(false)set_policy("build.fence",true)',
 'localprefix=adapter.build("opus",vendor_options(target,adapter))',
 'assert(os.isfile(path.join(prefix,"include/opus",header)),',
 'assert(os.isdir(path.join(prefix,"lib")),',
 'target("egp-utility-voice")set_kind("binary")set_default(false)',
 'set_languages("cxx23")', 'set_exceptions("cxx")', 'set_policy("build.ccache",false)',
 'add_deps("egp-utility-voice-opus")', 'add_files(sources[1],sources[2],sources[3])',
 'add_headerfiles(headers[1],headers[2],headers[3])', 'add_includedirs(engine,cases)',
 'for_,sourceinipairs(sources)doassert(os.isfile(source),',
 'for_,headerinipairs(headers)doassert(os.isfile(header),',
 'assert(os.isfile(path.join(opus,"include",header)),',
 'locallayout=adapter.attach(target,"opus",vendor_options(target,adapter))',
 'target:add("includedirs",path.join(layout.prefix,"include/opus"))',
)


def compact(text):
    return re.sub(r'\s+', '', re.sub(r'--[^\n]*', '', text))


def contract(source):
    text = compact(source)
    for rule in RULES:
        if text.count(rule) != 1:
            raise ValueError('missing/duplicate declaration: ' + rule)
    targets = re.findall(r'target\("([^"]+)"\)', text)
    if targets != ['egp-utility-voice-opus', 'egp-utility-voice']:
        raise ValueError('two ordered nondefault identities')
    for method in ('add_files', 'add_headerfiles', 'add_includedirs', 'add_deps'):
        if len(re.findall(r'\b'+method+r'\(', text)) != 1:
            raise ValueError('mixed closure')
    if text.count('import("adapter",{rootdir=vendor})') != 2:
        raise ValueError('same pinned adapter')
    for token in ('includes(', 'add_links(', 'add_linkdirs(', 'add_packages(',
                  'add_requires(', 'add_defines(', 'os.exec', 'os.iorun',
                  'egp-test-opus', 'test_opus.cpp', 'gde-opus/src', 'EGP_PRIVATE_GUEST_WORKER'):
        if token in text:
            raise ValueError('broad/product/system/provider substitution')
    producer, consumer = text.split('target("egp-utility-voice")')
    if producer.index('adapter.build(') > producer.index('path.join(prefix,"include/opus",header)'):
        raise ValueError('installed headers before producer')
    if 'adapter.build(' in consumer or 'adapter.attach(' in producer:
        raise ValueError('callback owner split')


class UtilityVoiceGraphTests(unittest.TestCase):
    mutants = 0

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'egp-validation/utility-voice/xmake.lua').read_text(encoding='utf-8-sig')

    @classmethod
    def tearDownClass(cls):
        print('VOICE_GRAPH_MUTANTS_REJECTED=' + str(cls.mutants), flush=True)

    def test_actual_declarations_except_runtime_mapping(self):
        contract(self.source)

    def test_all_closure_guards_and_output_rules(self):
        text = compact(self.source)
        for rule in RULES:
            with self.subTest(rule=rule):
                self.assertEqual(text.count(rule), 1)
                with self.assertRaises(ValueError):
                    contract(text.replace(rule, '', 1))
                type(self).mutants += 1

    def test_no_mixed_target_or_substitution(self):
        for extra in ('target("extra")', 'add_files("test_opus.cpp")',
                      'add_deps("egp-engine")', 'includes("../../xmake.lua")',
                      'add_includedirs("/usr/include/opus")', 'add_links("system-opus")'):
            with self.assertRaises(ValueError):
                contract(self.source+'\n'+extra)
            type(self).mutants += 1

    def test_vendor_runtime_uses_cmake_spelling_not_xmake_spelling(self):
        # Adapter forwards runtime unchanged; retained runner expects CMake names.
        text = compact(self.source)
        match = re.search(r'opt.runtime=is_mode\("debug"\)and"([^"]+)"or"([^"]+)"', text)
        self.assertIsNotNone(match)
        self.assertEqual(match.groups(), ('MultiThreadedDebugDLL', 'MultiThreadedDLL'),
                         'Windows vendor opt.runtime must map MDd/MD to CMake runtime names')

    def test_default_projects_and_subtree_stay_separate(self):
        for p in ('xmake.lua', 'egp-engine/xmake.lua', 'egp-tools/xmake/validation/xmake.lua'):
            text = compact((ROOT/p).read_text(encoding='utf-8-sig'))
            self.assertNotIn('utility-voice', text)
            self.assertNotIn('utility_voice', text)
        graph = (ROOT/'egp-engine/xmake/graph.lua').read_text(encoding='utf-8-sig')
        self.assertTrue(any(line.strip() == 'and not relative:find("^core/egp_world/")' for line in graph.splitlines()))


if __name__ == '__main__':
    unittest.main()
