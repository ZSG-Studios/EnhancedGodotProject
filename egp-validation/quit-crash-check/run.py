#!/usr/bin/env python3
"""Quit-crash check: a C# project must start and quit cleanly, many times, in five modes.

Builds the project offline against the bundle's packages, imports it with the editor, then
starts it <repeats> times in each mode (collect, nocollect, dispose, latenative, latethread). A run fails on
a non-zero exit, a time limit, a crash or binding-lifetime line in its log, or a missing ready
line. Headless, dummy renderer: no window. Exit 0 means every run passed.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import editor_check

MODES = ('collect', 'nocollect', 'dispose', 'latenative', 'latethread')
FILES = ('project.godot', 'main.tscn', 'QuitCrashCheck.cs', 'QuitCrashCheck.csproj')
BAD = r'FATAL|rc_owner|Program crashed|handle_crash|Unhandled exception|Disposable not registered'
DECIDING = BAD + r'|ERROR|EGP_QUIT_CHECK_READY|\.NET location|Framework:'


def body(args):
    check = editor_check.Check('quit-crash-check', 'QUIT_CRASH_CHECK', args, HERE, FILES)
    code, log = check.dotnet('build', 'build', check.project / 'QuitCrashCheck.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
    if code:
        return check.finish(False, 'build; see %s' % check.fail_file('build', 'build exit=%d' % code, log, r'error|rror:', 20))
    failures = 0
    code, log = check.editor('import', '--import', timeout=600)
    if code == 0 and editor_check.count(log, BAD) == 0:
        check.say('PASS  import')
    else:
        failures += 1
        check.say('FAIL  import exit=%d (see %s)' % (code, check.fail_file('import', 'import exit=%d' % code, log, DECIDING)))
    leaks = 0
    for mode in MODES:
        bad = 0
        for i in range(1, args.repeats + 1):
            code, log = check.editor('%s-%d' % (mode, i), '--', mode)
            text = editor_check.read(log)
            leaks += text.count('Leaked unsafe reference')
            if code != 0 or editor_check.count(log, BAD) or ('EGP_QUIT_CHECK_READY mode=' + mode) not in text:
                bad += 1
                check.fail_file(mode, 'run %d exit=%d log=%s' % (i, code, log), log, DECIDING)
        failures += bad
        if bad:
            check.say('FAIL  %s %d/%d (see %s)' % (mode, args.repeats - bad, args.repeats, check.logs / (mode + '.fail.txt')))
        else:
            check.say('PASS  %s %d/%d' % (mode, args.repeats, args.repeats))
    if failures:
        return check.finish(False, '%d failures, leaked-reference lines %d' % (failures, leaks))
    return check.finish(True, '%d runs + import, leaked-reference lines %d' % (args.repeats * len(MODES), leaks))


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 20))
