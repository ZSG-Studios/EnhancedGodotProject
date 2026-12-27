#!/usr/bin/env python3
"""Explicit dev-server quality registry; process evidence is not product acceptance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_identity
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'egp-tools/xmake/validation'))
import job_storage

# These are unconditional imports for a minimal projection, not optional cleanup tools.
STORAGE_HELPER = 'egp-tools/xmake/validation/job_storage.py'
EXECUTOR_PROJECTION_INPUTS = ('egp-validation/tests/run_quality_registry.py',
    'egp-validation/tests/host_identity.py', STORAGE_HELPER)
STORAGE_CONSUMERS = frozenset(('egp-validation/tests/run_quality_registry.py',
    'egp-tools/xmake/validation/matrix.py', 'egp-tools/xmake/validation/native.py',
    'egp-tools/xmake/build/egp_build.py', 'egp-validation/tests/quality_tooling/test_n0_runner.py',
    'egp-validation/tests/quality_tooling/test_registry_n0.py',
    'egp-validation/tests/test_quality_registry.py'))

KINDS = {'source-check', 'native-test', 'product-runtime-gate'}
TOOLS = {'python', 'xmake', 'powershell', 'dotnet', 'cxx', 'git'}
TOKEN = re.compile(r'\{([a-z][a-z0-9_:-]*)\}')
IDENTIFIER = re.compile(r'[a-z][a-z0-9_-]*\Z')


def require(value, message):
    if not value:
        raise ValueError(message)


def git_selection(selected, tools):
    require('git' not in tools or any('git' in entry['requirements']['tools'] for entry in selected), 'Unused Git tool mapping')


def git_binding(entry, tools, environment):
    """Bind bare Git lookup without changing PATH or invoking any executable."""
    if 'git' not in entry['requirements']['tools']:
        return None
    declared = tools.get('git')
    require(isinstance(declared, str) and Path(declared).is_absolute(), 'Missing absolute tool: git')
    path = environment.get('PATH')
    require(isinstance(path, str) and bool(path), 'Git requires explicit child PATH')
    # Never accept empty/relative PATH components that search the working tree.
    require(all(part and Path(part).is_absolute() for part in path.split(os.pathsep)), 'Git requires absolute PATH components')
    found = shutil.which('git', path=path)
    require(found and Path(found).is_absolute(), 'Git absent from declared child PATH')
    require(Path(found).resolve() == Path(declared).resolve(), 'Git lookup differs from declared tool')
    return dict(path=str(Path(declared).resolve()), lookup=str(Path(found).resolve()))


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def physical(path):
    p = Path(path).absolute()
    require(not any(q.is_symlink() for q in (p, *p.parents)), 'Linked path refused: ' + str(p))
    return p.resolve()


def server_platform(host, source, data):
    # One rule for both platforms: the build home's declared host file (see host_identity.py).
    return host_identity.admit(host, [source, data])


def read_registry(path):
    data = json.loads(path.read_text())
    require(set(data) == {'schema', 'entries'} and data['schema'] == 1, 'Unknown registry schema')
    require(isinstance(data['entries'], list) and data['entries'], 'Empty registry')
    seen = set()
    for entry in data['entries']:
        require(isinstance(entry, dict), 'Entry must be an object')
        require(set(entry) - {'notes', 'na'} == {'id', 'owner', 'kind', 'platforms', 'argv', 'inputs', 'requirements', 'env'}, 'Unknown/missing entry fields')
        # Optional remarks for people, for example why a count differs by platform. They change nothing that runs.
        require(isinstance(entry.get('notes', []), list) and all(isinstance(x, str) and x for x in entry.get('notes', [])), 'notes must be a list of nonempty strings')
        name = entry['id']
        require(isinstance(name, str) and IDENTIFIER.fullmatch(name) and name not in seen, 'Duplicate/invalid registry ID')
        seen.add(name)
        require(isinstance(entry['owner'], str) and entry['owner'], 'Missing owner')
        require(entry['kind'] in KINDS, 'Unknown check kind')
        require(isinstance(entry['platforms'], list) and entry['platforms'] and set(entry['platforms']) <= {'linux', 'windows'}, 'Invalid platforms')
        # No check is optional: a platform an entry leaves out is named in na with the reason it cannot apply there.
        na = entry.get('na', {})
        require(isinstance(na, dict) and set(na) == {'linux', 'windows'} - set(entry['platforms'])
                and all(isinstance(x, str) and x.strip() for x in na.values()), 'Each platform left out needs its reason in na, and only those')
        req = entry['requirements']
        require(isinstance(req, dict) and set(req) == {'tools', 'artifacts'}, 'Invalid requirements')
        require(isinstance(req['tools'], list) and set(req['tools']) <= TOOLS, 'Unknown required tool')
        require(isinstance(req['artifacts'], list) and all(isinstance(x, str) and IDENTIFIER.fullmatch(x) for x in req['artifacts']), 'Invalid artifact names')
        require(isinstance(entry['argv'], list) and entry['argv'] and all(isinstance(x, str) and x and '\x00' not in x for x in entry['argv']), 'argv must be nonempty strings')
        require(entry['argv'][0] in {'{' + x + '}' for x in req['tools']}, 'argv executable must be a declared tool')
        require(isinstance(entry['inputs'], list) and entry['inputs'] and all(isinstance(x, str) and x and not Path(x).is_absolute() and '..' not in Path(x).parts and '\\' not in x for x in entry['inputs']), 'Invalid source inputs')
        if STORAGE_CONSUMERS.intersection(entry['inputs']):
            require(STORAGE_HELPER in entry['inputs'], 'Missing unconditional cleanup helper projection input')
        require(isinstance(entry['env'], dict) and all(isinstance(k, str) and re.fullmatch(r'[A-Z][A-Z0-9_]*', k) and isinstance(v, str) and '\x00' not in v for k, v in entry['env'].items()), 'Invalid entry environment')
        allowed = {'source', 'output', 'host', *req['tools'], *('artifact:' + x for x in req['artifacts'])}
        for arg in [*entry['argv'], *entry['env'].values()]:
            require(all(m in allowed for m in TOKEN.findall(arg)), 'Unknown/undeclared placeholder')
            require('{' not in TOKEN.sub('', arg) and '}' not in TOKEN.sub('', arg), 'Malformed placeholder')
    return data


# A skipped test is not a pass: every check runs on both platforms or has a real equivalent there.
SKIP_TOTAL = re.compile(r'\bskipped=(\d+)\)|\b(\d+) skipped\b')
SKIP_CASE = re.compile(r' \.\.\. skipped\b|^SKIP\b')


def skipped_tests(log):
    """How many tests this log says were skipped: the largest total a runner printed ("OK (skipped=3)",
    "1 skipped") or, if larger, the number of single "... skipped" / "SKIP" lines."""
    totals, cases = [0], 0
    for line in Path(log).read_text(encoding='utf-8', errors='replace').splitlines():
        totals += [int(n) for pair in SKIP_TOTAL.findall(line) for n in pair if n]
        cases += bool(SKIP_CASE.search(line))
    return max(max(totals), cases)


def artifact_identity(row):
    require(isinstance(row, dict) and set(row) in ({'path', 'sha256'}, {'path', 'sha256', 'manifest'}), 'Invalid artifact declaration')
    require(isinstance(row['sha256'], str) and re.fullmatch(r'[0-9a-f]{64}', row['sha256']), 'Invalid artifact SHA256')
    require(Path(row['path']).is_absolute(), 'Artifact path must be absolute')
    path = physical(row['path'])
    if 'manifest' not in row:
        require(path.is_file() and digest(path) == row['sha256'], 'Artifact file absent/hash changed: ' + str(path))
        return dict(path=str(path), sha256=row['sha256'])
    require(Path(row['manifest']).is_absolute(), 'Absolute artifact manifest required')
    manifest = physical(row['manifest'])
    require(path.is_dir() and manifest.is_file() and digest(manifest) == row['sha256'], 'Artifact manifest absent/hash changed')
    files = json.loads(manifest.read_text())
    require(isinstance(files, dict) and files, 'Directory artifact requires nonempty relative-path/hash map')
    actual = {}
    for p in path.rglob('*'):
        require(not p.is_symlink(), 'Linked artifact entry')
        if p.is_file():
            actual[p.relative_to(path).as_posix()] = digest(p)
    require(actual == files, 'Directory artifact closure mismatch')
    return dict(path=str(path), sha256=row['sha256'], manifest=str(manifest), files=len(actual))


def execute(args):
    require(args.source_root.is_absolute(), 'Absolute source root required')
    source = physical(args.source_root)
    data = physical(args.data_root or source / '.egp-data')
    require(data.name == '.egp-data', 'Generated data root must name .egp-data')
    require(Path(args.output).is_absolute(), 'Absolute fresh output required')
    output = physical(args.output)
    require(output != data and output.is_relative_to(data) and not output.exists(), 'Output must be fresh beneath selected generated root')
    require(args.host.is_absolute(), 'Absolute host file required')
    host = server_platform(args.host, source, data)
    platform = host['platform']
    registry = physical(args.registry or source / 'egp-validation/tests/quality_registry.json')
    registry_bytes = registry.read_bytes()
    entries = read_registry(registry)['entries']
    selected = args.select.split(',')
    require(all(selected) and len(set(selected)) == len(selected), 'Explicit unique selection required')
    indexed = {x['id']: x for x in entries}
    require(all(x in indexed for x in selected), 'Unknown selected registry ID')
    selected = [indexed[x] for x in selected]
    inputs_path = physical(args.inputs) if args.inputs else None
    if inputs_path:
        require(args.inputs.is_absolute(), 'Absolute inputs manifest required')
    inputs = json.loads(inputs_path.read_text()) if inputs_path else {}
    inputs_sha256 = digest(inputs_path) if inputs_path else None
    executor_sha256 = digest(Path(__file__))
    storage_executor_sha256 = digest(Path(job_storage.__file__))
    require(isinstance(inputs, dict) and set(inputs) <= {'tools', 'artifacts'}, 'Invalid inputs manifest')
    tools = {'python': sys.executable, **inputs.get('tools', {})}
    for value in args.tool:
        name, separator, path = value.partition('=')
        require(separator and name in TOOLS, 'Expected --tool NAME=ABSOLUTE_PATH')
        tools[name] = path
    require(set(tools) <= TOOLS, 'Unknown tool mapping')
    git_selection(selected, tools)
    prepared = []
    tool_receipts = {}
    for entry in selected:
        require(platform in entry['platforms'], 'Selected check unsupported on this platform: ' + entry['id'])
        for tool in entry['requirements']['tools']:
            require(tool in tools and Path(tools[tool]).is_absolute(), 'Missing absolute tool: ' + tool)
            path = Path(tools[tool]).resolve()
            require(path.is_file() and (os.name == 'nt' or os.access(path, os.X_OK)), 'Tool is not executable: ' + str(path))
            tools[tool] = str(path)
            tool_receipts[tool] = dict(path=str(path), sha256=digest(path))
        artifacts = {}
        for name in entry['requirements']['artifacts']:
            require(name in inputs.get('artifacts', {}), 'Missing artifact: ' + name)
            artifacts[name] = artifact_identity(inputs['artifacts'][name])
        source_hashes = {}
        for relative in entry['inputs']:
            file = physical(source / relative)
            require(file.is_relative_to(source) and file.is_file(), 'Missing/escaping source: ' + relative)
            source_hashes[relative] = digest(file)
        prepared.append((entry, artifacts, source_hashes))
    output.mkdir(parents=True, exist_ok=False)
    with job_storage.workflow(output) as storage_owner:
        receipt = dict(schema=1, run_id=uuid.uuid4().hex, state='PLAN_ONLY' if args.plan else 'WORKING',
                       source_root=str(source), generated_root=str(data), platform=platform, host=host,
                       registry=str(registry), registry_sha256=hashlib.sha256(registry_bytes).hexdigest(),
                       executor_sha256=executor_sha256, storage_executor_sha256=storage_executor_sha256, tools=tool_receipts, selected=[x['id'] for x in selected], results=[],
                       inputs_manifest_sha256=inputs_sha256,
                       scope='Selected process outcomes only; native/product gates are separate')
        def save():
            (output / 'result.json').write_text(json.dumps(receipt, indent=2) + '\n')
        save()
        for entry, artifacts, source_hashes in prepared:
            child_output = output / entry['id']
            child_output.mkdir()
            values = dict(source=str(source), output=str(child_output), host=host['host_file'], **tools,
                          **{'artifact:' + name: row['path'] for name, row in artifacts.items()})
            def expand(value):
                return TOKEN.sub(lambda match: values[match[1]], value)
            argv = [expand(x) for x in entry['argv']]
            row = dict(id=entry['id'], owner=entry['owner'], kind=entry['kind'], argv=argv, cwd=str(source),
                       output=str(child_output), source_hashes=source_hashes, artifacts=artifacts, state='PLANNED', process_started=False)
            receipt['results'].append(row)
            environment = {k: v for k, v in os.environ.items() if not k.startswith('EGP_')}
            temporary = child_output / 'tmp'
            environment.update(PYTHONDONTWRITEBYTECODE='1', TMPDIR=str(temporary), TEMP=str(temporary), TMP=str(temporary),
                               XMAKE_CONFIGDIR=str(child_output / 'xmake-config'), XMAKE_GLOBALDIR=str(child_output / 'xmake-global'))
            environment.update({k: expand(v) for k, v in entry['env'].items()})
            binding = git_binding(entry, tools, environment)
            if binding is not None:
                row['git_binding'] = binding
            def changed_inputs():
                changed = []
                try:
                    for relative, sha in source_hashes.items():
                        if digest(physical(source / relative)) != sha:
                            changed.append(relative)
                    if registry.read_bytes() != registry_bytes:
                        changed.append(str(registry))
                    if digest(Path(job_storage.__file__)) != storage_executor_sha256:
                        changed.append('storage-executor')
                    if digest(Path(__file__)) != executor_sha256:
                        changed.append(str(Path(__file__)))
                    if inputs_path and digest(inputs_path) != inputs_sha256:
                        changed.append(str(inputs_path))
                    if git_binding(entry, tools, environment) != binding:
                        changed.append('tool:git-lookup')
                    for tool in entry['requirements']['tools']:
                        if digest(tools[tool]) != tool_receipts[tool]['sha256']:
                            changed.append('tool:' + tool)
                    for name, identity in artifacts.items():
                        if artifact_identity(inputs['artifacts'][name]) != identity:
                            changed.append('artifact:' + name)
                except (OSError, ValueError, TypeError, KeyError) as error:
                    changed.append(str(error))
                return changed
            if not args.plan:
                changed = changed_inputs()
                if changed:
                    row.update(state='FAIL', changed_inputs=changed, exit=None)
                    save()
                    continue
                temporary.mkdir()
                log = child_output / 'process.log'
                row.update(state='WORKING', log=str(log))
                save()
                try:
                    with log.open('w') as stream:
                        # On Windows the child gets its own console process group, so an operator's Ctrl+C or
                        # Ctrl+Break reaches the controller only, as a targeted SIGINT does on POSIX.
                        group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {}
                        process = subprocess.Popen(argv, cwd=source, env=environment, stdout=stream, stderr=subprocess.STDOUT, shell=False, **group)
                        row.update(pid=process.pid, process_started=True)
                        try:
                            save()
                            # A wait without a timeout cannot be interrupted on Windows; short waits let the
                            # interrupt through on both platforms.
                            while True:
                                try:
                                    row['exit'] = process.wait(timeout=0.2)
                                    break
                                except subprocess.TimeoutExpired:
                                    pass
                        except KeyboardInterrupt:
                            row.update(state='UNKNOWN', exit=None, next_action='Owner collects existing PID; no automatic restart or termination')
                            receipt.update(state='UNKNOWN', executed=sum(x['process_started'] for x in receipt['results']),
                                           failed=sum(x['state'] == 'FAIL' for x in receipt['results']))
                            save()
                            return 130
                    row['state'] = 'PASS' if row['exit'] == 0 else 'FAIL'
                    skipped = skipped_tests(log)
                    if skipped:
                        row.update(state='FAIL', skipped=skipped)
                except (OSError, ValueError) as error:
                    row.update(state='FAIL', error=str(error), exit=None)
                try:
                    row['log_sha256'] = digest(log)
                except OSError as error:
                    row.update(state='FAIL', error=str(error))
                changed = changed_inputs()
                if changed:
                    row.update(state='FAIL', changed_inputs=changed)
            save()
        if not args.plan:
            receipt['state'] = 'PASS' if all(x['state'] == 'PASS' for x in receipt['results']) else 'FAIL'
        receipt.update(executed=sum(x['process_started'] for x in receipt['results']),
                       failed=sum(x['state'] == 'FAIL' for x in receipt['results']))
        save()
        print(json.dumps(dict(state=receipt['state'], executed=receipt['executed'], failed=receipt['failed'], receipt=str(output / 'result.json'))))
        code = 1 if receipt['state'] == 'FAIL' else 0
        storage_owner.complete(code)
        return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--data-root', type=Path)
    parser.add_argument('--host', type=Path, required=True, help='host.json of this build home; children receive it as {host}')
    parser.add_argument('--registry', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--select', required=True)
    parser.add_argument('--tool', action='append', default=[])
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--plan', action='store_true')
    args = parser.parse_args()
    if os.name == 'nt':
        # A console Ctrl+Break, the interrupt that can target one process group, is handled like Ctrl+C.
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    try:
        return execute(args)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print('Quality registry: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
