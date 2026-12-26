"""Offline synthetic inventory regression; no vendor build or network access.

Run on the build host: python3 -B -m unittest discover -s
 egp-tools/xmake/dependencies/tests -p test_inventory_refresh.py -v
Set EGP_TEST_INVENTORY_SOURCE to a saved predecessor inventory.py for the
expected-failure control. Every mutable fixture lives in TemporaryDirectory.
"""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

DEPENDENCIES = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DEPENDENCIES))
source = Path(os.environ.get('EGP_TEST_INVENTORY_SOURCE', DEPENDENCIES / 'inventory.py'))
spec = importlib.util.spec_from_file_location('inventory_under_test', source)
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)

PINS = {
    'opus': ('egp-gde/gde-opus/opus', '02ba31e11009478dfde4a0604f2e56a8cefd7548'),
    'fastnoise2': ('egp-gde/gde-fastnoise2/FastNoise2', 'c35d6041ce7efc05bc84e26d762f6a38d2dcc71e'),
}


class RefreshTests(unittest.TestCase):
    def fixture(self, root, library='opus'):
        path, revision = PINS[library]
        vendor = root / path
        vendor.mkdir(parents=True)
        (vendor / 'vendor.c').write_text('/* reviewed fixture */\n')
        receipt = inventory.source_receipt(vendor)
        policy = {'kind': 'exact-pin-complete-raw-trees-v1', 'revision': revision,
                  'representations': [{'name': 'fixture', 'sha256': receipt['sha256'], 'file_count': 1}]}
        row = {'id': library, 'source': path, 'source_sha256': receipt['sha256'],
               'file_count': 1, 'revision': revision, 'source_qualification': policy}
        readme = root / 'egp-engine/thirdparty/README.md'
        readme.parent.mkdir(parents=True)
        readme.write_text('# empty fixture engine vendor inventory\n')
        output = root / 'egp-tools/xmake/dependencies/inventory.json'
        output.parent.mkdir(parents=True)
        output.write_text(json.dumps({'libraries': [row]}))
        recipes = {
            'fastnoise2': {
                'source': PINS['fastnoise2'][0],
                'backend': 'cmake',
                'requires': [{
                    'name': 'FastSIMD',
                    'revision': '1' * 40,
                    'source': 'fixture-cache/fastsimd',
                    'provenance': 'fixture-cache/fastsimd.json',
                    'url': 'https://example.invalid/FastSIMD.git',
                    'archive_sha256': '2' * 64,
                    'source_tree_sha256': '3' * 64,
                }],
            },
        }
        if library != 'fastnoise2':
            recipes[library] = {'source': path, 'backend': 'cmake'}
        return output, row, recipes

    def refresh(self, root, recipes, revision=None):
        location = root / 'egp-tools/xmake/dependencies/inventory.py'
        with patch.object(inventory, '__file__', str(location)), \
             patch.object(inventory, 'recipes', return_value=recipes), \
             patch.object(inventory, 'git_revision', return_value={'revision': revision, 'error': None}):
            inventory.main()
        return json.loads(location.with_name('inventory.json').read_text())

    def test_preserves_all_reviewed_policies_without_git_metadata(self):
        for library in PINS:
            with self.subTest(library=library), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                _, row, recipes = self.fixture(root, library)
                result = self.refresh(root, recipes)
                actual = next(r for r in result['libraries'] if r['id'] == library)
                self.assertEqual(actual['revision'], row['revision'])
                self.assertEqual(actual['revision_origin'], 'reviewed-registry; Git metadata unavailable')
                self.assertEqual(actual['source_qualification'], row['source_qualification'])

    def test_reports_fastsimd_pin_with_and_without_cached_source(self):
        for cached in (False, True):
            with self.subTest(cached=cached), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                _, _, recipes = self.fixture(root)
                if cached:
                    (root / 'fixture-cache/fastsimd').mkdir(parents=True)
                    (root / 'fixture-cache/fastsimd.json').write_text('{}')

                result = self.refresh(root, recipes)

                self.assertEqual([r['id'] for r in result['libraries']], ['opus'])
                self.assertEqual(result['external_pinned_inputs'], [{
                    'id': 'fastsimd',
                    'revision': '1' * 40,
                    'present': cached,
                    'source': 'fixture-cache/fastsimd',
                    'archive_url': 'https://example.invalid/FastSIMD/archive/' + '1' * 40 + '.tar.gz',
                    'archive_sha256': '2' * 64,
                    'source_tree_sha256': '3' * 64,
                    'qualification_receipt': 'fixture-cache/fastsimd.json' if cached else None,
                    'pin_source': 'egp-tools/xmake/dependencies/recipes/optional.py',
                }])

    def test_rejects_unreviewed_source_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, row, recipes = self.fixture(root)
            before = output.read_bytes()
            (root / row['source'] / 'vendor.c').write_text('changed\n')
            with self.assertRaises(ValueError):
                self.refresh(root, recipes)
            self.assertEqual(output.read_bytes(), before)

    def test_rejects_revision_drift_even_when_bytes_match(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, _, recipes = self.fixture(root)
            before = output.read_bytes()
            with self.assertRaises(ValueError):
                self.refresh(root, recipes, revision='0' * 40)
            self.assertEqual(output.read_bytes(), before)

    def test_accepts_matching_git_revision(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, row, recipes = self.fixture(root)
            result = self.refresh(root, recipes, revision=row['revision'])
            self.assertEqual(result['libraries'][0]['revision'], row['revision'])

    def test_rejects_policy_pin_path_and_count_drift(self):
        for field in ('revision', 'source', 'file_count'):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                output, row, recipes = self.fixture(root)
                row[field] = {'revision': '0' * 40, 'source': 'wrong/path', 'file_count': 2}[field]
                output.write_text(json.dumps({'libraries': [row]}))
                with self.assertRaises(ValueError):
                    self.refresh(root, recipes)

    def test_nonempty_engine_refresh_preserves_portable_registry_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, row, recipes = self.fixture(root)
            engine = root / 'egp-engine/thirdparty/fixture-vendor'
            engine.mkdir()
            (engine / 'vendor.c').write_text('/* fixture engine vendor */\n')
            (engine / 'local.patch').write_text('fixture patch\n')
            initial = json.loads(output.read_text())
            initial['libraries'].append({'id': 'engine-fixture-vendor',
                'source': 'egp-engine/thirdparty/fixture-vendor',
                'source_sha256': inventory.source_receipt(engine)['sha256'],
                'file_count': 2, 'revision': None})
            output.write_text(json.dumps(initial))
            result = self.refresh(root, recipes)
            actual = next(r for r in result['libraries'] if r['id'] == 'engine-fixture-vendor')
            self.assertEqual(actual['source'], 'egp-engine/thirdparty/fixture-vendor')
            self.assertEqual(actual['patches'][0]['path'], 'egp-engine/thirdparty/fixture-vendor/local.patch')
            self.assertEqual([row['source'] for row in result['first_party_boundaries']],
                             ['egp-gde/godot-cpp'])
            for external in result['external_pinned_inputs']:
                for key in ('source', 'qualification_receipt', 'cached_archive'):
                    if external.get(key):
                        self.assertNotIn('\\', external[key])
            self.assertEqual(next(r for r in result['libraries'] if r['id'] == 'opus')
                             ['source_qualification'], row['source_qualification'])

    def test_exact_icu_generated_header_is_excluded_with_raw_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, _, recipes = self.fixture(root)
            icu = root / 'egp-engine/thirdparty/icu4c'
            icu.mkdir()
            (icu / 'icudt_godot.dat').write_bytes(b'fixture ICU data')
            vendor_receipt = inventory.source_receipt(icu)
            initial = json.loads(output.read_text())
            initial['libraries'].append({'id':'engine-icu4c',
                'source':'egp-engine/thirdparty/icu4c',
                'source_sha256':vendor_receipt['sha256'], 'file_count':1, 'revision':None})
            output.write_text(json.dumps(initial))
            generated = icu / 'icudata.gen.h'
            generated.write_text('/* generated from icudt_godot.dat */\n')
            raw = inventory.source_receipt(icu)
            result = self.refresh(root, recipes)
            actual = next(r for r in result['libraries'] if r['id']=='engine-icu4c')
            self.assertEqual(actual['source_sha256'], vendor_receipt['sha256'])
            self.assertEqual(actual['file_count'], 1)
            self.assertEqual(actual['raw_source_sha256'], raw['sha256'])
            excluded = actual['excluded_generated_files']
            self.assertEqual(len(excluded), 1)
            self.assertEqual(excluded[0]['path'], 'egp-engine/thirdparty/icu4c/icudata.gen.h')
            self.assertEqual(excluded[0]['sha256'], inventory.hashlib.sha256(generated.read_bytes()).hexdigest())
            self.assertEqual(excluded[0]['producer'], 'egp-engine/xmake/generate.py:193')
            self.assertEqual(excluded[0]['consumer'], 'egp-tools/xmake/dependencies/engine.lua:70')
            # Same suffix elsewhere in ICU remains source, never a broad glob.
            (icu / 'unreviewed.gen.h').write_text('must remain inventoried\n')
            result = self.refresh(root, recipes)
            actual = next(r for r in result['libraries'] if r['id']=='engine-icu4c')
            self.assertEqual(actual['file_count'], 2)
            self.assertNotEqual(actual['source_sha256'], vendor_receipt['sha256'])
            # The identical basename outside ICU is likewise not excluded.
            other = root / 'egp-engine/thirdparty/other-vendor'
            other.mkdir()
            (other / 'icudata.gen.h').write_text('ordinary fixture source\n')
            result = self.refresh(root, recipes)
            other_row = next(r for r in result['libraries'] if r['id']=='engine-other-vendor')
            self.assertEqual(other_row['file_count'], 1)
            self.assertNotIn('excluded_generated_files', other_row)

    def test_alternate_accepted_form_preserves_reviewed_primary_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, row, recipes = self.fixture(root)
            primary = row['source_sha256']
            (root / row['source'] / 'vendor.c').write_text('/* accepted alternate form */\r\n')
            alternate = inventory.source_receipt(root / row['source'])
            row['source_qualification']['representations'].append({
                'name':'alternate-fixture', 'sha256':alternate['sha256'], 'file_count':1})
            output.write_text(json.dumps({'libraries':[row]}))
            result = self.refresh(root, recipes)
            actual = next(r for r in result['libraries'] if r['id']=='opus')
            self.assertEqual(actual['source_sha256'], primary)
            self.assertEqual(actual['source_qualification'], row['source_qualification'])
            self.assertEqual(actual['observed_source_sha256'], alternate['sha256'])
            self.assertEqual(actual['observed_source_qualification']['representation'], 'alternate-fixture')
            self.assertEqual(actual['observed_source_qualification']['source_sha256'], alternate['sha256'])
            self.assertEqual(actual['observed_source_qualification']['revision'], row['revision'])

    def test_publication_io_failure_preserves_registry_and_cleans_owned_temp(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, _, recipes = self.fixture(root)
            before = output.read_bytes()
            original_open = Path.open
            class FailingWriter:
                def __init__(self, stream):
                    self.stream = stream
                def __getattr__(self, name):
                    return getattr(self.stream, name)
                def write(self, text):
                    self.stream.write(text[:1])
                    self.stream.flush()
                    raise OSError('injected partial write')
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    self.stream.close()
            def failing_open(path, mode='r', *args, **kwargs):
                stream = original_open(path, mode, *args, **kwargs)
                return FailingWriter(stream) if path == output and 'w' in mode else stream
            def failing_dump(result, stream, **kwargs):
                stream.write('{')
                stream.flush()
                raise OSError('injected partial write')
            # Predecessor opens/truncates output directly; successor writes JSON
            # to an owned adjacent temp. Inject failure at each actual write API.
            with patch.object(Path, 'open', failing_open), \
                 patch.object(inventory.json, 'dump', side_effect=failing_dump):
                with self.assertRaisesRegex(OSError, 'injected partial write'):
                    self.refresh(root, recipes)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(list(output.parent.glob('inventory.json.*.tmp')), [])

    def test_successful_publication_preserves_registry_mode(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, _, recipes = self.fixture(root)
            output.chmod(0o640)
            before_mode = output.stat().st_mode & 0o777
            self.refresh(root, recipes)
            self.assertEqual(output.stat().st_mode & 0o777, before_mode)
            self.assertEqual(list(output.parent.glob('inventory.json.*.tmp')), [])

    def test_missing_qualified_source_does_not_erase_reviewed_policy(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, row, recipes = self.fixture(root)
            before = output.read_bytes()
            (root / row['source'] / 'vendor.c').unlink()
            (root / row['source']).rmdir()
            with self.assertRaises(ValueError):
                self.refresh(root, recipes)
            self.assertEqual(output.read_bytes(), before)

    def test_missing_reviewed_pin_without_policy_does_not_erase_entry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output, row, recipes = self.fixture(root)
            del row['source_qualification']
            output.write_text(json.dumps({'libraries': [row]}))
            before = output.read_bytes()
            (root / row['source'] / 'vendor.c').unlink()
            (root / row['source']).rmdir()
            with self.assertRaisesRegex(ValueError, 'pinned sources are missing'):
                self.refresh(root, recipes)
            self.assertEqual(output.read_bytes(), before)


class EngineRevisionTests(unittest.TestCase):
    """--engine-rev reads egp-engine's Git objects; its receipt equals source_receipt of the same tree on disk."""
    def git(self, cwd, *argv):
        import subprocess
        return subprocess.run(['git', '-c', 'core.autocrlf=false', *argv], cwd=cwd, check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_git_receipt_equals_the_working_tree_receipt(self):
        import shutil
        if not shutil.which('git'):
            self.fail('missing prerequisite: git on PATH')
        with tempfile.TemporaryDirectory() as temp:
            engine = Path(temp) / 'egp-engine'
            files = {'thirdparty/lib/b.c': b'b\n', 'thirdparty/lib/A.h': b'a\r\n', 'thirdparty/lib/z/y.c': b'y\n',
                     'thirdparty/lib/a_dir/x.c': b'x\n', 'thirdparty/lib/patches/0001-fix.patch': b'p\n',
                     'thirdparty/lib/CMakeLists.txt': b'c\n', 'thirdparty/README.md': b'# fixture\n\n## lib\n\n- Version: 1.0\n\nPatches:\n\n- fix\n'}
            for name, data in files.items():
                (engine / name).parent.mkdir(parents=True, exist_ok=True)
                (engine / name).write_bytes(data)
            self.git(temp, 'init', '-q', str(engine))
            self.git(engine, 'add', '-A')
            self.git(engine, '-c', 'user.name=t', '-c', 'user.email=t@invalid', 'commit', '-q', '-m', 'fixture')
            rev = self.git(engine, 'rev-parse', 'HEAD')
            (engine / 'thirdparty/lib/b.c').write_bytes(b'changed after the commit\n')
            rows = inventory.engine_rows_at(Path(temp), rev, {})
            (engine / 'thirdparty/lib/b.c').write_bytes(b'b\n')
            expected = inventory.source_receipt(engine / 'thirdparty/lib')
            self.assertEqual([row['id'] for row in rows], ['engine-lib'])
            row = rows[0]
            self.assertEqual((row['source_sha256'], row['file_count']), (expected['sha256'], len(expected['files'])))
            self.assertEqual(row['declared_version'], ['1.0'])
            self.assertEqual(row['backend'], 'cmake-available')
            self.assertEqual([x['path'] for x in row['patches']], ['egp-engine/thirdparty/lib/patches/0001-fix.patch'])
            self.assertTrue(row['patch_notes'].startswith('Patches:'))


class VendorPatchTests(unittest.TestCase):
    git = EngineRevisionTests.git

    def fixture_patch(self, temp):
        root = Path(temp)
        source = root / 'vendor'
        source.mkdir()
        patch_file = source / 'fix.patch'
        patch_file.write_bytes(b'line one\nline two\n')
        self.git(root, 'init', '-q', str(source))
        self.git(source, 'add', 'fix.patch')
        self.git(source, '-c', 'user.name=t', '-c', 'user.email=t@invalid', 'commit', '-q', '-m', 'fixture')
        row = {'id':'fixture', 'source':'vendor', 'revision':self.git(source, 'rev-parse', 'HEAD'),
               'patches':[{'path':'vendor/fix.patch', 'sha256':'old-rendering'}]}
        return root, source, patch_file, row

    def test_lf_crlf_ledger_uses_committed_origin(self):
        with tempfile.TemporaryDirectory() as temp:
            root, source, patch_file, row = self.fixture_patch(temp)
            lf = inventory.source_receipt(source)
            expected = inventory.canonical_vendor_patches(root, row, row)
            patch_file.write_bytes(b'line one\r\nline two\r\n')
            crlf = inventory.source_receipt(source)
            self.assertNotEqual(lf['sha256'], crlf['sha256'])
            self.assertEqual(inventory.canonical_vendor_patches(root, row, row), expected)
            self.assertEqual(expected[0]['sha256'], inventory.hashlib.sha256(b'line one\nline two\n').hexdigest())
            patch_file.write_bytes(b'in-progress genuine edit\n')
            self.assertEqual(inventory.canonical_vendor_patches(root, row, row), expected)
            reviewed = dict(row, source_sha256=lf['sha256'])
            entry = dict(row, source_sha256=inventory.source_receipt(source)['sha256'])
            with self.assertRaisesRegex(ValueError, 'reviewed vendor source bytes changed'):
                inventory.retain_reviewed_identity(entry, inventory.source_receipt(source), reviewed)
            with self.assertRaisesRegex(ValueError, 'reviewed vendor revision changed'):
                inventory.retain_reviewed_identity(dict(entry, revision='f' * 40), lf, reviewed)

    def test_missing_object_and_changed_paths_fail_closed(self):
        import subprocess
        with tempfile.TemporaryDirectory() as temp:
            root, source, patch_file, row = self.fixture_patch(temp)
            with self.assertRaises(subprocess.CalledProcessError):
                inventory.canonical_vendor_patches(root, row, dict(row, revision='f' * 40))
            with self.assertRaisesRegex(ValueError, 'reviewed vendor patch paths changed'):
                inventory.canonical_vendor_patches(root, row, dict(row, patches=[]))
            with self.assertRaisesRegex(ValueError, 'working vendor patch paths changed'):
                inventory.canonical_vendor_patches(root, dict(row, patches=[]), row)


if __name__ == '__main__':
    unittest.main()
