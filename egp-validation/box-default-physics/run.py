#!/usr/bin/env python3
"""Box default physics check: a project at DEFAULT physics with the Box addons runs on Jolt.

The project leaves physics/2d/physics_engine and physics/3d/physics_engine at DEFAULT and gets
the Box2D and Box3D addons from the built addon prefix, the way a user installs them. The editor
imports it once (its first start) and then runs the scene <repeats> times. Every start must have
exit 0 and no "Falling back to dummy PhysicsServer" line and no ERROR line; every run must also
report the built-in JoltPhysicsServer2D and JoltPhysicsServer3D as the active servers (they outrank
the addons' servers), with a body that holds the shape added to it (the dummy servers report none). Headless, dummy renderer: no window.
Exit 0 means pass.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import editor_check

FILES = ('project.godot', 'main.tscn', 'BoxDefaultPhysics.cs', 'BoxDefaultPhysics.csproj')
ADDONS = ('gde_box2d', 'gde_box3d')
FALLBACK = 'Falling back to dummy PhysicsServer'
SENTINEL = 'EGP_BOX_DEFAULT_PHYSICS server2d=JoltPhysicsServer2D server3d=JoltPhysicsServer3D passed=4 failed=0'
BAD = r'^\s*ERROR:|FATAL|Unhandled exception|' + FALLBACK
DECIDING = BAD + r'|EGP_BOX_DEFAULT_PHYSICS|BOX_DEFAULT_CHECK|\.NET location|Framework:'


def reasons(code, text, run):
    """Why one start fails; empty when it passes."""
    found = []
    if code != 0:
        found.append('exit %d' % code)
    fallback = text.count(FALLBACK)
    if fallback:
        found.append('%d fallback line(s)' % fallback)
    errors = [x for x in text.splitlines() if re.match(r'\s*ERROR:', x) or 'FATAL' in x or 'Unhandled exception' in x]
    if errors:
        found.append('%d ERROR line(s)' % len(errors))
    if run and SENTINEL not in text:
        found.append('result line missing or not Jolt on both servers')
    return found


def body(args):
    check = editor_check.Check('box-default-physics', 'BOX_DEFAULT_PHYSICS', args, HERE, FILES, addons=ADDONS)
    code, log = check.dotnet('build', 'build', check.project / 'BoxDefaultPhysics.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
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
    for i in range(1, args.repeats + 1):
        code, log = check.editor('run-%d' % i)
        why = reasons(code, editor_check.read(log), run=True)
        if why:
            bad += 1
            check.fail_file('run', 'run %d %s log=%s' % (i, '; '.join(why), log), log, DECIDING)
    failures += bad
    if bad:
        check.say('FAIL  run %d/%d (see %s)' % (args.repeats - bad, args.repeats, check.logs / 'run.fail.txt'))
    else:
        check.say('PASS  run %d/%d' % (args.repeats, args.repeats))
    return check.finish(failures == 0, '%d failures, %d runs + import' % (failures, args.repeats))


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 3))
