#!/usr/bin/env python3
"""C# glue checks: GodotSharp's hand-written glue in a running engine.

A headless C# project whose scene runs fixed checks and prints one line for each:
MD5 and SHA-1 digests of known strings through StringExtensions (computed by the engine's
HashingContext), CasecmpTo and NocasecmpTo results equal to the engine's and the obsolete
CompareTo's culture comparison, each under the en-US and tr-TR cultures, and IDisposable on
Array<T> and Dictionary<TKey, TValue>, including the untyped collection they wrap.

The editor imports the project once and runs the scene <repeats> times. Every start must exit 0 with
no ERROR line. Every run must print every check as passed and the closing count line. Headless,
dummy renderer: no window. Exit 0 means pass.

For the gate runner (gates/registry.json, R6-csharp-glue) the summary ends with
"<passed> of <total> passed": the import, then for each run a clean exit and every check, so
1 + <repeats> * (1 + CHECKS) in all.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'tests'))
import editor_check

FILES = ('project.godot', 'main.tscn', 'GlueCheck.cs', 'GlueCheck.csproj')
CHECKS = (
    'md5-empty', 'md5-abc', 'md5-fox', 'md5-buffer',
    'sha1-empty', 'sha1-abc', 'sha1-fox', 'sha1-buffer',
    'casecmp-engine-en-US', 'nocasecmp-engine-en-US', 'compareto-culture-en-US',
    'casecmp-engine-tr-TR', 'nocasecmp-engine-tr-TR', 'compareto-culture-tr-TR',
    'array-typed-dispose-wrapped', 'array-typed-dispose-converted', 'array-typed-using-twice',
    'dictionary-typed-dispose-wrapped', 'dictionary-typed-dispose-converted', 'dictionary-typed-using-twice',
    'dictionary-derived-dispose',
)
DECIDING = r'^\s*ERROR:|FATAL|Unhandled exception|EGP_GLUE|\.NET location|Framework:'


def errors(code, text, expected_code=0):
    """Why a start fails as a whole; empty when it exited with expected_code and printed no ERROR line."""
    found = []
    if code != expected_code:
        found.append('exit %d, expected %d' % (code, expected_code))
    bad = [x for x in text.splitlines() if re.match(r'\s*ERROR:', x) or 'FATAL' in x or 'Unhandled exception' in x]
    if bad:
        found.append('%d ERROR line(s)' % len(bad))
    return found


def results(text):
    """Each check's verdict in one run: name -> None when it passed, else the reason."""
    verdicts = {name: 'no result line' for name in CHECKS}
    for line in text.splitlines():
        passed = re.match(r'^EGP_GLUE PASS (\S+)$', line)
        failed = re.match(r'^EGP_GLUE FAIL (\S+): (.*)$', line)
        if passed and passed.group(1) in verdicts:
            verdicts[passed.group(1)] = None
        elif failed and failed.group(1) in verdicts:
            verdicts[failed.group(1)] = failed.group(2)
    return verdicts


def run_problems(code, text, verdicts):
    """Why a run is not clean: exit code, ERROR lines and the closing count line, apart from each check's own verdict.
    The scene quits with 1 exactly when it reported a failed check, and its count line names that many failures."""
    reported = sum(1 for v in verdicts.values() if v and v != 'no result line')
    found = errors(code, text, 1 if reported else 0)
    closing = re.findall(r'^EGP_GLUE checks=(\d+) failed=(\d+)$', text, re.M)
    if closing != [(str(len(CHECKS)), str(reported))]:
        found.append('count line %s, expected checks=%d failed=%d' % (
            ' '.join('checks=%s failed=%s' % c for c in closing) or 'missing', len(CHECKS), reported))
    return found


def body(args):
    check = editor_check.Check('csharp-glue', 'CSHARP_GLUE', args, HERE, FILES)
    code, log = check.dotnet('build', 'build', check.project / 'GlueCheck.csproj', '-c', 'Debug', '-p:UseSharedCompilation=false')
    if code:
        return check.finish(False, 'build; see %s' % check.fail_file('build', 'build exit=%d' % code, log, r'error|rror:', 20))
    failures = 0
    code, log = check.editor('import', '--import', timeout=600)
    why = errors(code, editor_check.read(log))
    if why:
        failures += 1
        check.say('FAIL  import (first start) %s (see %s)' % ('; '.join(why), check.fail_file('import', 'import ' + '; '.join(why), log, DECIDING)))
    else:
        check.say('PASS  import (first start)')
    for i in range(1, args.repeats + 1):
        code, log = check.editor('run-%d' % i, timeout=300)
        text = editor_check.read(log)
        verdicts = results(text)
        why = run_problems(code, text, verdicts)
        if why:
            failures += 1
            check.say('FAIL  run %d clean exit: %s (see %s)' % (i, '; '.join(why),
                      check.fail_file('run-%d' % i, 'run %d %s' % (i, '; '.join(why)), log, DECIDING)))
        else:
            check.say('PASS  run %d clean exit' % i)
        for name, reason in verdicts.items():
            if reason is None:
                check.say('PASS  run %d %s' % (i, name))
            else:
                failures += 1
                check.say('FAIL  run %d %s: %s (see %s)' % (i, name, reason,
                          check.fail_file('run-%d' % i, 'run %d %s: %s' % (i, name, reason), log, DECIDING)))
    total = 1 + args.repeats * (len(CHECKS) + 1)
    check.say('%d of %d passed' % (total - min(failures, total), total))
    return check.finish(failures == 0, '%d failures, %d runs + import' % (failures, args.repeats))


if __name__ == '__main__':
    sys.exit(editor_check.main(body, __doc__, 1))
