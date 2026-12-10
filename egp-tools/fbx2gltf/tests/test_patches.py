"""fbx2gltf's pinned dependency inputs: the explicit fetch keeps an archive only at its pinned SHA256, and the
pinned patches are applied after extraction, in order, or the preparation fails.

Run: python -B egp-tools/fbx2gltf/tests/test_patches.py -v   (needs git on PATH; no network, no compiler)
"""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('egp_fbx_build', HERE.parent / 'build.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)

ORIGINAL = b'int a = 1;\n'
PATCHED = b'int a = 2;\n'
PATCH = (b'--- a/src/a.c\n+++ b/src/a.c\n@@ -1 +1 @@\n-int a = 1;\n+int a = 2;\n')
STALE = (b'--- a/src/a.c\n+++ b/src/a.c\n@@ -1 +1 @@\n-int a = 9;\n+int a = 2;\n')


def sha(data):
    return hashlib.sha256(data).hexdigest()


class PatchStepTests(unittest.TestCase):
    def setUp(self):
        if not shutil.which('git'):
            self.fail('missing prerequisite: git on PATH (git apply applies the patches)')
        self.temp = Path(tempfile.mkdtemp(prefix='fbx-patches-'))
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.here = self.temp / 'tool'
        self.data = self.temp / '.egp-data'
        self.archive = self.temp / 'fx-1.0.tar.gz'
        with tarfile.open(self.archive, 'w:gz') as tar:
            for name, data in (('fx-1.0/src/a.c', ORIGINAL), ('fx-1.0/README', b'fixture\n')):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))

    def write_patch(self, name, data):
        file = self.here / 'patches/fx' / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return {'file': 'patches/fx/' + name, 'sha256': sha(data)}

    def plan(self, patches):
        row = {'id': 'fx', 'archive': self.archive.name, 'sha256': sha(self.archive.read_bytes()), 'patches': patches}
        files, digest = build.resolve_patches(row, self.here)
        key = row['sha256'] + ('-patched-' + digest[:16] if digest else '')
        source = self.data / 'cache/fbx2gltf/extracted/fx' / key / 'source'
        row.update(input_archive=str(self.archive), source=str(source), receipt=str(source.parent / 'source-receipt.json'),
                   patch_files=files, patch_digest=digest)
        return {'data_root': str(self.data), 'dependencies': {'fx': row}, 'spec': {'vendor_sources': {'fx': ['src/a.c']}}}

    def test_patch_is_applied_and_recorded(self):
        p = self.plan([self.write_patch('0001-change.patch', PATCH)])
        build.prepare(p, 'fx')
        row = p['dependencies']['fx']
        self.assertIn('-patched-', row['source'])
        self.assertEqual((Path(row['source']) / 'src/a.c').read_bytes(), PATCHED)
        receipt = json.loads(Path(row['receipt']).read_text())
        self.assertEqual(receipt['patches'], [{'name': 'patches/fx/0001-change.patch', 'sha256': sha(PATCH)}])
        build.prepare(p, 'fx')  # the receipted cache is reused unchanged

    def test_unpatched_dependency_keeps_its_cache_path(self):
        p = self.plan([])
        build.prepare(p, 'fx')
        row = p['dependencies']['fx']
        self.assertNotIn('-patched-', row['source'])
        self.assertEqual((Path(row['source']) / 'src/a.c').read_bytes(), ORIGINAL)
        self.assertEqual(json.loads(Path(row['receipt']).read_text())['patches'], [])

    def test_patch_that_does_not_apply_fails_and_leaves_no_source(self):
        p = self.plan([self.write_patch('0001-stale.patch', STALE)])
        with self.assertRaisesRegex(ValueError, 'does not apply'):
            build.prepare(p, 'fx')
        self.assertFalse(Path(p['dependencies']['fx']['source']).exists())

    def test_unlisted_patch_in_the_folder_fails(self):
        listed = self.write_patch('0001-change.patch', PATCH)
        self.write_patch('0002-extra.patch', PATCH)
        with self.assertRaisesRegex(ValueError, "unlisted \\['0002-extra.patch'\\]"):
            self.plan([listed])

    def test_changed_patch_bytes_fail(self):
        entry = self.write_patch('0001-change.patch', PATCH)
        entry['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'Patch SHA256 mismatch'):
            self.plan([entry])

    def test_changed_patched_cache_fails(self):
        p = self.plan([self.write_patch('0001-change.patch', PATCH)])
        build.prepare(p, 'fx')
        (Path(p['dependencies']['fx']['source']) / 'src/a.c').write_bytes(b'int a = 3;\n')
        with self.assertRaisesRegex(ValueError, 'Qualified source cache changed'):
            build.prepare(p, 'fx')


class FetchTests(unittest.TestCase):
    """fetch through a file: URL, so no network is used."""
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix='fbx-fetch-'))
        self.addCleanup(shutil.rmtree, self.temp, True)
        self.upstream = self.temp / 'upstream/fx-1.0.tar.gz'
        self.upstream.parent.mkdir()
        self.upstream.write_bytes(b'archive bytes\n')
        self.cache = self.temp / 'cache'

    def plan(self, pin, url=None):
        row = {'id': 'fx', 'archive': 'fx-1.0.tar.gz', 'sha256': pin, 'url': url or self.upstream.as_uri(),
               'input_archive': str(self.cache / 'fx-1.0.tar.gz')}
        return {'dependencies': {'fx': row}}

    def test_fetch_keeps_an_archive_of_the_pinned_sha256(self):
        build.fetch(self.plan(sha(self.upstream.read_bytes())), 'fx')
        self.assertEqual((self.cache / 'fx-1.0.tar.gz').read_bytes(), self.upstream.read_bytes())

    def test_fetch_discards_an_archive_of_another_sha256(self):
        with self.assertRaisesRegex(ValueError, 'not kept'):
            build.fetch(self.plan('0' * 64), 'fx')
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_cached_archive_is_not_downloaded_again(self):
        self.cache.mkdir()
        (self.cache / 'fx-1.0.tar.gz').write_bytes(self.upstream.read_bytes())
        missing = (self.temp / 'absent.tar.gz').as_uri()
        build.fetch(self.plan(sha(self.upstream.read_bytes()), missing), 'fx')


if __name__ == '__main__':
    unittest.main()
