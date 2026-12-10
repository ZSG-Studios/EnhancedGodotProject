"""engine-modules.json input_sha256: the build check (real engine_modules.lua through the pinned xmake) and the
refresh command (refresh_module_hashes.py).

Server: python -B THIS --xmake PINNED_XMAKE [--engine ENGINE_ROOT] -v
The xmake cases fail without --xmake or EGP_TEST_XMAKE. The real-tree case checks the committed engine-modules.json
against ENGINE_ROOT (default: the workspace's egp-engine), which must hold committed bytes.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
DEPENDENCIES = HERE.parent
WORKSPACE = DEPENDENCIES.parents[2]
OPTIONS = None

spec = importlib.util.spec_from_file_location('refresh_module_hashes', DEPENDENCIES / 'refresh_module_hashes.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_fixture(root, hashes=None, extra_files=()):
    """A workspace with one vendored library (a compiled source, its listed header, an unlisted header, a .c that
    a.c #includes and a data file), a library no group uses, the optional thorvg loaders and libraries, and the
    manifest. Every file under thirdparty/ is an input; the engine's own files under the exported "." are not."""
    engine = root / 'engine'
    sources = {'thirdparty/fx/a.c': b'#include "impl/inc.c"\nint a(void) { return 1; }\n',
               'thirdparty/fx/a.h': b'int a(void);\n',
               'thirdparty/fx/detail/b.inl': b'inline int b() { return 2; }\n',
               'thirdparty/fx/impl/inc.c': b'static int inc(void) { return 3; }\n',
               'thirdparty/fx/data/table.bin': b'\x00\x01\x02',
               'thirdparty/other/unused.c': b'int unused;\n'}
    (engine / 'core').mkdir(parents=True)
    (engine / 'core/engine.h').write_bytes(b'/* engine */\n')
    for name in refresh.OPTIONAL_INPUTS:
        sources[name] = b'/* loader */\n'
    for library in refresh.OPTIONAL_LIBRARIES:
        sources[library + '/fixture.h'] = b'/* header */\n'
    for name, data in sources.items():
        (engine / name).parent.mkdir(parents=True, exist_ok=True)
        (engine / name).write_bytes(data)
    manifest = root / 'workspace/egp-tools/xmake/dependencies/engine-modules.json'
    manifest.parent.mkdir(parents=True)
    data = {'version': 1, 'baseline_x86_64': {'linux': [], 'windows': []}, 'groups': [{
        'name': 'fixture', 'files': ['thirdparty/fx/a.c', *extra_files], 'headers': ['thirdparty/fx/a.h'],
        'includedirs': ['thirdparty/fx'], 'defines': [],
        'exports': {'includedirs': ['thirdparty/fx', '.'], 'defines': []}}],
        'input_sha256': hashes if hashes is not None else {name: sha(sources[name]) for name in sorted(sources)}}
    manifest.write_bytes((json.dumps(data, indent=2) + '\n').encode())
    return engine, manifest


def run_refresh(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = refresh.main([str(arg) for arg in argv])
    return code, out.getvalue().splitlines()


class RefreshCommandTests(unittest.TestCase):
    def test_refresh_records_every_selectable_input_sorted_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp), hashes={})
            code, lines = run_refresh('--engine', engine, '--manifest', manifest)
            self.assertEqual(code, 0, lines)
            recorded = json.loads(manifest.read_bytes())['input_sha256']
            self.assertEqual(list(recorded), sorted(['thirdparty/fx/a.c', 'thirdparty/fx/a.h', 'thirdparty/fx/detail/b.inl',
                                                     'thirdparty/fx/impl/inc.c', 'thirdparty/fx/data/table.bin',
                                                     'thirdparty/other/unused.c',
                                                     *refresh.OPTIONAL_INPUTS,
                                                     *(library + '/fixture.h' for library in refresh.OPTIONAL_LIBRARIES)]))
            self.assertEqual(recorded['thirdparty/fx/a.c'], sha((engine / 'thirdparty/fx/a.c').read_bytes()))
            before = manifest.read_bytes()
            code, lines = run_refresh('--engine', engine, '--manifest', manifest)
            self.assertEqual((code, manifest.read_bytes()), (0, before))
            self.assertEqual(lines[-1], 'refresh: PASS 11 inputs, 0 changed, 0 added, 0 dropped')

    def test_check_reports_file_expected_and_actual_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            self.assertEqual(run_refresh('--engine', engine, '--manifest', manifest, '--check')[0], 0)
            old = sha((engine / 'thirdparty/fx/a.c').read_bytes())
            (engine / 'thirdparty/fx/a.c').write_bytes(b'int a(void) { return 2; }\n')
            before = manifest.read_bytes()
            code, lines = run_refresh('--engine', engine, '--manifest', manifest, '--check')
            self.assertEqual(code, 1)
            new = sha(b'int a(void) { return 2; }\n')
            self.assertIn(f'mismatch thirdparty/fx/a.c expected {old} actual {new}', lines)
            self.assertTrue(lines[-1].startswith('check: FAIL'), lines)
            self.assertEqual(manifest.read_bytes(), before)

    def test_unlisted_vendor_file_is_recorded_and_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            self.assertEqual(run_refresh('--engine', engine, '--manifest', manifest, '--check')[0], 0)
            old = sha((engine / 'thirdparty/fx/detail/b.inl').read_bytes())
            changed, added = b'inline int b() { return 3; }\n', b'int c();\n'
            (engine / 'thirdparty/fx/detail/b.inl').write_bytes(changed)
            (engine / 'thirdparty/fx/detail/c.hpp').write_bytes(added)
            (engine / 'core/engine.h').write_bytes(b'/* engine, changed */\n')
            code, lines = run_refresh('--engine', engine, '--manifest', manifest, '--check')
            self.assertEqual(code, 1)
            self.assertIn(f'mismatch thirdparty/fx/detail/b.inl expected {old} actual {sha(changed)}', lines)
            self.assertIn(f'unrecorded thirdparty/fx/detail/c.hpp actual {sha(added)}', lines)
            self.assertFalse(any('core/engine.h' in line for line in lines), lines)

    def test_library_no_group_uses_is_recorded_checked_and_named(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            code, lines = run_refresh('--engine', engine, '--manifest', manifest, '--check')
            self.assertEqual(code, 0, lines)
            self.assertIn('info: 1 recorded libraries used by no build group: thirdparty/other', lines)
            self.assertTrue(lines[-1].startswith('check: PASS'), lines)
            old = sha(b'int unused;\n')
            changed = b'int changed;\n'
            (engine / 'thirdparty/other/unused.c').write_bytes(changed)
            code, lines = run_refresh('--engine', engine, '--manifest', manifest, '--check')
            self.assertEqual(code, 1)
            self.assertIn(f'mismatch thirdparty/other/unused.c expected {old} actual {sha(changed)}', lines)

    def test_changed_included_c_file_fails_the_check(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            old = sha((engine / 'thirdparty/fx/impl/inc.c').read_bytes())
            changed = b'static int inc(void) { return 4; }\n'
            (engine / 'thirdparty/fx/impl/inc.c').write_bytes(changed)
            code, lines = run_refresh('--engine', engine, '--manifest', manifest, '--check')
            self.assertEqual(code, 1)
            self.assertIn(f'mismatch thirdparty/fx/impl/inc.c expected {old} actual {sha(changed)}', lines)

    def test_missing_library_directory_fails_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            data = json.loads(manifest.read_bytes())
            data['groups'][0]['includedirs'].append('thirdparty/absent/include')
            manifest.write_bytes((json.dumps(data, indent=2) + '\n').encode())
            before = manifest.read_bytes()
            code, lines = run_refresh('--engine', engine, '--manifest', manifest)
            self.assertEqual(code, 1)
            self.assertIn('missing thirdparty/absent/', lines)
            self.assertEqual(manifest.read_bytes(), before)

    def test_missing_selected_input_fails_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp), extra_files=['thirdparty/fx/gone.c'])
            before = manifest.read_bytes()
            code, lines = run_refresh('--engine', engine, '--manifest', manifest)
            self.assertEqual(code, 1)
            self.assertIn('missing thirdparty/fx/gone.c', lines)
            self.assertEqual(manifest.read_bytes(), before)

    def test_unselected_entry_is_dropped_and_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            data = json.loads(manifest.read_bytes())
            data['input_sha256']['thirdparty/fx/old.c'] = '0' * 64
            manifest.write_bytes((json.dumps(data, indent=2) + '\n').encode())
            self.assertEqual(run_refresh('--engine', engine, '--manifest', manifest, '--check')[0], 1)
            code, lines = run_refresh('--engine', engine, '--manifest', manifest)
            self.assertEqual(code, 0)
            self.assertIn('dropped thirdparty/fx/old.c', lines)
            self.assertNotIn('thirdparty/fx/old.c', json.loads(manifest.read_bytes())['input_sha256'])

    def test_crlf_manifest_keeps_crlf(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp), hashes={})
            manifest.write_bytes(manifest.read_bytes().replace(b'\n', b'\r\n'))
            self.assertEqual(run_refresh('--engine', engine, '--manifest', manifest)[0], 0)
            raw = manifest.read_bytes()
            self.assertEqual(raw.count(b'\n'), raw.count(b'\r\n'))

    def test_rev_hashes_committed_blobs_not_the_working_tree(self):
        if not shutil.which('git'):
            raise AssertionError('git is required')
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp), hashes={})
            env = dict(os.environ, GIT_CEILING_DIRECTORIES=temp, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t',
                       GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')
            for command in (['init', '-q'], ['-c', 'core.autocrlf=false', 'add', '-A'], ['commit', '-qm', 'f']):
                subprocess.run(['git', '-C', str(engine), *command], check=True, env=env, capture_output=True)
            committed = (engine / 'thirdparty/fx/a.c').read_bytes()
            (engine / 'thirdparty/fx/a.c').write_bytes(b'/* uncommitted */\n')
            (engine / 'thirdparty/fx/detail/untracked.h').write_bytes(b'/* uncommitted */\n')
            self.assertEqual(run_refresh('--engine', engine, '--manifest', manifest, '--rev', 'HEAD')[0], 0)
            recorded = json.loads(manifest.read_bytes())['input_sha256']
            self.assertEqual(recorded['thirdparty/fx/a.c'], sha(committed))
            self.assertIn('thirdparty/fx/detail/b.inl', recorded)
            self.assertNotIn('thirdparty/fx/detail/untracked.h', recorded)


class BuildCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xmake = (OPTIONS.xmake if OPTIONS else None) or os.environ.get('EGP_TEST_XMAKE')
        if not cls.xmake:
            raise AssertionError('Pinned xmake required: pass --xmake or set EGP_TEST_XMAKE')

    def source_groups(self, workspace, engine, editor='editor'):
        with tempfile.TemporaryDirectory(prefix='egp-module-hashes-') as temp:
            output = Path(temp) / 'result.json'
            process = subprocess.run([self.xmake, 'lua', str(HERE / 'test_module_input_hashes.lua'), str(DEPENDENCIES),
                                      str(workspace), str(engine), editor, str(output)],
                                     capture_output=True, text=True, timeout=300)
            if process.returncode or not output.is_file():
                raise AssertionError('xmake lua failed: ' + process.stdout + process.stderr)
            return json.loads(output.read_text(encoding='utf-8-sig'))

    def test_matching_inputs_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            result = self.source_groups(manifest.parents[3], engine)
            self.assertEqual((result['ok'], result.get('ngroups')), (True, 1), result)

    def test_changed_input_fails_with_file_expected_and_actual(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            old = sha((engine / 'thirdparty/fx/a.h').read_bytes())
            changed = b'int a(int);\n'
            (engine / 'thirdparty/fx/a.h').write_bytes(changed)
            result = self.source_groups(manifest.parents[3], engine)
            self.assertFalse(result['ok'], result)
            self.assertIn(f'thirdparty/fx/a.h expected {old} actual {sha(changed)}', result['error'])
            self.assertIn('refresh_module_hashes.py', result['error'])

    def test_changed_included_c_file_fails_the_build_check(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            old = sha((engine / 'thirdparty/fx/impl/inc.c').read_bytes())
            changed = b'static int inc(void) { return 5; }\n'
            (engine / 'thirdparty/fx/impl/inc.c').write_bytes(changed)
            result = self.source_groups(manifest.parents[3], engine)
            self.assertFalse(result['ok'], result)
            self.assertIn(f'thirdparty/fx/impl/inc.c expected {old} actual {sha(changed)}', result['error'])

    def test_changed_unlisted_header_fails_the_build_check(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            old = sha((engine / 'thirdparty/fx/detail/b.inl').read_bytes())
            changed = b'inline int b() { return 4; }\n'
            (engine / 'thirdparty/fx/detail/b.inl').write_bytes(changed)
            result = self.source_groups(manifest.parents[3], engine)
            self.assertFalse(result['ok'], result)
            self.assertIn(f'thirdparty/fx/detail/b.inl expected {old} actual {sha(changed)}', result['error'])

    def test_missing_input_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp))
            (engine / 'thirdparty/fx/a.c').unlink()
            result = self.source_groups(manifest.parents[3], engine)
            self.assertFalse(result['ok'], result)
            self.assertIn('thirdparty/fx/a.c expected', result['error'])
            self.assertIn('actual missing', result['error'])

    def test_selected_input_without_a_record_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, manifest = write_fixture(Path(temp), extra_files=['thirdparty/fx/b.c'])
            (engine / 'thirdparty/fx/b.c').write_bytes(b'int b;\n')
            result = self.source_groups(manifest.parents[3], engine)
            self.assertFalse(result['ok'], result)
            self.assertIn('selected input has no input_sha256 entry: thirdparty/fx/b.c', result['error'])

    def test_committed_manifest_matches_the_engine_tree(self):
        engine = (OPTIONS.engine if OPTIONS and OPTIONS.engine else WORKSPACE / 'egp-engine').resolve()
        for editor in ('editor', 'template'):
            result = self.source_groups(WORKSPACE, engine, editor)
            self.assertTrue(result['ok'], result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xmake')
    parser.add_argument('--engine', type=Path)
    OPTIONS, remaining = parser.parse_known_args()
    unittest.main(argv=[sys.argv[0], *remaining])
