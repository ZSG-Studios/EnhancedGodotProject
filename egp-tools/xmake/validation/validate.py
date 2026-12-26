"""Consumer checks for the xmake validation lane; no default engine launch.

Three parts: catalog (scene catalog and scenario matrix structure), bindings (the generator DLL contract) and runtime
(strict readiness fixtures). --require names the parts this call must run (default: all three). Every part is reported
PASS, FAIL or NOT RUN with its reason, and the status is PASS only when every required part ran and passed; a required
part that did not run fails the result by name. The scenario matrix cases themselves are run by gate R6-matrix, not here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "managed"))
import dotnet_contract
import re
import subprocess

# Preserve the readiness IDs, completion expressions and frame budgets.
SCENARIOS = {
    'ecs-physics': ('test_ecs_physics.tscn', 600, r'^\[ecs-physics\] ([1-9]\d*)/\1 passed\s*$', True),
    'rollback-2d': ('test_rollback.tscn', 1200, r'^\[rollback\] ALL PASSED\s*$', True),
    'joltln-2d': ('test_joltln.tscn', 1800, r'^\[joltln\] ALL PASSED\s*$', False),
    'joltln-3d': ('test_joltln_3d.tscn', 1800, r'^\[joltln3d\] ([1-9]\d*)/\1 passed\s*$', False),
    'litenet': ('test_litenet.tscn', 1200, r'^\[litenet\] ([1-9]\d*)/\1 passed\s*$', False),
    'ecs-litenet': ('test_ecs_litenet.tscn', 1800, r'^\[ecs-litenet\] ([1-9]\d*)/\1 passed\s*$', False),
    'limboai': ('test_limboai.tscn', 600, r'^LimboAI: [1-9]\d* checks passed, exit 0\s*$', True),
    'opus': ('test_opus.tscn', 600, r'^\[opus\] ([1-9]\d*)/\1 passed\s*$', True),
}
PARTS = ('catalog', 'bindings', 'runtime')


def completed(text, code, expression):
    return (code == 0 and re.search(r'^(?:PASS |\[PASS\] )', text, re.M)
            and re.search(expression, text, re.M)
            and not re.search(r'^(?:FAIL |\[FAIL\] |(?:SCRIPT )?ERROR:)', text, re.M))


def invoke(argv, cwd, expected, evidence, timeout=120):
    kwargs = {}
    if sys.platform != 'win32':
        import resource
        def no_core():
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        kwargs['preexec_fn'] = no_core
    try:
        result = subprocess.run(argv, cwd=cwd, text=True, capture_output=True, timeout=timeout, **kwargs)
        row = dict(command=argv, cwd=str(cwd), expected=expected, exit=result.returncode,
                   stdout=result.stdout, stderr=result.stderr)
    except subprocess.TimeoutExpired as error:
        row = dict(command=argv, cwd=str(cwd), expected=expected, exit=None,
                   error=f'timeout after {timeout} seconds', stdout=str(error.stdout or ''), stderr=str(error.stderr or ''))
    evidence.append(row)
    return row


def bindings_contract(dll, scratch, evidence):
    """Exercise real generator output, stable output and destructive-input rejection."""
    out = scratch / 'Generated.cs'
    api = scratch / 'extension_api.json'
    data = {'classes': [
        {'name': 'Node', 'api_type': 'core', 'is_instantiable': True},
        {'name': 'MigrationProbe', 'api_type': 'extension', 'inherits': 'RefCounted',
         'is_instantiable': True, 'methods': [{'name': 'answer', 'is_static': False,
         'is_virtual': False, 'return_value': {'type': 'int'}, 'arguments': []}]}]}
    api.write_text(json.dumps(data))
    dotnet_contract.runtime_config(Path(dll).with_suffix('.runtimeconfig.json'))
    dotnet_contract.probe('dotnet', scratch)
    cmd = ['dotnet', str(dll), str(api), str(out)]
    row = invoke(cmd, scratch, 'exit 0 and typed MigrationProbe wrapper', evidence)
    if row['exit'] != 0 or not out.is_file():
        raise ValueError('binding generator did not produce output')
    code = out.read_text()
    for token in ['namespace Gde.Generated', 'sealed class MigrationProbe', 'long Answer(', 'Call("answer")']:
        if token not in code:
            raise ValueError(f'generated wrapper missing consumer contract: {token}')
    if 'sealed class Node :' in code:
        raise ValueError('generator emitted core engine wrapper')
    original = out.read_bytes()
    if invoke(cmd, scratch, 'exit 0 and byte-stable output', evidence)['exit'] != 0 or out.read_bytes() != original:
        raise ValueError('generator output is not deterministic')
    for invalid in [{'classes': [{'name': 'Node', 'api_type': 'core'}]}, None]:
        api.write_text(json.dumps(invalid) if invalid else '{broken')
        row = invoke(cmd, scratch, 'nonzero exit and existing generated output preserved', evidence)
        if row['exit'] in (None, 0) or out.read_bytes() != original:
            raise ValueError('invalid API input did not fail while preserving generated output')
    return hashlib.sha256(original).hexdigest()


def runtime_preflight(root, project, editor, checks):
    if not project or not editor or not checks:
        raise ValueError('runtime requires explicit scratch --project, --editor and --checks')
    project, editor = Path(project).resolve(), Path(editor).resolve()
    if not project.is_relative_to((root / '.egp-data/tests').resolve()):
        raise ValueError('runtime project must be a disposable project under .egp-data/tests')
    selected = checks.split(',')
    for key in selected:
        if key not in SCENARIOS or not SCENARIOS[key][3]:
            raise ValueError(f'network/unknown fixture prohibited in this socket-free lane: {key}')
        if not (project / 'tests' / SCENARIOS[key][0]).is_file():
            raise ValueError(f'fixture scene absent: {key}')
    if not editor.is_file() or not (project / 'project.godot').is_file():
        raise ValueError('matching editor and prebuilt/imported scratch project required')
    return project, editor, selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--generated-root', type=Path, help='explicit isolated .egp-data root for mutable validation output')
    parser.add_argument('--bindings', type=Path, help='explicit xmake-built gde-csgen.dll')
    parser.add_argument('--runtime', action='store_true')
    parser.add_argument('--runtime-only', action='store_true', help='explicit authored runtime-only fixture mode')
    parser.add_argument('--pwsh', default='pwsh', help='PowerShell executable for the strict readiness runner')
    parser.add_argument('--runtime-timeout-seconds', type=int, default=120, help='owned native-process timeout; outer controller allows cleanup grace')
    parser.add_argument('--project')
    parser.add_argument('--editor')
    parser.add_argument('--checks')
    parser.add_argument('--require', default=','.join(PARTS),
                        help='comma-separated parts this call must run: ' + ', '.join(PARTS) + ' (default: all)')
    args = parser.parse_args()
    required = [part for part in args.require.split(',') if part]
    unknown = sorted(set(required) - set(PARTS))
    if unknown or not required:
        parser.error('--require takes a non-empty list of: ' + ', '.join(PARTS) + (f' (unknown: {", ".join(unknown)})' if unknown else ''))
    if args.runtime_only and not args.runtime:
        parser.error('--runtime-only requires --runtime')
    if not 1 <= args.runtime_timeout_seconds <= 2147483:
        parser.error('--runtime-timeout-seconds must be between 1 and 2147483')
    root = args.root.resolve()
    data_root = root / '.egp-data'
    if args.generated_root is not None:
        data_root = args.generated_root
        if (not data_root.is_absolute() or data_root.name != '.egp-data'
                or data_root.parent == Path(data_root.anchor)):
            parser.error('--generated-root must be an absolute isolated .egp-data root')
        data_root = data_root.resolve()
    scratch = data_root / 'tests/xmake-migration/worker-3/validation'
    scratch.mkdir(parents=True, exist_ok=True)
    evidence = []
    parts = {part: 'NOT RUN' for part in PARTS}
    result = {'status': 'FAIL', 'required': required, 'parts': parts, 'commands': evidence}
    try:
        parts['catalog'] = 'FAIL'
        for scene, _, _, _ in SCENARIOS.values():
            if not (root / 'egp-validation/project-overlay/tests' / scene).is_file():
                raise ValueError(f'validation catalog source scene absent: {scene}')
        result['catalog'] = {key: {'scene': row[0], 'frame_cap': row[1], 'socket_free': row[3]} for key, row in SCENARIOS.items()}
        matrix_path = root / 'egp-tools/test-matrix.json'
        matrix_bytes = matrix_path.read_bytes()
        matrix = json.loads(matrix_bytes)
        ids = [case['id'] for case in matrix['cases']]
        if len(ids) != len(set(ids)):
            raise ValueError('duplicate scenario matrix ID')
        for case in matrix['cases']:
            scene = case['scene']
            if not scene.startswith('res://tests/'):
                raise ValueError(f'unsafe matrix scene: {scene}')
            scene_path = (root / 'egp-validation/project-overlay' / scene[6:]).resolve()
            if not scene_path.is_relative_to((root / 'egp-validation/project-overlay').resolve()) or not scene_path.is_file():
                raise ValueError(f'matrix scene source absent or outside overlay: {scene}')
        result['scenario_matrix'] = {'path': str(matrix_path), 'sha256': hashlib.sha256(matrix_bytes).hexdigest(), 'cases': ids,
                                     'cases_run_by': 'gate R6-matrix'}
        parts['catalog'] = 'PASS'

        if args.bindings:
            parts['bindings'] = 'FAIL'
            result['generated_sha256'] = bindings_contract(args.bindings.resolve(), scratch, evidence)
            parts['bindings'] = 'PASS'
        else:
            parts['bindings'] = 'NOT RUN: no --bindings generator DLL given'
        if args.runtime:
            parts['runtime'] = 'FAIL'
            project, editor, selected = runtime_preflight(root, args.project, args.editor, args.checks)
            # Consumers must build/import through their owning xmake targets first.
            for key in selected:
                cmd = [args.pwsh, '-NoLogo', '-NoProfile', '-NonInteractive', '-File',
                       str(root / 'egp-tools/run-readiness.ps1'), '-Check', key, '-SkipBuild',
                       '-ProjectPath', str(project), '-EditorPath', str(editor),
                       '-TimeoutSeconds', str(args.runtime_timeout_seconds), '-Python', sys.executable]
                if args.runtime_only:
                    cmd.append('-RuntimeOnly')
                row = invoke(cmd, scratch, 'strict readiness assertions/completion, verbose lifecycle/source and native exit', evidence,
                             timeout=args.runtime_timeout_seconds + 60)
                if row['exit'] != 0:
                    raise ValueError(f'fixture failed, crashed or did not complete: {key}')
            parts['runtime'] = 'PASS: ' + ','.join(selected)
        else:
            parts['runtime'] = 'NOT RUN: --runtime not given'
    except (ValueError, OSError) as error:
        result['error'] = str(error)
        for part, state in parts.items():
            if state == 'NOT RUN':
                parts[part] = 'NOT RUN: stopped by the error above'
    missing = [f'{part} ({parts[part]})' for part in required if not parts[part].startswith('PASS')]
    if missing:
        result['failed_required'] = missing
    else:
        result['status'] = 'PASS'
    (scratch / 'receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
