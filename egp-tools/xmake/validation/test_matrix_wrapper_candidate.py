"""Candidate request/wrapper controls; run on dev-server, no product processes.

Discover with python -B -m unittest discover -s egp-tools/xmake/validation
-p test_matrix_wrapper_candidate.py. Popen is a recording stand-in only.
"""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

SOURCE = Path(__file__).with_name('matrix.py')
MATRIX = types.ModuleType('egp_matrix_candidate_test')
MATRIX.__file__ = str(SOURCE)
exec(compile(Path(os.environ.get('EGP_MATRIX_WRAPPER_SOURCE', SOURCE)).read_bytes(), str(SOURCE), 'exec'), MATRIX.__dict__)


class MatrixCandidateChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.data = self.root/'.egp-data'
        self.project = self.data/'tests/project'
        self.project.mkdir(parents=True)
        for name in MATRIX.CONTROLLERS:
            p = self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('SYNTHETIC CONTROLLER; NEVER EXECUTE')
        self.engine = self.data/'engine/editor';self.engine.parent.mkdir();self.engine.write_bytes(b'SYNTHETIC ENGINE')
        self.project_file = self.project/'project.godot';self.project_file.write_bytes(b'SYNTHETIC PROJECT')
        self.engine_file = self.engine.parent/'consumer.pck';self.engine_file.write_bytes(b'SYNTHETIC PCK')
        self.candidate = dict(schema=1,kind='egp-validation-candidate',id='reviewed-unit-candidate',platform='windows' if sys.platform=='win32' else 'linux',arch='x86_64',mode='release',engine=dict(path=str(self.engine),sha256=MATRIX.sha(self.engine),files=[dict(path='consumer.pck',sha256=MATRIX.sha(self.engine_file))]),project=dict(root=str(self.project),files=[dict(path='project.godot',sha256=MATRIX.sha(self.project_file))]))
        self.path = self.data/'candidate.json'
        self.write_candidate()
        pwsh = self.data/'pwsh';pwsh.write_bytes(b'SYNTHETIC PWSH')
        manifest = self.data/'scenarios.json';manifest.write_text('{}')
        self.request = dict(id='unit-controller',data_root=str(self.data/'owned/.egp-data'),candidate=self.descriptor,pwsh=dict(path=str(pwsh),sha256=MATRIX.sha(pwsh)),manifest=str(manifest),manifest_sha256=MATRIX.sha(manifest),project=str(self.project),editor=dict(path=str(self.engine),sha256=MATRIX.sha(self.engine)),seed=1,seeds=[1],repeat=1,modes=['local','listen','dedicated'],summaries=[str(self.data/'summary-deliberately-absent.json')])
        self.request_path = self.data/'request.json'

    def write_candidate(self):
        self.path.write_text(json.dumps(self.candidate,indent=2))
        self.descriptor = dict(path=str(self.path),sha256=MATRIX.sha(self.path))

    def call_wrapper(self,action='run',after=None,timed_out=False,cleanup_failure=False):
        self.request_path.write_text(json.dumps(self.request))
        class Child:
            pid=45678
            def __init__(this,*args,**kwargs):
                stream=kwargs.get('stdout') if 'stdout' in kwargs else args[3]
                stream.write(b'SYNTHETIC CONTROLLER RESPONSE; NO PRODUCT EXECUTED\n')
            def wait(this,timeout=None):
                if timed_out:raise MATRIX.subprocess.TimeoutExpired('recording controller',timeout)
                if after:after()
                return 0
            def finish(this,timeout):
                if cleanup_failure:raise OSError('injected cleanup failure')
                return dict(passed=True,remaining_pids=[],custody='recording-only')
            def close(this):
                if cleanup_failure:raise OSError('injected close failure')
        current=hasattr(MATRIX,'spawn_controller')
        if timed_out and not current and sys.platform!='win32':
            self.skipTest('Predecessor timeout uses fake PID; reproduce only Windows missing os.killpg, never signal on POSIX')
        spawn_target,spawn_name=(MATRIX,'spawn_controller') if current else (MATRIX.subprocess,'Popen')
        with mock.patch.object(spawn_target,spawn_name,side_effect=Child) as popen, mock.patch.object(sys,'argv',['matrix.py',action,'--root',str(self.root),'--request',str(self.request_path)]), contextlib.redirect_stdout(io.StringIO()):
            code=MATRIX.main()
        return code,popen

    def test_run_passes_exact_candidate_manifest_parameter(self):
        code,popen=self.call_wrapper();self.assertEqual(code,0);self.assertEqual(popen.call_count,1)
        params=json.loads((Path(self.request['data_root'])/'logs/run/unit-controller/parameters.json').read_text())
        self.assertEqual(params['CandidateManifestPath'],str(self.path))
        self.assertNotIn('ExpectedCandidateSha256',params)

    def test_qc_passes_reviewed_digest_without_reading_summary(self):
        # Producer closure may be archived: QC validates reviewed metadata and
        # summary evidence, not a freshly reexecuted physical producer.
        shutil.rmtree(self.project);self.engine.unlink();self.engine_file.unlink()
        code,_=self.call_wrapper('qc');self.assertEqual(code,0)
        params=json.loads((Path(self.request['data_root'])/'logs/qc/unit-controller/parameters.json').read_text())
        self.assertEqual(params['ExpectedCandidateSha256'],self.descriptor['sha256'])
        self.assertNotIn('CandidateManifestPath',params)

    def test_missing_descriptor_rejected_before_process(self):
        del self.request['candidate']
        with mock.patch.object(MATRIX.subprocess,'Popen') as process:
            with self.assertRaises((ValueError,KeyError)):
                self.call_wrapper()
            process.assert_not_called()

    def test_prelaunch_raw_manifest_mutation_rejected(self):
        self.path.write_bytes(self.path.read_bytes()+b'\n')
        with self.assertRaisesRegex(ValueError,'raw SHA256'):
            self.call_wrapper()

    def test_typed_schema_and_digest_rejections(self):
        for invalid in (True,1.0,'1',None):
            with self.subTest(schema=invalid):
                self.candidate['schema']=invalid;self.write_candidate()
                with self.assertRaisesRegex(ValueError,'schema'):
                    MATRIX.validate_candidate(self.descriptor)
        self.candidate['schema']=1;self.write_candidate()
        for digest in ('A'*64,'0'*63,1,None):
            with self.subTest(digest=digest),self.assertRaisesRegex(ValueError,'SHA256'):
                MATRIX.validate_candidate(dict(self.descriptor,sha256=digest))

    def test_platform_arch_mode_id_types_rejected(self):
        for key,value in [('platform','macos'),('platform','linux' if sys.platform=='win32' else 'windows'),('arch',True),('mode','Release'),('id','bad\nidentity'),('id',1)]:
            candidate=copy.deepcopy(self.candidate);candidate[key]=value;self.path.write_text(json.dumps(candidate));descriptor=dict(path=str(self.path),sha256=MATRIX.sha(self.path))
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                MATRIX.validate_candidate(descriptor)

    def test_relative_absolute_duplicate_and_unsafe_file_paths_rejected(self):
        with self.assertRaisesRegex(ValueError,'absolute'):
            MATRIX.validate_candidate(dict(self.descriptor,path='relative/candidate.json'))
        for name in ('/absolute','C:/drive','../escape','a//b','a/./b','a\\b',''):
            self.candidate['project']['files']=[dict(path=name,sha256='0'*64)];self.write_candidate()
            with self.subTest(path=name),self.assertRaisesRegex(ValueError,'relative file'):
                MATRIX.validate_candidate(self.descriptor)
        self.candidate['project']['files']=[dict(path='same',sha256='0'*64)]*2;self.write_candidate()
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            MATRIX.validate_candidate(self.descriptor)

    def test_run_checks_exact_engine_and_prepared_project(self):
        other=self.data/'other-editor';other.write_bytes(self.engine.read_bytes())
        with self.assertRaisesRegex(ValueError,'selected engine'):
            MATRIX.validate_candidate(self.descriptor,editor=other,physical=True)
        other_project=self.data/'other-project';other_project.mkdir()
        with self.assertRaisesRegex(ValueError,'prepared project'):
            MATRIX.validate_candidate(self.descriptor,project=other_project,physical=True)

    def test_immutable_engine_project_and_pck_bytes_rejected(self):
        for p in (self.engine,self.project_file,self.engine_file):
            original=p.read_bytes();p.write_bytes(b'CHANGED INPUT')
            with self.subTest(path=p.name),self.assertRaises(ValueError):
                MATRIX.validate_candidate(self.descriptor,physical=True)
            p.write_bytes(original)

    def test_post_terminal_manifest_mutation_rejects_success(self):
        code,_=self.call_wrapper(after=lambda:self.path.write_bytes(self.path.read_bytes()+b'\n'))
        self.assertEqual(code,125)

    def test_post_terminal_immutable_input_mutation_rejects_success(self):
        code,_=self.call_wrapper(after=lambda:self.project_file.write_bytes(b'CHANGED AFTER TERMINAL'))
        self.assertEqual(code,125)

    def test_nonblank_identity_matches_dotnet(self):
        for value in ('',' ', '\t','\u00a0','\u2003',' \t\u00a0\u2003'):
            self.candidate['id']=value;self.write_candidate()
            with self.subTest(id=repr(value)),self.assertRaisesRegex(ValueError,'identity'):
                MATRIX.validate_candidate(self.descriptor)
        for value in ('\x1c','\x1d','\x1e','\x1f','\u200b',' x '):
            self.candidate['id']=value;self.write_candidate()
            self.assertEqual(MATRIX.validate_candidate(self.descriptor)['id'],value)

    def test_empty_or_malformed_modes_rejected_before_launch(self):
        for modes in (None,[],True,'local',['LOCAL'],['local',None],['local','local']):
            self.request['modes']=modes
            with self.subTest(modes=modes),self.assertRaisesRegex(ValueError,'nonempty array'):
                self.call_wrapper()
        self.request.pop('modes')
        with self.assertRaisesRegex(ValueError,'nonempty array'):self.call_wrapper()

    def test_predecessor_windows_timeout_trace_is_reproduced_without_live_child(self):
        if hasattr(MATRIX,'spawn_controller') or sys.platform!='win32':
            self.skipTest('Predecessor-only Windows static child control')
        with self.assertRaisesRegex(AttributeError,'killpg'):
            self.call_wrapper(timed_out=True)
        receipt=Path(self.request['data_root'])/'logs/run/unit-controller/receipt.json'
        self.assertFalse(receipt.exists(),'Predecessor unexpectedly wrote a terminal receipt')

    def test_timeout_writes_bounded_terminal_receipt(self):
        code,_=self.call_wrapper(timed_out=True)
        self.assertEqual(code,124)
        receipt=json.loads((Path(self.request['data_root'])/'logs/run/unit-controller/receipt.json').read_text())
        self.assertTrue(receipt['timed_out']);self.assertEqual(receipt['exit'],124)
        self.assertTrue(receipt['cleanup']['passed'])

    def test_cleanup_error_still_writes_terminal_failure_receipt(self):
        code,_=self.call_wrapper(timed_out=True,cleanup_failure=True)
        self.assertEqual(code,126)
        receipt=json.loads((Path(self.request['data_root'])/'logs/run/unit-controller/receipt.json').read_text())
        self.assertEqual(receipt['exit'],126);self.assertEqual(receipt['pid'],45678)
        self.assertTrue(receipt['cleanup']['membership_unconfirmed'])
        self.assertEqual(len(receipt['cleanup']['cleanup_errors']),2)

    def test_optional_engine_files_are_additive(self):
        self.candidate['engine'].pop('files');self.write_candidate()
        self.assertEqual(MATRIX.validate_candidate(self.descriptor,physical=True)['sha256'],self.descriptor['sha256'])


if __name__=='__main__':unittest.main()
