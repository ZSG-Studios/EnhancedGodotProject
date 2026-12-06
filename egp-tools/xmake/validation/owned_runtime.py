"""Dedicated native-runtime custody; no lifecycle classifier or global process kills."""
import argparse
import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def linux_run(argv, timeout):
    # This dedicated launcher alone adopts its orphaned descendants.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0):
        raise OSError(ctypes.get_errno(), 'cannot establish runtime child subreaper')
    if not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal'):
        raise RuntimeError('Linux runtime custody requires pidfd support')
    root = subprocess.Popen(argv, start_new_session=True)
    started = time.monotonic()
    reason = None
    reaped = []
    def children():
        return [int(p) for p in Path(f'/proc/{os.getpid()}/task/{os.getpid()}/children').read_text().split()]
    def reap():
        for pid in children():
            if pid == root.pid:
                continue
            try:
                result = os.waitpid(pid, os.WNOHANG)
                if result[0]:
                    reaped.append(result[0])
            except ChildProcessError:
                pass
    def terminate():
        # Kill only a group with a currently owned member; never a stale PGID.
        members = children()
        group_owned = False
        for pid in members:
            try:
                group_owned = group_owned or os.getpgid(pid) == root.pid
            except ProcessLookupError:
                pass
        if group_owned:
            try:
                os.killpg(root.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        # Adopted descendants may have their own session. Pin each live identity.
        for pid in children():
            try:
                fd = os.pidfd_open(pid)
                try:
                    signal.pidfd_send_signal(fd, signal.SIGKILL)
                finally:
                    os.close(fd)
            except ProcessLookupError:
                pass
    try:
        while root.poll() is None:
            if timeout and time.monotonic() - started >= timeout:
                reason = 'timeout'
                break
            time.sleep(0.02)
        if reason is None:
            reap()
            if children():
                reason = 'descendants-after-root-exit'
    finally:
        if reason is not None or root.poll() is None or children():
            terminate()
        deadline = time.monotonic() + 10
        while True:
            root.poll()
            reap()
            if not children():
                break
            if time.monotonic() >= deadline:
                raise RuntimeError('owned Linux descendants did not terminate/reap')
            terminate()
            time.sleep(0.02)
    code = root.returncode
    return dict(root_pid=root.pid, root_exit=code, reason=reason, remaining_pids=children(),
                reaped_descendants=reaped, custody='linux-private-session-and-dedicated-subreaper',
                exit=124 if reason == 'timeout' else 125 if reason else (code if code >= 0 else 128-code))


def windows_run(argv, timeout):
    # Reuse the existing ABI/API declarations without changing resource policy.
    module_path = Path(__file__).resolve().parents[1] / 'remote/windows_resource.py'
    before = hashlib.sha256(module_path.read_bytes()).hexdigest()
    spec = importlib.util.spec_from_file_location('runtime_windows_resource', module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    api = module.Windows()
    C, W = module.C, module.W
    api.k.TerminateJobObject.argtypes = [W.HANDLE, W.UINT]
    api.k.TerminateJobObject.restype = W.BOOL
    api.k.TerminateProcess.argtypes = [W.HANDLE, W.UINT]
    api.k.TerminateProcess.restype = W.BOOL
    job = api.check(api.k.CreateJobObjectW(None, None))
    process = None
    reason = None
    code = W.DWORD()
    started = time.monotonic()
    try:
        limits = module.LIMIT()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE; no breakaway.
        api.check(api.k.SetInformationJobObject(job, 9, C.byref(limits), C.sizeof(limits)))
        if api.limits(job).BasicLimitInformation.LimitFlags != 0x2000:
            raise RuntimeError('runtime Job kill-on-close readback mismatch')
        si = module.STARTUP(); si.cb = C.sizeof(si); si.dwFlags = 0x100
        si.hStdInput = api.k.GetStdHandle(0xfffffff6)
        si.hStdOutput = api.k.GetStdHandle(0xfffffff5)
        si.hStdError = api.k.GetStdHandle(0xfffffff4)
        pi = module.PROCESS()
        line = C.create_unicode_buffer(subprocess.list2cmdline(argv))
        api.check(api.k.CreateProcessW(None, line, None, None, True, 0x08000004,
                                      None, None, C.byref(si), C.byref(pi)))
        process = pi
        try:
            api.check(api.k.AssignProcessToJobObject(job, pi.hProcess))
            if not api.member(pi.hProcess, job):
                raise RuntimeError('runtime child not assigned before resume')
            if api.k.ResumeThread(pi.hThread) == 0xffffffff:
                api.check(False)
        except BaseException:
            api.check(api.k.TerminateProcess(pi.hProcess, 126))
            api.k.WaitForSingleObject(pi.hProcess, 10000)
            raise
        finally:
            api.k.CloseHandle(pi.hThread)
        while True:
            wait = api.k.WaitForSingleObject(pi.hProcess, 20)
            if wait == 0:
                break
            if wait != 258:
                raise RuntimeError('runtime root wait failed')
            if timeout and time.monotonic() - started >= timeout:
                reason = 'timeout'
                break
        api.check(api.k.GetExitCodeProcess(pi.hProcess, C.byref(code)))
        if reason is None:
            # Job membership may briefly outlive the root (e.g. console teardown).
            # Give every owned member the same bounded natural drain; no name bypass.
            settle_deadline = time.monotonic() + 1.0
            if timeout:
                settle_deadline = min(settle_deadline, started + timeout)
            while any(pid != pi.dwProcessId for pid in api.process_ids(job)):
                if time.monotonic() >= settle_deadline:
                    reason = 'descendants-after-root-exit'
                    break
                time.sleep(0.02)
        if reason:
            api.check(api.k.TerminateJobObject(job, 124 if reason == 'timeout' else 125))
        deadline = time.monotonic() + 10
        while api.process_ids(job):
            if time.monotonic() >= deadline:
                raise RuntimeError('owned runtime Job did not drain')
            time.sleep(0.02)
        # Job accounting can reach zero before the retained root HANDLE signals.
        # Both observations are required; wait within this same cleanup deadline.
        root_wait_ms = max(0, int((deadline - time.monotonic()) * 1000))
        if api.k.WaitForSingleObject(pi.hProcess, root_wait_ms) != 0:
            raise RuntimeError('owned runtime root did not signal before cleanup deadline')
        api.check(api.k.GetExitCodeProcess(pi.hProcess, C.byref(code)))
        if hashlib.sha256(module_path.read_bytes()).hexdigest() != before:
            raise RuntimeError('runtime Windows custody helper changed')
        return dict(root_pid=pi.dwProcessId, root_exit=code.value, reason=reason, remaining_pids=[],
                    custody='windows-suspended-before-private-kill-on-close-job',
                    windows_helper_sha256=before,
                    exit=124 if reason == 'timeout' else 125 if reason else code.value)
    finally:
        # Closing only this handle kills its still-owned members on every failure.
        api.k.CloseHandle(job)
        if process:
            api.k.CloseHandle(process.hProcess)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--timeout-seconds', type=int, default=0)
    p.add_argument('--receipt', type=Path, required=True)
    p.add_argument('command', nargs=argparse.REMAINDER)
    a = p.parse_args()
    if not 0 <= a.timeout_seconds <= 2147483 or not a.command or a.command[0] != '--' or len(a.command) < 2:
        p.error('require valid timeout and -- native-command arguments')
    before = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    # Fail before launch on evidence collision; exactly one writer owns this file.
    with a.receipt.open('x') as handle:
        json.dump(dict(state='WORKING', launcher_pid=os.getpid()), handle)
    try:
        if sys.platform == 'win32':
            result = windows_run(a.command[1:], a.timeout_seconds)
        elif sys.platform.startswith('linux'):
            result = linux_run(a.command[1:], a.timeout_seconds)
        else:
            raise RuntimeError('strict runtime custody requires qualified Linux or Windows host')
        result.update(state='DONE', command=a.command[1:], timeout_seconds=a.timeout_seconds,
                      launcher_sha256=before, source_stable=before == hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        if not result['source_stable']:
            result['exit'] = 126
    except BaseException as error:
        result = dict(state='FAILED', exit=126, error=str(error), launcher_sha256=before)
    a.receipt.write_text(json.dumps(result, indent=2)+'\n')
    return result['exit']


if __name__ == '__main__':
    sys.exit(main())
