#!/usr/bin/env python3
"""Start a child that can be stopped together with everything it started, on Linux and Windows.

A runner that enforces a timeout must stop the whole tree it launched and nothing else. The
platform adapter is how a tree is held: a new session and its process group on Linux, a job
object on Windows. Only the caller's own child tree is ever stopped; no global shutdown, no
name matching.

    child = process_group.start(argv, cwd=..., env=..., stdout=..., stderr=...)
    try:
        code = child.wait(timeout=180)
    except subprocess.TimeoutExpired:
        process_group.stop(child)
        code = child.wait()
"""
import os
import signal
import subprocess
import sys
import time

if os.name == 'nt':
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel32.TerminateJobObject.restype = wintypes.BOOL
    _kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)


def start(argv, **options):
    """Popen with the child placed in its own stoppable group. Returns the Popen object."""
    options.setdefault('stdin', subprocess.DEVNULL)
    if os.name != 'nt':
        return subprocess.Popen(argv, start_new_session=True, **options)
    flags = options.pop('creationflags', 0) | subprocess.CREATE_NEW_PROCESS_GROUP
    job = _kernel32.CreateJobObjectW(None, None)
    if not job:
        raise OSError(ctypes.get_last_error(), 'Job object could not be created')
    try:
        child = subprocess.Popen(argv, creationflags=flags, **options)
    except BaseException:
        _kernel32.CloseHandle(job)
        raise
    # Processes the child starts after this point belong to the job too.
    if not _kernel32.AssignProcessToJobObject(job, int(child._handle)):
        error = ctypes.get_last_error()
        child.kill()
        _kernel32.CloseHandle(job)
        raise OSError(error, 'Child could not be placed in its job object')
    child.egp_job = job
    return child


def stop(child):
    """Stop the child and everything it started. Safe to call when it has already ended."""
    if os.name != 'nt':
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return
    job = getattr(child, 'egp_job', None)
    if job:
        _kernel32.TerminateJobObject(job, 1)
    else:
        child.kill()


def release(child):
    """Give back the group's handle once the child has been waited for. Stops nothing."""
    job = getattr(child, 'egp_job', None)
    if job:
        _kernel32.CloseHandle(job)
        child.egp_job = None


def _alive(pid):
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        try:  # A stopped process that nobody has waited for is not running.
            with open('/proc/%d/stat' % pid) as stream:
                return stream.read().rsplit(')', 1)[1].split()[0] != 'Z'
        except OSError:
            return False
    handle = ctypes.WinDLL('kernel32').OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    code = wintypes.DWORD()
    ctypes.WinDLL('kernel32').GetExitCodeProcess(handle, ctypes.byref(code))
    ctypes.WinDLL('kernel32').CloseHandle(handle)
    return code.value == 259  # STILL_ACTIVE


def self_test():
    """A child starts a grandchild; stopping the group must end both. Prints one marker line."""
    grandchild = 'import time; time.sleep(120)'
    parent = ('import subprocess, sys, time\n'
              'g = subprocess.Popen([sys.executable, "-I", "-c", %r])\n'
              'print(g.pid, flush=True)\n'
              'time.sleep(120)\n') % grandchild
    child = start([sys.executable, '-I', '-c', parent], stdout=subprocess.PIPE, text=True)
    failures = []
    try:
        grand_pid = int(child.stdout.readline().strip())
        if not (_alive(child.pid) and _alive(grand_pid)):
            failures.append('tree not running before stop')
        try:
            child.wait(timeout=1)
            failures.append('child ended by itself')
        except subprocess.TimeoutExpired:
            stop(child)
            child.wait(timeout=20)
        for _ in range(50):
            if not _alive(grand_pid):
                break
            time.sleep(0.1)
        if _alive(child.pid):
            failures.append('child survived')
        if _alive(grand_pid):
            failures.append('grandchild survived')
        stop(child)  # Stopping an ended tree must be harmless.
    finally:
        try:
            child.kill()
        except OSError:
            pass
        release(child)
    quick = start([sys.executable, '-I', '-c', 'print("done")'], stdout=subprocess.PIPE, text=True)
    out = quick.communicate(timeout=30)[0].strip()
    release(quick)
    if quick.returncode != 0 or out != 'done':
        failures.append('ordinary child did not run to its end')
    print('PROCESS_GROUP_TEST %s (%s, 3 checks%s)' % ('PASS' if not failures else 'FAIL', 'windows' if os.name == 'nt' else 'posix',
                                                      '' if not failures else ': ' + '; '.join(failures)))
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(self_test())
