"""Socket-free, per-run Windows build memory admission and Job Object supervisor."""
import argparse
import contextlib
import ctypes as C
from ctypes import wintypes as W
import json
import mmap
import os
from pathlib import Path
import subprocess
import sys
import time

GIB = 1024 ** 3
MIB = 1024 ** 2


def budget(total, available, commit_available=None):
    reserve = max(2 * GIB, (total + 9) // 10)
    cap = max(0, available - reserve)
    if commit_available is not None:
        cap = min(cap, max(0, commit_available - reserve))
    return reserve, cap // mmap.PAGESIZE * mmap.PAGESIZE


def admission(state, cap, kind):
    """Account for not-yet-resident reservations as well as measured trees."""
    estimate = max(state['estimates'][kind], state['peaks'].get(kind, 0) * 5 // 4)
    pending = sum(max(0, v['reservation'] - v['usage']) for v in state['active'].values())
    used = max(sum(v['usage'] for v in state['active'].values()), state.get('tree_usage', 0))
    room = min(cap, max(0, state['limit'] - used)) - pending
    return estimate, estimate <= room


class IO(C.Structure):
    _fields_ = [(x, C.c_ulonglong) for x in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class BASIC(C.Structure):
    _fields_ = [('PerProcessUserTimeLimit', C.c_longlong), ('PerJobUserTimeLimit', C.c_longlong), ('LimitFlags', W.DWORD), ('MinimumWorkingSetSize', C.c_size_t), ('MaximumWorkingSetSize', C.c_size_t), ('ActiveProcessLimit', W.DWORD), ('Affinity', C.c_size_t), ('PriorityClass', W.DWORD), ('SchedulingClass', W.DWORD)]


class LIMIT(C.Structure):
    _fields_ = [('BasicLimitInformation', BASIC), ('IoInfo', IO), ('ProcessMemoryLimit', C.c_size_t), ('JobMemoryLimit', C.c_size_t), ('PeakProcessMemoryUsed', C.c_size_t), ('PeakJobMemoryUsed', C.c_size_t)]


class MEMORY(C.Structure):
    _fields_ = [('dwLength', W.DWORD), ('dwMemoryLoad', W.DWORD)] + [(x, C.c_ulonglong) for x in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile', 'ullTotalVirtual', 'ullAvailVirtual', 'ullAvailExtendedVirtual')]


class STARTUP(C.Structure):
    _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR), ('lpTitle', W.LPWSTR)] + [(x, W.DWORD) for x in ('dwX', 'dwY', 'dwXSize', 'dwYSize', 'dwXCountChars', 'dwYCountChars', 'dwFillAttribute', 'dwFlags')] + [('wShowWindow', W.WORD), ('cbReserved2', W.WORD), ('lpReserved2', C.c_void_p), ('hStdInput', W.HANDLE), ('hStdOutput', W.HANDLE), ('hStdError', W.HANDLE)]


class PROCESS(C.Structure):
    _fields_ = [('hProcess', W.HANDLE), ('hThread', W.HANDLE), ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]


class COUNTERS(C.Structure):
    _fields_ = [('cb', W.DWORD), ('PageFaultCount', W.DWORD)] + [(x, C.c_size_t) for x in ('PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage', 'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]


class JOB_MEMORY(C.Structure):
    _fields_ = [('JobMemory', C.c_ulonglong), ('PeakJobMemoryUsage', C.c_ulonglong)]


class Windows:
    def __init__(self):
        if sys.platform != 'win32':
            raise RuntimeError('unsupported: Windows Job Objects require Windows')
        self.k = C.WinDLL('kernel32', use_last_error=True)
        signatures = {
            'GetStdHandle': ([W.DWORD], W.HANDLE),
            'CreateJobObjectW': ([C.c_void_p, W.LPCWSTR], W.HANDLE),
            'SetInformationJobObject': ([W.HANDLE, C.c_int, C.c_void_p, W.DWORD], W.BOOL),
            'QueryInformationJobObject': ([W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.c_void_p], W.BOOL),
            'GlobalMemoryStatusEx': ([C.c_void_p], W.BOOL),
            'CreateProcessW': ([W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD, C.c_void_p, W.LPCWSTR, C.c_void_p, C.c_void_p], W.BOOL),
            'AssignProcessToJobObject': ([W.HANDLE, W.HANDLE], W.BOOL),
            'ResumeThread': ([W.HANDLE], W.DWORD),
            'WaitForSingleObject': ([W.HANDLE, W.DWORD], W.DWORD),
            'GetExitCodeProcess': ([W.HANDLE, C.c_void_p], W.BOOL),
            'CloseHandle': ([W.HANDLE], W.BOOL),
            'IsProcessInJob': ([W.HANDLE, W.HANDLE, C.c_void_p], W.BOOL),
            'GetCurrentProcess': ([], W.HANDLE),
            'OpenProcess': ([W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
            'K32GetProcessMemoryInfo': ([W.HANDLE, C.c_void_p, W.DWORD], W.BOOL),
        }
        for name, (args, result) in signatures.items():
            fn = getattr(self.k, name)
            fn.argtypes, fn.restype = args, result

    def check(self, result):
        if not result:
            raise OSError(C.get_last_error(), 'unsupported/resource API failure; child not resumed')
        return result

    def memory(self):
        m = MEMORY(); m.dwLength = C.sizeof(m)
        self.check(self.k.GlobalMemoryStatusEx(C.byref(m)))
        return m.ullTotalPhys, m.ullAvailPhys, m.ullAvailPageFile

    def limits(self, job):
        limits = LIMIT()
        self.check(self.k.QueryInformationJobObject(job, 9, C.byref(limits), C.sizeof(limits), None))
        return limits

    def current_commit(self, job):
        usage = JOB_MEMORY()
        self.check(self.k.QueryInformationJobObject(job, 28, C.byref(usage), C.sizeof(usage), None))
        return usage.JobMemory

    def member(self, process, job):
        value = W.BOOL()
        self.check(self.k.IsProcessInJob(process, job, C.byref(value)))
        return bool(value.value)

    def job(self, cap):
        job = self.check(self.k.CreateJobObjectW(None, None))
        limits = LIMIT()
        limits.BasicLimitInformation.LimitFlags = 0x200  # JOB_OBJECT_LIMIT_JOB_MEMORY; no kill-on-close
        limits.JobMemoryLimit = cap
        self.check(self.k.SetInformationJobObject(job, 9, C.byref(limits), C.sizeof(limits)))
        actual = self.limits(job)
        if not actual.BasicLimitInformation.LimitFlags & 0x200 or actual.JobMemoryLimit != cap:
            raise RuntimeError('unsupported: Job Object memory cap readback mismatch')
        return job

    def spawn(self, job, command):
        si = STARTUP(); si.cb = C.sizeof(si)
        si.dwFlags = 0x100  # STARTF_USESTDHANDLES; preserve compiler pipes
        si.hStdInput = self.k.GetStdHandle(0xfffffff6)
        si.hStdOutput = self.k.GetStdHandle(0xfffffff5)
        si.hStdError = self.k.GetStdHandle(0xfffffff4)
        pi = PROCESS()
        line = C.create_unicode_buffer(subprocess.list2cmdline(command))
        self.check(self.k.CreateProcessW(None, line, None, None, True, 4, None, None, C.byref(si), C.byref(pi)))
        # Failure preserves this owned process suspended, reports PID, never resumes uncapped.
        try:
            self.check(self.k.AssignProcessToJobObject(job, pi.hProcess))
            verified = self.limits(job)
            member = W.BOOL()
            self.check(self.k.IsProcessInJob(pi.hProcess, job, C.byref(member)))
            if not member.value or not verified.BasicLimitInformation.LimitFlags & 0x200 or not verified.JobMemoryLimit:
                raise RuntimeError('unsupported: child membership/hard cap verification failed')
            if self.k.ResumeThread(pi.hThread) == 0xffffffff:
                self.check(False)
        except BaseException as exc:
            raise RuntimeError(f'unsupported: PID {pi.dwProcessId} preserved suspended: {exc}') from exc
        finally:
            self.k.CloseHandle(pi.hThread)
        return pi

    def process_ids(self, job):
        # Job PID list includes all living descendants; resize on ERROR_MORE_DATA.
        count = 64
        while True:
            buf = C.create_string_buffer(8 + count * C.sizeof(C.c_size_t))
            if self.k.QueryInformationJobObject(job, 3, buf, len(buf), None):
                break
            if C.get_last_error() != 234:
                self.check(False)
            count *= 2
        n = W.DWORD.from_buffer(buf, 4).value
        ids = (C.c_size_t * n).from_buffer(buf, 8)
        return list(ids)

    def sample(self, job, strict=False):
        ids = self.process_ids(job)
        rss = private = 0
        for pid in ids:
            p = self.k.OpenProcess(0x1000 | 0x10, False, pid)
            if not p:
                if strict:
                    self.check(False)
                continue  # exited between enumeration and open
            try:
                if strict and not self.member(p, job):
                    raise RuntimeError('owned Job member changed during measurement')
                counters = COUNTERS(); counters.cb = C.sizeof(counters)
                if self.k.K32GetProcessMemoryInfo(p, C.byref(counters), C.sizeof(counters)):
                    rss += counters.WorkingSetSize
                    private += counters.PrivateUsage
                elif strict:
                    self.check(False)
            finally:
                self.k.CloseHandle(p)
        return len(ids), rss, private


def replace_state(source, destination, attempts=50):
    """Windows readers/antivirus may briefly deny delete-sharing; keep the pool lock."""
    for attempt in range(attempts):
        try:
            os.replace(source, destination)
            return attempt
        except PermissionError as error:
            if getattr(error, 'winerror', 5) not in (5, 32, 33) or attempt + 1 == attempts:
                raise
            time.sleep(.02)


@contextlib.contextmanager
def locked(run):
    import msvcrt
    with (run / 'admission.lock').open('a+b') as handle:
        handle.seek(0); handle.write(b'0'); handle.flush(); handle.seek(0)
        while True:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(.05)
        try:
            state = json.loads((run / 'state.json').read_text())
            yield state
            tmp = run / f'state-{os.getpid()}.tmp'
            tmp.write_text(json.dumps(state, indent=2))
            retries = replace_state(tmp, run / 'state.json')
            if retries:
                with (run / 'sharing-retries.jsonl').open('a') as log:
                    log.write(json.dumps(dict(pid=os.getpid(), retries=retries, time=time.time())) + '\n')
        finally:
            handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def terminal(root_status, live_count, top):
    """A compiler completes at its root; the aggregate supervisor keeps descendants."""
    return root_status == 0 and (not top or live_count == 0)


def refresh_cap(api, job, process, state):
    """Supervisor-only, called under admission.lock with its original handles.

    Refuse all enclosing jobs: their complete ancestor chain is not inspectable
    through this interface. Never infer current commit from a peak or RSS.
    """
    if state['active'] or not state.get('ready') or state.get('supervisor') != os.getpid() or not state.get('waiting'):
        return False
    try:
        if api.member(api.k.GetCurrentProcess(), None):
            return False
        if not api.member(process, job):
            raise RuntimeError('owned scheduler membership lost')
        before = api.limits(job)
        flags = before.BasicLimitInformation.LimitFlags
        if flags != 0x200 or before.JobMemoryLimit != state['limit']:
            raise RuntimeError('owned Job cap/flags predecessor mismatch')
        _, rss, private = api.sample(job, strict=True)
        used = max(rss, private)
        # No active reservations: raise only enough for a waiting kind.
        estimate = min(max(state['estimates'][k], state['peaks'].get(k, 0) * 5 // 4)
                       for k in state['waiting'].values())
        candidate = (used + estimate + mmap.PAGESIZE - 1) // mmap.PAGESIZE * mmap.PAGESIZE
        if candidate <= state['limit']:
            return False
        current = api.current_commit(job)
        reserve, headroom = budget(*api.memory())
        if reserve != state['reserve'] or estimate > headroom or candidate > current + headroom:
            return False
    except Exception as error:
        state['cap_refresh_blocked'] = str(error)
        return False  # unsupported measurement leaves both caps untouched
    desired = LIMIT.from_buffer_copy(before)
    desired.JobMemoryLimit = candidate
    try:
        api.check(api.k.SetInformationJobObject(job, 9, C.byref(desired), C.sizeof(desired)))
        after = api.limits(job)
        # Peak fields are observations, not writable limits; they may advance.
        for name in ('BasicLimitInformation', 'IoInfo', 'ProcessMemoryLimit', 'JobMemoryLimit'):
            left, right = getattr(desired, name), getattr(after, name)
            mismatch = bytes(left) != bytes(right) if isinstance(left, C.Structure) else left != right
            if mismatch:
                raise RuntimeError('owned Job full limit readback mismatch: ' + name)
    except Exception as error:
        # Kernel/filesystem updates are not atomic. Prevent admissions, retain
        # supervision and the original handle; never attempt blind rollback.
        state['ready'] = False
        state['cap_refresh_error'] = str(error)
        return False
    state['limit'] = candidate
    state['tree_usage'] = used
    state.setdefault('cap_refreshes', []).append(dict(previous=before.JobMemoryLimit,
        limit=candidate, current_commit=current, headroom=headroom, reserve=reserve,
        tree_usage=used, estimate=estimate, flags=flags, supervisor=os.getpid()))
    return True


def reserve_tool(api, run, kind, key):
    while True:
        with locked(run) as s:
            if not s.get('ready'):
                raise RuntimeError('supervisor not ready: launch scheduler through top')
            reserve, cap = budget(*api.memory())
            _, parent_rss, parent_commit = api.sample(None)
            s['tree_usage'] = max(parent_rss, parent_commit)
            estimate, fits = admission(s, cap, kind)
            if fits:
                # Own a nested capped tree before any compiler can run.
                job = api.job(s['limit'])
                s.setdefault('waiting', {}).pop(key, None)
                s['active'][key] = dict(reservation=estimate, usage=0, kind=kind)
                s['max_concurrency'] = max(s['max_concurrency'], len(s['active']))
                s['last_available_cap'] = cap
                return job
            s.setdefault('waiting', {})[key] = kind
        time.sleep(.2)


def execute(api, run, kind, command, top=False):
    key = str(os.getpid())
    if not top and os.environ.get('EGP_WINDOWS_RESOURCE_ACTIVE'):
        return subprocess.call(command)  # already contained/admitted by its tool parent
    if top:
        with locked(run) as s:
            if s.get('supervisor'):
                raise RuntimeError('run already has a supervisor; use a fresh run directory')
            reserve, cap = budget(*api.memory())
            if cap <= 0:
                raise RuntimeError('no available memory above host reserve')
            # Enclosing container/job may impose a smaller hard cap.
            inside = W.BOOL()
            api.check(api.k.IsProcessInJob(api.k.GetCurrentProcess(), None, C.byref(inside)))
            if inside.value:
                inherited = api.limits(None)
                if inherited.BasicLimitInformation.LimitFlags & 0x200:
                    cap = min(cap, max(0, inherited.JobMemoryLimit - inherited.PeakJobMemoryUsed))
            cap = cap // mmap.PAGESIZE * mmap.PAGESIZE
            if cap <= 0:
                raise RuntimeError('enclosing Job Object has no available memory budget')
            s.update(limit=cap, reserve=reserve, supervisor=os.getpid())
        job = api.job(cap)
    else:
        job = reserve_tool(api, run, kind, key)
    old = os.environ.get('EGP_WINDOWS_RESOURCE_ACTIVE')
    if not top:
        os.environ['EGP_WINDOWS_RESOURCE_ACTIVE'] = key
    try:
        if top:
            with locked(run) as s:
                s['ready'] = True
        if not top:
            while True:
                with locked(run) as s:
                    _, launch_cap = budget(*api.memory())
                    retry = launch_cap < s['active'][key]['reservation']
                    if retry:
                        del s['active'][key]
                        s['admission_rechecks'] = s.get('admission_rechecks', 0) + 1
                if not retry:
                    break
                api.k.CloseHandle(job)  # empty job: no compiler was started
                time.sleep(.2)
                job = reserve_tool(api, run, kind, key)
        pi = api.spawn(job, command)
        peak_rss = peak_commit = 0
        while True:
            count, rss, commit = api.sample(job)
            peak_rss, peak_commit = max(peak_rss, rss), max(peak_commit, commit)
            with locked(run) as s:
                if not top:
                    s['active'][key]['usage'] = max(rss, commit)
                else:
                    s['tree_usage'] = max(rss, commit)
                    s['peak_tree_rss'] = max(s.get('peak_tree_rss', 0), rss)
                    s['peak_tree_commit'] = max(s.get('peak_tree_commit', 0), commit)
                    refresh_cap(api, job, pi.hProcess, s)
            status = api.k.WaitForSingleObject(pi.hProcess, 0)
            if terminal(status, count, top):
                break
            if status == 0xffffffff:
                api.check(False)
            time.sleep(.1)
        code = W.DWORD()
        api.check(api.k.GetExitCodeProcess(pi.hProcess, C.byref(code)))
        with locked(run) as s:
            if not top:
                del s['active'][key]
                s['peaks'][kind] = max(s['peaks'].get(kind, 0), peak_rss, peak_commit)
            else:
                s['ready'] = False
            row = dict(pid=pi.dwProcessId, command=command, kind='top' if top else kind, exit=code.value, peak_rss=peak_rss, peak_commit=peak_commit, verified_job_cap=api.limits(job).JobMemoryLimit,
                       remaining_descendant_pids=api.process_ids(job), descendant_custody='aggregate supervisor JobObject retains cap and ownership until descendants terminate')
            directory = run / 'receipts'; directory.mkdir(exist_ok=True)
            receipt = directory / (key + '-' + str(time.time_ns()) + '.json'); receipt.write_text(json.dumps(row, indent=2))
            compact = {k: v for k, v in row.items() if k != 'command'}
            compact['receipt'] = str(receipt)
            s['receipts'].append(compact)
        api.k.CloseHandle(pi.hProcess)
        return code.value
    finally:
        if old is None:
            os.environ.pop('EGP_WINDOWS_RESOURCE_ACTIVE', None)
        else:
            os.environ['EGP_WINDOWS_RESOURCE_ACTIVE'] = old
        api.k.CloseHandle(job)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['init', 'top', 'exec', 'finish'])
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--kind', choices=['compiler', 'link'], default='compiler')
    p.add_argument('--compiler-mib', type=int, default=512)
    p.add_argument('--link-mib', type=int, default=1024)
    args, command = p.parse_known_args()
    if command[:1] == ['--']:
        command = command[1:]
    if args.action != 'finish':
        raise ValueError('Legacy capped Windows scheduler is retired; use egp-server xmake --platform windows -- <xmake argv>; preserve existing runs with their original frozen controller')
    if args.action == 'init':
        if min(args.compiler_mib, args.link_mib) <= 0:
            p.error('estimates must be positive')
        args.run.mkdir(parents=True, exist_ok=False)
        (args.run / 'state.json').write_text(json.dumps(dict(estimates={'compiler': args.compiler_mib * MIB, 'link': args.link_mib * MIB}, peaks={}, active={}, receipts=[], max_concurrency=0, limit=0)))
        return 0
    if args.action == 'finish':
        s = json.loads((args.run / 'state.json').read_text())
        if s['active'] or s.get('ready'):
            raise RuntimeError('run still active or interrupted; preserve ownership and inspect state')
        print(json.dumps(s, indent=2))
        return 0
    if not command:
        p.error('command required after --')
    return execute(Windows(), args.run, args.kind, command, args.action == 'top')


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print(f'windows_resource: {error}', file=sys.stderr)
        sys.exit(125)
