#!/usr/bin/env python3
"""R6 Jolt cross-platform determinism fixture (owner decision D1): per-step hashes of fixed 2D and 3D scenes.

The project sets both physics engines to "Jolt Physics" and runs six scenes, 2D and 3D: stacking,
joints, and areas, each with fixed ray casts, a shape cast and a shape overlap. They are built from
one seed and stepped by hand with space_step. After every step the fixture writes one line: a hash
of each scene's body states, area events and query results, and Jolt's own state hash of that space.

The editor imports the project once and then runs the scene <repeats> times. Every start must exit 0
with no fallback to the dummy server and no ERROR line. Every run must write a complete hash file,
and every run's file must equal the first, step by step. The first run's file is kept as
<output>/hashes.txt; compare.py holds the Windows file against the Linux file. Headless, dummy
renderer: no window. Exit 0 means pass.

For the gate runner (gates/registry.json, R6-jolt-determinism-steps) the summary ends with
"<passed> of <total> passed": the import, each run and the same-file check, so <repeats> + 2 in all.
A pass also prints "HASH EGP_JOLT_STEPS_FILE <sha256 of hashes.txt>"; the parity step compares it
across platforms, and compare.py names the first step where two files differ.
"""
import hashlib
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
sys.path.insert(0, str(HERE))
import compare
import editor_check

FILES = ('project.godot', 'main.tscn', 'JoltDeterminism.cs', 'JoltDeterminism.csproj')
SCENES = 6
FALLBACK = 'Falling back to dummy PhysicsServer'
BAD = r'^\s*ERROR:|FATAL|Unhandled exception|' + FALLBACK
DECIDING = BAD + r'|EGP_JOLT_DET|\.NET location|Framework:'


def sentinel(seed, steps):
    return re.compile(r'^EGP_JOLT_DET seed=%d steps=%d scenes=%d chain=[0-9a-f]{16}$' % (seed, steps, SCENES), re.M)


def reasons(code, text, run, seed=0, steps=0):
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
    if run:
        failed = [x for x in text.splitlines() if x.startswith('EGP_JOLT_DET FAIL ')]
        if failed:
            found.append(failed[0][len('EGP_JOLT_DET '):])
        if len(sentinel(seed, steps).findall(text)) != 1:
            found.append('result line missing')
    return found


def add_arguments(parser):
    parser.add_argument('--steps', type=int, default=600, help='steps per scene (default 600)')
    parser.add_argument('--seed', type=int, default=1729, help='scene seed (default 1729)')


def body(args):
    if args.steps < 1 or args.seed < 0:
        raise ValueError('--steps must be at least 1 and --seed not negative')
    check = editor_check.Check('jolt-determinism', 'JOLT_DET_FIXTURE', args, HERE, FILES)
    check.say('seed=%d steps=%d scenes=%d' % (args.seed, args.steps, SCENES))
    code, log = check.dotnet('build', 'build', check.project / 'JoltDeterminism.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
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
    files = []
    for i in range(1, args.repeats + 1):
        target = check.out / ('run-%d.hashes.txt' % i)
        code, log = check.editor('run-%d' % i, '--', '--egp-hash-file=%s' % target, '--egp-steps=%d' % args.steps,
                                 '--egp-seed=%d' % args.seed, timeout=900)
        why = reasons(code, editor_check.read(log), run=True, seed=args.seed, steps=args.steps)
        if not why and not target.is_file():
            why = ['no hash file']
        if why:
            failures += 1
            check.say('FAIL  run %d %s (see %s)' % (i, '; '.join(why), check.fail_file('run-%d' % i, 'run %d %s' % (i, '; '.join(why)), log, DECIDING)))
            continue
        check.say('PASS  run %d' % i)
        files.append((i, target))
    if len(files) == args.repeats:
        first = files[0][1].read_text(encoding='utf-8')
        for i, path in files:
            ok, line = compare.compare(first, path.read_text(encoding='utf-8'), 'run-1', 'run-%d' % i)
            if not ok:
                failures += 1
                check.say('FAIL  same hashes run 1 and run %d: %s' % (i, line))
                break
        else:
            kept = check.out / 'hashes.txt'
            shutil.copyfile(files[0][1], kept)
            final = compare.parse(first, 'run-1')[1][-1][1]['all']
            check.say('PASS  same hashes in %d runs, %d steps' % (args.repeats, args.steps))
            digest = hashlib.sha256(kept.read_bytes()).hexdigest()
            check.say('EGP_JOLT_DET_FILE %s sha256=%s final=%s' % (kept, digest, final))
            check.say('HASH EGP_JOLT_STEPS_FILE %s' % digest)
    else:
        check.say('FAIL  same hashes: not compared, only %d of the %d runs passed' % (len(files), args.repeats))
        failures += 1
    total = args.repeats + 2
    check.say('%d of %d passed' % (total - min(failures, total), total))
    return check.finish(failures == 0, '%d failures, %d runs + import' % (failures, args.repeats))


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 2, add_arguments))
