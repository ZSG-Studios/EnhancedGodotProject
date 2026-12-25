#!/usr/bin/env python3
"""New-project check: a plain new C# project must restore, build and run from the bundle alone.

Offline is enforced, not assumed: the bundle's package folder is the only source, the package
cache is new and empty, fallback folders are cleared, and every HTTP(S) request from dotnet is
sent to a dead local port. The build must have 0 warnings and 0 errors; every run must print the
sentinel line and no ERROR line. Headless, dummy renderer: no window. Exit 0 means pass.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import editor_check

FILES = ('project.godot', 'main.tscn', 'Hello.cs', 'FirstProject.csproj')
# A user's first EGP project with the Box physics addons added; physics stays at DEFAULT.
ADDONS = ('gde_box2d', 'gde_box3d', 'gde_shared')  # gde_shared: the base class of the addons' C#
SENTINEL = 'EGP_NEW_PROJECT_OK=True'
BAD = r'ERROR|FATAL|Unhandled exception'
DECIDING = BAD + r'|EGP_NEW_PROJECT_OK|\.NET location|Framework:'


def number(log, word):
    found = re.search(r'(\d+)\s+' + word + r'\(s\)', editor_check.read(log))
    return int(found[1]) if found else -1


def body(args):
    check = editor_check.Check('new-project-check', 'NEW_PROJECT_CHECK', args, HERE, FILES, offline_proxy=True, addons=ADDONS)
    project = check.project / 'FirstProject.csproj'
    _, version_log = check.dotnet('dotnet-version', '--version', timeout=120)
    code, log = check.dotnet('restore', 'restore', project, '-v', 'normal')
    if code:
        return check.finish(False, 'restore; see %s' % check.fail_file('restore', 'restore exit=%d' % code, log, r'error|NU[0-9]', 20))
    installed = [x for x in editor_check.read(log).splitlines() if re.search(r'Installed .* from ', x)]
    from_bundle = [x for x in installed if str(args.feed) in x]
    code, log = check.dotnet('build', 'build', project, '-c', 'Debug', '--no-restore', '-p:UseSharedCompilation=false')
    if code:
        return check.finish(False, 'build; see %s' % check.fail_file('build', 'build exit=%d' % code, log, r'error', 20))
    warnings, errors = number(log, 'Warning'), number(log, 'Error')
    packages = sorted('%s@%s' % (v.parent.name, v.name) for v in (check.out / 'nuget').glob('*/*') if v.is_dir())
    check.say('build sdk=%s warnings=%d errors=%d packages=%d/%d from bundle: %s' % (
        editor_check.read(version_log).strip(), warnings, errors, len(from_bundle), len(installed), ' '.join(packages)))
    import_code, import_log = check.editor('import', '--import', timeout=600)
    failures = 0 if import_code == 0 else 1
    good, error_lines, sentinel = 0, editor_check.count(import_log, 'ERROR'), ''
    for i in range(1, args.repeats + 1):
        code, log = check.editor('run-%d' % i, timeout=120)
        text = editor_check.read(log)
        error_lines += editor_check.count(log, 'ERROR')
        if SENTINEL in text:
            good += 1
            sentinel = sentinel or next(x for x in text.splitlines() if SENTINEL in x)
        if code != 0 or SENTINEL not in text or editor_check.count(log, BAD):
            failures += 1
            check.fail_file('run', 'run %d exit=%d log=%s' % (i, code, log), log, DECIDING)
    check.say('runs import_exit=%d ok=%d/%d error_lines=%d' % (import_code, good, args.repeats, error_lines))
    check.say('sentinel ' + sentinel)
    if failures or warnings != 0 or errors != 0 or len(from_bundle) != len(installed):
        return check.finish(False, '%d failures, warnings=%d errors=%d, %d package(s) not from the bundle; see %s' % (
            failures, warnings, errors, len(installed) - len(from_bundle), check.logs / 'run.fail.txt'))
    return check.finish(True, '%d runs' % args.repeats)


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 10))
