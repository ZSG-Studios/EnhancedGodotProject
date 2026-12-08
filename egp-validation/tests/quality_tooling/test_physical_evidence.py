"""Discoverable permanent VAL-MATRIX-001/002 and TESTS-QC-001 regressions.

Run only on dev-server via run.py or the documented unittest discovery entry.
Every assertion calls the actual shared PowerShell helper or public QC script;
there is no duplicate classifier and no editor/game/compiler invocation.
"""
import copy
import json
import unittest
from quality_fixtures import CATALOG,CLEAN,harness,physical_text,result_record,candidate_record,CANDIDATE_SHA256

class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.h=harness()
    @classmethod
    def tearDownClass(cls):
        if not cls.h.sources_stable():raise AssertionError('Frozen controller/helper inputs changed during suite')
    def physical(self,paths,expected,*,matrix=False):
        r=self.h.physical(paths,matrix=matrix)
        self.assertIs(r['passed'],expected,r)
        self.assertEqual(r['version'],1)
        self.assertEqual(r['policy'],'physical-role-v1')
        self.assertTrue(all(isinstance(line,str) for line in r['lines']))
        return r
    def qc(self,case,expected,**kwargs):
        p=case.qc(**kwargs);self.assertEqual(p.returncode==0,expected,p.stdout+p.stderr)

class PhysicalStreamTests(EvidenceTests):
    def test_runtime_diagnostics_reject_each_drained_stream(self):
        for stream in range(3):
            for diagnostic in CATALOG['runtime_diagnostics']:
                with self.subTest(stream=stream,line=diagnostic):
                    paths=self.h.logs(stdout='PASS fixture assertion\n[opus] 1/1 passed\n'+CLEAN)
                    paths[stream].write_text(paths[stream].read_text()+diagnostic+'\n',encoding='utf8')
                    result=self.physical(paths,False)
                    self.assertTrue(result['diagnostics'])
                    self.assertTrue(any(d['file']==paths[stream].name and d['raw']==diagnostic for d in result['diagnostics']))
    def test_expected_diagnostic_narratives_are_not_native_errors(self):
        text='\n'.join(CATALOG['clean_narratives'])+'\n'
        paths=self.h.logs(stdout=text+CLEAN,stderr=text)
        result=self.physical(paths,True)
        self.assertEqual(result['diagnostics'],[])
        self.assertIsNone(result['result'])
        self.assertEqual(len(result['logFiles']),3)
    def test_ansi_bom_and_whitespace_do_not_hide_real_error(self):
        for stream in range(3):
            with self.subTest(stream=stream):
                paths=self.h.logs();paths[stream].write_text('\ufeff\x1b[31m \tERROR: genuine unexpected diagnostic\x1b[0m\n',encoding='utf8')
                self.physical(paths,False)
    def test_missing_and_invalid_utf8_streams_fail_closed(self):
        paths=self.h.logs();paths[2].unlink();self.assertTrue(self.physical(paths,False)['failures'])
        paths=self.h.logs();paths[1].write_bytes(b'\xff');self.assertTrue(self.physical(paths,False)['failures'])

class MatrixPhysicalTests(EvidenceTests):
    def test_clean_final_and_authored_optional_skip(self):
        for skip in (False,True):
            with self.subTest(skip=skip):
                expected=result_record(skip=skip);r=self.physical(self.h.logs(stdout=physical_text(expected)),True,matrix=True)
                self.assertEqual(r['result'],expected);self.assertEqual(r['assertionPassed'],0 if skip else 1);self.assertEqual(r['assertionFailed'],0)
    def test_missing_duplicate_and_malformed_final_marker_rejected(self):
        marker='EGP_TEST_RESULT '+json.dumps(result_record())+'\n'
        for text in (CATALOG['matrix_assertion']+CLEAN,physical_text()+marker,CATALOG['matrix_assertion']+'EGP_TEST_RESULT {bad-json}\n'+CLEAN):
            with self.subTest(text=text):self.physical(self.h.logs(stdout=text),False,matrix=True)
    def test_final_marker_must_be_from_designated_stdout(self):
        for stream in (0,2):
            with self.subTest(stream=stream):
                paths=self.h.logs(stdout=CATALOG['matrix_assertion']+CLEAN)
                paths[stream].write_text(physical_text(),encoding='utf8');self.physical(paths,False,matrix=True)
    def test_assertion_scope_counts_order_and_skip_reason(self):
        count=result_record();count['passed']=2
        skip=result_record(skip=True);skip['message']=''
        marker='EGP_TEST_RESULT '+json.dumps(result_record())+'\n'
        values=[physical_text(count),physical_text(assertion=''),physical_text(assertion='[PASS] other/local: wrong case\n'),marker+CATALOG['matrix_assertion']+CLEAN,physical_text(skip)]
        for text in values:
            with self.subTest(text=text):self.physical(self.h.logs(stdout=text),False,matrix=True)
    def test_matrix_result_schema_is_strictly_typed(self):
        for field,value in [('version',2),('passed',True),('passed',1.0),('failed',-1)]:
            with self.subTest(field=field,value=value):
                r=result_record();r[field]=value;self.physical(self.h.logs(stdout=physical_text(r)),False,matrix=True)
        r=result_record();r['unexpected']=0;self.physical(self.h.logs(stdout=physical_text(r)),False,matrix=True)
    def test_ansi_result_and_expected_error_label_stay_clean(self):
        text=physical_text(assertion='[PASS] probe/local: expected ERROR: argument rejected\n')
        text='\n'.join('\x1b[32m'+line+'\x1b[0m' for line in text.splitlines())+'\n'
        self.physical(self.h.logs(stdout=text),True,matrix=True)

class ResultMatchTests(EvidenceTests):
    def test_exact_twelve_fields_and_ordinal_equality(self):
        result=result_record();self.assertEqual(len(result),12);self.assertIs(self.h.match(result,copy.deepcopy(result)),True)
        for field,value in [('caseId','Probe'),('role','server'),('runId','b'*32+'-probe-local-1'),('seed',1730),('status','skipped'),('passed',2),('elapsedMs',2),('message','')]:
            with self.subTest(field=field):
                recorded=copy.deepcopy(result);recorded[field]=value;self.assertIs(self.h.match(result,recorded),False)
    def test_numeric_types_and_exact_field_set(self):
        result=result_record()
        for value in (True,1.0,'1'):
            with self.subTest(value=value):
                recorded=copy.deepcopy(result);recorded['passed']=value;self.assertIs(self.h.match(result,recorded),False)
        extra=copy.deepcopy(result);extra['extra']=0;self.assertIs(self.h.match(result,extra),False)
        missing=copy.deepcopy(result);missing.pop('message');self.assertIs(self.h.match(result,missing),False)

class ArchiveQcTests(EvidenceTests):
    def test_qc_clean_has_real_result_and_assertion(self):self.qc(self.h.matrix_fixture(),True)
    def test_optional_skip_is_explicit_and_physical(self):
        self.qc(self.h.matrix_fixture(skip=True),True,allow_skip=True)
        self.qc(self.h.matrix_fixture(skip=True),False,allow_skip=False)
    def test_hash_consistent_missing_duplicate_or_malformed_result(self):
        for mode in ('missing','duplicate','malformed'):
            with self.subTest(mode=mode):
                f=self.h.matrix_fixture();text=f.paths[1].read_text()
                if mode=='missing':text=CATALOG['matrix_assertion']+CLEAN
                elif mode=='duplicate':text+='EGP_TEST_RESULT '+json.dumps(f.result)+'\n'
                else:text=CATALOG['matrix_assertion']+'EGP_TEST_RESULT {bad-json}\n'+CLEAN
                f.paths[1].write_text(text,encoding='utf8');f.hash_consistent_lifecycle();self.qc(f,False)
    def test_error_in_any_stream_rejects_even_with_native_zero_and_clean_summary(self):
        for stream in range(3):
            with self.subTest(stream=stream):
                f=self.h.matrix_fixture();f.paths[stream].write_text(f.paths[stream].read_text()+'ERROR: genuine physical failure\n',encoding='utf8');f.hash_consistent_lifecycle();self.qc(f,False)
    def test_physical_identity_changes_are_not_hidden_by_summary(self):
        for field,value in [('caseId','other'),('role','server'),('runId','b'*32+'-probe-local-1'),('seed',1730)]:
            with self.subTest(field=field):
                f=self.h.matrix_fixture();physical=copy.deepcopy(f.result);physical[field]=value;f.rewrite_stdout(physical);f.hash_consistent_lifecycle();self.qc(f,False)
    def test_summary_counter_status_and_fingerprint_mismatch(self):
        for field,value in [('passed',2),('status','failed'),('failed',1),('fingerprint','A'*64)]:
            with self.subTest(field=field):
                f=self.h.matrix_fixture();f.role['result'][field]=value;self.qc(f,False)
    def test_missing_stream_or_lifecycle_failure_not_repaired_by_hashes(self):
        f=self.h.matrix_fixture();f.paths[2].unlink();self.qc(f,False)
        f=self.h.matrix_fixture();f.paths[2].write_text('StringName: 6 unclaimed string names at exit.\n',encoding='utf8');f.hash_consistent_lifecycle();self.qc(f,False)
        f=self.h.matrix_fixture();f.paths[0].write_text('',encoding='utf8');f.paths[1].write_text(physical_text(tail=''),encoding='utf8');f.hash_consistent_lifecycle();self.qc(f,False)
    def test_native_nonzero_and_forced_termination_remain_failures(self):
        f=self.h.matrix_fixture();f.role['exitCode']=7;self.qc(f,False)
        f=self.h.matrix_fixture();f.role['terminated']=True;self.qc(f,False)


class CandidateCohortTests(EvidenceTests):
    """Approved additive cohort contract only; physical-role-v1 fixtures stay real."""
    def pair(self,left,right):
        return [self.h.matrix_fixture(run_id='a'*32,seed=1729,candidate=left),
                self.h.matrix_fixture(run_id='b'*32,seed=1730,candidate=right)]
    def many(self,fixtures,expected,*,strict=False):
        kwargs={'expected_candidate_sha256':CANDIDATE_SHA256} if strict else {}
        output=self.h.qc_many(fixtures,seeds=[1729,1730],**kwargs)
        self.assertEqual(output.returncode==0,expected,output.stdout+output.stderr)
        return output
    def test_01_single_valid_strict_candidate_positive(self):
        # Independent expectation is fixed by this fixture contract, never read from row1.
        self.qc(self.h.matrix_fixture(candidate=candidate_record()),True,expected_candidate_sha256=CANDIDATE_SHA256)
    def test_02_same_candidate_complete_nonoverlapping_seed_summaries(self):
        fixtures=self.pair(candidate_record(),candidate_record())
        self.assertNotEqual(fixtures[0].summary['runId'],fixtures[1].summary['runId'])
        self.assertEqual([f.summary['seed'] for f in fixtures],[1729,1730])
        for f in fixtures:
            self.assertIn(f.summary['runId'],f.role['result']['runId'])
            self.assertEqual(f.role['result']['seed'],f.summary['seed'])
        self.many(fixtures,True,strict=True)
    def test_03_same_labels_different_digest_rejects_in_both_scopes(self):
        for strict in (False,True):
            with self.subTest(strict=strict):self.many(self.pair(candidate_record(),candidate_record(sha256='d'*64)),False,strict=strict)
    def test_04_same_digest_distinct_and_ordinal_identity_labels_reject(self):
        changes=[{'id':'another-candidate'},{'id':'Quality-tooling-candidate'},{'platform':'linux'},{'mode':'debug'},{'arch':'arm64'}]
        for strict in (False,True):
            for change in changes:
                with self.subTest(strict=strict,change=change):self.many(self.pair(candidate_record(),candidate_record(**change)),False,strict=strict)
        # Individually valid IDs that culture-aware comparison may equate stay distinct.
        for strict in (False,True):
            with self.subTest(strict=strict,unicode=True):self.many(self.pair(candidate_record(id='cohort-caf\u00e9'),candidate_record(id='cohort-cafe\u0301')),False,strict=strict)
    def test_05_strict_missing_null_and_nonobject_candidates_reject(self):
        self.qc(self.h.matrix_fixture(),False,expected_candidate_sha256=CANDIDATE_SHA256)
        for value in (None,True,1,'candidate',[],{}):
            with self.subTest(value=value):self.qc(self.h.matrix_fixture(candidate=value),False,expected_candidate_sha256=CANDIDATE_SHA256)
    def test_06_strict_candidate_field_types_and_values(self):
        bad={'schema':[True,'1',1.0,0,2,None],
             'id':[None,0,True,[],{},'','bad\nlabel','bad\rlabel'],
             'sha256':[None,True,64,[], 'C'*64,'c'*63,'g'*64,CANDIDATE_SHA256+'\n'],
             'platform':[None,1,True,[],'Windows','macos'],
             'arch':[None,1,True,{},'X86_64','arm64'],
             'mode':[None,1,False,[],'Release','profile']}
        for field,values in bad.items():
            for value in values:
                with self.subTest(field=field,value=value):self.qc(self.h.matrix_fixture(candidate=candidate_record(**{field:value})),False,expected_candidate_sha256=CANDIDATE_SHA256)
    def test_07_required_fields_and_malformed_present_consistency_only(self):
        for field in ('schema','id','sha256','platform','arch','mode'):
            with self.subTest(missing=field):
                candidate=candidate_record();candidate.pop(field);self.qc(self.h.matrix_fixture(candidate=candidate),False,expected_candidate_sha256=CANDIDATE_SHA256)
        for value in (True,1,'candidate',[],{},candidate_record(schema=1.0),candidate_record(sha256='C'*64),candidate_record(sha256=CANDIDATE_SHA256+'\n')):
            with self.subTest(present=value):self.qc(self.h.matrix_fixture(candidate=value),False)
    def test_08_strict_expected_digest_parameter_is_explicit_and_valid(self):
        for value in (None,'','C'*64,'c'*63,'g'*64,' '+CANDIDATE_SHA256,CANDIDATE_SHA256+' ','d'*64,CANDIDATE_SHA256+'\n'):
            with self.subTest(expected=value):self.qc(self.h.matrix_fixture(candidate=candidate_record()),False,expected_candidate_sha256=value)
    def test_09_legacy_absent_null_only_without_expectation(self):
        for left_null,right_null in ((False,False),(True,True),(False,True),(True,False)):
            fixtures=self.pair(None,None)
            if not left_null:fixtures[0].summary.pop('candidate')
            if not right_null:fixtures[1].summary.pop('candidate')
            with self.subTest(left_null=left_null,right_null=right_null):self.many(fixtures,True)
    def test_10_mixed_legacy_current_rejects_both_orders(self):
        for missing in (False,True):
            for reverse in (False,True):
                fixtures=self.pair(None,candidate_record())
                if missing:fixtures[0].summary.pop('candidate')
                if reverse:fixtures.reverse()
                with self.subTest(missing=missing,reverse=reverse):self.many(fixtures,False)
    def test_11_consistency_only_is_not_caller_selected_acceptance(self):
        fixtures=self.pair(candidate_record(sha256='d'*64),candidate_record(sha256='d'*64))
        self.many(fixtures,True)
        self.many(fixtures,False,strict=True)
    def test_12_distinct_runIDs_and_complete_seed_coverage_stay_required(self):
        fixtures=self.pair(candidate_record(),candidate_record())
        output=self.h.qc_many(fixtures[:1],seeds=[1729,1730],expected_candidate_sha256=CANDIDATE_SHA256)
        self.assertNotEqual(output.returncode,0,output.stdout+output.stderr)
        duplicate=[self.h.matrix_fixture(run_id='a'*32,seed=1729,candidate=candidate_record()),self.h.matrix_fixture(run_id='a'*32,seed=1730,candidate=candidate_record())]
        self.many(duplicate,False,strict=True)

if __name__=='__main__':unittest.main(verbosity=2)
