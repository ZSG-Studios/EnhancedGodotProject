"""Native export joins; run on dev-server with unittest discovery in packaging.

Synthetic byte fixtures exercise the actual planner with ONLY the independent
Mono compatibility verifier mocked; they never qualify a product or execute it.
EGP_EXPORT_SOURCE selects preserved predecessor bytes for before/after controls.
"""
import configparser
import inspect
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

BACKEND = Path(__file__).with_name('export.py')
EXPORT = types.ModuleType('egp_test_export_backend')
EXPORT.__file__ = str(BACKEND)
exec(compile(Path(os.environ.get('EGP_EXPORT_SOURCE', BACKEND)).read_bytes(), str(BACKEND), 'exec'), EXPORT.__dict__)


class NativeExportChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def artifact(self, name, value):
        p = self.root/name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(value.encode() if isinstance(value,str) else value)
        return dict(path=str(p),sha256=EXPORT.sha(p))

    def candidate(self, platform='windows', mode='release', extra='', dependencies='', produced=True, suffix=None):
        suffix = suffix or ('.dll' if platform == 'windows' else '.so')
        lib = 'native/example.template_'+mode+'.x86_64'+suffix
        other = 'native/other.template_'+mode+'.x86_64'+suffix
        desc = '[configuration]\nentry_symbol="example_init"\n[libraries]\n'+platform+'.'+mode+'.x86_64="res://'+lib+'"\n'+extra
        if dependencies: desc += '\n[dependencies]\n'+dependencies
        contents = {'project.godot':'[display]\nwindow/size/no_focus=true\n[dotnet]\nproject/assembly_name="Test"\n', 'Test.csproj':'<Project><PropertyGroup><TargetFramework>net11.0</TargetFramework></PropertyGroup></Project>', 'addon.gdextension':desc,lib:'SYNTHETIC LIBRARY A',other:'SYNTHETIC LIBRARY B', 'native/dependency'+suffix:'SYNTHETIC DEPENDENCY'}
        rows = []
        for name,value in contents.items():
            row = self.artifact('project/'+name,value)
            rows.append(dict(path=name,sha256=row['sha256']))
        hashes = {r['path']:r['sha256'] for r in rows}
        native_files = {lib:hashes[lib]}
        if produced: native_files.update({other:hashes[other], 'native/dependency'+suffix:hashes['native/dependency'+suffix]})
        editor = self.artifact('editor','SYNTHETIC EDITOR')
        editor.update(platform='linux',source_identity='synthetic-source')
        template = self.artifact('template','SYNTHETIC TEMPLATE')
        template.update(platform=platform,variant='template_'+mode,tools=False,source_identity='synthetic-source')
        sdk = self.artifact('sdk.json',json.dumps(dict(editor_sha256=editor['sha256'],native_xmake_provenance=True,dotnet_contract=dict(framework='net11.0',sdk_baseline='11.0.101',runtime_baseline='11.0.1'))))
        notice = self.artifact('NOTICE','SYNTHETIC NOTICE');notice['install_name']='NOTICE'
        pkg = self.artifact('feed/pkg.nupkg','SYNTHETIC NUPKG')
        request = dict(schema=1,target_platform=platform,editor=editor,template=template,sdk_receipt=sdk,licenses=[notice],data_root=str(self.root/'output/.egp-data'),project=dict(root=str(self.root/'project'),files=rows,mode=mode),dotnet=self.artifact('dotnet','SYNTHETIC DOTNET'),nuget_feed=str(self.root/'feed'),nuget_files=[dict(path='pkg.nupkg',sha256=pkg['sha256'])],native_receipts=[self.artifact('native.json',json.dumps(dict(platform=platform,mode=mode,files=native_files)))])
        if platform == 'windows':
            request['console']=self.artifact('console','SYNTHETIC CONSOLE');request['console']['source_identity']='synthetic-source'
        self.artifact('request.json',json.dumps(request))
        return request, lib, other

    def plan(self):
        # Native guard tests do not manufacture a complete Mono runtime proof.
        with mock.patch.object(EXPORT,'_compatibility_verifier') as verifier:
            result = EXPORT.plan(self.root/'request.json')
            verifier.return_value.verify.assert_called_once()
            return result[1]

    def test_supported_platform_modes_positive(self):
        for platform in ('linux','windows'):
            for mode in ('debug','release'):
                with self.subTest(platform=platform,mode=mode):
                    self.candidate(platform,mode)
                    result = self.plan()
                    self.assertEqual(len(result['expected_package_native']),1)
                    EXPORT.verify_native_package(result['expected_package_native'],result['expected_package_native'])

    def test_unbound_more_specific_library_rejected_by_real_plan(self):
        extra='windows.release.x86_64.template="res://native/other.template_release.x86_64.dll"\n'
        self.candidate(extra=extra,produced=False)
        with self.assertRaisesRegex(ValueError,'producer receipt'):
            self.plan()

    def test_bound_more_specific_library_is_actual_expectation(self):
        extra='linux.release.x86_64.template.single="res://native/other.template_release.x86_64.so"\n'
        self.candidate('linux',extra=extra)
        self.assertEqual(self.plan()['expected_package_native'][0]['path'],'other.template_release.x86_64.so')

    def test_runtime_only_selector_cannot_shadow_export(self):
        extra='windows.release.x86_64.64="res://native/other.template_release.x86_64.dll"\n'
        self.candidate(extra=extra)
        with self.assertRaisesRegex(ValueError,'export/runtime library'):
            self.plan()

    def test_unbound_selected_dependency_rejected(self):
        self.candidate(produced=False,dependencies='windows.release.x86_64={"res://native/dependency.dll":"deps"}\n')
        with self.assertRaisesRegex(ValueError,'producer receipt'):
            self.plan()

    def test_dependency_first_match_and_exact_destination(self):
        dependencies='windows={"res://native/dependency.dll":"deps"}\nwindows.release.x86_64={"res://missing.dll":"other"}\n'
        self.candidate(dependencies=dependencies)
        expected=self.plan()['expected_package_native']
        self.assertIn('deps/dependency.dll',[r['path'] for r in expected])
        EXPORT.verify_native_package(expected,expected)
        changed=[dict(row) for row in expected];changed[0]['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'missing/changed'):
            EXPORT.verify_native_package(changed,expected)
        with self.assertRaisesRegex(ValueError,'missing/changed'):
            EXPORT.verify_native_package([],expected)

    def test_payload_file_type_matches_target(self):
        self.candidate('linux',suffix='.dll')
        with self.assertRaisesRegex(ValueError,'payload type'):
            self.plan()

    def test_equal_specificity_preserves_first_match(self):
        cfg=configparser.ConfigParser(interpolation=None)
        cfg.read_string('[libraries]\nwindows.release="first"\nrelease.windows="second"\n')
        self.assertEqual(EXPORT.native_library_selection(cfg,'release'),'first')

    def test_relative_dependency_resolves_at_descriptor(self):
        self.assertEqual(EXPORT.native_resource('deps/child.dll','addons/example/entry.gdextension'),'addons/example/deps/child.dll')

    def test_duplicate_package_destination_rejected(self):
        self.candidate()
        expected=self.plan()['expected_package_native']
        with self.assertRaisesRegex(ValueError,'Case-alias'):
            EXPORT.verify_native_package(expected+expected,expected)


    def without_no_focus(self, request, no_focus=None):
        """Rewrite the candidate as an ordinary project that does not set NoFocus."""
        settings = self.artifact('project/project.godot','[dotnet]\nproject/assembly_name="Test"\n')
        next(row for row in request['project']['files'] if row['path']=='project.godot')['sha256'] = settings['sha256']
        if no_focus is not None: request['project']['no_focus'] = no_focus
        self.artifact('request.json',json.dumps(request))

    def test_ordinary_project_without_no_focus_plans(self):
        for platform in ('linux','windows'):
            with self.subTest(platform=platform):
                request, _, _ = self.candidate(platform,'release')
                self.without_no_focus(request)
                self.assertIs(self.plan()['no_focus'],False)

    def test_harness_requests_no_focus_in_the_request(self):
        request, _, _ = self.candidate('linux','release')
        self.without_no_focus(request,True)
        self.assertIs(self.plan()['no_focus'],True)
        self.without_no_focus(request,False)
        self.assertIs(self.plan()['no_focus'],False)
        for invalid in ('true',1,None):
            request['project']['no_focus'] = invalid
            self.artifact('request.json',json.dumps(request))
            with self.assertRaisesRegex(ValueError,'project.no_focus must be true or false'):
                with mock.patch.object(EXPORT,'_compatibility_verifier'):
                    EXPORT.plan(self.root/'request.json')

    def test_no_focus_override_text(self):
        wanted = 'window/size/no_focus=true'
        cases = {
            '[dotnet]\nproject/assembly_name="Test"\n': '[dotnet]\nproject/assembly_name="Test"\n\n[display]\n\n'+wanted+'\n',
            '[dotnet]\nproject/assembly_name="Test"': '[dotnet]\nproject/assembly_name="Test"\n\n[display]\n\n'+wanted+'\n',
            '[display]\n\nwindow/size/viewport_width=640\n[dotnet]\nx=1\n': '[display]\n'+wanted+'\n\nwindow/size/viewport_width=640\n[dotnet]\nx=1\n',
            '[display]\nwindow/size/no_focus=false\n[dotnet]\nx=1\n': '[display]\n'+wanted+'\n[dotnet]\nx=1\n',
            '[display]\nwindow/size/no_focus = false\n': '[display]\n'+wanted+'\n',
            '[display]\n'+wanted+'\n[dotnet]\nx=1\n': '[display]\n'+wanted+'\n[dotnet]\nx=1\n',
            # Another section's key of the same name is not the display setting.
            '[other]\nwindow/size/no_focus=false\n': '[other]\nwindow/size/no_focus=false\n\n[display]\n\n'+wanted+'\n',
            '[display]\r\nx=1\r\n': '[display]\r\n'+wanted+'\r\nx=1\r\n',
            '': '\n[display]\n\n'+wanted+'\n',
        }
        for settings, expected in cases.items():
            with self.subTest(settings=settings):
                result = EXPORT.with_no_focus(settings)
                self.assertEqual(result,expected)
                self.assertEqual(EXPORT.with_no_focus(result),result)
                parsed = configparser.ConfigParser(interpolation=None);parsed.optionxform = str
                parsed.read_string(result)
                self.assertEqual(parsed['display']['window/size/no_focus'],'true')

    def verify_for_platform(self,files,expected,platform):
        # Predecessor compatibility permits a genuine wrong-case rejection
        # assertion, rather than failing solely on a new argument signature.
        if 'target_platform' in inspect.signature(EXPORT.verify_native_package).parameters:
            return EXPORT.verify_native_package(files,expected,platform)
        return EXPORT.verify_native_package(files,expected)

    def bind_for_platform(self,exports,source,digest,platform):
        if 'target_platform' in inspect.signature(EXPORT.bind_exported_native).parameters:
            return EXPORT.bind_exported_native(exports,source,digest,target_platform=platform)
        return EXPORT.bind_exported_native(exports,source,digest)

    def test_linux_wrong_case_is_rejected_and_distinct_cases_survive(self):
        expected=[dict(path='libexample.so',sha256='a'*64)]
        self.verify_for_platform(expected,expected,'linux')
        with self.assertRaisesRegex(ValueError,'missing/changed'):
            self.verify_for_platform([dict(path='Libexample.so',sha256='a'*64)],expected,'linux')
        distinct=expected+[dict(path='Libexample.so',sha256='b'*64)]
        self.verify_for_platform(distinct,distinct,'linux')
        exports={}
        self.bind_for_platform(exports,'a/libexample.so','a'*64,'linux')
        self.bind_for_platform(exports,'b/Libexample.so','b'*64,'linux')
        self.assertEqual(len(exports),2)

    def test_windows_case_alias_collision_remains_rejected(self):
        exports={}
        self.bind_for_platform(exports,'a/example.dll','a'*64,'windows')
        with self.assertRaisesRegex(ValueError,'collision'):
            self.bind_for_platform(exports,'b/Example.dll','b'*64,'windows')
        expected=[dict(path='example.dll',sha256='a'*64)]
        self.verify_for_platform([dict(path='Example.dll',sha256='a'*64)],expected,'windows')
        with self.assertRaisesRegex(ValueError,'Case-alias'):
            self.verify_for_platform(expected+[dict(path='Example.dll',sha256='a'*64)],expected,'windows')

    def composition(self):
        return dict(expected_package_native=[dict(path='libexample.template_release.x86_64.so',sha256='a'*64)],
                    imports=[dict(path='native/libexample.template_debug.x86_64.so',sha256='d'*64)],
                    exclude_from_package=['native/libexample.template_debug.x86_64.so'])

    def test_composed_package_is_case_exact_on_linux(self):
        good=[dict(path='libexample.template_release.x86_64.so',sha256='a'*64)]
        renamed=[dict(path='LibExample.template_release.x86_64.so',sha256='a'*64)]
        EXPORT.verify_composed_package(good,self.composition(),'linux')
        with self.assertRaisesRegex(ValueError,'missing/changed at exact destination'):
            EXPORT.verify_composed_package(renamed,self.composition(),'linux')
        # Distinct-case names are distinct Linux files, not an alias collision.
        EXPORT.verify_composed_package(good+[dict(path='LIBEXAMPLE.template_release.x86_64.so',sha256='b'*64)],self.composition(),'linux')

    def test_composed_package_stays_case_insensitive_on_windows(self):
        renamed=[dict(path='LibExample.template_release.x86_64.so',sha256='a'*64)]
        EXPORT.verify_composed_package(renamed,self.composition(),'windows')
        EXPORT.verify_composed_package(renamed,self.composition())
        with self.assertRaisesRegex(ValueError,'Case-alias'):
            EXPORT.verify_composed_package(renamed+[dict(path='libexample.template_release.x86_64.so',sha256='a'*64)],self.composition(),'windows')
        with self.assertRaisesRegex(ValueError,'Editor-only native payload'):
            EXPORT.verify_composed_package(renamed+[dict(path='NATIVE/LibExample.template_debug.x86_64.so',sha256='c'*64)],self.composition(),'windows')


    def test_additional_feed_is_manifest_bound(self):
        request, _, _ = self.candidate('linux','debug')
        pack = self.artifact('packs/microsoft.netcore.app.runtime.linux-x64.11.0.0.nupkg','SYNTHETIC PACK')
        row = dict(path=str(self.root/'packs'),files=[dict(path=Path(pack['path']).name,sha256=pack['sha256'])])
        request['additional_nuget_feeds'] = [row]
        self.artifact('request.json',json.dumps(request))
        self.plan()
        self.artifact('packs/unlisted.nupkg','SYNTHETIC UNLISTED')
        with self.assertRaisesRegex(ValueError,'Unmanifested offline package input'):
            self.plan()
        (self.root/'packs/unlisted.nupkg').unlink()
        request['additional_nuget_feeds'] = [dict(row,files=[dict(path=Path(pack['path']).name,sha256='0'*64)])]
        self.artifact('request.json',json.dumps(request))
        with self.assertRaisesRegex(ValueError,'Missing/changed physical artifact'):
            self.plan()

    def test_missing_packages_are_named(self):
        text = ('error,/x/p.csproj,0,0,NU1101,Unable to find package Microsoft.NETCore.App.Runtime.linux-x64. No packages exist with this id in source(s): frozen,/x/p.csproj\n'
                'p.csproj : error NU1102: Unable to find package Example.Pack with version (>= 2.0.0)\n'
                'error NU1101: Unable to find package Microsoft.NETCore.App.Runtime.linux-x64. No packages exist with this id in source(s): frozen\n')
        self.assertEqual(EXPORT.missing_packages(text),['Example.Pack','Microsoft.NETCore.App.Runtime.linux-x64'])
        self.assertEqual(EXPORT.missing_packages('error CS0103: unrelated'),[])


class WindowsExecutionHost(unittest.TestCase):
    """export.py admits a Windows export only on a native Windows server named by the request; a desktop is refused.
    The real host reader (managed/runner_eligibility.py) runs with only its Windows API probe replaced."""
    def admit(self, product_type):
        import importlib.util
        import sys
        path = BACKEND.resolve().parents[1] / "managed" / "runner_eligibility.py"
        spec = importlib.util.spec_from_file_location("egp_test_runner_eligibility", path)
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        request = {"editor": {"platform": "windows"}, "target_platform": "windows",
                   "execution_host": {"platform": "windows", "expected_host": "BUILD-SERVER"}}
        probe = {"computer_name": "BUILD-SERVER", "product_type": product_type, "major": 10, "minor": 0, "build": 26100}
        with mock.patch.object(EXPORT, "_native_eligibility", return_value=(reader, "digest")),                 mock.patch.object(reader, "windows_identity", return_value=probe),                 mock.patch.object(sys, "platform", "win32"):
            return EXPORT.execution_host(request)

    def test_server_is_admitted(self):
        self.assertEqual(self.admit(3)["platform"], "windows")

    def test_desktop_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "desktop"):
            self.admit(1)



if __name__ == '__main__':
    unittest.main()
