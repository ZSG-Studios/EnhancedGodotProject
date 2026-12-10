"""Read actual public Box2D shape-order results from an isolated Windows fixture."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # classify.py, also for a Python that does not add the script folder
import host_identity
from classify import classify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--editor', type=Path, required=True)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', type=Path, required=True, help='host.json of this build home')
    parser.add_argument('--owned-runtime', type=Path, required=True)
    parser.add_argument('--variant', choices=['predecessor', 'successor'], required=True)
    args = parser.parse_args()
    host_identity.admit(args.host, [args.output.absolute()])
    args.output.mkdir(parents=True, exist_ok=False)
    commands = []
    common = [str(args.editor), '--headless', '--rendering-method', 'dummy',
              '--rendering-driver', 'dummy', '--audio-driver', 'Dummy',
              '--verbose', '--path', str(args.project)]
    for name, argv in [('import', common + ['--editor', '--import']),
                       ('runtime', [sys.executable, '-I', '-B', str(args.owned_runtime),
                                    '--timeout-seconds', '45', '--receipt',
                                    str(args.output / 'natural-cleanup.json'), '--',
                                    *common, '--quit-after', '1800'])]:
        with (args.output / (name + '.stdout.log')).open('w') as out, (args.output / (name + '.stderr.log')).open('w') as err:
            child = subprocess.Popen(argv, cwd=args.project, stdout=out, stderr=err)
            row = dict(name=name, argv=argv, pid=child.pid, exit=child.wait())
        commands.append(row)
        (args.output / 'phases.json').write_text(json.dumps(commands, indent=2) + '\n')
        print(json.dumps(row), flush=True)
        if name == 'import' and row['exit']:
            raise RuntimeError('Fixture import failed; preserve output.')
    stdout = (args.output / 'runtime.stdout.log').read_text(errors='replace')
    stderr = (args.output / 'runtime.stderr.log').read_text(errors='replace')
    checks = [json.loads(line[len('SHAPE_ORDER_CHECK '):]) for line in stdout.splitlines() if line.startswith('SHAPE_ORDER_CHECK ')]
    markers = [json.loads(line[len('SHAPE_ORDER_RESULT '):]) for line in stdout.splitlines() if line.startswith('SHAPE_ORDER_RESULT ')]
    servers = [json.loads(line[len('SHAPE_ORDER_SERVER '):]) for line in stdout.splitlines() if line.startswith('SHAPE_ORDER_SERVER ')]
    diagnostics = [line for line in (stdout + '\n' + stderr).splitlines()
                   if re.match(r'^\s*(?:ERROR:|SCRIPT ERROR:|Orphan StringName:|StringName: [1-9])', line)
                   or any(token in line for token in ['ObjectDB instances leaked', 'resources still in use at exit', 'Leaked instance:', 'RID allocations of type', 'Falling back to dummy PhysicsServer'])]
    cleanup = json.loads((args.output / 'natural-cleanup.json').read_text())
    complete = (len(checks) == 262 and len(markers) == 1 and markers[0]['total'] == 262
                and markers[0]['physicsFramesAfterFree'] == 3 and not diagnostics
                and cleanup.get('state') == 'DONE' and cleanup.get('source_stable') is True
                and cleanup.get('reason') is None and cleanup.get('remaining_pids') == [])
    failures = [row for row in checks if not row['passed']]
    complete = complete and markers[0]['failed'] == len(failures) and markers[0]['passed'] == len(checks) - len(failures)
    controls = [row for row in checks if not row['label'].startswith(('growth-centre-', 'remove-centre-'))]
    controls_pass = len(controls) == 6 and all(row['passed'] for row in controls)
    disposition = 'INCONCLUSIVE'
    if complete and controls_pass and not failures and commands[-1]['exit'] == 0:
        disposition = 'SUCCESSOR_PASS' if args.variant == 'successor' else 'PREDECESSOR_NONREPRODUCTION'
    elif (args.variant == 'predecessor' and complete and controls_pass and failures
          and commands[-1]['exit'] == 1
          and all(row['label'].startswith(('growth-centre-', 'remove-centre-')) for row in failures)):
        disposition = 'PREDECESSOR_FUNCTIONAL_FAILURE'
    result = dict(variant=args.variant, disposition=disposition, complete=complete,
                  servers=servers, checks=checks, markers=markers, failures=failures, diagnostics=diagnostics,
                  commands=commands, cleanup=cleanup,
                  stdout_sha256=hashlib.sha256((args.output / 'runtime.stdout.log').read_bytes()).hexdigest(),
                  stderr_sha256=hashlib.sha256((args.output / 'runtime.stderr.log').read_bytes()).hexdigest())
    verification = classify(result)
    result['initial_strict_disposition'] = disposition
    result['public_evidence_verification'] = verification
    disposition = verification['verdict']
    result['disposition'] = disposition
    (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(variant=args.variant, disposition=disposition, checks=len(checks), failed=len(failures))), flush=True)
    return 1 if disposition == 'INCONCLUSIVE' else 0


if __name__ == '__main__':
    raise SystemExit(main())
