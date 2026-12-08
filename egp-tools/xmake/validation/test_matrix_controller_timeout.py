"""Native Windows disposable controller+descendant timeout, no Godot/build process.
Run only on dev-server: python -B test_matrix_controller_timeout.py --scratch OWNED
--module FROZEN_MATRIX. The test owns every created sleeper through cleanup.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest import mock

sys.dont_write_bytecode=True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scratch',type=Path,required=True)
    parser.add_argument('--module',type=Path,default=Path(__file__).with_name('matrix.py'))
    args=parser.parse_args()
    if sys.platform!='win32':raise RuntimeError('Actual Windows Job control requires native Windows dev-server')
    spec=importlib.util.spec_from_file_location('matrix_timeout_under_test',args.module)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    args.scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='matrix-timeout-',dir=args.scratch) as temp:
        root=Path(temp)
        sleeper=root/'sleeper.py';pidfile=root/'descendant.json'
        sleeper.write_text("import json,pathlib,subprocess,sys,time\np=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])\npathlib.Path(sys.argv[1]).write_text(json.dumps({'root':__import__('os').getpid(),'descendant':p.pid}))\ntime.sleep(60)\n")
        unrelated=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
        try:
            row={};started=time.monotonic();log=root/'controller.log'
            with log.open('wb') as stream:
                code=module.execute_controller([sys.executable,str(sleeper),str(pidfile)],root,dict(os.environ),stream,2,row,root/'running.json')
            elapsed=time.monotonic()-started
            if code!=124 or not row.get('timed_out') or not row.get('cleanup',{}).get('passed') or row['cleanup'].get('remaining_pids'):
                raise AssertionError(f'Owned timeout did not settle cleanly: code={code}, row={row}')
            if elapsed>16:raise AssertionError(f'Owned timeout cleanup exceeded bounded grace: {elapsed}')
            if not pidfile.is_file():raise AssertionError('Disposable descendant never started')
            pids=json.loads(pidfile.read_text())
            if unrelated.poll() is not None:raise AssertionError('Independent owned control process was affected')
            # Read-only checks of the two just-owned process identities. No PID
            # based kill, global process query or existing user process touched.
            import ctypes
            from ctypes import wintypes as W
            k=ctypes.WinDLL('kernel32',use_last_error=True)
            k.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD];k.OpenProcess.restype=W.HANDLE
            k.GetExitCodeProcess.argtypes=[W.HANDLE,ctypes.POINTER(W.DWORD)];k.GetExitCodeProcess.restype=W.BOOL
            k.CloseHandle.argtypes=[W.HANDLE];k.CloseHandle.restype=W.BOOL
            for pid in pids.values():
                handle=k.OpenProcess(0x1000,False,pid)
                if handle:
                    try:
                        status=W.DWORD()
                        if not k.GetExitCodeProcess(handle,ctypes.byref(status)):raise ctypes.WinError(ctypes.get_last_error())
                        if status.value==259:raise AssertionError(f'Owned disposable process still alive: {pid}')
                    finally:k.CloseHandle(handle)
            original_inheritance=module.os.set_handle_inheritable
            calls=0
            def restore_failure(handle,value):
                nonlocal calls
                calls+=1;original_inheritance(handle,value)
                if calls==2:raise OSError('injected stdout inheritance restoration failure')
            # This child remains suspended: restoration fails before assignment
            # and resume. Rollback must still know/terminate its exact handle.
            with (root/'restore-failure.log').open('wb') as stream:
                with mock.patch.object(module.os,'set_handle_inheritable',side_effect=restore_failure):
                    try:module.WindowsController([sys.executable,'-c','import time;time.sleep(60)'],root,dict(os.environ),stream)
                    except RuntimeError as error:rollback=getattr(error,'custody',{})
                    else:raise AssertionError('Injected pre-resume failure did not fail')
            if not rollback.get('root_pid') or rollback.get('remaining_pids') or rollback.get('cleanup_errors'):
                raise AssertionError(f'Pre-resume rollback lost process ownership: {rollback}')
            handle=k.OpenProcess(0x1000,False,rollback['root_pid'])
            if handle:
                try:
                    status=W.DWORD()
                    if not k.GetExitCodeProcess(handle,ctypes.byref(status)):raise ctypes.WinError(ctypes.get_last_error())
                    if status.value==259:raise AssertionError('Suspended rollback child survived')
                finally:k.CloseHandle(handle)
            result=dict(status='PASS',exit=code,seconds=elapsed,processes=pids,cleanup=row['cleanup'],pre_resume_rollback=rollback,unrelated_survived=True,scope='native Windows disposable Python controller+descendant and suspended rollback only; no product process')
            (args.scratch/'matrix-controller-timeout-result.json').write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps(result))
        finally:
            if unrelated.poll() is None:unrelated.terminate()
            unrelated.wait(timeout=5)


if __name__=='__main__':main()
