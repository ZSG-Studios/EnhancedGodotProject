"""Synthetic-only adapter controls; never launches compiler/runtime or a guest."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import authoring_storage_producer as producer
import job_storage as storage

BASE = Path(__file__).resolve().parents[3] / '.egp-data/Gantril/docs/team/Execution'


class Controls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='Storage-producer-', dir=BASE)
        self.addCleanup(self.tmp.cleanup)
        area = Path(self.tmp.name)
        self.root = area / '.egp-data/job'
        self.root.mkdir(parents=True)
        (self.root/'intermediates').mkdir()
        self.proofs = area / '.egp-data/proofs'
        self.proofs.mkdir()
        self.d = dict(schema='authoring-storage-retirement-1', root=str(self.root),
            uid=self.root.stat().st_uid, job_id='synthetic-job', owner='synthetic-owner',
            generation='1'*32, target=producer.TARGET, nonincremental=True,
            source_sha256='a'*64, tool_sha256='b'*64, host_sha256='c'*64,
            launcher_sha256='d'*64, link_argv_sha256='e'*64, link_exit=0,
            link_stderr_sha256=producer.hashlib.sha256(b'').hexdigest(),
            shared_artifacts=dict(archive='world.a', world='world.o', scheduler='scheduler.o'),
            native_receipt='native.json', custody_receipt='custody.json',
            binary='binary', producer_receipt='compiled.json', custody_command=['SYNTHETIC-NOT-RUN'],
            shared_retained=['world.a', 'world.o', 'scheduler.o'])
        rows=[]
        for n, source in enumerate(producer.SOURCES):
            name='intermediates/unit'+str(n)+'.o'
            (self.root/name).write_bytes(b'SYNTHETIC-OBJECT-'+bytes([n]))
            rows.append(dict(source=source, object=name, target=producer.TARGET, shared=False,
                source_sha256='f'*64, tool_sha256='b'*64, argv_sha256='0'*64,
                sha256=storage.digest(self.root/name), exit=0, stderr_sha256=producer.hashlib.sha256(b'').hexdigest()))
        self.d.update(compiled=rows, direct_link_objects=[r['object'] for r in rows])
        for n in ['binary', *self.d['shared_retained']]:
            (self.root/n).write_bytes(b'SYNTHETIC RETAINED NEVER EXECUTE')
        native=dict(passed=1, total=1, checks=[dict(target=producer.TARGET,
            command=[str(self.root/'binary')], exit=0, passed=True, stderr='',
            stdout='\n'.join(producer.MARKERS)+'\n', sha256=storage.digest(self.root/'binary'))])
        custody=dict(state='DONE', exit=0, root_exit=0, reason=None, remaining_pids=[],
            source_stable=True, launcher_sha256='d'*64, command=self.d['custody_command'])
        self.write('native.json', native)
        self.write('custody.json', custody)
        self.write('compiled.json', {k:self.d[k] for k in ('job_id','generation','target',
            'source_sha256','tool_sha256','compiled','direct_link_objects','link_argv_sha256',
            'link_exit','link_stderr_sha256','shared_retained','shared_artifacts')})
        self.d['retained']={n:storage.digest(self.root/n) for n in (
            'native.json','custody.json','compiled.json','binary',*self.d['shared_retained'])}
        self.released=0
        self.observed=0
        self.acquisitions=0
        self.requests=[]
        self.releases=[]
        self.release_mutate=lambda f:None
        self.mutate=lambda f:None
        outer=self
        class Authority:
            def acquire(self, declaration, phase, invocation):
                outer.acquisitions+=1
                acquired=f'{outer.acquisitions:032x}'
                class Lease:
                    acquisition_id=acquired
                    def observe(self, request):
                        outer.observed+=1
                        outer.requests.append(copy.deepcopy(request))
                        facts=dict(request, root=str(outer.root), job_id=outer.d['job_id'],
                            owner=outer.d['owner'], terminal=True,
                            custody=dict(passed=True,remaining_pids=[]), consumers=[],
                            exclusive=True, closed=True, retention_complete=True, capacity_admitted=True)
                        facts.update({k:dict(coverage='complete-owned-scope',matches=[]) for k in producer.CATEGORIES})
                        outer.mutate(facts)
                        return facts
                    def release(self, request):
                        outer.released+=1
                        outer.releases.append(copy.deepcopy(request))
                        ack=dict(request,released=True)
                        outer.release_mutate(ack)
                        return ack
                return Lease()
        self.authority=Authority()

    def write(self, name, value): storage.durable(self.root/name,value)
    def invoke(self, phase='post-run', proofs=None):
        with producer.Producer(self.d,self.authority).workflow(proofs or self.proofs,phase) as report:
            return report
    def present(self): return all((self.root/r['object']).exists() for r in self.d['compiled'])
    def refusal(self):
        try: result=self.invoke()
        except (ValueError,OSError,KeyError): result={'state':'HOLD'}
        self.assertEqual(result['state'],'HOLD')
        self.assertTrue(self.present())

    def test_success_teardown_then_preflight_idempotence(self):
        result=self.invoke()
        self.assertEqual(result['state'],'DONE')
        self.assertEqual(len(result['removed']),8)
        other=self.proofs.parent/'proofs2'; other.mkdir()
        second=self.invoke('preflight',other)
        self.assertEqual(second['state'],'DONE')
        self.assertEqual(second['bytes_removed'],result['bytes_removed'])
        self.assertEqual(second['removed'],result['removed'])
        self.assertEqual(self.released,2)
        self.assertGreater(self.observed,8)
        self.assertTrue(all((self.root/n).exists() for n in self.d['retained']))

    def test_preflight_recovers_sealed_missed_teardown(self):
        actual=storage.automatic
        def missed(root,phase,*args,**kwargs):
            if phase=='post-run': return dict(state='HOLD',reason='SYNTHETIC missed teardown')
            return actual(root,phase,*args,**kwargs)
        with patch.object(storage,'automatic',side_effect=missed):
            self.assertEqual(self.invoke()['state'],'HOLD')
        self.assertTrue(self.present())
        other=self.proofs.parent/'recover'; other.mkdir()
        result=self.invoke('preflight',other)
        self.assertEqual(result['state'],'DONE')
        self.assertEqual(len(result['removed']),8)

    def test_retained_drift_preserves_every_object(self):
        (self.root/'world.a').write_bytes(b'CHANGED SHARED')
        self.refusal()

    def test_proof_inside_job_refused(self):
        with self.assertRaises(ValueError):
            with producer.Producer(self.d,self.authority).workflow(self.root,'post-run'): pass
        self.assertTrue(self.present())

    def test_single_use_and_missing_lease(self):
        item=producer.Producer(self.d,self.authority)
        with item.workflow(self.proofs,'post-run') as result:self.assertEqual(result['state'],'DONE')
        with self.assertRaises(ValueError):
            with item.workflow(self.proofs,'preflight'):pass

    def test_missing_prior_preflight_preserves_all(self):
        with self.assertRaises(ValueError): self.invoke('preflight')
        self.assertTrue(self.present())

    def test_failed_native_receipt(self):
        value=json.loads((self.root/'native.json').read_text()); value['checks'][0]['exit']=1
        self.write('native.json',value); self.d['retained']['native.json']=storage.digest(self.root/'native.json')
        self.refusal()

    def test_missing_or_changed_marker(self):
        value=json.loads((self.root/'native.json').read_text()); value['checks'][0]['stdout']=''
        self.write('native.json',value); self.d['retained']['native.json']=storage.digest(self.root/'native.json')
        self.refusal()

    def test_unclosed_custody(self):
        value=json.loads((self.root/'custody.json').read_text()); value['remaining_pids']=[123]
        self.write('custody.json',value); self.d['retained']['custody.json']=storage.digest(self.root/'custody.json')
        self.refusal()

    def test_all_consumer_classes_and_unknown_coverage(self):
        for category in producer.CATEGORIES:
            with self.subTest(category=category):
                self.mutate=lambda f,c=category:f.update({c:dict(coverage='complete-owned-scope',matches=['SYNTHETIC'])})
                # Each refusal needs a new exclusive proof namespace.
                self.proofs=self.proofs.parent/('proof-'+category); self.proofs.mkdir()
                self.refusal()
        self.proofs=self.proofs.parent/'proof-unknown'; self.proofs.mkdir()
        self.mutate=lambda f:f.update(replay=dict(coverage='unknown',matches=[]))
        self.refusal()

    def test_late_consumer_preserves_objects(self):
        self.mutate=lambda f:f.update(queued=dict(coverage='complete-owned-scope',matches=['SYNTHETIC'])) if self.observed>=2 else None
        self.refusal()

    def test_shared_incremental_and_partial_mapping(self):
        original=copy.deepcopy(self.d)
        for change in ('shared','incremental','partial','link'):
            self.d=copy.deepcopy(original)
            if change=='shared': self.d['compiled'][0]['shared']=True
            if change=='incremental': self.d['nonincremental']=False
            if change=='partial': self.d['compiled'].pop()
            if change=='link': self.d['direct_link_objects'].reverse()
            with self.subTest(change=change),self.assertRaises(ValueError): producer.Producer(self.d,self.authority)
        self.d=original; self.assertTrue(self.present())

    def test_missing_authority(self):
        with self.assertRaises(ValueError): producer.Producer(self.d,None)
        self.assertTrue(self.present())

    def test_changed_object_and_retained_bytes(self):
        (self.root/self.d['compiled'][0]['object']).write_bytes(b'CHANGED')
        self.refusal()

    def test_proof_collision_before_removal(self):
        (self.proofs/('producer-'+self.d['generation'])).mkdir()
        self.refusal()
        self.assertEqual(self.released,0)

    def test_stale_observation(self):
        self.mutate=lambda f:f.update(ordinal=0)
        self.refusal()
        self.assertEqual(self.released,1)

    def test_source_and_producer_drift(self):
        self.d['source_sha256']='9'*64
        self.refusal()

    def test_unsuccessful_compile_or_link_and_missing_shared_roles(self):
        original=copy.deepcopy(self.d)
        for change in ('compile','link','shared'):
            self.d=copy.deepcopy(original)
            if change=='compile':self.d['compiled'][0]['exit']=1
            if change=='link':self.d['link_exit']=1
            if change=='shared':self.d['shared_artifacts'].pop('world')
            with self.subTest(change=change),self.assertRaises(ValueError):producer.Producer(self.d,self.authority)
        self.d=original; self.assertTrue(self.present())

    def capture_released_invocation(self, phase, proofs):
        cached={}
        self.mutate=lambda f:cached.update({f['ordinal']:copy.deepcopy(f)})
        actual=storage.automatic
        def capture_only(root, current, authorization=None, *args, **kwargs):
            if authorization is not None:
                for _ in range(18):authorization.verify(root,current)
                return dict(state='HOLD',reason='SYNTHETIC capture-only, no reclaim')
            return actual(root,current,authorization,*args,**kwargs)
        with patch.object(storage,'automatic',side_effect=capture_only):
            self.assertEqual(self.invoke(phase,proofs)['state'],'HOLD')
        self.assertTrue(self.present())
        self.assertFalse((self.root/storage.REPORT).exists())
        self.assertEqual(len(cached),19)
        return cached

    def replay_then_fresh(self, phase, cached):
        released_before=self.released
        self.mutate=lambda f:f.update(copy.deepcopy(cached[f['ordinal']]))
        stale=self.proofs.parent/('stale-'+phase);stale.mkdir()
        with self.assertRaisesRegex(ValueError,'stale observation'):
            self.invoke(phase,stale)
        self.assertTrue(self.present())
        self.assertFalse((self.root/storage.REPORT).exists())
        self.assertEqual(self.released,released_before+1)
        observed=json.loads((stale/('producer-'+self.d['generation'])/'observation-1.json').read_text())
        final=json.loads((stale/('producer-'+self.d['generation'])/'final.json').read_text())
        self.assertEqual(observed,cached[1]);self.assertEqual(final['state'],'HOLD')
        self.assertNotEqual(final['invocation'],cached[1]['invocation'])
        self.assertNotEqual(final['acquisition_id'],cached[1]['acquisition_id'])
        self.mutate=lambda f:None
        fresh=self.proofs.parent/('fresh-'+phase);fresh.mkdir()
        result=self.invoke(phase,fresh)
        self.assertEqual(result['state'],'DONE');self.assertEqual(len(result['removed']),8)
        release=json.loads((fresh/('producer-'+self.d['generation'])/'release.json').read_text())
        self.assertEqual(release['request']['invocation'],release['observed']['invocation'])
        self.assertEqual(release['request']['acquisition_id'],release['observed']['acquisition_id'])
        self.assertTrue(release['observed']['released'])

    def test_same_generation_postrun_released_witness_replay_holds_then_fresh_succeeds(self):
        cached=self.capture_released_invocation('post-run',self.proofs)
        self.assertEqual(self.released,1)
        self.replay_then_fresh('post-run',cached)

    def test_same_generation_preflight_released_witness_replay_holds_then_fresh_recovers(self):
        self.capture_released_invocation('post-run',self.proofs)
        first=self.proofs.parent/'first-preflight';first.mkdir()
        cached=self.capture_released_invocation('preflight',first)
        self.replay_then_fresh('preflight',cached)

    def test_missing_incorrect_invocation_acquisition_and_proof_hold(self):
        for edit in ('missing-invocation','wrong-invocation','missing-acquisition','wrong-acquisition','wrong-proof'):
            def mutate(f):
                if edit=='missing-invocation':f.pop('invocation')
                elif edit=='wrong-invocation':f['invocation']['id']='0'*32
                elif edit=='missing-acquisition':f.pop('acquisition_id')
                elif edit=='wrong-acquisition':f['acquisition_id']='0'*32
                else:f['invocation']['inode']+=1
            self.mutate=mutate
            self.proofs=self.proofs.parent/('identity-'+edit);self.proofs.mkdir()
            with self.subTest(edit=edit):self.refusal()
        self.assertFalse((self.root/storage.MANIFEST).exists())

    def test_lease_identity_change_before_observation_holds(self):
        authority=self.authority
        class Changed:
            def acquire(inner,*args):
                lease=authority.acquire(*args)
                original=lease.observe
                def observe(request):
                    result=original(request)
                    lease.acquisition_id='f'*32
                    return result
                lease.observe=observe
                return lease
        self.authority=Changed()
        self.refusal()

    def test_missing_actual_acquisition_identity_holds_without_observation(self):
        authority=self.authority
        class Missing:
            def acquire(inner,*args):
                lease=authority.acquire(*args)
                return type('UnknownLease',(),dict(observe=staticmethod(lease.observe),
                    release=staticmethod(lease.release)))()
        self.authority=Missing()
        self.refusal()
        self.assertEqual(self.observed,0)
        self.assertEqual(self.released,1)

    def test_release_ack_bound_and_failure_retains_observed_cleanup_report(self):
        self.release_mutate=lambda f:f.update(acquisition_id='0'*32)
        with self.assertRaisesRegex(ValueError,'unverified acquisition release'):self.invoke()
        final=json.loads((self.proofs/('producer-'+self.d['generation'])/'final.json').read_text())
        self.assertEqual(final['state'],'HOLD')
        self.assertEqual(len(final['report']['removed']),8)
        self.assertEqual(self.released,1)

    def test_lease_precedes_registration_and_releases(self):
        def check(f):
            self.assertTrue((self.root/'storage-active.lock').exists())
            if self.observed==1:self.assertFalse((self.root/storage.MANIFEST).exists())
        self.mutate=check
        self.assertEqual(self.invoke()['state'],'DONE')
        self.assertFalse((self.root/'storage-active.lock').exists())
        self.assertEqual(self.released,1)


if __name__=='__main__': unittest.main()
