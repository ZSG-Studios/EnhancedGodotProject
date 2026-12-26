"""Actual registry CLI controls; explicit dev-server scratch required, no product build."""
import argparse
import hashlib
import json
import os
import signal
import time
from pathlib import Path
import subprocess
import sys
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_identity

OPTIONS = None


def ensure_ctrl_break():
    """Windows delivers Ctrl+Break through a console that sender and receiver share. A build container or a
    service can start this run without a usable one, so try it on a throwaway child and, if that fails,
    replace the console before the controller starts and inherits it."""
    def deliver():
        child = subprocess.Popen([sys.executable, '-c', "import time; print('up', flush=True); time.sleep(30)"],
                                 stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            child.stdout.readline()
            child.send_signal(signal.CTRL_BREAK_EVENT)
            child.wait(timeout=10)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()

    try:
        deliver()
    except (OSError, subprocess.TimeoutExpired):
        import ctypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel32.FreeConsole()
        if not kernel32.AllocConsole():
            raise OSError(ctypes.get_last_error(), 'No console to deliver Ctrl+Break through')
        deliver()



class GitBindingContracts(unittest.TestCase):
    """Inert selected-lookup checks; no tool, host or registry case launch."""
    def setUp(self):
        import run_quality_registry
        from unittest import mock
        import tempfile
        self.api = run_quality_registry
        self.mock = mock
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.git = self.base / 'git-fixture'
        self.git.write_bytes(b'inert executable identity, never launched')
        self.entry = dict(requirements=dict(tools=['python', 'git']))
        self.tools = dict(git=str(self.git))
        self.environment = dict(PATH=str(self.base))

    def test_default_selector_does_not_lookup_or_change_environment(self):
        original = dict(self.environment)
        entry = dict(requirements=dict(tools=['python']))
        with self.mock.patch.object(self.api.shutil, 'which') as lookup:
            self.assertIsNone(self.api.git_binding(entry, {}, self.environment))
            lookup.assert_not_called()
        self.assertEqual(self.environment, original)

    def test_exact_explicit_lookup_is_recorded_without_launch(self):
        with self.mock.patch.object(self.api.shutil, 'which', return_value=str(self.git)) as lookup:
            result = self.api.git_binding(self.entry, self.tools, self.environment)
            self.assertEqual(result['path'], str(self.git))
            self.assertEqual(result['lookup'], str(self.git))
            lookup.assert_called_once_with('git', path=str(self.base))

    def test_absent_relative_or_other_lookup_refused(self):
        for result in (None, 'git', str(self.base / 'different')):
            with self.subTest(result=result), self.mock.patch.object(self.api.shutil, 'which', return_value=result), self.assertRaises(ValueError):
                self.api.git_binding(self.entry, self.tools, self.environment)
        for tool in ({}, dict(git='git')):
            with self.subTest(tool=tool), self.assertRaises(ValueError):
                self.api.git_binding(self.entry, tool, self.environment)

    def test_empty_relative_or_implicit_path_refused(self):
        for path in (None, '', '.', str(self.base) + os.pathsep):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.api.git_binding(self.entry, self.tools, dict(PATH=path))

    def test_unused_git_mapping_refused(self):
        with self.assertRaises(ValueError):
            self.api.git_selection([dict(requirements=dict(tools=['python']))], self.tools)
        self.api.git_selection([self.entry], self.tools)
        self.api.git_selection([dict(requirements=dict(tools=['python']))], {})

    def test_schema_allows_git_and_still_rejects_unknown_tool(self):
        entry = dict(id='fixture', owner='inert', kind='source-check', platforms=['linux','windows'],
                     argv=['{python}', '-B', '{source}/fixture.py'], inputs=['fixture.py'],
                     requirements=dict(tools=['python','git'], artifacts=[]), env={})
        file = self.base / 'registry.json'
        file.write_text(json.dumps(dict(schema=1, entries=[entry])))
        self.assertEqual(self.api.read_registry(file)['entries'][0]['requirements']['tools'], ['python','git'])
        entry['requirements']['tools'].append('unknown')
        file.write_text(json.dumps(dict(schema=1, entries=[entry])))
        with self.assertRaises(ValueError): self.api.read_registry(file)


class RegistryContracts(unittest.TestCase):
    def setUp(self):
        if OPTIONS is None:
            self.fail('prerequisites missing: run this file directly with --executor <frozen quality executor> and --scratch <absolute assigned server scratch>; these cases never skip')
        self.root = OPTIONS.scratch / ('case-' + uuid.uuid4().hex)
        self.root.mkdir(parents=True)
        self.output = self.root / '.egp-data/result'
        self.registry = self.root / 'registry.json'
        self.probe = self.root / 'probe.py'
        self.probe.write_text('''from pathlib import Path
import argparse,sys,time
p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--mode',default='pass');p.add_argument('--target');a=p.parse_args()
Path(a.output).mkdir(parents=True,exist_ok=True)
(Path(a.output)/'marker').write_text('actual process ran')
print('probe',a.mode)
if a.mode=='change':Path(a.target).write_text('changed by controlled fixture')
if a.mode=='delete':Path(a.target).unlink()
if a.mode=='wait':
    # Wait for the test to release it, not for a fixed time: a slow machine must not end it before the interrupt.
    for _ in range(3000):
        if Path(a.target).exists():break
        time.sleep(.02)
if a.mode=='fail':sys.exit(23)
''')
        self.entries = [self.entry('probe')]
        self.inputs = self.root / 'inputs.json'
        self.inputs.write_text('{}')
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        # Each case is its own small build home: the rule under test is the real one.
        self.host = self.root / 'host.json'
        self.write_host()

    def write_host(self, **changes):
        host = dict(schema=1, name='Registry-Contract', platform=host_identity.platform_name(), root=str(self.root), owner=host_identity.current_user())
        host.update(changes)
        self.host.write_text(json.dumps(host))

    def entry(self, name, mode='pass', target=None):
        argv = ['{python}', '-B', '{source}/probe.py', '--output', '{output}', '--mode', mode]
        if target:
            argv += ['--target', str(target)]
        return dict(id=name, owner='EGP-AUDIT-BUILD', kind='source-check', platforms=['linux','windows'],
                    argv=argv, inputs=['probe.py'], requirements=dict(tools=['python'], artifacts=[]), env={})

    def run_registry(self, expected=0, select='probe', plan=False, extra=None):
        self.registry.write_text(json.dumps(dict(schema=1, entries=self.entries)))
        command = [sys.executable, '-B', str(OPTIONS.executor), '--source-root', str(self.root),
                   '--registry', str(self.registry), '--output', str(self.output), '--select', select,
                   '--inputs', str(self.inputs), '--host', str(self.host)]
        if plan:
            command.append('--plan')
        command += extra or []
        child = subprocess.run(command, env=self.env, capture_output=True, text=True)
        (self.root / ('invocation-' + uuid.uuid4().hex + '.json')).write_text(json.dumps(dict(command=command, exit=child.returncode, stdout=child.stdout, stderr=child.stderr), indent=2))
        self.assertEqual(child.returncode, expected, child.stdout + child.stderr)
        return json.loads((self.output / 'result.json').read_text()) if (self.output / 'result.json').is_file() else None

    def test_real_process_pass_and_no_shell_interpolation(self):
        self.entries[0]['argv'] += ['--target', 'literal-$(touch SHELL_SENTINEL);space']
        result = self.run_registry()
        self.assertEqual((result['state'], result['executed'], result['failed']), ('PASS', 1, 0))
        self.assertEqual((self.output/'probe/marker').read_text(), 'actual process ran')
        self.assertFalse((self.root/'SHELL_SENTINEL').exists())
        self.assertTrue(result['results'][0]['pid'])
        self.assertNotIn('test_count', result)

    def test_plan_executes_zero_children(self):
        result = self.run_registry(plan=True)
        self.assertEqual((result['state'], result['executed']), ('PLAN_ONLY', 0))
        self.assertFalse((self.output/'probe/marker').exists())

    def test_child_failure_propagates_and_independent_check_runs(self):
        self.entries = [self.entry('failed','fail'), self.entry('clean')]
        result = self.run_registry(expected=1, select='failed,clean')
        self.assertEqual((result['state'], result['executed'], result['failed']), ('FAIL', 2, 1))
        self.assertEqual([x['exit'] for x in result['results']], [23, 0])
        self.assertEqual([x['state'] for x in result['results']], ['FAIL','PASS'])

    def test_duplicate_and_unknown_selection_fail_before_output(self):
        for selection in ['missing','probe,probe','probe,']:
            self.assertIsNone(self.run_registry(expected=2, select=selection))
            self.assertFalse(self.output.exists())

    def test_malformed_registry_and_placeholder_rejected(self):
        for change in ['duplicate','placeholder','argv','kind','extra','env']:
            self.entries = [self.entry('probe')]
            if change=='duplicate':self.entries.append(self.entry('probe'))
            elif change=='placeholder':self.entries[0]['argv'].append('{undeclared}')
            elif change=='argv':self.entries[0]['argv']='shell string forbidden'
            elif change=='kind':self.entries[0]['kind']='automatic-build'
            elif change=='extra':self.entries[0]['expected_exit']=23
            else:self.entries[0]['env']={'BAD':'nul\x00value'}
            self.assertIsNone(self.run_registry(expected=2))

    def test_optional_notes_accepted_and_malformed_notes_rejected(self):
        self.entries[0]['notes']=['Counts differ by platform for a written reason.']
        self.assertEqual(self.run_registry()['executed'],1)
        for bad in ('one string',[''],[1],{'a':'b'}):
            self.entries[0]['notes']=bad
            self.output=self.root/'.egp-data'/('result-'+uuid.uuid4().hex)
            self.assertIsNone(self.run_registry(expected=2))

    def test_wrong_host_or_platform_fails_not_skips(self):
        self.write_host(owner=host_identity.current_user()+'-someone-else')
        self.assertIsNone(self.run_registry(expected=2))
        self.write_host(platform='windows' if os.name!='nt' else 'linux')
        self.assertIsNone(self.run_registry(expected=2))
        self.write_host(root=str(self.root/'.egp-data'))
        self.assertIsNone(self.run_registry(expected=2))
        self.host.unlink()
        self.assertIsNone(self.run_registry(expected=2))
        self.write_host()
        other='windows' if os.name!='nt' else 'linux'
        self.entries[0]['platforms']=[other]
        self.entries[0]['na']={host_identity.platform_name():'a written reason it cannot apply here'}
        self.assertIsNone(self.run_registry(expected=2))

    def test_left_out_platform_needs_its_reason(self):
        this, other = host_identity.platform_name(), ('windows' if os.name!='nt' else 'linux')
        self.entries.append(dict(self.entry('elsewhere'), platforms=[this], na={other:'no such compiler there'}))
        self.assertEqual(self.run_registry()['executed'],1)
        for na in (None, {}, {other:''}, {other:' '}, {other:'r', this:'r'}, {other:1}, 'reason'):
            elsewhere=dict(self.entry('elsewhere'), platforms=[this])
            if na is not None:elsewhere['na']=na
            self.entries=[self.entry('probe'), elsewhere]
            self.output=self.root/'.egp-data'/('result-'+uuid.uuid4().hex)
            self.assertIsNone(self.run_registry(expected=2))
        self.entries=[dict(self.entry('probe'), na={other:'not left out, so no reason belongs here'})]
        self.output=self.root/'.egp-data'/('result-'+uuid.uuid4().hex)
        self.assertIsNone(self.run_registry(expected=2))

    def test_host_rule_ignores_environment_and_child_receives_host_file(self):
        self.env.update(COMPUTERNAME='wrong-host',WSL_DISTRO_NAME='wrong-host',EGP_VALIDATION_WINDOWS_HOST='wrong-host',
                        EGP_VALIDATION_WSL_DISTRO='wrong-host',EGP_VALIDATION_WINDOWS_ROOT='Z:/nowhere',EGP_VALIDATION_LINUX_ROOT='/nowhere')
        self.entries[0]['argv']+=['--target','{host}']
        result=self.run_registry()
        self.assertEqual(result['results'][0]['argv'][-1],str(self.host.resolve()))
        self.assertEqual((result['host']['name'],result['host']['platform']),('Registry-Contract',host_identity.platform_name()))

    def test_missing_tool_and_artifact_fail_before_output(self):
        self.entries[0]['requirements']['tools'].append('cxx')
        self.assertIsNone(self.run_registry(expected=2))
        self.entries[0]['requirements']['tools']=['python']
        self.entries[0]['requirements']['artifacts']=['editor']
        self.assertIsNone(self.run_registry(expected=2))

    def test_missing_source_and_escaped_output_rejected(self):
        self.entries[0]['inputs']=['missing.py']
        self.assertIsNone(self.run_registry(expected=2))
        self.entries[0]['inputs']=['../escape']
        self.assertIsNone(self.run_registry(expected=2))
        self.entries[0]['inputs']=['probe.py']
        self.output=self.root/'outside-generated'
        self.assertIsNone(self.run_registry(expected=2))

    def test_existing_output_and_symlink_parent_preserved(self):
        self.output.mkdir(parents=True)
        sentinel=self.output/'sentinel';sentinel.write_text('preserve')
        self.run_registry(expected=2)
        self.assertEqual(sentinel.read_text(),'preserve')
        if os.name=='nt':
            return  # Windows symlink privilege is not assumed; Fedora covers link rejection.
        target=self.root/'.egp-data/physical';target.mkdir()
        alias=self.root/'.egp-data/linked';alias.symlink_to(target,target_is_directory=True)
        self.output=alias/'run'
        self.assertIsNone(self.run_registry(expected=2))
        self.assertFalse((target/'run').exists())

    def artifact(self, directory=False):
        path=self.root/'artifact'
        if directory:
            path.mkdir();(path/'payload').write_text('qualified')
            manifest=self.root/'artifact-manifest.json'
            manifest.write_text(json.dumps({'payload': hashlib.sha256(b'qualified').hexdigest()}))
            row=dict(path=str(path),manifest=str(manifest),sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
        else:
            path.write_text('qualified')
            row=dict(path=str(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        self.inputs.write_text(json.dumps({'artifacts':{'editor':row}}))
        self.entries[0]['requirements']['artifacts']=['editor']
        return path

    def test_artifact_hash_mismatch_rejected(self):
        self.artifact().write_text('changed before run')
        self.assertIsNone(self.run_registry(expected=2))

    def test_hyphenated_artifact_placeholder_uses_literal_path(self):
        path=self.artifact()
        inputs=json.loads(self.inputs.read_text())
        inputs['artifacts']['editor-files']=inputs['artifacts'].pop('editor')
        self.inputs.write_text(json.dumps(inputs))
        self.entries[0]['requirements']['artifacts']=['editor-files']
        self.entries[0]['argv']+=['--target','{artifact:editor-files}']
        result=self.run_registry()
        self.assertEqual(result['results'][0]['argv'][-1],str(path))

    def test_directory_artifact_positive_and_complete_manifest(self):
        self.artifact(directory=True)
        result=self.run_registry()
        self.assertEqual(result['state'],'PASS')
        self.output=self.root/'.egp-data/second'
        (self.root/'artifact/extra').write_text('unlisted')
        self.assertIsNone(self.run_registry(expected=2))

    def test_changed_artifact_fails_and_later_consumer_is_not_launched(self):
        artifact=self.artifact()
        self.entries[0]=self.entry('probe','change',artifact)
        self.entries[0]['requirements']['artifacts']=['editor']
        second=self.entry('consumer');second['requirements']['artifacts']=['editor'];self.entries.append(second)
        result=self.run_registry(expected=1,select='probe,consumer')
        self.assertEqual(result['executed'],1)
        self.assertEqual(result['failed'],2)
        self.assertFalse((self.output/'consumer/marker').exists())

    def test_tool_change_is_not_a_pass(self):
        tool=self.root/'declared-tool';tool.write_text('controlled tool bytes');tool.chmod(0o755)
        self.inputs.write_text(json.dumps({'tools':{'cxx':str(tool)}}))
        self.entries=[self.entry('probe','change',tool)]
        self.entries[0]['requirements']['tools'].append('cxx')
        result=self.run_registry(expected=1)
        self.assertEqual(result['results'][0]['state'],'FAIL')
        self.assertIn('tool:cxx',result['results'][0]['changed_inputs'])

    def test_deleted_registry_becomes_terminal_failure(self):
        self.entries=[self.entry('probe','delete',self.registry)]
        result=self.run_registry(expected=1)
        self.assertEqual(result['state'],'FAIL')
        self.assertEqual(result['results'][0]['state'],'FAIL')

    def test_changed_source_is_not_a_pass(self):
        self.entries=[self.entry('probe','change',self.probe)]
        result=self.run_registry(expected=1)
        self.assertIn('probe.py',result['results'][0]['changed_inputs'])

    def test_interrupted_controller_records_unknown_without_killing_child(self):
        release=self.root/'release-child'
        self.entries=[self.entry('probe','wait',release)]
        self.registry.write_text(json.dumps(dict(schema=1,entries=self.entries)))
        command=[sys.executable,'-B',str(OPTIONS.executor),'--source-root',str(self.root),
                 '--registry',str(self.registry),'--output',str(self.output),'--select','probe','--host',str(self.host)]
        log=self.root/'interruption.log'
        if os.name=='nt':ensure_ctrl_break()
        with log.open('w') as stream:
            # A child inherits an ignored SIGINT (a shell starts background jobs that way), and Python then never
            # raises KeyboardInterrupt. Give the controller default SIGINT handling, as an operator's shell would.
            if os.name=='nt':
                # Its own console process group, so the Ctrl+Break below reaches the controller and nothing else.
                controller=subprocess.Popen(command,env=self.env,stdout=stream,stderr=subprocess.STDOUT,
                                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            else:
                controller=subprocess.Popen(command,env=self.env,stdout=stream,stderr=subprocess.STDOUT,
                                            preexec_fn=lambda:signal.signal(signal.SIGINT,signal.SIG_DFL))
            started=None
            for _ in range(1500):
                result_path=self.output/'result.json'
                if result_path.is_file():
                    try:
                        current=json.loads(result_path.read_text())
                        if current['results'] and current['results'][0].get('pid'):
                            started=current['results'][0]['pid'];break
                    except (ValueError,KeyError):pass
                if controller.poll() is not None:break
                time.sleep(.02)
            self.assertIsNotNone(started,'controlled child never started')
            child=WindowsProcess(started) if os.name=='nt' else None
            try:
                controller.send_signal(signal.CTRL_BREAK_EVENT if os.name=='nt' else signal.SIGINT)
                try:
                    self.assertEqual(controller.wait(timeout=30),130)
                finally:
                    release.write_text('interrupt handled')
                if child:
                    # The owned dummy child ends by itself once released, with its own exit code 0: it was not stopped.
                    self.assertEqual(child.wait_exit(30),0,'owned dummy child did not reach its natural boundary')
            finally:
                if child:child.close()
        result=json.loads((self.output/'result.json').read_text())
        self.assertEqual(result['state'],'UNKNOWN')
        self.assertEqual(result['results'][0]['state'],'UNKNOWN')
        self.assertEqual(result['results'][0]['pid'],started)
        if os.name=='nt':return
        # The owned dummy child exits naturally once released; do not kill a process to fake cleanup.
        for _ in range(1500):
            stat=Path('/proc')/str(started)/'stat'
            try:
                if not stat.exists() or stat.read_text().rsplit(')',1)[1].split()[0]=='Z':break
            except FileNotFoundError:break
            time.sleep(.02)
        else:self.fail('owned dummy child did not reach its natural boundary')

    def test_spawn_failure_is_not_counted_as_execution(self):
        # POSIX refuses an executable text file without a #! line (ENOEXEC); Windows refuses a text file
        # named as a program (ERROR_BAD_EXE_FORMAT). Either way the process never starts.
        tool=self.root/('not-an-executable-format'+('.exe' if os.name=='nt' else ''));tool.write_text('unlaunchable');tool.chmod(0o755)
        self.inputs.write_text(json.dumps({'tools':{'cxx':str(tool)}}))
        self.entries[0]['requirements']['tools']=['cxx'];self.entries[0]['argv']=['{cxx}']
        result=self.run_registry(expected=1)
        self.assertEqual((result['executed'],result['failed']),(0,1))
        self.assertFalse(result['results'][0]['process_started'])


class WindowsProcess:
    """A handle to a running process by pid, opened before it can exit, to read how it ended."""
    def __init__(self,pid):
        import ctypes
        from ctypes import wintypes
        self.kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
        self.kernel32.OpenProcess.restype=wintypes.HANDLE
        self.kernel32.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
        self.kernel32.WaitForSingleObject.argtypes=(wintypes.HANDLE,wintypes.DWORD)
        self.kernel32.GetExitCodeProcess.argtypes=(wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD))
        self.kernel32.CloseHandle.argtypes=(wintypes.HANDLE,)
        self.DWORD=wintypes.DWORD
        # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        self.handle=self.kernel32.OpenProcess(0x00100000|0x1000,False,pid)
        if not self.handle:raise OSError(ctypes.get_last_error(),f'Cannot open process {pid}')
    def wait_exit(self,seconds):
        import ctypes
        if self.kernel32.WaitForSingleObject(self.handle,int(seconds*1000))!=0:return None
        code=self.DWORD()
        if not self.kernel32.GetExitCodeProcess(self.handle,ctypes.byref(code)):raise OSError(ctypes.get_last_error(),'GetExitCodeProcess failed')
        return code.value
    def close(self):
        self.kernel32.CloseHandle(self.handle)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executor',type=Path,required=True)
    parser.add_argument('--scratch',type=Path,required=True)
    OPTIONS,remaining=parser.parse_known_args()
    if not OPTIONS.scratch.is_absolute():parser.error('Absolute assigned server scratch required')
    OPTIONS.scratch.mkdir(parents=True,exist_ok=True)
    unittest.main(argv=[sys.argv[0],*remaining])
