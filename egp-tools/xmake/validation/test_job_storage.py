"""Synthetic D: files only. No native processes, real jobs or host cleanup."""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import ast
import importlib.util
import json
import os
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('job_storage_tested',Path(__file__).with_name('job_storage.py'))
storage = importlib.util.module_from_spec(spec); spec.loader.exec_module(storage)
BASE = ROOT/'.egp-data/Gantril/docs/team/Execution'


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='Storage-fix-test-',dir=BASE)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'.egp-data/job'
        (self.root/'intermediates').mkdir(parents=True)
        for name,text in [('intermediates/a.obj','object'),('intermediates/b.tmp','scratch'),('binary','retained binary'),('log','retained log')]:
            (self.root/name).write_text(text)
        self.proof=dict(job_id='synthetic',state='PASS',custody=dict(passed=True,remaining_pids=[]),consumers=[],intermediates_unused=True)
        self.files=storage.inventory(self.root,['intermediates/a.obj','intermediates/b.tmp'])
        self.write()
        self.facts=dict(root=str(self.root),job_id='synthetic',owner='synthetic-owner',terminal=True,
                        custody=dict(passed=True,remaining_pids=[]),consumers=[])

    def write(self):
        storage.durable(self.root/'result.json',self.proof)
        self.manifest=dict(schema=1,job_id='synthetic',result='result.json',result_sha256=storage.digest(self.root/'result.json'),
            files=self.files,retained=[dict(path=n,sha256=storage.digest(self.root/n)) for n in ('binary','log')])
        storage.durable(self.root/storage.MANIFEST,self.manifest)

    def auth(self):
        return storage.Authorization(self.root,'synthetic','synthetic-owner',self.root.stat().st_uid,
            storage.digest(self.root/storage.MANIFEST),storage.digest(self.root/'result.json'),lambda phase:dict(self.facts))

    def call(self,phase='preflight',authority=None,**kwargs):
        return storage.automatic(self.root,phase,authority or self.auth(),**kwargs)

    def intact(self):
        for name in ('intermediates/a.obj','intermediates/b.tmp','binary','log'):
            self.assertTrue((self.root/name).exists(),name)

    def held(self,**kwargs):
        result=self.call(**kwargs);self.assertEqual(result['state'],'HOLD',result);self.intact();return result

    def register(self):
        storage.register_closed_intermediates(self.root,'synthetic',['intermediates/a.obj','intermediates/b.tmp'],'result.json',['binary','log'])

    def binding(self):
        a=self.auth()
        return dict(schema=2,job_id=a.job_id,owner=a.owner,uid=a.uid,root=str(a.root),scope=list(a.identity),
            manifest_sha256=a.manifest_sha256,result_sha256=a.result_sha256,phase='preflight',state='DONE',removed=[],bytes_removed=0)

    def test_authorized_preflight_exact_files_and_idempotence(self):
        result=self.call();self.assertEqual(result['state'],'DONE',result)
        self.assertEqual(result['bytes_removed'],sum(x['size'] for x in self.files))
        self.assertTrue((self.root/'intermediates').is_dir());self.assertTrue((self.root/'binary').exists())
        again=self.call('post-run',owner_success=True);self.assertEqual(again['state'],'DONE',again)
        self.assertEqual(again['bytes_removed'],result['bytes_removed'])

    def test_missing_independent_authority_is_hold(self):
        self.assertEqual(storage.automatic(self.root,'preflight')['state'],'HOLD');self.intact()

    def test_late_registration_always_has_active_lease(self):
        (self.root/storage.MANIFEST).unlink()
        with storage.workflow(self.root) as owner:
            self.assertTrue((self.root/'storage-active.lock').is_file())
            self.register();a=self.auth();owner.authorize(a)
            self.held(authority=a)
            owner.complete(0)
        self.assertFalse((self.root/'intermediates/a.obj').exists())

    def test_no_explicit_success_and_nonzero_preserve(self):
        for code in (None,7,130,False,True):
            with self.subTest(code=code):
                (self.root/storage.MANIFEST).unlink()
                with storage.workflow(self.root) as owner:
                    self.register();owner.authorize(self.auth())
                    if code is not None:owner.complete(code)
                self.intact()

    def test_exception_and_second_workflow_preserve(self):
        (self.root/storage.MANIFEST).unlink()
        with self.assertRaises(RuntimeError):
            with storage.workflow(self.root) as owner:
                self.register();owner.authorize(self.auth());owner.complete(0)
                with self.assertRaises(FileExistsError):
                    with storage.workflow(self.root):pass
                raise RuntimeError('synthetic interruption')
        self.intact();self.assertFalse((self.root/'storage-active.lock').exists())

    def test_failed_unknown_live_and_consumer_facts_hold(self):
        for key,value in [('state','FAIL'),('state','UNKNOWN'),('consumers',['queued']),('intermediates_unused',False),('custody',{})]:
            old=self.proof[key];self.proof[key]=value;self.write();self.held();self.proof[key]=old
        self.write()
        for key,value in [('terminal',False),('consumers',['future']),('custody',dict(passed=True,remaining_pids=[123])),('owner','other')]:
            old=self.facts[key];self.facts[key]=value;self.held();self.facts[key]=old

    def test_postrun_requires_explicit_success(self):
        for value in (False,None,0,1):self.held(phase='post-run',owner_success=value)

    def test_malformed_previous_accounting_preserves_before_unlink(self):
        bad=[('bytes_removed','UNKNOWN'),('bytes_removed',True),('bytes_removed',-1),('bytes_removed',1),
             ('removed','bad'),('removed',[{}]),('removed',['intermediates/a.obj']*2),
             ('removed',['unregistered.obj']),('state','READY'),('state','HOLD'),
             ('schema',1),('job_id','other'),('manifest_sha256','0'*64),('phase','unknown')]
        for field,value in bad:
            with self.subTest(field=field,value=value):
                report=self.binding();report[field]=value;storage.durable(self.root/storage.REPORT,report)
                before=(self.root/storage.REPORT).read_bytes();self.held()
                self.assertEqual((self.root/storage.REPORT).read_bytes(),before)

    def test_truncated_and_oversized_prior_proof_preserved(self):
        for content in ('{','[]',' '* (storage.MAX_RECORD_BYTES+1)):
            (self.root/storage.REPORT).write_text(content);self.held()
            self.assertEqual((self.root/storage.REPORT).read_text(),content)

    def test_proof_collision_refuses_before_any_reclaim(self):
        (self.root/storage.REPORT).mkdir();self.held();self.assertTrue((self.root/storage.REPORT).is_dir())

    def test_authorized_manifest_and_result_cannot_be_rewritten(self):
        a=self.auth();self.manifest['extra']='same job new authority not granted'
        storage.durable(self.root/storage.MANIFEST,self.manifest);self.held(authority=a)
        self.write();a=self.auth();self.proof['extra']=1;self.write();self.held(authority=a)

    def test_wrong_root_and_foreign_uid_refuse(self):
        with self.assertRaises(ValueError):
            storage.Authorization(self.root,'synthetic','owner',self.root.stat().st_uid+1,'0'*64,'0'*64,lambda p:{})
        a=self.auth();other=self.root.parent/'other';other.mkdir()
        self.assertEqual(storage.automatic(other,'preflight',a)['state'],'HOLD');self.intact()

    def test_changed_intermediate_retained_artifact_and_result_hold(self):
        a=self.auth();(self.root/'intermediates/b.tmp').write_text('changed');self.held(authority=a)
        (self.root/'intermediates/b.tmp').write_text('scratch');self.files=storage.inventory(self.root,['intermediates/a.obj','intermediates/b.tmp']);self.write()
        a=self.auth();(self.root/'binary').write_text('changed artifact');self.held(authority=a)

    def test_protected_input_overlap_refuses(self):
        self.manifest['retained'].append(dict(path='intermediates/a.obj',sha256=storage.digest(self.root/'intermediates/a.obj')))
        storage.durable(self.root/storage.MANIFEST,self.manifest);self.held()

    def test_strict_names_reject_drive_colon_empty_and_traversal(self):
        for name in ('D:outside.obj','intermediates/D:outside.obj','intermediates//x.obj','../x.obj','/x.obj','intermediates/./x.obj','intermediates/../x.obj','intermediates\\x.obj'):
            with self.subTest(name=name),self.assertRaises(ValueError):storage.relative_name(name)
        self.intact()

    def test_hardlink_reparse_and_lock_are_protected(self):
        os.link(self.root/'intermediates/a.obj',self.root/'shared');self.held()
        (self.root/'shared').unlink();(self.root/'cleanup.lock').write_text('someone else owns')
        self.held();self.assertEqual((self.root/'cleanup.lock').read_text(),'someone else owns')

    def test_reparse_ancestor_hold(self):
        old=Path.lstat
        def reparse(p,*args,**kwargs):
            info=old(p,*args,**kwargs)
            if p==self.root/'intermediates':return SimpleNamespace(st_mode=info.st_mode,st_file_attributes=0x400)
            return info
        with patch.object(Path,'lstat',reparse):self.held()

    def test_bounds_and_invalid_file_types_hold(self):
        for field in ('MAX_FILE_BYTES','MAX_BATCH_BYTES','MAX_FILES'):
            with patch.object(storage,field,1):self.held()
        self.manifest['files'][0]['size']=True;storage.durable(self.root/storage.MANIFEST,self.manifest);self.held()

    def test_report_write_failure_has_reason_and_preserves_data(self):
        with patch.object(storage,'durable',side_effect=OSError('synthetic full proof disk')):
            answer=self.held();self.assertIn('full proof disk',answer['reason'])

    def test_unknown_unjournaled_absence_hold(self):
        (self.root/'intermediates/b.tmp').unlink()
        answer=self.call();self.assertEqual(answer['state'],'HOLD');self.assertTrue((self.root/'intermediates/a.obj').exists())

    def test_no_recursive_or_broad_discovery(self):
        with patch.object(Path,'rglob',side_effect=AssertionError('sweep')),patch.object(Path,'glob',side_effect=AssertionError('sweep')):
            self.assertEqual(self.call()['state'],'DONE')

    def test_actual_build_main_nonzero_interrupt_warning_and_success(self):
        path=ROOT/'egp-tools/xmake/build/egp_build.py'
        spec=importlib.util.spec_from_file_location('inert_build',path);entry=importlib.util.module_from_spec(spec);spec.loader.exec_module(entry)
        for outcome,warning,expected in ((1,0,1),('interrupt',0,130),(0,1,1),(0,0,0)):
            # New independent synthetic job for every actual main return path.
            self.root=Path(self.temp.name)/'.egp-data'/('main-'+str(outcome)+'-'+str(warning));(self.root/'intermediates').mkdir(parents=True)
            for n in ('intermediates/a.obj','intermediates/b.tmp','binary','log'):(self.root/n).write_text('synthetic')
            self.facts['root']=str(self.root);self.files=storage.inventory(self.root,['intermediates/a.obj','intermediates/b.tmp']);self.write();(self.root/storage.MANIFEST).unlink()
            holder={}
            @contextmanager
            def captured(root):
                with storage.workflow(root) as owner:
                    holder['owner']=owner;yield owner
            def stage(*args):
                self.register();holder['owner'].authorize(self.auth())
                if outcome=='interrupt':raise entry.Interrupted('synthetic')
                return outcome
            settings=SimpleNamespace(platform='linux',out_release='r',out_debug='d',logs=str(self.root),summary=None,name='synthetic',stage='tests',warnings='enforce')
            with patch.object(entry,'job_storage',SimpleNamespace(workflow=captured)),patch.object(entry,'parser') as parser,patch.object(entry,'platform_module',return_value=SimpleNamespace(NAME='linux',MAX_OUTPUT_ROOT_LENGTH=None)),patch.object(entry.core,'Build',return_value=SimpleNamespace(warnings=warning)),patch.object(entry.core,'close_open_stage'),patch.object(entry.core,'run_stage',side_effect=stage),patch.object(entry,'stop_on_signals'):
                parser.return_value.parse_args.return_value=settings;self.assertEqual(entry.main([]),expected)
            self.assertEqual((self.root/'intermediates/a.obj').exists(),expected!=0)

    def test_actual_projected_executor_requires_and_loads_helper(self):
        import sys
        import importlib
        source=Path(self.temp.name)/'source'
        tests=source/'egp-validation/tests';tests.mkdir(parents=True)
        for name in ('run_quality_registry.py','host_identity.py'):
            (tests/name).write_bytes((ROOT/'egp-validation/tests'/name).read_bytes())
        helper=source/'egp-tools/xmake/validation/job_storage.py'
        previous_path=list(sys.path)
        saved={name:sys.modules.pop(name,None) for name in ('job_storage','host_identity')}
        try:
            sys.path[:]=[str(tests)]+[x for x in previous_path if not str(x).startswith(str(ROOT))]
            for present in (False,True):
                if present:
                    helper.parent.mkdir(parents=True)
                    helper.write_bytes((ROOT/'egp-tools/xmake/validation/job_storage.py').read_bytes())
                sys.modules.pop('job_storage',None);sys.modules.pop('host_identity',None)
                importlib.invalidate_caches()
                spec=importlib.util.spec_from_file_location('projected_registry',tests/'run_quality_registry.py')
                projected=importlib.util.module_from_spec(spec)
                if present:
                    spec.loader.exec_module(projected)
                    self.assertEqual(Path(projected.job_storage.__file__),helper)
                else:
                    with self.assertRaises(ModuleNotFoundError):spec.loader.exec_module(projected)
        finally:
            sys.path[:]=previous_path
            for name,value in saved.items():
                sys.modules.pop(name,None)
                if value is not None:sys.modules[name]=value

    def test_authorization_is_frozen_and_provider_failure_is_hold(self):
        a=self.auth()
        with self.assertRaises(AttributeError):a.manifest_sha256='0'*64
        a=storage.Authorization(self.root,'synthetic','synthetic-owner',self.root.stat().st_uid,
            storage.digest(self.root/storage.MANIFEST),storage.digest(self.root/'result.json'),
            lambda phase:(_ for _ in ()).throw(RuntimeError('release evidence unavailable')))
        result=self.held(authority=a);self.assertIn('unavailable',result['reason'])

    def test_failed_final_report_write_preserves_cause(self):
        actual=storage.durable;calls=[]
        def fail_after_intent(path,value):
            calls.append(path)
            if len(calls)>1:raise OSError('synthetic post-intent write failure')
            return actual(path,value)
        with patch.object(storage,'durable',side_effect=fail_after_intent):
            result=self.call()
        self.assertEqual(result['state'],'HOLD')
        self.assertIn('write failure',result['reason']);self.assertIn('write failure',result['report_error'])
        self.assertTrue((self.root/'intermediates/b.tmp').exists())
        # Unjournaled removal never licenses an automatic resume.
        self.assertEqual(self.call()['state'],'HOLD')

    def test_occupied_proof_staging_preserves_old_journal_and_files(self):
        prior=self.binding();storage.durable(self.root/storage.REPORT,prior)
        original=(self.root/storage.REPORT).read_bytes()
        (self.root/(storage.REPORT+'.next')).write_text('unknown prior proof')
        self.held()
        self.assertEqual((self.root/storage.REPORT).read_bytes(),original)
        self.assertEqual((self.root/(storage.REPORT+'.next')).read_text(),'unknown prior proof')

    def test_projection_required_edges_and_all_four_omission_controls(self):
        data=json.loads((ROOT/'egp-validation/tests/quality_registry.json').read_text());entries={r['id']:r for r in data['entries']}
        helper='egp-tools/xmake/validation/job_storage.py'
        import sys
        sys.path.insert(0,str(ROOT/'egp-validation/tests'))
        import run_quality_registry as registry
        self.assertIn(helper,registry.EXECUTOR_PROJECTION_INPUTS)
        registry.read_registry(ROOT/'egp-validation/tests/quality_registry.json')
        for name in ('build-registry-contract','validation-matrix-lifecycle','validation-matrix-wrapper-candidate','n0-registry-inputs'):
            paths=entries[name]['inputs'];self.assertIn(helper,paths)
            def closure(names):
                if helper not in names:raise ValueError('missing projection helper')
                return {p:storage.digest(ROOT/p) for p in names}
            before=closure(paths)
            with self.assertRaises(ValueError):closure([p for p in paths if p!=helper])
            altered=json.loads(json.dumps(data))
            next(r for r in altered['entries'] if r['id']==name)['inputs'].remove(helper)
            candidate=Path(self.temp.name)/'projection-registry.json'
            candidate.write_text(json.dumps(altered))
            with self.assertRaisesRegex(ValueError,'unconditional cleanup helper'):
                registry.read_registry(candidate)
            after=dict(before);after[helper]='0'*64;self.assertNotEqual(before,after)
        # N0 runner imports executor; source metadata records its unconditional dependency.
        self.assertIn('import run_quality_registry', (ROOT/'egp-validation/tests/quality_tooling/test_n0_runner.py').read_text())
        self.assertIn(helper,entries['n0-registry-inputs']['inputs'])


if __name__=='__main__':unittest.main()
