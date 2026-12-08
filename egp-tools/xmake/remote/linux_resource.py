#!/usr/bin/env python3
"""Broker-authorized Linux process/output ownership; stdlib only.

prepare --state DIR creates ownership state; no compiler wrappers or resource gates.
run --request FILE --permit WINDOWS_PATH --state DIR -- <immutable argv>
requires the live Windows broker; there is no unsigned/local-budget fallback.
Only Fedora runtime controls may qualify this helper; local source/AST checks
are not execution evidence. This controller never provisions a host or distro.
"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
import uuid

GIB = 1024 ** 3
MIB = 1024 ** 2
WORKROOT = Path('/srv/devbuild/egp')
REQUEST_ROOT = WORKROOT
DWP_ROOT = Path('/srv/devbuild/dwp')
BROKER_CONFIG = Path('/etc/egp-devbuild/windows-broker.json')
BROKER_SCRIPT = 'c:/devbuild/pipeline/server_run.py'
TOOLS = ('gcc', 'g++', 'clang', 'clang++', 'cc', 'c++', 'ld', 'ld.lld', 'ar', 'llvm-ar')
JOBS = 32


def require(value, message):
    if not value:
        raise ValueError(message)


def positive(value, name):
    require(type(value) is int and value > 0, name + ' must be a positive integer')
    return value


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def atomic(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp-' + uuid.uuid4().hex)
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


@contextlib.contextmanager
def locked(state):
    with (state / 'lock').open('a+') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def read(state):
    return json.loads((state / 'state.json').read_text())


def event(state, name, **facts):
    with (state / 'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(time=time.time(), event=name, pid=os.getpid(), **facts)) + '\n')


def contained(raw, parent=None):
    parent = REQUEST_ROOT if parent is None else parent
    path = Path(raw)
    require(path.is_absolute(), 'absolute ext4 workspace paths are required')
    path = path.resolve()
    require(path.is_relative_to(parent.resolve()), 'path escapes owner-bound root ' + str(parent) + ': ' + str(path))
    return path


def ext4(path):
    """Use the longest real mountpoint, rejecting drvfs/9p/NTFS/overlay paths."""
    path = Path(path).resolve()
    unescape = lambda value: re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), value)
    matches = []
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        before, separator, after = line.partition(' - ')
        if not separator:
            continue
        fields = before.split()
        mount = Path(unescape(fields[4]))
        if path == mount or path.is_relative_to(mount):
            tail = after.split()
            matches.append((len(mount.parts), {'path': str(path), 'mount': str(mount),
                                               'filesystem': tail[0], 'device': unescape(tail[1]),
                                               'mount_options': fields[5]}))
    require(matches, 'cannot identify filesystem for ' + str(path))
    facts = max(matches, key=lambda item: item[0])[1]
    require(facts['filesystem'] == 'ext4', 'build/source/cache/state must be ext4: ' + str(facts))
    return facts


def cgroup():
    rows = Path('/proc/self/cgroup').read_text().splitlines()
    paths = [line[3:] for line in rows if line.startswith('0::')]
    require(len(paths) == 1 and Path('/sys/fs/cgroup/cgroup.controllers').is_file(), 'cgroup v2 is mandatory')
    return Path('/sys/fs/cgroup') / paths[0].lstrip('/')


def proc_identity(pid):
    try:
        fields = Path('/proc', str(pid), 'stat').read_text().rsplit(')', 1)[1].split()
        return {'pid': int(pid), 'ppid': int(fields[1]), 'start_ticks': int(fields[19]),
                'rss': int(fields[21]) * os.sysconf('SC_PAGE_SIZE')}
    except (OSError, ValueError, IndexError):
        return None


def alive(pid, start):
    row = proc_identity(pid)
    return row is not None and row['start_ticks'] == start


def processes(pid):
    rows = {int(p.name): proc_identity(int(p.name)) for p in Path('/proc').iterdir() if p.name.isdigit()}
    rows = {p: row for p, row in rows.items() if row is not None}
    selected = {int(pid)}
    while True:
        added = {p for p, row in rows.items() if row['ppid'] in selected}
        if added <= selected:
            break
        selected |= added
    return {p: rows[p] for p in selected if p in rows}


def group_pids(group):
    found = set()
    if not group.exists():
        return found
    for file in [group / 'cgroup.procs', *group.glob('**/cgroup.procs')]:
        try:
            found.update(int(pid) for pid in file.read_text().split())
        except FileNotFoundError:
            pass
    return found


def linux_memory():
    values = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        name, _, value = line.partition(':')
        if name in ('MemTotal', 'MemAvailable', 'CommitLimit', 'Committed_AS'):
            values[name] = int(value.split()[0]) * 1024
    safety = 0  # Observation only; no reservation or admission gate.
    physical = max(0, values['MemAvailable'] - safety)
    commit = max(0, values['CommitLimit'] - values['Committed_AS'])
    overcommit = int(Path('/proc/sys/vm/overcommit_memory').read_text())
    # CommitLimit is a hard Linux ceiling only with strict overcommit. Windows commit is always broker-checked.
    room = min(physical, commit) if overcommit == 2 else physical
    ceilings = []
    current = cgroup()
    for directory in [current, *current.parents]:
        if not directory.is_relative_to(Path('/sys/fs/cgroup')):
            break
        limit = directory / 'memory.max'
        if limit.is_file():
            maximum = limit.read_text().strip()
            usage = int((directory / 'memory.current').read_text())
            stats = dict(line.split() for line in (directory / 'memory.stat').read_text().splitlines())
            reclaimable = min(usage, int(stats.get('inactive_file', '0')))
            ceilings.append({'cgroup': str(directory), 'memory.max': maximum, 'memory.current': usage,
                             'inactive_file': reclaimable})
            if maximum != 'max':
                room = min(room, max(0, int(maximum) - usage + reclaimable))
    return {'meminfo': values, 'overcommit_mode': overcommit, 'strict_commit_available': commit,
            'host_safety_bytes': safety, 'available_bytes': max(0, room),
            'cgroup_ceilings': ceilings}


def linux_facts(kind):
    require(sys.platform == 'linux', 'Linux execution only; no local/Windows fallback')
    group = cgroup()
    release = dict(line.split('=', 1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    require(release.get('ID', '').strip(chr(34)) == 'fedora' and
            release.get('VERSION_ID', '').strip(chr(34)) == '45', 'official Fedora45 execution required')
    require(os.environ.get('WSL_DISTRO_NAME') == 'DevBuild-Fedora-45', 'actual WSL distro identity mismatch')
    cpus = sorted(os.sched_getaffinity(0))
    quotas = []
    for directory in [group, *group.parents]:
        if not directory.is_relative_to(Path('/sys/fs/cgroup')):
            break
        file = directory / 'cpu.max'
        if file.is_file():
            maximum, period = file.read_text().split()
            quotas.append({'cgroup': str(directory), 'cpu.max': maximum + ' ' + period})
    if kind == 'compile':
        require(len(cpus) >= JOBS, 'compiler host must expose all 32 logical CPUs')
    return {'uname': list(os.uname()), 'affinity_cpus': cpus, 'logical_cpu_count': os.cpu_count(),
            'jobs': JOBS, 'cpu_quotas': quotas, 'cgroup': str(group),
            'os_release': Path('/etc/os-release').read_text(), 'memory': linux_memory()}


def load_request(path):
    global REQUEST_ROOT
    # Control-plane JSON may arrive on /mnt/c; heavy source/output/cache paths may not.
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    require(type(data) is dict and type(data.get('schema')) is int and data['schema'] == 1, 'request schema must be 1')
    require(data.get('platform') == 'linux', 'Windows products cannot run through Linux resource control')
    require(data.get('kind') in ('compile', 'headless'), 'request kind must be compile or headless')
    for field in ('owner', 'candidate'):
        require(isinstance(data.get(field), str) and data[field].strip(), 'missing request ' + field)
    project = 'DWP' if data['owner'].startswith('DWP-') else 'EGP'
    require(data.get('project', project) == project, 'explicit project differs from bound owner prefix')
    REQUEST_ROOT = DWP_ROOT if project == 'DWP' else WORKROOT
    argv = data.get('argv')
    require(isinstance(argv, list) and argv and all(isinstance(a, str) and a and '\0' not in a for a in argv),
            'immutable argv must be a nonempty string list')
    require('cap_bytes' not in data, 'new ownership-only requests must omit cap_bytes')
    require(re.fullmatch(r'[0-9a-f]{64}', data.get('source_receipt_sha256', '')), 'frozen source receipt SHA256 required')
    require(data.get('distro') == 'DevBuild-Fedora-45', 'only provisioned DevBuild-Fedora-45 may execute')
    linux = data.get('linux', {})
    require(linux.get('user') == 'devbuild' and linux.get('uid') == 1000, 'provisioned devbuild UID1000 required')
    for field in ('resource_helper_sha256', 'provisioning_receipt_sha256'):
        require(re.fullmatch(r'[0-9a-f]{64}', linux.get(field, '')), 'missing pinned linux.' + field)
    require(digest(Path(__file__).resolve()) == linux['resource_helper_sha256'], 'running Linux helper differs from submission')
    require(isinstance(linux.get('resource_helper'), str) and contained(linux['resource_helper'], WORKROOT), 'pinned helper path required')
    environment = data.get('environment', {})
    require(isinstance(environment, dict) and all(isinstance(k, str) and isinstance(v, str) and
            '=' not in k and '\0' not in k + v and not k.startswith(('EGP_SERVER_', 'EGP_LINUX_RESOURCE_', 'WSL_')) and k != 'WSLENV'
            for k, v in environment.items()), 'invalid/reserved request environment')
    require(data.get('jobs', JOBS) == JOBS, 'scheduler jobs32 required')
    for field in ('source', 'output'):
        require(contained(data[field]) != REQUEST_ROOT, 'project root itself is not an owned source/output')
    source, output = contained(data['source']), contained(data['output'])
    require(not source.is_relative_to(output) and not output.is_relative_to(source),
            'source and output must be separate non-overlapping ext4 roots')
    return data, hashlib.sha256(raw).hexdigest()


def windows_path(value, base=None):
    path = PureWindowsPath(value)
    require(path.is_absolute() and path.drive.lower() == 'c:' and '..' not in path.parts,
            'absolute C: broker control path required')
    if base is not None:
        require(path.is_relative_to(PureWindowsPath(base)), 'Windows control path escapes broker root')
    return path


def default_state(request, permit_path):
    # A mutable output is reused across configure/build/incremental runs, but a
    # state record belongs to one immutable request and broker run. Keep every
    # predecessor record intact; the output-wide writer flock still excludes
    # concurrent runs regardless of this per-run state location.
    permit = windows_path(permit_path, 'C:/DevBuild/pipeline/runs')
    require(permit.name == 'permit.json' and re.fullmatch(r'[0-9a-f]{32}', permit.parent.name),
            'exact broker run permit required for default state')
    return contained(request['output']) / '.linux-resource' / 'runs' / permit.parent.name


def interop_path(value):
    process = subprocess.run(['/usr/bin/wslpath', '-u', str(windows_path(value))],
                             capture_output=True, text=True, timeout=10, check=False)
    require(process.returncode == 0, 'wslpath failed: ' + process.stderr[-1000:])
    path = Path(process.stdout.strip())
    require(path.is_absolute(), 'wslpath did not return an absolute interop path')
    return path


def broker_config(path):
    path = Path(path).resolve()
    # Only bootstrap may install this trust anchor; WSLENV alone cannot name a fake verifier.
    for entry in [path, *path.parents]:
        info = entry.stat()
        require(info.st_uid == 0 and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH),
                'broker configuration and ancestors must be root-owned and not group/world writable')
    data = json.loads(path.read_text())
    require(data.get('schema') == 1, 'broker trust configuration schema must be 1')
    python_value = data['windows_python']
    if PureWindowsPath(python_value).is_absolute():
        executable = interop_path(python_value)
    else:
        executable = Path(python_value)
    require(executable.is_absolute() and executable.is_file() and executable.suffix.lower() == '.exe',
            'trusted Windows Python interop executable is missing')
    script = data['broker']
    normalized = script.replace('\\', '/').lower()
    versioned = 'c:/devbuild/pipeline/runs/broker-controls-source10-88f3b14a95/server_run.py'
    qualified = {versioned: '4b2fd6a34fefe036a27fda581aff5272064e2fb5b5458878d8408f1b9758e9db',
                 'c:/devbuild/pipeline/runs/broker-controls-source11-f07329666d0f/server_run.py':
                 'd046d87e74d911ccedd7398fab332f48c4b414f45d3671c97bec5be9c1a139d2'}
    require(normalized == BROKER_SCRIPT or (normalized in qualified and
            data.get('broker_sha256') == qualified[normalized]),
            'broker path is not an explicitly released installation')
    env_python = os.environ.get('EGP_SERVER_PYTHON')
    env_broker = os.environ.get('EGP_SERVER_BROKER')
    require(env_python and env_broker, 'broker WSLENV identity is missing')
    require(os.path.samefile(interop_path(env_python), executable), 'WSLENV Python differs from trusted installation')
    require(windows_path(env_broker) == windows_path(script), 'WSLENV broker differs from trusted installation')
    for field in ('windows_python_sha256', 'broker_sha256'):
        require(re.fullmatch(r'[0-9a-f]{64}', data.get(field, '')), 'trusted configuration lacks ' + field)
    actual_python = digest(executable)
    actual_broker = digest(interop_path(script))
    require(actual_python == data['windows_python_sha256'] and actual_broker == data['broker_sha256'],
            'trusted Windows Python/broker file bytes changed; stage a qualified helper release')
    require(windows_path(os.environ.get('EGP_SERVER_STATE_ROOT', '')) ==
            PureWindowsPath('C:/DevBuild/pipeline/control'), 'unexpected broker state root')
    return {'windows_python': str(executable), 'broker': env_broker}, {
        'path': str(path), 'sha256': digest(path), 'windows_python': str(executable), 'broker': script,
        'windows_python_sha256': actual_python, 'broker_sha256': actual_broker,
        'allow_system_scope': data.get('allow_system_scope') is True}


def verify_permit(request, request_sha, permit_path, config_path):
    require(os.environ.get('EGP_SERVER_REQUEST_SHA256') == request_sha, 'WSLENV request digest mismatch')
    require(windows_path(permit_path, 'C:/DevBuild/pipeline/runs').name == 'permit.json', 'broker-owned permit path required')
    require(windows_path(os.environ.get('EGP_SERVER_PERMIT', '')) == windows_path(permit_path),
            'CLI permit differs from broker WSLENV permit')
    config, trust = broker_config(config_path)
    command = [config['windows_python'], config['broker'], 'verify', '--permit', permit_path,
               '--request-sha256', request_sha]
    process = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
    require(process.returncode == 0, 'Windows broker rejected permit: ' + process.stderr[-2000:])
    verified = json.loads(process.stdout)
    require(verified.get('schema') == 1 and verified.get('verified') is True and
            verified.get('state') == 'VERIFIED_ACTUAL_ADMISSION',
            'Windows broker did not return actual authenticated admission')
    permit = verified['permit']
    require(permit.get('request_sha256') == request_sha and
            permit.get('source_receipt_sha256') == request['source_receipt_sha256'], 'broker permit request/source hash mismatch')
    for field in ('platform', 'kind', 'owner', 'candidate'):
        require(permit.get(field) == request[field], 'broker permit mismatch: ' + field)
    require(permit.get('broker_sha256') == trust['broker_sha256'], 'signed broker hash differs from trusted installed bytes')
    run_id = permit.get('run_id')
    require(isinstance(run_id, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', run_id)
            and run_id not in ('.', '..'), 'invalid broker run_id')
    controller = permit.get('controller', {})
    positive(controller.get('pid'), 'Windows controller PID')
    positive(controller.get('creation_filetime'), 'Windows controller creation FILETIME')
    expires = permit.get('expires_unix')
    require(type(expires) in (int, float) and math.isfinite(expires) and expires > time.time(), 'broker permit expired')
    require(permit.get('resource_policy') == 'os-managed-uncapped', 'requires released ownership-only broker; capped broker cannot authorize this helper')
    return permit, {'command': command, 'trust': trust, 'verified_unix': time.time(), 'response': verified}


def terminal_file(request_sha, permit, child_exit, installed, group, remaining):
    require(not remaining, 'cannot attest cleanup with live Linux descendants')
    raw = os.environ.get('EGP_SERVER_LINUX_TERMINAL')
    require(raw, 'Windows broker terminal control-file path was not exported')
    target = windows_path(raw, 'C:/DevBuild/pipeline/runs')
    original_permit = windows_path(os.environ['EGP_SERVER_PERMIT'])
    require(target.parent == original_permit.parent and target.name == 'linux-terminal.json' and
            target.parent.name == permit['run_id'], 'terminal is not the matched broker run control file')
    path = interop_path(str(target))
    require(path.parent.is_dir() and not path.exists(), 'terminal parent missing or terminal already exists; preserve custody')
    require(not group_pids(group) - {os.getpid()}, 'Linux descendants appeared before terminal write')
    actual = controls(group)
    atomic(path, {'schema': 1, 'run_id': permit['run_id'], 'request_sha256': request_sha,
                 'exit': child_exit, 'children_absent': True,
                 'resource_policy': 'os-managed-uncapped',
                 'memory_max_bytes': None if actual['memory.max'] == 'max' else int(actual['memory.max']),
                 'memory_swap_max_bytes': None if actual['memory.swap.max'] == 'max' else int(actual['memory.swap.max']),
                 'cgroup_state': {'path': str(group), 'controller_pid': os.getpid(),
                                  'controller_only': True, 'remaining_child_pids': [],
                                  'controls': actual,
                                  'events': (group / 'cgroup.events').read_text().strip()}})


def prepare(args):
    request, request_sha, permit = authorize_state(args, existing=False)
    state = contained(args.state)
    ext4(state)
    require(not state.exists(), 'state exists; preserve ownership')
    state.mkdir(parents=True)
    atomic(state / 'state.json', {'schema': 1, 'active': False, 'slots': {}, 'policy': 'os-managed-uncapped',
           'owner': request['owner'], 'output': str(contained(request['output'])),
           'request_sha256': request_sha, 'permit_run_id': permit['run_id']})
    event(state, 'prepared', policy='os-managed-uncapped', jobs=JOBS)
    return 0



def check_context(request, state):
    source, output = contained(request['source']), contained(request['output'])
    require(source.is_dir(), 'source worktree is absent')
    require(state.is_relative_to(output), 'state/cache must be contained in the owned output')
    mounts = [ext4(source), ext4(output), ext4(state)]
    return source, output, mounts


def bind_state(data, request, request_sha, permit):
    require(data.get('owner') == request['owner'] and
            data.get('output') == str(contained(request['output'])) and
            data.get('request_sha256') == request_sha and
            data.get('permit_run_id') == permit['run_id'],
            'state owner/output/request/permit binding mismatch; preserve victim state')


def authorize_state(args, existing):
    require(args.request and args.permit, 'state mutation requires immutable request and live broker permit')
    request, request_sha = load_request(args.request)
    if request['linux'].get('broker_config'):
        args.broker_config = Path(request['linux']['broker_config'])
    permit, _ = verify_permit(request, request_sha, args.permit, args.broker_config)
    check_context(request, contained(args.state))  # Read-only containment before any mkdir/flock/events.
    if existing:
        bind_state(read(contained(args.state)), request, request_sha, permit)
    return request, request_sha, permit


def controls(group):
    result = {name: (group / name).read_text().strip() for name in
              ('memory.max', 'memory.high', 'memory.swap.max')}
    for name in ('cpu.max', 'cpuset.cpus.effective'):
        result[name] = (group / name).read_text().strip() if (group / name).is_file() else None
    return result


def validate_scope(state, data):
    require(str(cgroup()) == data['cgroup'], 'process left owned scope')



def privileged_tool(path):
    file = Path(path).resolve()
    require(file.is_file(), 'provisioned delegation utility missing: ' + path)
    for entry in [file, *file.parents]:
        info = entry.stat()
        require(info.st_uid == 0 and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH),
                'delegation executable/ancestors must be root-owned and not writable')
    return str(file)


def run(args, command):
    request_path = Path(args.request).resolve()
    request, request_sha = load_request(request_path)
    if request['linux'].get('broker_config'):
        args.broker_config = Path(request['linux']['broker_config'])
    backend = args.scope_backend or request['linux'].get('scope_backend', 'user')
    require(backend in ('user', 'system', 'wsl-system'), 'unsupported scope backend')
    args.scope_backend = backend
    require(os.getuid() == request['linux']['uid'], 'outer submission must run as provisioned UID1000')
    require(not command or command == request['argv'], 'CLI argv differs from immutable request')
    require(args.cwd is None or Path(args.cwd).resolve() == contained(request['source']), 'cwd differs from request source')
    state = contained(args.state)
    source, output, mounts = check_context(request, state)
    permit, verified = verify_permit(request, request_sha, args.permit, args.broker_config)
    if args.scope_backend in ('system', 'wsl-system'):
        require(verified['trust']['allow_system_scope'], 'system delegation is not provisioned in the trusted configuration')
    facts = linux_facts(request['kind'])
    cap = None  # No application RAM/CPU/swap ceiling; OS retains authority.
    if not (state / 'state.json').exists():
        prepare(args)
    with locked(state):
        data = read(state)
        bind_state(data, request, request_sha, permit)
        require(not data.get('active'), 'state has active/unresolved ownership; do not replace a writer')
        if data.get('candidate'):
            require(data['candidate'] == request['candidate'] and data['source'] == str(source),
                    'select new state/output for a different frozen candidate')
        nonce = uuid.uuid4().hex
        unit = 'egp-linux-' + uuid.uuid4().hex
        atomic(state / 'submission.json', {'request': request, 'request_sha256': request_sha,
                                         'permit': permit, 'verification': verified, 'linux': facts,
                                         'mounts': mounts, 'cap': cap, 'unit': unit, 'nonce': nonce})
    executable = privileged_tool('/usr/bin/systemd-run')
    inside = [sys.executable, str(Path(__file__).resolve()), 'inside', '--request', str(request_path),
              '--permit', args.permit, '--broker-config', str(Path(args.broker_config).resolve()),
              '--state', str(state), '--scope-backend', args.scope_backend]
    exported = {key: value for key, value in os.environ.items() if key.startswith('EGP_SERVER_')}
    exported['EGP_LINUX_RESOURCE_NONCE'] = nonce
    for key in ('WSL_DISTRO_NAME', 'WSL_INTEROP', 'WSLENV'):
        if key in os.environ:
            exported[key] = os.environ[key]
    if args.scope_backend in ('system', 'wsl-system') and os.geteuid() != 0:
        if args.scope_backend == 'system':
            sudo = privileged_tool('/usr/bin/sudo')
        setpriv = privileged_tool('/usr/bin/setpriv')
        # Drop privilege before applying arbitrary caller/project environment. No host configuration is modified.
        inside = [setpriv, '--reuid=' + str(os.getuid()), '--regid=' + str(os.getgid()),
                  '--init-groups', '/usr/bin/env', *[key + '=' + value for key, value in exported.items()], *inside]
    if request['linux'].get('private_tmp') is True:
        require(args.scope_backend in ('system', 'wsl-system'), 'private tmp requires explicit root delegation')
        inside = [privileged_tool('/usr/bin/unshare'), '--mount', '--propagation', 'private',
                  '/bin/sh', '-c', 'mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp && exec "$@"',
                  'egp-owned-private-tmp', *inside]
    scope = [executable, *(['--user'] if args.scope_backend == 'user' else []), '--scope', '--quiet', '--unit=' + unit,
             *inside]
    command = ([sudo, '-n', '--', *scope] if args.scope_backend == 'system' and os.geteuid() != 0 else scope)
    if args.scope_backend == 'wsl-system':
        # Explicit operator WSL root delegation; privilege drops before project code.
        # No sudoers, user bus, host limits or package configuration is changed.
        wsl = subprocess.check_output(['/usr/bin/wslpath', '-u', 'C:/Windows/System32/wsl.exe'], text=True).strip()
        require(Path(wsl).is_file(), 'fixed Windows WSL delegation executable absent')
        command = [wsl, '--distribution', 'DevBuild-Fedora-45', '--user', 'root', '--exec', *scope]
    env = os.environ.copy()
    env['EGP_LINUX_RESOURCE_NONCE'] = nonce
    event(state, 'scope_submit', request_sha256=request_sha, permit_run_id=permit['run_id'], command=command)
    print(shlex.join(command), flush=True)
    return subprocess.call(command, env=env)


def monitor(args):
    state = contained(args.state)
    request, request_sha = load_request(args.request)
    submission = json.loads((state / 'submission.json').read_text())
    require(request_sha == submission['request_sha256'] and
            os.environ.get('EGP_LINUX_RESOURCE_NONCE') == submission['nonce'], 'inside submission identity mismatch')
    source, output, mounts = check_context(request, state)
    permit, verified = verify_permit(request, request_sha, args.permit, args.broker_config)
    require(permit['run_id'] == submission['permit']['run_id'] and
            permit.get('resource_policy') == 'os-managed-uncapped', 'live ownership policy changed')
    group = cgroup()
    cap = submission['cap']
    require(group.name == submission['unit'] + '.scope', 'not the unique admitted systemd scope')
    installed = controls(group)
    facts = linux_facts(request['kind'])
    require(os.getuid() == request['linux']['uid'], 'scope did not preserve provisioned UID1000')
    # Per-output writer exclusion only; no heavy-resource arbitration.
    with (output / '.linux-resource-writer.lock').open('a+') as writer:
        try:
            fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('output already owned; preserve the live writer') from error
        logdir = output / 'linux-resource' / permit['run_id']
        logdir.mkdir(parents=True, exist_ok=False)
        logfile = logdir / 'process.log'
        identity = proc_identity(os.getpid())
        require(identity, 'cannot read Linux controller identity')
        with locked(state):
            data = read(state)
            require(not data.get('active'), 'another controller owns state')
            bind_state(data, request, request_sha, permit)
            data.update(owner=request['owner'], output=str(output), active=True, controller=os.getpid(), controller_start=identity['start_ticks'],
                        cgroup=str(group), cap=cap, slots={}, candidate=request['candidate'], source=str(source),
                        request=str(Path(args.request).resolve()), request_sha256=request_sha, permit=args.permit,
                        broker_config=str(Path(args.broker_config).resolve()), permit_run_id=permit['run_id'],
                        stop_admission=False, unit=submission['unit'])
            atomic(state / 'state.json', data)
            event(state, 'start', request=request, request_sha256=request_sha, verification=verified,
                  linux=facts, cgroup=str(group), controls=installed, mounts=mounts)
        pending_signals = []
        def checkpoint(signum, _frame):
            pending_signals.append(signum)
        previous = {sig: signal.signal(sig, checkpoint) for sig in (signal.SIGTERM, signal.SIGINT)}
        env = os.environ.copy()
        env.update(request.get('environment', {}))
        env.update(CMAKE_BUILD_PARALLEL_LEVEL=str(JOBS), MAKEFLAGS='-j' + str(JOBS), CARGO_BUILD_JOBS=str(JOBS),
                   DOTNET_PROCESSOR_COUNT=str(JOBS), DOTNET_GENERATE_ASPNET_CERTIFICATE='false',
                   DOTNET_EnableDiagnostics='0', COMPlus_EnableDiagnostics='0',
                   DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1', MSBUILDDISABLENODEREUSE='1')
        peak = 0
        child = None
        code = None
        next_verify = 0.0
        failure = None
        ordinary_failure = False
        try:
            with logfile.open('xb') as log:
                child = subprocess.Popen(request['argv'], cwd=source, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
                atomic(logdir / 'running.json', {'owner': request['owner'], 'candidate': request['candidate'],
                       'controller': identity, 'pid': child.pid, 'request_sha256': request_sha,
                       'command': request['argv'], 'log': str(logfile), 'cap': cap})
                while True:
                    if pending_signals:
                        with locked(state):
                            value = read(state)
                            value['stop_admission'] = True
                            atomic(state / 'state.json', value)
                            event(state, 'checkpoint_signal', signals=list(pending_signals), healthy_children_preserved=True)
                        pending_signals.clear()
                    rows = processes(os.getpid())
                    peak = max(peak, sum(row['rss'] for row in rows.values()))
                    if time.monotonic() >= next_verify:
                        try:
                            fresh, verification = verify_permit(request, request_sha, args.permit, args.broker_config)
                            require(fresh['run_id'] == permit['run_id'] and fresh.get('resource_policy') == 'os-managed-uncapped',
                                    'broker live allocation changed')
                            with locked(state):
                                event(state, 'broker_live', verification=verification)
                        except Exception as error:
                            with locked(state):
                                value = read(state)
                                value['stop_admission'] = True
                                atomic(state / 'state.json', value)
                                event(state, 'broker_blocked_new_admissions', error=str(error), healthy_children_preserved=True)
                        next_verify = time.monotonic() + 5
                    code = child.poll()
                    remaining = group_pids(group) - {os.getpid()}
                    with locked(state):
                        event(state, 'sample', children=rows, rss=sum(row['rss'] for row in rows.values()),
                              remaining_cgroup_pids=sorted(remaining), primary_exit=code)
                    if code is not None and not remaining:
                        break
                    time.sleep(.25)
            return code % 256
        except BaseException as error:
            ordinary_failure = isinstance(error, Exception)
            failure = str(error)
            raise
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
            remaining = group_pids(group) - {os.getpid()}
            stats = {name: (group / name).read_text().strip() for name in
                     ('memory.peak', 'memory.events', 'memory.swap.peak', 'cpu.stat') if (group / name).is_file()}
            with locked(state):
                data = read(state)
                # Never publish false cleanup if an exception leaves live owned descendants.
                data['active'] = bool(remaining)
                data['remaining_pids'] = sorted(remaining)
                atomic(state / 'state.json', data)
                event(state, 'finish', returncode=code, peak_rss=peak, cgroup_stats=stats,
                      remaining_pids=sorted(remaining), error=failure, stop_admission=data['stop_admission'])
            atomic(logdir / 'receipt.json', {'schema': 1, 'state': 'UNRESOLVED_CHILDREN' if remaining else
                   ('CHECKPOINTED' if data['stop_admission'] else ('DONE' if code == 0 and not failure else 'FAILED')),
                   'request': request, 'request_sha256': request_sha, 'permit': permit, 'initial_verification': verified,
                   'linux': facts, 'controls': installed, 'controller': identity,
                   'PID': child.pid if child else None, 'exit': code, 'log': str(logfile),
                   'log_sha256': digest(logfile) if logfile.exists() else None, 'peak_rss': peak,
                   'cgroup_stats': stats, 'remaining_pids': sorted(remaining), 'error': failure})
            if not remaining and (code is not None or ordinary_failure):
                try:
                    terminal_file(request_sha, permit, 2 if ordinary_failure else code % 256, installed, group, remaining)
                except Exception as error:
                    receipt = json.loads((logdir / 'receipt.json').read_text())
                    receipt.update(state='LINUX_CUSTODY_UNKNOWN', terminal_error=str(error))
                    atomic(logdir / 'receipt.json', receipt)
                    raise


def tool_room(data, kind):
    return 0, True



def tool(state, name, arguments):
    raise RuntimeError('ownership-only launches use actual compiler PATH; no resource wrappers')



def main():
    os.umask(0o077)
    raw = sys.argv[1:]
    command = []
    if '--' in raw:
        index = raw.index('--')
        raw, command = raw[:index], raw[index + 1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('prepare', 'run', 'inside', 'tool', 'checkpoint', 'recover'))
    parser.add_argument('--state', type=Path)
    parser.add_argument('--request', type=Path)
    parser.add_argument('--permit', default=os.environ.get('EGP_SERVER_PERMIT'))
    parser.add_argument('--broker-config', type=Path, default=BROKER_CONFIG)
    parser.add_argument('--scope-backend', choices=('user', 'system', 'wsl-system'))
    parser.add_argument('--cwd', type=Path)
    parser.add_argument('--peaks-file', type=Path)
    parser.add_argument('--name', choices=TOOLS)
    args = parser.parse_args(raw)
    if args.request:
        load_request(args.request)  # Select the signed owner namespace before state containment.
    if args.state is None:
        require(args.mode in ('run', 'inside') and args.request, '--state required for this mode')
        request, _ = load_request(args.request)
        args.state = default_state(request, args.permit)
    state = contained(args.state)
    if args.mode == 'prepare':
        return prepare(args)
    if args.mode != 'run':
        require((state / 'state.json').is_file(), 'prepare the owned ext4 state first')
    if args.mode == 'tool':
        require(args.name and command, 'tool name and argv required')
        return tool(state, args.name, command)
    if args.mode in ('checkpoint', 'recover'):
        admin_request, admin_sha, admin_permit = authorize_state(args, existing=True)
    if args.mode == 'recover':
        with locked(state):
            data = read(state)
            bind_state(data, admin_request, admin_sha, admin_permit)
            require(data.get('active'), 'no unresolved own controller to recover')
            require(not alive(data['controller'], data['controller_start']), 'own controller is still live')
            require(not group_pids(Path(data['cgroup'])), 'own cgroup still has live processes')
            require(not any(alive(int(pid), slot['start_ticks']) for pid, slot in data['slots'].items()),
                    'an admitted compiler is still live')
            event(state, 'recover_proven_dead_own_state', previous_controller=data['controller'],
                  broker_lease_untouched=True)
            data.update(active=False, slots={}, remaining_pids=[])
            atomic(state / 'state.json', data)
        return 0
    if args.mode == 'checkpoint':
        with locked(state):
            data = read(state)
            bind_state(data, admin_request, admin_sha, admin_permit)
            data['stop_admission'] = True
            atomic(state / 'state.json', data)
            event(state, 'checkpoint_requested', controller=data.get('controller'), healthy_children_preserved=True)
        return 0
    require(args.request and args.permit, 'immutable request and live Windows broker permit required')
    if args.mode == 'run':
        return run(args, command)
    require(not command, 'inside uses only the admitted immutable argv')
    return monitor(args)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, TypeError, KeyError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(json.dumps({'state': 'BLOCKED', 'error': str(error)}), file=sys.stderr)
        sys.exit(2)
