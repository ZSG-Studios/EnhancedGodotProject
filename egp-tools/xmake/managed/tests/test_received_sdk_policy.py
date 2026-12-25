"""Execute policy from the received admitted archive, on dev-server only.

Run with EGP_DOTNET11_TEST_ROOT=<owned scratch> and
EGP_DOTNET11_POLICY_DOTNET=<qualified absolute SDK11 host>. Without both
variables every case fails and names the missing one; nothing is skipped.
No SDK installation, restore, compiler, engine or product process is launched.
Synthetic package payloads exercise archive admission; full real Sdk.targets
bytes are then extracted from the admitted output feed and run by MSBuild.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile
from xml.sax.saxutils import escape

import test_dotnet_contract as fixtures


class ReceivedPolicyTests(unittest.TestCase):
    make_bundle = fixtures.BundleAdmissionTests.make_bundle

    def setUp(self):
        missing = [name for name in ('EGP_DOTNET11_POLICY_DOTNET', 'EGP_DOTNET11_TEST_ROOT') if not os.environ.get(name)]
        if missing:
            self.fail('missing prerequisite: ' + ', '.join(missing)
                      + ' (the received SDK policy gate sets them; this test needs the qualified SDK11 host)')
        scratch = Path(os.environ['EGP_DOTNET11_TEST_ROOT'])
        scratch.mkdir(parents=True, exist_ok=True)
        # Keep logs, received archive and extracted target after terminal result.
        # A short name: the SDK feed below adds about 190 characters and Windows stops at 260.
        self.root = Path(tempfile.mkdtemp(prefix='rp-',dir=scratch))
        self.dotnet = Path(os.environ['EGP_DOTNET11_POLICY_DOTNET'])
        self.assertTrue(self.dotnet.is_absolute() and self.dotnet.is_file())
        module,args,_ = self.make_bundle()
        module.prepare_bundled_sdk(args)
        source = json.loads((args.out/'source-receipt.json').read_text())
        self.assertEqual(source['package_inputs']['sdk_targets_sha256'],fixtures.SDK_TARGETS_SHA256)
        package = args.out/'feed'/f"Godot.NET.Sdk.{source['version']}.nupkg"
        package_row = next(row for row in source['package_inputs']['packages'] if row['id']=='Godot.NET.Sdk')
        self.assertEqual(hashlib.sha256(package.read_bytes()).hexdigest(),package_row['sha256'])
        with zipfile.ZipFile(package) as archive:
            received = archive.read('Sdk/Sdk.targets')
        self.assertEqual(hashlib.sha256(received).hexdigest(),fixtures.SDK_TARGETS_SHA256)
        self.target = self.root/'received/Sdk.targets'
        self.target.parent.mkdir()
        self.target.write_bytes(received)
        self.project = self.root/'Probe.proj'
        # Import the full received target. The optional Microsoft SDK import is
        # left disabled so this is evaluation/target execution without restore.
        self.project.write_text('<Project><PropertyGroup>'
            '<TargetFramework>net11.0</TargetFramework>'
            '<DisableImplicitGodotGeneratorReferences>true</DisableImplicitGodotGeneratorReferences>'
            '<DisableImplicitGodotSharpReferences>true</DisableImplicitGodotSharpReferences>'
            '</PropertyGroup><Import Project="'+escape(str(self.target),{'"':'&quot;'})+'" />'
            '<Target Name="ProbeReceivedPolicy" DependsOnTargets="CheckGodotDotNet11">'
            '<Message Importance="high" Text="RECEIVED_POLICY_ACCEPTED $(NETCoreSdkVersion)" />'
            '</Target></Project>')
        self.commands = []
        (self.root/'received-source.json').write_text(json.dumps({
            'admitted_source_receipt':str(args.out/'source-receipt.json'),
            'received_archive':str(package),'archive_sha256':package_row['sha256'],
            'extracted_target':str(self.target),'target_sha256':fixtures.SDK_TARGETS_SHA256,
            'scope':'Actual received full policy; synthetic other archive members, no product build'},indent=2)+'\n')

    def check_policy(self,version,accept,**overrides):
        index = len(self.commands)
        argv = [str(self.dotnet),'msbuild',str(self.project),'-nologo',
                '-target:ProbeReceivedPolicy','-m:32','-nr:false',
                '-property:NETCoreSdkVersion='+version]
        argv += ['-property:'+key+'='+value for key,value in overrides.items()]
        env = dict(os.environ,DOTNET_ROOT=str(self.dotnet.parent),
                   DOTNET_CLI_HOME=str(self.root/'dotnet-home'),
                   NUGET_PACKAGES=str(self.root/'nuget'),
                   DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',
                   DOTNET_CLI_USE_MSBUILD_SERVER='0',MSBUILDDISABLENODEREUSE='1')
        result = subprocess.run(argv,cwd=self.root,env=env,capture_output=True,text=True,timeout=60)
        (self.root/f'{index:02d}.stdout.log').write_text(result.stdout)
        (self.root/f'{index:02d}.stderr.log').write_text(result.stderr)
        self.commands.append(dict(command=argv,expected='ACCEPT' if accept else 'REJECT',
                                  exit=result.returncode,sdk_property=version,overrides=overrides,
                                  target_sha256=hashlib.sha256(self.target.read_bytes()).hexdigest()))
        (self.root/'commands.json').write_text(json.dumps(self.commands,indent=2)+'\n')
        text=result.stdout+'\n'+result.stderr
        self.assertEqual(self.commands[-1]['target_sha256'],fixtures.SDK_TARGETS_SHA256)
        if accept:
            self.assertEqual(result.returncode,0,text)
            self.assertIn('RECEIVED_POLICY_ACCEPTED '+version,text)
        else:
            self.assertNotEqual(result.returncode,0,text)
            self.assertIn('EGP requires',text)
            self.assertNotIn('RECEIVED_POLICY_ACCEPTED',text)

    def test_received_archive_accepts_stable_sdk_feature_band(self):
        for version in ('11.0.101','11.0.102','11.0.199'):
            with self.subTest(version=version):self.check_policy(version,True)

    def test_received_archive_rejects_wrong_or_preview_sdk_feature_band(self):
        for version in ('10.0.100','12.0.100','11.0.200','11.1.100',
                        '11.0.99','11.0.100','11.0.101-preview.1','11.0.1000','garbage'):
            with self.subTest(version=version):self.check_policy(version,False)

    def test_received_archive_rejects_framework_runtime_and_rollforward_overrides(self):
        controls = ({'TargetFramework':'net10.0'}, {'TargetFrameworks':'net11.0'},
                    {'RuntimeFrameworkVersion':'10.0.15'}, {'RuntimeFrameworkVersion':'11.0.2'},
                    {'RollForward':'LatestMajor'}, {'TargetLatestRuntimePatch':'true'},
                    {'RuntimeFrameworkName':'Microsoft.AspNetCore.App'})
        for properties in controls:
            with self.subTest(properties=properties):self.check_policy('11.0.101',False,**properties)


if __name__=='__main__':unittest.main()
