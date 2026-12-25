"""Production .NET11 gates: no SDK installation, compiler or product process."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

LANE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LANE))
import dotnet_contract as contract

SDK_TARGETS_FIXTURE = Path(__file__).with_name("fixtures") / "sdk11/Sdk.targets"
SDK_TARGETS_SHA256 = "7f169a1313b2c2d7daf2702004a1aa5900f1978682dc4f2523a05769dde9940e"


class ContractTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(os.environ['EGP_DOTNET11_TEST_ROOT'])
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.root = Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def test_stable_sdk11_patch_policy(self):
        for version in ['11.0.101', '11.0.102', '11.0.199']:
            self.assertEqual(contract.sdk_version(version+'\n'), version)
    def test_old_new_preview_or_wrong_feature_band_rejected(self):
        for version in ['10.0.100', '10.0.403', '9.0.100', '12.0.100', '11.0.101-preview.1', '11.0.200', '11.0.99', '11.0.100', 'garbage']:
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, '11'):
                contract.sdk_version(version)
    def test_runtime11_required_not_merely_sdk(self):
        for inventory in ['Microsoft.NETCore.App 10.0.15 [/old]', 'Microsoft.AspNetCore.App 11.0.1 [/asp]', '']:
            with self.assertRaises(ValueError): contract.runtime_list(inventory)
        self.assertEqual(contract.runtime_list('Microsoft.NETCore.App 10.0.15 [/old]\nMicrosoft.NETCore.App 11.0.1 [/new]')[0]['version'],'11.0.1')
    def config(self, tfm='net11.0', version='11.0.1', roll='LatestPatch', contained=False):
        options={'tfm':tfm,'rollForward':roll}
        framework={'name':'Microsoft.NETCore.App','version':version}
        options.update({'includedFrameworks':[framework]} if contained else {'framework':framework})
        p=self.root/'app.runtimeconfig.json';p.write_text(json.dumps({'runtimeOptions':options}));return p
    def test_framework_and_self_contained11_configs(self):
        for contained in [False,True]:self.assertEqual(contract.runtime_config(self.config(contained=contained))['self_contained'],contained)
    def test_old_mixed_major_and_rollforward_configs_rejected(self):
        for tfm,version,roll in [('net10.0','10.0.0','LatestPatch'),('net11.0','10.0.15','LatestPatch'),('net11.0','12.0.0','LatestPatch'),('net11.0','11.0.1','LatestMajor'),('net11.0','11.0.1','Major')]:
            with self.subTest(tfm=tfm,version=version,roll=roll),self.assertRaises(ValueError):contract.runtime_config(self.config(tfm,version,roll))
    def test_project11_only_and_mixed10_rejected(self):
        p=self.root/'Consumer.csproj'
        for target in ['net11.0','net11.0-windows','net10.0','net11.0;net10.0','net12.0']:
            p.write_text(f'<Project><PropertyGroup><TargetFrameworks>{target}</TargetFrameworks></PropertyGroup></Project>')
            if target.startswith('net11') and ';' not in target:contract.project_framework(p)
            else:
                with self.assertRaises(ValueError):contract.project_framework(p)
    def test_conflicting_old_generated_sdk_policy_preserved(self):
        path=contract.pin_sdk(self.root);before=path.read_bytes();contract.pin_sdk(self.root);self.assertEqual(before,path.read_bytes())
        path.write_text('{"sdk":{"version":"10.0.100"}}');before=path.read_bytes()
        with self.assertRaises(ValueError):contract.pin_sdk(self.root)
        self.assertEqual(before,path.read_bytes())
    def test_probe_rejects10_before_runtime_probe(self):
        with mock.patch.object(contract.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'10.0.115','')) as run:
            with self.assertRaises(ValueError):contract.probe('/selected/dotnet',self.root)
            self.assertEqual(run.call_count,1)
    def test_probe_11_records_selected_binary_and_runtime(self):
        values=[subprocess.CompletedProcess([],0,'11.0.101\n',''),subprocess.CompletedProcess([],0,'Microsoft.NETCore.App 11.0.1 [/selected/shared/Microsoft.NETCore.App]\n','')]
        with mock.patch.object(contract.subprocess,'run',side_effect=values) as run:
            result=contract.probe('/selected/dotnet',self.root)
            self.assertEqual(result['sdk'],'11.0.101');self.assertFalse(result['major_fallback'])
            self.assertEqual(run.call_args.kwargs['env']['DOTNET_GENERATE_ASPNET_CERTIFICATE'],'false')
    def test_file_spec_metadata_import_without_sibling_sys_path(self):
        with mock.patch.object(sys,'path',[p for p in sys.path if p!=str(LANE)]):
            spec=importlib.util.spec_from_file_location('isolated_sdk_metadata',LANE/'metadata.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        self.assertEqual(module.dotnet_contract.FRAMEWORK,'net11.0')
    def test_real_metadata_boundary_blocks_old_sdk_before_producer(self):
        spec=importlib.util.spec_from_file_location('metadata_gate_test',LANE/'metadata.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        data=self.root/'.egp-data';out=data/'managed';out.mkdir(parents=True)
        args=types.SimpleNamespace(root=self.root,data_root=data,out=out,cwd=out,log=out/'build.log',command=['dotnet','build','Consumer.csproj'])
        with mock.patch.object(module.dotnet_contract.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'10.0.115','')),mock.patch.object(module.subprocess,'Popen') as launch:
            with self.assertRaises(ValueError):module.run(args)
            launch.assert_not_called()
        self.assertFalse((out/'global.json').exists())
    def test_receipt_cannot_relabel_old_framework(self):
        for receipt in [{},{'dotnet_contract':{'framework':'net10.0','sdk_baseline':'11.0.101','runtime_baseline':'11.0.1'}}]:
            with self.assertRaises(ValueError):contract.sdk_receipt(receipt)



class BundleAdmissionTests(unittest.TestCase):
    setUp = ContractTests.setUp
    tearDown = ContractTests.tearDown
    """Exercise real bundle preparation with consistent archive/receipt bytes."""
    def make_bundle(self, framework='net11.0', policy=True):
        import hashlib
        import zipfile
        bundle = self.root / 'bundle'
        editor = bundle / 'bin/godot.exe'
        editor.parent.mkdir(parents=True)
        editor.write_bytes(b'frozen-editor-fixture')
        feed = editor.parent / 'GodotSharp/Tools/nupkgs'
        feed.mkdir(parents=True)
        version = '4.8.0-dev'
        rows = []
        for name in ('Godot.NET.Sdk', 'Godot.SourceGenerators', 'GodotSharp', 'GodotSharpEditor'):
            package = feed / f'{name}.{version}.nupkg'
            with zipfile.ZipFile(package, 'w') as archive:
                if name == 'Godot.NET.Sdk':
                    if policy is True:
                        targets = SDK_TARGETS_FIXTURE.read_bytes()
                    elif policy is False:
                        targets = b'<Project />'
                    elif isinstance(policy, bytes):
                        targets = policy
                    else:
                        raise TypeError('Explicit SDK policy bytes or boolean required')
                    archive.writestr('Sdk/Sdk.targets', targets)
                elif name == 'Godot.SourceGenerators':
                    archive.writestr('analyzers/dotnet/cs/Godot.SourceGenerators.dll', b'analyzer-fixture')
                else:
                    archive.writestr(f'lib/{framework}/{name}.dll', b'api-fixture')
            rows.append({'path':package.relative_to(bundle).as_posix(), 'sha256':hashlib.sha256(package.read_bytes()).hexdigest()})
        receipt = bundle / 'bundle-receipt.json'
        receipt.write_text(json.dumps({'schema':1, 'editor':'bin/godot.exe', 'editor_sha256':hashlib.sha256(editor.read_bytes()).hexdigest(), 'sdk_version':version, 'artifacts':rows}))
        spec=importlib.util.spec_from_file_location('bundle_admission_metadata',LANE/'metadata.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        out=self.root/'.egp-data/managed';out.mkdir(parents=True)
        args=types.SimpleNamespace(root=self.root,data_root=self.root/'.egp-data',out=out,bundle_receipt=receipt,editor=editor,offline=False,package_source=None)
        return module,args,receipt

    def test_consistent_net10_bundle_rejected_before_feed(self):
        module,args,_=self.make_bundle(framework='net10.0')
        with self.assertRaisesRegex(ValueError,'net11.0'):
            module.prepare_bundled_sdk(args)
        self.assertFalse((args.out/'feed').exists())

    def test_guardless_sdk_bundle_rejected_before_feed(self):
        module,args,_=self.make_bundle(policy=False)
        with self.assertRaisesRegex(ValueError,'admission policy'):
            module.prepare_bundled_sdk(args)
        self.assertFalse((args.out/'feed').exists())

    def test_net11_bundle_records_admitted_inputs(self):
        module,args,_=self.make_bundle()
        module.prepare_bundled_sdk(args)
        source=json.loads((args.out/'source-receipt.json').read_text())
        contract.sdk_receipt(source)
        self.assertEqual(len(source['package_inputs']['packages']),4)
        self.assertEqual(source['package_inputs']['sdk_targets_sha256'],SDK_TARGETS_SHA256)
        self.assertEqual(len(list((args.out/'feed').glob('*.nupkg'))),4)

    def test_token_only_policy_rejected_with_consistent_archive_receipt(self):
        targets = b'<Project><Target Name="CheckGodotDotNet11"><Error Condition="TargetFramework RuntimeFrameworkVersion RollForward NETCoreSdkVersion" /></Target></Project>'
        module,args,_=self.make_bundle(policy=targets)
        with self.assertRaisesRegex(ValueError,'admission policy'):
            module.prepare_bundled_sdk(args)
        self.assertFalse((args.out/'feed').exists())

    def test_always_false_policy_rejected_with_consistent_archive_receipt(self):
        targets = b'''<Project><Target Name="CheckGodotDotNet11"><Error Condition="'TargetFramework RuntimeFrameworkVersion RollForward NETCoreSdkVersion' == 'disabled'" Text="never reached" /></Target></Project>'''
        module,args,_=self.make_bundle(policy=targets)
        with self.assertRaisesRegex(ValueError,'admission policy'):
            module.prepare_bundled_sdk(args)
        self.assertFalse((args.out/'feed').exists())

    def test_weakened_feature_band_rejected_with_consistent_archive_receipt(self):
        targets = SDK_TARGETS_FIXTURE.read_bytes()
        strict = br'^11\.0\.1[0-9]{2}$'
        self.assertEqual(targets.count(strict),1)
        weakened = targets.replace(strict,br'^11\.0\.[0-9]{3}$')
        module,args,_=self.make_bundle(policy=weakened)
        with self.assertRaisesRegex(ValueError,'admission policy'):
            module.prepare_bundled_sdk(args)
        self.assertFalse((args.out/'feed').exists())

    def test_bundle_hash_mismatch_still_rejected(self):
        module,args,receipt=self.make_bundle()
        document=json.loads(receipt.read_text());document['artifacts'][0]['sha256']='0'*64
        receipt.write_text(json.dumps(document))
        with self.assertRaisesRegex(ValueError,'differs from bundle receipt'):
            module.prepare_bundled_sdk(args)
        self.assertFalse((args.out/'feed').exists())

if __name__=='__main__':unittest.main()
