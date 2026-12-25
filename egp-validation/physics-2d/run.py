#!/usr/bin/env python3
"""Jolt Physics 2D scene fixtures (PLAN-B 9.2, P1 to P11) and the T-DET state hash.

The project sets physics/2d/physics_engine="Jolt Physics" and runs real nodes and server objects
on real physics frames: CharacterBody2D, one-way tiles, RigidBody2D, Area2D, ray and shape casts,
joints, two-way layer filtering, rollback, shared shapes, deferred frees and shape order. The
editor imports it once (its first start) and then runs the scene <repeats> times. Every start
must exit 0 with no fallback to the dummy server; every run must report all checks passed and
print exactly the two ERROR lines the fixture provokes on purpose (a nested space_step and a
damaged snapshot), and no other ERROR line. Every run must print the same state hash (T-DET);
the summary carries it so that compare_hash.py can hold the Windows run against the Linux run.
Headless, dummy renderer: no window. Exit 0 means pass.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import editor_check

FILES = ('project.godot', 'main.tscn', 'Physics2DFixture.cs', 'CountingBody.cs', 'Physics2DFixture.csproj')
CHECKS = 119
CASES = 12
FALLBACK = 'Falling back to dummy PhysicsServer'
SENTINEL = 'EGP_PHYSICS_2D passed=%d failed=0 cases=%d' % (CHECKS, CASES)
HASH = re.compile(r'^EGP_PHYSICS_2D_STATE_HASH steps=300 hash=([0-9a-f]{16})$', re.M)
# Message -> how many times one run prints it on purpose.
EXPECTED_ERRORS = {
    'space_step cannot run inside a step or a physics callback.': 1,
    'Damaged Jolt Physics 2D snapshot: its checksum does not match.': 1,
}
BAD = r'^\s*ERROR:|FATAL|Unhandled exception|' + FALLBACK
DECIDING = BAD + r'|EGP_PHYSICS_2D|PHYS2D_CHECK .* FAIL|\.NET location|Framework:'


def reasons(code, text, run):
    """Why one start fails; empty when it passes."""
    found = []
    if code != 0:
        found.append('exit %d' % code)
    fallback = text.count(FALLBACK)
    if fallback:
        found.append('%d fallback line(s)' % fallback)
    errors = [x for x in text.splitlines() if re.match(r'\s*ERROR:', x) or 'FATAL' in x or 'Unhandled exception' in x]
    expected = dict(EXPECTED_ERRORS) if run else {}
    unexpected = 0
    for line in errors:
        message = next((m for m in expected if m in line), None)
        if message is None:
            unexpected += 1
        else:
            expected[message] -= 1
    if unexpected:
        found.append('%d ERROR line(s)' % unexpected)
    missing = [m for m, left in expected.items() if left != 0]
    if missing:
        found.append('expected ERROR count wrong: ' + '; '.join(missing))
    if run:
        failed = [x.split()[1] + ' ' + x.split()[2] for x in text.splitlines() if x.startswith('PHYS2D_CHECK ') and x.split()[3:4] == ['FAIL']]
        if failed:
            found.append('%d check(s) failed: %s' % (len(failed), ', '.join(failed[:5])))
        if SENTINEL not in text:
            found.append('result line missing or not all %d checks passed' % CHECKS)
        if len(HASH.findall(text)) != 1:
            found.append('state hash line missing')
    return found


def state_hash(text):
    found = HASH.findall(text)
    return found[0] if len(found) == 1 else None


def body(args):
    check = editor_check.Check('physics-2d', 'PHYSICS_2D', args, HERE, FILES)
    code, log = check.dotnet('build', 'build', check.project / 'Physics2DFixture.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
    if code:
        return check.finish(False, 'build; see %s' % check.fail_file('build', 'build exit=%d' % code, log, r'error|rror:', 20))
    failures = 0
    code, log = check.editor('import', '--import', timeout=600)
    why = reasons(code, editor_check.read(log), run=False)
    if why:
        failures += 1
        check.say('FAIL  import (first start) %s (see %s)' % ('; '.join(why), check.fail_file('import', 'import ' + '; '.join(why), log, DECIDING)))
    else:
        check.say('PASS  import (first start)')
    bad = 0
    hashes = []
    for i in range(1, args.repeats + 1):
        code, log = check.editor('run-%d' % i, timeout=600)
        text = editor_check.read(log)
        hashes.append(state_hash(text))
        why = reasons(code, text, run=True)
        if why:
            bad += 1
            check.fail_file('run', 'run %d %s log=%s' % (i, '; '.join(why), log), log, DECIDING)
    failures += bad
    if bad:
        check.say('FAIL  run %d/%d (see %s)' % (args.repeats - bad, args.repeats, check.logs / 'run.fail.txt'))
    else:
        check.say('PASS  run %d/%d' % (args.repeats, args.repeats))
    same = len(set(hashes)) == 1 and hashes[0] is not None
    if not same:
        failures += 1
    check.say('%s  T-DET same state hash in %d runs: %s' % ('PASS' if same else 'FAIL', args.repeats, ' '.join(h or 'none' for h in hashes)))
    if same:
        check.say('EGP_PHYSICS_2D_STATE_HASH %s' % hashes[0])
    return check.finish(failures == 0, '%d failures, %d runs + import' % (failures, args.repeats))


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 3))
