"""Offline GDExtension compatibility fixture staging and socket-free execution."""
import argparse
import ctypes
import ctypes.util
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys
import time


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, data):
    path = Path(path)
    data = data.encode() if isinstance(data, str) else data
    if not path.exists() or path.read_bytes() != data:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def record(path, data):
    write(path, json.dumps(data, indent=2) + '\n')


def local_output(root, path):
    path = Path(path).resolve()
    if not path.is_relative_to((root / '.egp-data').resolve()):
        raise ValueError(f'generated output must stay under workspace .egp-data: {path}')
    return path


def socket_filter():
    """Inherited Linux seccomp filter: no socket creation or network listeners."""
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    lib = ctypes.CDLL(ctypes.util.find_library('seccomp') or 'libseccomp.so.2')
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    context = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not context:
        os._exit(126)
    for name in (b'socket', b'socketpair', b'bind', b'listen', b'connect', b'accept', b'accept4'):
        number = lib.seccomp_syscall_resolve_name(name)
        if number >= 0 and lib.seccomp_rule_add(context, 0x00050000 | errno.EPERM, number, 0) != 0:
            os._exit(126)
    if lib.seccomp_load(context) != 0:
        os._exit(126)
    lib.seccomp_release(context)


def execute(argv, cwd, evidence, phase):
    if sys.platform != 'linux':
        raise ValueError('socket-free editor execution currently qualified only on Linux')
    if not ctypes.util.find_library('seccomp'):
        raise ValueError('libseccomp is required for socket-free execution; no automatic install')
    evidence.mkdir(parents=True, exist_ok=True)
    userdata = evidence / 'userdata'
    env = os.environ.copy()
    env.update(DOTNET_EnableDiagnostics='0', DOTNET_CLI_TELEMETRY_OPTOUT='1',
               XDG_DATA_HOME=str(userdata / 'data'), XDG_CONFIG_HOME=str(userdata / 'config'),
               XDG_CACHE_HOME=str(userdata / 'cache'), DOTNET_CLI_HOME=str(userdata / 'dotnet'),
               APPDATA=str(userdata / 'roaming'), LOCALAPPDATA=str(userdata / 'local'))
    row = dict(command=[str(x) for x in argv], cwd=str(cwd), expected='exit 0; socket syscalls denied by inherited seccomp filter',
               socket_free=True, started=time.time())
    proc = subprocess.Popen(row['command'], cwd=cwd, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, preexec_fn=socket_filter)
    row['pid'] = proc.pid
    record(evidence / (phase + '.running.json'), row)
    try:
        stdout, stderr = proc.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        row['timed_out'] = True
    row.update(exit=proc.returncode, stdout=stdout, stderr=stderr, finished=time.time())
    write(evidence / (phase + '.stdout.log'), stdout)
    write(evidence / (phase + '.stderr.log'), stderr)
    record(evidence / (phase + '.json'), row)
    return row


def editor_input(raw):
    if not raw:
        raise ValueError('explicit matching editor required: --egp_compatibility_editor or --egp_editor')
    editor = Path(raw).resolve()
    if not editor.is_file() or not os.access(editor, os.X_OK):
        raise ValueError(f'editor executable missing: {editor}')
    return editor


def prepare(root, output, editor):
    editor_hash = sha(editor)
    cache = root / '.egp-data/cache/godot-api' / editor_hash / 'compatibility-interface'
    header = cache / 'gdextension_interface.h'
    receipt = cache / 'receipt.json'
    cache.mkdir(parents=True, exist_ok=True)
    old = json.loads(receipt.read_text()) if receipt.exists() else {}
    if not header.exists() or old.get('header_sha256') != sha(header) or old.get('editor_sha256') != editor_hash:
        dump = cache / 'dump'
        dump.mkdir(exist_ok=True)
        write(dump / 'project.godot', 'config_version=5\n')
        command = [editor, '--headless', '--rendering-method', 'dummy', '--rendering-driver', 'dummy', '--path', dump, '--dump-gdextension-interface', '--quit']
        row = execute(command, dump, cache / 'evidence', 'dump-interface')
        generated = dump / 'gdextension_interface.h'
        if row['exit'] != 0 or not generated.is_file():
            raise ValueError(f'matching-editor interface generation failed; see {cache / "evidence"}')
        if sha(editor) != editor_hash:
            raise ValueError('editor changed during interface generation; retry after producer handoff')
        write(header, generated.read_bytes())
        record(receipt, dict(editor=str(editor), editor_sha256=sha(editor), header_sha256=sha(header), command=row['command'], exit=row['exit']))
    if b'GDExtensionInterfaceRegisterMainLoopCallbacks' not in header.read_bytes():
        raise ValueError('matching editor header lacks required main-loop callback interface (Godot 4.5+)')
    if sha(editor) != editor_hash:
        raise ValueError('editor changed while preparing compatibility interface')
    write(output / 'interface/deps/gdextension_interface.h', header.read_bytes())
    record(output / 'interface/receipt.json', dict(editor=str(editor), editor_sha256=sha(editor),
            cache_header=str(header), header_sha256=sha(header)))


def references(manifest):
    if not manifest:
        return []
    manifest = Path(manifest).resolve()
    data = json.loads(manifest.read_text())
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('references'), list) or not data['references']:
        raise ValueError('reference manifest requires version 1 and a nonempty references list')
    result, names = [], set()
    for item in data['references']:
        if not isinstance(item, dict):
            raise ValueError('reference manifest entries must be objects')
        name = item.get('name', '')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or name in names:
            raise ValueError(f'invalid/duplicate reference name: {name}')
        names.add(name)
        path = Path(item['path'])
        if not path.is_absolute():
            path = manifest.parent / path
        path = path.resolve()
        expected = item.get('sha256', '')
        if not re.fullmatch(r'[0-9a-f]{64}', expected) or sha(path) != expected:
            raise ValueError(f'local reference SHA-256 mismatch: {name}')
        result.append((name, path, expected))
    return result


def test_data(api):
    def token(text):
        if not isinstance(text, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', text) or len(text) >= 128:
            raise ValueError(f'API name is unsafe for the preserved native fixture: {text!r}')
        return text
    def method_hash(method):
        value = method['hash']
        if type(value) is not int or not 0 <= value <= 0xffffffff:
            raise ValueError('API method hash must be an unsigned 32-bit integer')
        return value
    classes = [f"{token(cls['name'])} {token(method['name'])} {method_hash(method)}\n"
               for cls in api['classes'] for method in cls.get('methods', []) if not method.get('is_virtual')]
    variants = next((enum['values'] for enum in api['global_enums'] if enum['name'] == 'Variant.Type'), None)
    if variants is None:
        raise ValueError('reference API is missing Variant.Type')
    types = {v['name'].removeprefix('TYPE_').lower().replace('_', ''): v['value'] for v in variants}
    builtins = [f"{types[cls['name'].lower()]} {token(method['name'])} {method_hash(method)}\n"
                for cls in api['builtin_classes'] for method in cls.get('methods', [])]
    utility = [f"{token(method['name'])} {method_hash(method)}\n" for method in api['utility_functions']]
    if not classes or not builtins or not utility:
        raise ValueError('reference API must supply nonempty class, builtin and utility method sets')
    return {'class_methods.txt': classes, 'builtin_methods.txt': builtins, 'utility_functions.txt': utility}


def stage(root, output, library, manifest):
    library = local_output(root, library)
    if not library.is_file():
        raise ValueError(f'build egp-compatibility-native first: {library}')
    refs = references(manifest)
    projects = []
    source = root / 'egp-engine/tests/compatibility_test/godot/project.godot'
    for name, api, digest in refs:
        project = output / 'projects' / (name + '-' + digest[:12])
        project.mkdir(parents=True, exist_ok=True)
        write(project / 'project.godot', source.read_bytes() + b'\n[physics]\n2d/physics_engine="Dummy"\n3d/physics_engine="Dummy"\n')
        write(project / 'main.tscn', '[gd_scene format=3]\n\n[node name="CompatibilityMain" type="Node"]\n')
        write(project / '.godot/extension_list.cfg', 'res://compatibility_test.gdextension\n')
        write(project / library.name, library.read_bytes())
        write(project / 'compatibility_test.gdextension', '[configuration]\nentry_symbol="compatibility_test_init"\ncompatibility_minimum="4.1"\n\n[libraries]\nlinux.debug.x86_64="res://' + library.name + '"\nlinux.release.x86_64="res://' + library.name + '"\n')
        lists = test_data(json.loads(api.read_text()))
        for filename, lines in lists.items():
            write(project / filename, ''.join(lines))
        projects.append(dict(name=name, project=str(project), reference=str(api), reference_sha256=digest,
                             counts={key:len(value) for key,value in lists.items()},
                             data_sha256={key:sha(project / key) for key in lists}))
    result = dict(library=str(library), library_sha256=sha(library), projects=projects,
                  historical_reference_inputs='Only explicitly supplied local reference manifests are covered; historical releases without inputs remain unavailable.',
                  execution='NOT RUN')
    record(output / 'stage.json', result)
    return result


def _run_attempt(root, output, library, manifest, editor):
    # Runtime preflight belongs to the attempt, so even invalid CLI inputs
    # replace a stale latest-success index with a retained terminal failure.
    editor = editor_input(editor)
    if not library:
        raise ValueError('native --library required')
    staged = stage(root, output, library, manifest)
    if not staged['projects']:
        raise ValueError('execution requires explicit local --egp_compatibility_references manifest; no historical API downloads')
    results = []
    for item in staged['projects']:
        project = Path(item['project'])
        logs = project / 'evidence'
        command = [editor, '--headless', '--rendering-method', 'dummy', '--rendering-driver', 'dummy', '--audio-driver', 'Dummy', '--path', project,
                   '--quit-after', '5', 'res://main.tscn']
        checked = execute(command, project, logs, 'check-non-editor')
        transcript = checked['stdout'] + checked['stderr']
        failure_markers = ['Outcome = FAILURE', 'Error loading extension', 'Failed to load interface method',
                           'Method bind not found:', 'Utility function not found:', 'Failed to open file `',
                           'has changed and no compatibility fallback has been provided', 'ERROR:']
        passed = checked['exit'] == 0 and not checked.get('timed_out') and 'Outcome = SUCCESS' in transcript and 'COMPATIBILITY TEST FINISHED.' in transcript and not any(x in transcript for x in failure_markers)
        results.append(dict(reference=item['name'], passed=passed, engine_exit=checked['exit'], logs=str(logs), counts=item['counts']))
    result = dict(editor=str(editor), editor_sha256=sha(editor), socket_free=True, startup='non-editor; explicit native Node scene and generated extension list', checks=results,
                  passed=sum(row['passed'] for row in results), total=len(results), historical_inputs='Not implied by a matching-current-API self-check')
    return result


def run(root, output, library, manifest, editor):
    # Build staging remains deterministic; runtime projects and their evidence
    # belong to one invocation, including failed attempts and changed inputs.
    output = local_output(root, output)
    output.mkdir(parents=True, exist_ok=True)
    attempts = output / 'attempts'
    attempts.mkdir(parents=True, exist_ok=True)
    attempt = Path(tempfile.mkdtemp(prefix='runtime-', dir=attempts))
    try:
        result = _run_attempt(root, attempt, library, manifest, editor)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result = dict(state='FAILED', error=str(error), checks=[], passed=0, total=0,
                      attempt=str(attempt))
        record(attempt / 'runtime.json', result)
        record(output / 'runtime.json', result)
        raise
    result.update(state='COMPLETE', attempt=str(attempt))
    record(attempt / 'runtime.json', result)
    # Keep the existing consumer contract as a latest-result index. Its logs
    # always name the immutable attempt, never deterministic build projects.
    record(output / 'runtime.json', result)
    if result['passed'] != result['total']:
        raise ValueError(f'compatibility result failed: {result["passed"]}/{result["total"]}; engine exit 0 alone is insufficient; see {attempt / "runtime.json"}')
    print(f'[egp-compatibility-test] {result["passed"]}/{result["total"]} references passed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'stage', 'run'])
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--editor')
    parser.add_argument('--library', type=Path)
    parser.add_argument('--references')
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        output = local_output(root, args.output)
        output.mkdir(parents=True, exist_ok=True)
        if args.action == 'prepare':
            prepare(root, output, editor_input(args.editor))
        elif args.action == 'stage':
            if not args.library: raise ValueError('native --library required')
            result = stage(root, output, args.library, args.references)
            print(json.dumps(result, indent=2))
        else:
            run(root, output, args.library, args.references, args.editor)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f'compatibility: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
