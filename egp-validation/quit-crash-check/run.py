#!/usr/bin/env python3
"""Quit-crash check: a C# project must start and quit cleanly, many times, in each mode.

Builds the project offline against the bundle's packages, imports it with the editor, then
starts it <repeats> times in each mode. The default modes are collect, nocollect, dispose and latenative;
a run of them fails on any ERROR line, a leaked reference included. A run fails on
a non-zero exit, a time limit, a crash or binding-lifetime line in its log, or a missing ready
line. Headless, dummy renderer: no window. Exit 0 means every run passed.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import editor_check

MODES = ('collect', 'nocollect', 'dispose', 'latenative')
# Selected only by --modes. A managed thread creates objects while the engine quits, which a debug build
# reports, correctly, as 'Leaked unsafe reference' ERROR lines: the mode measures crashes, not a clean log.
MEASURING_MODES = ('latethread',)
FILES = ('project.godot', 'main.tscn', 'QuitCrashCheck.cs', 'QuitCrashCheck.csproj')
# Installed as in a real EGP project, so physics is live (Box2D and Box3D at DEFAULT) during every quit.
ADDONS = ('gde_box2d', 'gde_box3d', 'gde_shared')  # gde_shared: the base class of the addons' C#
BAD = r'FATAL|rc_owner|Program crashed|handle_crash|Unhandled exception|Disposable not registered'
DECIDING = BAD + r'|ERROR|EGP_QUIT_CHECK_READY|\.NET location|Framework:'
LEAK = 'Leaked unsafe reference'


def reasons(mode, code, text):
    """Why one run fails; empty when it passes. The same rule the release gate applies: no ERROR line.

    A measuring mode makes the engine report leaked references on purpose, so for it those lines alone are
    counted and not judged; any other ERROR line still fails it.
    """
    found = []
    if code != 0:
        found.append('exit %d' % code)
    if re.search(BAD, text):
        found.append('crash or binding-lifetime line')
    if ('EGP_QUIT_CHECK_READY mode=' + mode) not in text:
        found.append('ready line missing')
    errors = [x for x in text.splitlines() if re.match(r'\s*ERROR:', x)]
    if mode in MEASURING_MODES:
        errors = [x for x in errors if LEAK not in x]
    if errors:
        found.append('%d ERROR line(s)' % len(errors))
    return found


def body(args):
    unknown = [m for m in args.modes if m not in MODES + MEASURING_MODES]
    if unknown or not args.modes or len(set(args.modes)) != len(args.modes):
        raise ValueError('Unknown, repeated or missing mode: ' + ','.join(args.modes))
    check = editor_check.Check('quit-crash-check', 'QUIT_CRASH_CHECK', args, HERE, FILES, addons=ADDONS)
    code, log = check.dotnet('build', 'build', check.project / 'QuitCrashCheck.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
    if code:
        return check.finish(False, 'build; see %s' % check.fail_file('build', 'build exit=%d' % code, log, r'error|rror:', 20))
    failures = 0
    code, log = check.editor('import', '--import', timeout=600)
    if code == 0 and editor_check.count(log, BAD) == 0 and editor_check.count(log, r'^\s*ERROR:') == 0:
        check.say('PASS  import')
    else:
        failures += 1
        check.say('FAIL  import exit=%d (see %s)' % (code, check.fail_file('import', 'import exit=%d' % code, log, DECIDING)))
    leaks = 0
    for mode in args.modes:
        bad = 0
        for i in range(1, args.repeats + 1):
            code, log = check.editor('%s-%d' % (mode, i), '--', mode)
            text = editor_check.read(log)
            leaks += text.count(LEAK)
            why = reasons(mode, code, text)
            if why:
                bad += 1
                check.fail_file(mode, 'run %d %s log=%s' % (i, '; '.join(why), log), log, DECIDING)
        failures += bad
        if bad:
            check.say('FAIL  %s %d/%d (see %s)' % (mode, args.repeats - bad, args.repeats, check.logs / (mode + '.fail.txt')))
        else:
            check.say('PASS  %s %d/%d' % (mode, args.repeats, args.repeats))
    if failures:
        return check.finish(False, '%d failures, reference lines leaked: %d' % (failures, leaks))
    return check.finish(True, '%d runs + import, modes %s, reference lines leaked: %d' % (args.repeats * len(args.modes), ','.join(args.modes), leaks))


if __name__ == '__main__':
    def modes(parser):
        parser.add_argument('--modes', type=lambda text: tuple(text.split(',')), default=MODES,
                            help='comma-separated; default %s; also available: %s' % (','.join(MODES), ','.join(MEASURING_MODES)))
    sys.exit(editor_check.main(body, __doc__, 20, modes))
