#!/usr/bin/env python3
"""Demo check: Signal Recovery runs solo, as a dedicated server and as its client.

A copy of egp-project gets every addon of the built prefix, the test harness and the smoke code of
signal-recovery/ (the same wiring patch Mount-SignalRecoveryValidation.ps1 applies). It is built in
Debug, imported once and run headless with the dummy renderer and audio:

  demo-solo       --demo-smoke --demo-smoke-save, the whole mission and an isolated save
  demo-dedicated  --demo-dedicated=0 --demo-remote-smoke, an ephemeral loopback port
  demo-client     --demo-join=<that port> --demo-remote-smoke, drives the mission on the server

Each role must exit 0 with no ERROR line, report status "passed" for its role and print exactly the
number of distinct [PASS] lines that tests/expected/addon-counts.json gives it. For the gate runner
(gates/registry.json, R9-demo) the summary ends with "<passed> of <total> passed". Exit 0 means pass.
Uses loopback sockets. Needs git for the wiring patch.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VALIDATION = HERE.parent
sys.path.insert(0, str(VALIDATION / 'tests'))
import editor_check
import process_group

PROJECT = VALIDATION.parent / 'egp-project'
HARNESS = VALIDATION / 'project-overlay' / 'tests' / 'harness'
SMOKE = VALIDATION / 'signal-recovery'
# demo row -> the role its EGP_DEMO_RESULT line names
ROLES = {'demo-solo': 'local', 'demo-dedicated': 'authority', 'demo-client': 'client'}
READY = re.compile(r'^EGP_DEMO_READY version=1 mode=dedicated port=(\d+)\s*$', re.M)
DECIDING = r'^\s*(ERROR|SCRIPT ERROR|FATAL)|Unhandled exception|EGP_DEMO_|\.NET location|Framework:'


def expected_counts():
    rows = json.loads((VALIDATION / 'tests' / 'expected' / 'addon-counts.json').read_text(encoding='utf-8'))['rows']
    return {r['id']: r['expected'] for r in rows if r['gate'] == 'R9-demo'}


def judge(row, code, text, expected):
    """(passed checks, reasons the role fails; empty when it passed)."""
    labels = re.findall(r'^\[PASS\] (.+?)\s*$', text, re.M)
    passed, why = len(set(labels)), []
    if code != 0:
        why.append('timed out' if code == editor_check.TIMED_OUT else 'exit %d' % code)
    bad = [x for x in text.splitlines() if re.match(r'\s*(SCRIPT )?ERROR:', x) or 'FATAL' in x or 'Unhandled exception' in x]
    if bad:
        why.append('%d ERROR line(s)' % len(bad))
    results = re.findall(r'^EGP_DEMO_RESULT (\{.*\})\s*$', text, re.M)
    try:
        result = json.loads(results[-1])
    except (IndexError, ValueError):
        result = {}
    if result.get('status') != 'passed' or result.get('role') != ROLES[row]:
        why.append('result line %s' % (results[-1][:160] if results else 'missing'))
    if len(labels) != passed:
        why.append('%d repeated [PASS] line(s)' % (len(labels) - passed))
    if passed != expected:
        why.append('%d checks, expected %d' % (passed, expected))
    return passed, why


def stage(check):
    """Lay the demo, the harness and the smoke wiring over the project that already holds the addons."""
    shutil.copytree(PROJECT / 'demos', check.project / 'demos')
    for name in ('project.godot', 'egp-project.csproj'):
        shutil.copyfile(PROJECT / name, check.project / name)
    (check.project / 'tests' / 'harness').mkdir(parents=True)
    for name in ('EgpTestHarness.cs', 'EgpTestReplication.cs'):
        shutil.copyfile(HARNESS / name, check.project / 'tests' / 'harness' / name)
    demo = check.project / 'demos' / 'egp_demo'
    for name in ('EgpDemo.Smoke.cs', 'EgpDemo.Smoke.cs.uid'):
        shutil.copyfile(SMOKE / name, demo / name)
    # Inside a repository git apply skips the paths and still exits 0: hide the parent, then look.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(check.project.parent))
    # A Windows checkout can give the patch CRLF line ends while the demo sources are pinned to LF.
    wiring = check.project.parent / 'runtime-wiring.lf.patch'
    wiring.write_bytes((SMOKE / 'runtime-wiring.patch').read_bytes().replace(b'\r\n', b'\n'))
    applied = subprocess.run(['git', '-c', 'core.autocrlf=false', 'apply', str(wiring)],
                             cwd=check.project, env=env, capture_output=True, text=True, check=False)
    if applied.returncode or '_autopilot' not in editor_check.read(demo / 'EgpDemo.cs'):
        return 'smoke wiring not applied: ' + applied.stderr.strip()[:300]
    return ''


def start(check, label, user_args):
    log = check.logs / (label + '.log')
    with open(log, 'wb') as stream:
        child = process_group.start(
            [str(check.args.editor), *editor_check.HEADLESS, '--path', str(check.project), '--', *user_args],
            cwd=check.project, env=check.env, stdout=stream, stderr=subprocess.STDOUT)
    return child, log


def wait(child, deadline):
    try:
        return child.wait(timeout=max(1, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        process_group.stop(child)
        child.wait()
        return editor_check.TIMED_OUT


def run_roles(check, timeout=300):
    """row -> (exit code, log path). The client starts once the server has named its port."""
    done, started = {}, []
    try:
        solo, log = start(check, 'demo-solo', ['--demo-smoke', '--demo-smoke-save'])
        started.append(solo)
        done['demo-solo'] = (wait(solo, time.monotonic() + timeout), log)

        server, server_log = start(check, 'demo-dedicated', ['--demo-dedicated=0', '--demo-remote-smoke'])
        started.append(server)
        deadline = time.monotonic() + timeout
        ready = None
        while ready is None and server.poll() is None and time.monotonic() < deadline:
            time.sleep(0.1)
            ready = READY.search(editor_check.read(server_log))
        if ready:
            client, log = start(check, 'demo-client', ['--demo-join=' + ready[1], '--demo-remote-smoke'])
            started.append(client)
            done['demo-client'] = (wait(client, deadline), log)
        done['demo-dedicated'] = (wait(server, deadline), server_log)
    finally:
        for child in started:
            if child.poll() is None:
                process_group.stop(child)
                child.wait()
            process_group.release(child)
    return done


def body(args):
    prefix = args.addon_prefix
    if prefix is None or not (prefix / 'addons').is_dir():
        raise ValueError('--addon-prefix required: the demo project installs the built addons')
    addons = sorted(p.name for p in (prefix / 'addons').iterdir() if p.is_dir())
    check = editor_check.Check('demo-check', 'DEMO_CHECK', args, PROJECT, (), addons=addons)
    # The demo saves under user://; keep that inside the output folder and tell the smoke code so.
    user = check.out / 'userdata'
    user.mkdir()
    check.env.update(XDG_DATA_HOME=str(user), XDG_CONFIG_HOME=str(user), APPDATA=str(user),
                     LOCALAPPDATA=str(user), EGP_DEMO_SMOKE_USER_ROOT=str(user))
    problem = stage(check)
    if problem:
        return check.finish(False, problem)
    code, log = check.dotnet('build', 'build', check.project / 'egp-project.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
    if code:
        return check.finish(False, 'build; see %s' % check.fail_file('build', 'build exit=%d' % code, log, r'error', 20))
    code, log = check.editor('import', '--import', timeout=600)
    if code or editor_check.count(log, r'^\s*ERROR:'):
        return check.finish(False, 'import; see %s' % check.fail_file('import', 'import exit=%d' % code, log, DECIDING))
    done = run_roles(check)
    total, good, failed = 0, 0, []
    for row, expected in expected_counts().items():
        total += expected
        if row not in done:
            failed.append(row)
            check.say('FAIL  %s 0 of %d: not started, the server named no port' % (row, expected))
            continue
        code, log = done[row]
        passed, why = judge(row, code, editor_check.read(log), expected)
        good += passed
        if why:
            failed.append(row)
            check.fail_file(row, '%s %s' % (row, '; '.join(why)), log, DECIDING)
            check.say('FAIL  %s %d of %d: %s (see %s)' % (row, passed, expected, '; '.join(why), check.logs / (row + '.fail.txt')))
        else:
            check.say('PASS  %s %d of %d' % (row, passed, expected))
    check.say('%d of %d passed' % (good, total))
    return check.finish(not failed, '%d of %d roles failed' % (len(failed), len(expected_counts())))


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 1))
