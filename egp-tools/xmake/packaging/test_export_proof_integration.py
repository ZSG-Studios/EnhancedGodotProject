"""Physical strict-proof and export-boundary unit integration, dev-server only.

Every evidence/binary byte is an explicitly SYNTHETIC fixture. The actual sibling
verifier, artifact resolver, Mono/SDK/source/dataset guards and exporter execute
path run unchanged. Only command execution and its host observation are stand-ins;
no compiler, engine, export product or runtime is launched or qualified.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest import mock

PACKAGING = Path(__file__).resolve().parent


class PhysicalProofFixture:
    def __init__(self, root):
        self.root=root
        self.cohort=root/'source/egp-tools/xmake/packaging'
        self.cohort.mkdir(parents=True)
        self.backend_source=Path(os.environ.get('EGP_EXPORT_SOURCE',PACKAGING/'export.py'))
        shutil.copyfile(self.backend_source,self.cohort/'export.py')
        for name in ('source_compatibility.py','template_applicability.py'):
            shutil.copyfile(PACKAGING/name,self.cohort/name)
        managed=self.cohort.parent/'managed';managed.mkdir()
        for name in ('dotnet_contract.py','runner_eligibility.py'):
            shutil.copyfile(PACKAGING.parent/'managed'/name,managed/name)
        self.module=types.ModuleType('egp_physical_export_unit')
        self.module.__file__=str(self.cohort/'export.py')
        exec(compile((self.cohort/'export.py').read_bytes(),self.module.__file__,'exec'),self.module.__dict__)
        self.editor=self.file('inputs/editor',b'SYNTHETIC EDITOR')
        self.template=self.file('inputs/template',b'SYNTHETIC TEMPLATE')
        self.pkg=self.file('feed/Synthetic.nupkg',b'SYNTHETIC SDK PACKAGE')
        sdk=dict(version='unit',editor_sha256=self.editor['sha256'],native_xmake_provenance=True,
                 artifacts=[dict(path='feed/Synthetic.nupkg',sha256=self.pkg['sha256'])],
                 dotnet_contract=dict(framework='net11.0',sdk_baseline='11.0.101',runtime_baseline='11.0.1'))
        self.sdk=self.doc('evidence/sdk.json',sdk)
        # Exact source maps (no applicability bridge or ignored authored changes).
        source_rows={}
        mono_files={}
        for name,path in [('runtime_interop.cpp','modules/mono/glue/runtime_interop.cpp'),('NativeFuncs.cs','modules/mono/glue/GodotSharp/GodotSharp/Core/NativeInterop/NativeFuncs.cs'),('class_db.cpp','core/object/class_db.cpp'),('bindings_generator.cpp','modules/mono/editor/bindings_generator.cpp'),('gd_mono.cpp','modules/mono/mono_gd/gd_mono.cpp')]:
            row=self.file('evidence/source/'+name,'SYNTHETIC SOURCE '+name)
            mono_files[name]=row;source_rows[path]=row['sha256']
        config=self.file('evidence/source/lightmapper.py','SYNTHETIC env.editor_build')
        source_rows['modules/lightmapper_rd/config.py']=config['sha256']
        source_manifest=self.doc('evidence/source-map.json',dict(sha256=source_rows))
        template_manifest=self.doc('evidence/template-map.json',dict(files=source_rows))
        inputs=self.doc('evidence/editor-inputs.json',dict(accepted_editor_sha256=self.editor['sha256'],source_receipt_sha256=source_manifest['sha256']))
        self.editor.update(platform='linux',source_identity=inputs['path'])
        self.template.update(platform='linux',variant='template_release',tools=False,source_identity='SYNTHETIC TEMPLATE SOURCE')
        producer=self.doc('evidence/template-producer.json',dict(source_identity=self.template['source_identity'],artifact=self.template,features=dict(linux=True,template=True,template_release=True,editor=False,mono_class_registered=True,debug=False)))
        api=self.doc('evidence/api.json',dict(classes=[dict(name='Object',api_type='core',methods=[dict(name='probe',hash=1)]),dict(name='LightmapperRD',api_type='core',methods=[])],global_enums=[dict(name='Variant.Type',values=[dict(name='TYPE_INT',value=2)])],builtin_classes=[dict(name='int',methods=[dict(name='test',hash=2)])],utility_functions=[dict(name='unit',hash=3)]))
        api_producer=self.doc('evidence/api-producer.json',dict(editor_sha256=self.editor['sha256'],api_sha256=api['sha256']))
        class_cs=self.file('evidence/generated/Object.cs','SYNTHETIC GENERATED CLASS')
        native_calls=self.file('evidence/generated/NativeCalls.cs','SYNTHETIC NATIVE CALLS')
        glue=self.doc('evidence/glue.json',dict(editor_sha256=self.editor['sha256'],files=[dict(path='GodotSharp/Generated/GodotObjects/Object.cs',sha256=class_cs['sha256']),dict(path='GodotSharp/Generated/NativeCalls.cs',sha256=native_calls['sha256'])]))
        generated=self.doc('evidence/generated.json',dict(editor_sha256=self.editor['sha256'],glue_receipt_sha256=glue['sha256'],verified_generated_class_files=1,inputs=[class_cs],bindings=[dict(**{'class':'Object'},method='probe',hash=1)]))
        self.datasets={name:self.file('evidence/data/'+name+'.txt',value) for name,value in dict(class_methods='Object probe 1\n',builtin_methods='2 test 2\n',utility_functions='unit 3\n',type_classes='Object\n').items()}
        profiles=self.doc('evidence/profiles.json',dict(template_release=dict(excluded_modules=['lightmapper_rd'])))
        positive=dict(template_sha256=self.template['sha256'],variant='template_release',platform='linux',exit=0,socket_free=True,data_sha256={k:v['sha256'] for k,v in self.datasets.items()},stdout='SYNTHETIC OBSERVATION\nOutcome = SUCCESS\nCOMPATIBILITY TEST FINISHED.\nTYPE_CLOSURE checked=1 missing=0\n',stderr='')
        negative=dict(template_sha256=self.template['sha256'],variant='template_release',platform='linux',exit=0,socket_free=True,stdout='',stderr='SYNTHETIC OBSERVATION\nOutcome = FAILURE',detected={k:True for k in ('missing_type','unrelated_method','wrong_method_hash','wrong_builtin_hash','wrong_utility_hash')})
        observed=lambda row:dict(command=[self.template['path'],'SYNTHETIC ONLY'],exit=0,socket_free=True,stdout=row['stdout'],stderr=row['stderr'])
        linux=self.doc('evidence/linux-observation.json',dict(qualified=dict(all=[dict(variant='release',artifact=self.template,result=observed(positive),actual_data_sha256={dict(class_methods='class_methods.txt',builtin_methods='builtin_methods.txt',utility_functions='utility_functions.txt',type_classes='type_classes.txt')[k]:v['sha256'] for k,v in self.datasets.items()})]),negative_controls=[dict(variant='release',result=observed(negative))]))
        mono_files.update({'sdk-receipt.json':self.sdk,'glue-receipt.json':glue,'NativeCalls.cs':native_calls})
        mono=self.doc('evidence/mono.json',dict(callbacks_order_equal=True,callback_count=1,callback_names=['synthetic_callback'],sdk_version='unit',files=mono_files,package_versions=dict(PackageVersion_GodotSharp='unit',PackageVersion_Godot_SourceGenerators='unit')))
        self.proof=dict(schema=1,kind='egp-mono-template-compatibility',editor=self.editor,template=self.template,sdk_receipt=self.sdk,template_producer=producer,source_relation=dict(editor_inputs=inputs,editor_manifest=source_manifest,template_manifest=template_manifest),native_binding=dict(api=api,api_producer=api_producer,sdk_glue=glue,sdk_bindings=generated,excluded_types=['LightmapperRD'],exclusion_evidence=dict(module_config=config,profiles=profiles),datasets=self.datasets,positive=self.doc('evidence/positive.json',positive),negative=self.doc('evidence/negative.json',negative),linux_binding_receipt=linux),mono_relation=mono)
        project={
            'project.godot':'[display]\nwindow/size/no_focus=true\n[dotnet]\nproject/assembly_name="Test"\n',
            'Test.csproj':'<Project><PropertyGroup><TargetFramework>net11.0</TargetFramework></PropertyGroup></Project>',
            'addon.gdextension':'[configuration]\nentry_symbol="synthetic_init"\n[libraries]\nlinux.release.x86_64="res://example.template_release.x86_64.so"\n',
            'example.template_release.x86_64.so':'SYNTHETIC NATIVE LIBRARY',
        }
        rows=[]
        for name,value in project.items():
            row=self.file('project/'+name,value);rows.append(dict(path=name,sha256=row['sha256']))
        lib=next(r for r in rows if r['path'].endswith('.so'))
        notice=self.file('NOTICE','SYNTHETIC NOTICE');notice['install_name']='NOTICE'
        self.request=dict(schema=1,target_platform='linux',editor=self.editor,template=self.template,sdk_receipt=self.sdk,licenses=[notice],data_root=str(root/'output/.egp-data'),project=dict(root=str(root/'project'),mode='release',files=rows),dotnet=self.file('dotnet','SYNTHETIC DOTNET'),nuget_feed=str(root/'feed'),nuget_files=[dict(path='Synthetic.nupkg',sha256=self.pkg['sha256'])],native_receipts=[self.doc('evidence/native-producer.json',dict(platform='linux',mode='release',files={lib['path']:lib['sha256']}))])
        self.publish_proof()

    def file(self,name,value):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(value.encode() if isinstance(value,str) else value)
        return dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest())

    def doc(self,name,value):return self.file(name,json.dumps(value,sort_keys=True,indent=2))

    def publish_proof(self):
        self.request['compatibility_receipt']=self.doc('evidence/compatibility.json',self.proof)
        self.path=self.root/'request.json';self.path.write_text(json.dumps(self.request,sort_keys=True,indent=2))


class PhysicalProofIntegrationChecks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='egp-proof-unit-')
        self.addCleanup(self.temp.cleanup)
        self.fixture=PhysicalProofFixture(Path(self.temp.name));self.backend=self.fixture.module

    def test_actual_physical_strict_verifier_accepts_complete_synthetic_closure(self):
        _,plan=self.backend.plan(self.fixture.path)
        self.assertEqual(plan['target_platform'],'linux')
        self.assertEqual(len(plan['expected_package_native']),1)
        self.assertEqual(self.backend._compatibility_verifier().VERIFIER_API,2)
        reader,digest=self.backend._native_eligibility()
        self.assertTrue(callable(reader.check))
        self.assertEqual(digest,self.backend.sha(self.fixture.cohort.parent/'managed/runner_eligibility.py'))

    def test_physical_missing_or_wrong_api_sibling_rejected(self):
        sibling=self.fixture.cohort/'source_compatibility.py';raw=sibling.read_bytes();sibling.unlink()
        with self.assertRaisesRegex(ValueError,'Physical compatibility'):
            self.backend.plan(self.fixture.path)
        sibling.write_bytes(raw.replace(b'VERIFIER_API = 2',b'VERIFIER_API = 999'))
        with self.assertRaisesRegex(ValueError,'sibling/cohort API'):
            self.backend.plan(self.fixture.path)

    def test_malformed_proof_schema_rejects_before_any_command(self):
        self.fixture.proof['kind']='malformed-proof';self.fixture.publish_proof()
        with mock.patch.object(self.backend.subprocess,'run') as command:
            with self.assertRaisesRegex(ValueError,'receipt schema/kind'):
                self.backend.execute(self.fixture.path)
            command.assert_not_called()
        self.assertFalse((self.fixture.root/'output').exists())

    def test_rehashed_stale_api_producer_is_rejected(self):
        relation=self.fixture.proof['native_binding']
        relation['api_producer']=self.fixture.doc('evidence/api-producer.json',dict(editor_sha256='0'*64,api_sha256=relation['api']['sha256']))
        self.fixture.publish_proof()
        with self.assertRaisesRegex(ValueError,'unbound native API'):
            self.backend.plan(self.fixture.path)

    def test_changed_physical_dataset_is_rejected(self):
        Path(self.fixture.datasets['class_methods']['path']).write_text('CHANGED DATASET')
        with self.assertRaisesRegex(ValueError,'Missing/changed compatibility'):
            self.backend.plan(self.fixture.path)

    def test_rehashed_malformed_dataset_is_rejected_semantically(self):
        self.fixture.proof['native_binding']['datasets']['class_methods']=self.fixture.file('evidence/data/class_methods.txt','Object probe 999\n')
        self.fixture.publish_proof()
        with self.assertRaisesRegex(ValueError,'class_methods dataset'):
            self.backend.plan(self.fixture.path)

    def command_standin(self,fail_stage=None):
        def invoke(argv,**kwargs):
            if argv[1]=='--version':stage='dotnet-version';text='11.0.101\n'
            elif argv[1]=='--list-runtimes':stage='dotnet-runtimes';text='Microsoft.NETCore.App 11.0.1 [/SYNTHETIC]\n'
            elif argv[1]=='build':stage='consumer-build';text='SYNTHETIC BUILD RESPONSE\n'
            elif '--import' in argv:stage='import';text='SYNTHETIC IMPORT RESPONSE\n'
            else:stage='export';text='SYNTHETIC EXPORT RESPONSE\n'
            kwargs['stdout'].write(text.encode())
            if stage==fail_stage:
                kwargs['stderr'].write(b'SYNTHETIC CONTROLLED FAILURE\n')
                return subprocess.CompletedProcess(argv,23)
            if stage=='export':
                package=Path(argv[-1]).parent
                Path(argv[-1]).write_bytes(Path(self.fixture.template['path']).read_bytes())
                (package/'consumer.pck').write_bytes(b'SYNTHETIC PCK')
                (package/'GodotSharp.dll').write_bytes(b'SYNTHETIC MANAGED API')
                (package/'Test.dll').write_bytes(b'SYNTHETIC MANAGED CONSUMER')
                (package/'Test.runtimeconfig.json').write_text(json.dumps(dict(runtimeOptions=dict(tfm='net11.0',framework=dict(name='Microsoft.NETCore.App',version='11.0.1'),rollForward='LatestPatch'))))
                native=getattr(self,'native_standin',None) or ('example.template_release.x86_64.so',None)
                (package/native[0]).write_bytes(native[1] if native[1] is not None else (self.fixture.root/'project/example.template_release.x86_64.so').read_bytes())
            return subprocess.CompletedProcess(argv,0)
        return invoke

    def execute_unit(self,fail_stage=None):
        # Windows metadata worker can exercise Linux execute control flow without
        # claiming Linux host eligibility. All commands remain intercepted.
        with mock.patch.object(self.backend.platform,'system',return_value='Linux'),mock.patch.object(self.backend.subprocess,'run',side_effect=self.command_standin(fail_stage)):
            return self.backend.execute(self.fixture.path)

    def test_export_stage_failure_preserves_partial_evidence_without_success(self):
        _,plan=self.backend.plan(self.fixture.path)
        with self.assertRaisesRegex(RuntimeError,'Export phase failed: export'):
            self.execute_unit('export')
        base=Path(plan['base'])
        commands=json.loads((base/'commands.json').read_text())
        self.assertEqual(commands[-1]['stage'],'export');self.assertEqual(commands[-1]['exit'],23)
        self.assertTrue((base/'export.stderr.log').is_file())
        self.assertTrue((base/'project/project.godot').is_file())
        self.assertFalse((base/'package-receipt.json').exists())
        self.assertFalse(Path(plan['archive']).exists())

    def test_consumer_build_failure_never_reaches_import_or_archive(self):
        _,plan=self.backend.plan(self.fixture.path)
        with self.assertRaisesRegex(RuntimeError,'Export phase failed: consumer-build'):
            self.execute_unit('consumer-build')
        base=Path(plan['base'])
        self.assertEqual([r['stage'] for r in json.loads((base/'commands.json').read_text())],['dotnet-version','dotnet-runtimes','consumer-build'])
        self.assertFalse((base/'package-receipt.json').exists());self.assertFalse(Path(plan['archive']).exists())

    def test_changed_request_during_export_never_gets_success_receipt_or_archive(self):
        _,plan=self.backend.plan(self.fixture.path)
        original=self.command_standin()
        def change_request(argv,**kwargs):
            result=original(argv,**kwargs)
            if '--export-release' in argv:
                self.fixture.path.write_bytes(self.fixture.path.read_bytes()+b'\n')
            return result
        with mock.patch.object(self.backend.platform,'system',return_value='Linux'),mock.patch.object(self.backend.subprocess,'run',side_effect=change_request):
            with self.assertRaisesRegex(ValueError,'request changed'):
                self.backend.execute(self.fixture.path)
        base=Path(plan['base'])
        self.assertTrue((base/'export.stdout.log').is_file())
        self.assertTrue((base/'package/consumer.pck').is_file())
        self.assertFalse((base/'package-receipt.json').exists())
        self.assertFalse(Path(plan['archive']).exists())

    def ordinary_project(self,no_focus=None):
        """Replace the fixture project settings with ones that do not set NoFocus."""
        authored='[dotnet]\nproject/assembly_name="Test"\n'
        row=self.fixture.file('project/project.godot',authored)
        next(r for r in self.fixture.request['project']['files'] if r['path']=='project.godot')['sha256']=row['sha256']
        if no_focus is not None:self.fixture.request['project']['no_focus']=no_focus
        self.fixture.publish_proof()
        return authored

    def test_ordinary_project_is_exported_as_authored(self):
        authored=self.ordinary_project()
        receipt=self.execute_unit()
        self.assertEqual(receipt['state'],'EXPORTED_RUNTIME_PENDING')
        self.assertIs(receipt['plan']['no_focus'],False)
        self.assertEqual((Path(receipt['plan']['project'])/'project.godot').read_text(),authored)

    def test_harness_no_focus_changes_only_the_scratch_project(self):
        authored=self.ordinary_project(True)
        receipt=self.execute_unit()
        self.assertIs(receipt['plan']['no_focus'],True)
        scratch=(Path(receipt['plan']['project'])/'project.godot').read_text()
        self.assertEqual(scratch,authored+'\n[display]\n\nwindow/size/no_focus=true\n')
        self.assertEqual((self.fixture.root/'project/project.godot').read_text(),authored)

    def test_synthetic_execute_control_emits_runtime_pending_receipt_only(self):
        receipt=self.execute_unit()
        self.assertEqual(receipt['state'],'EXPORTED_RUNTIME_PENDING')
        self.assertFalse(receipt['runtime_accepted'])
        self.assertEqual(receipt['request_sha256'],self.backend.sha(self.fixture.path))
        self.assertTrue(Path(receipt['plan']['archive']).is_file())
        self.assertEqual(len(receipt['commands']),5)


    # Native package guards through the real plan/execute/materialize/verify/archive path:
    # the compatibility verifier is NOT mocked here; only process launch is a stand-in.
    def rejected_native(self,name,data,message):
        _,plan=self.backend.plan(self.fixture.path)
        self.native_standin=(name,data)
        with self.assertRaisesRegex(ValueError,message):
            self.execute_unit()
        base=Path(plan['base'])
        self.assertEqual([r['stage'] for r in json.loads((base/'commands.json').read_text())][-1],'export')
        self.assertTrue((base/'package'/name).is_file())
        self.assertFalse((base/'package-receipt.json').exists());self.assertFalse(Path(plan['archive']).exists())

    def test_real_execute_rejects_case_renamed_native_on_linux(self):
        self.rejected_native('Example.template_release.x86_64.so',None,'missing/changed at exact destination')

    def test_real_execute_rejects_changed_native_bytes(self):
        self.rejected_native('example.template_release.x86_64.so',b'SYNTHETIC OTHER NATIVE','missing/changed at exact destination')

    def test_real_execute_archives_exact_native_destination(self):
        import zipfile
        receipt=self.execute_unit()
        native=receipt['plan']['expected_package_native']
        self.assertEqual([row['path'] for row in native],['example.template_release.x86_64.so'])
        with zipfile.ZipFile(receipt['plan']['archive']) as archive:
            self.assertIn(native[0]['path'],archive.namelist())
            self.assertEqual(hashlib.sha256(archive.read(native[0]['path'])).hexdigest(),native[0]['sha256'])
            self.assertEqual(sorted(archive.namelist()),sorted(row['path'] for row in receipt['files']))
        self.assertEqual(receipt['archive_sha256'],self.backend.sha(receipt['plan']['archive']))

    def republish_descriptor(self,text):
        path=self.fixture.root/'project/addon.gdextension';path.write_text(text)
        for row in self.fixture.request['project']['files']:
            if row['path']=='addon.gdextension':row['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        self.fixture.publish_proof()

    def test_real_plan_rejects_unbound_more_specific_library(self):
        other=self.fixture.file('project/other.template_release.x86_64.so','SYNTHETIC UNBOUND NATIVE')
        self.fixture.request['project']['files'].append(dict(path='other.template_release.x86_64.so',sha256=other['sha256']))
        self.republish_descriptor('[configuration]\nentry_symbol="synthetic_init"\n[libraries]\nlinux.release.x86_64="res://example.template_release.x86_64.so"\n'
                                  'linux.release.template_release.x86_64="res://other.template_release.x86_64.so"\n')
        with mock.patch.object(self.backend.subprocess,'run') as command:
            with self.assertRaisesRegex(ValueError,'producer receipt'):
                self.backend.execute(self.fixture.path)
            command.assert_not_called()
        self.assertFalse((self.fixture.root/'output').exists())

    def test_real_plan_rejects_wrong_platform_only_descriptor(self):
        self.republish_descriptor('[configuration]\nentry_symbol="synthetic_init"\n[libraries]\nwindows.release.x86_64="res://example.template_release.x86_64.so"\n')
        with self.assertRaisesRegex(ValueError,'selection differs'):
            self.backend.plan(self.fixture.path)


if __name__=='__main__':unittest.main()
