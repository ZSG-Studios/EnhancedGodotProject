#!/usr/bin/env python3
"""Pinned dependency archive acquisition: offline extraction and its refusals.

Uses synthetic archives only; no network and no compiler. Run on the build host.
"""
import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import acquire  # noqa: E402
import provenance  # noqa: E402

REV = 'a' * 40


def make_archive(files, top=f'Dep-{REV}', comment=REV, extra=None):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz', format=tarfile.PAX_FORMAT,
                      pax_headers={'comment': comment} if comment else None) as tar:
        folder = tarfile.TarInfo(top); folder.type = tarfile.DIRTYPE
        tar.addfile(folder)
        for name, data in files.items():
            info = tarfile.TarInfo(f'{top}/{name}'); info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for info in extra or []:
            tar.addfile(info, io.BytesIO(b'x' * info.size))
    return buffer.getvalue()


class AcquireTest(unittest.TestCase):
    FILES = {'CMakeLists.txt': b'project(Dep)\r\n', 'src/a.cpp': b'int a;\n'}

    def fixture(self, temporary, archive=None, seed=True):
        root = Path(temporary) / 'workspace'; data = Path(temporary) / 'generated/.egp-data'
        root.mkdir(); data.mkdir(parents=True)
        good = make_archive(self.FILES)
        reference = Path(temporary) / 'reference'
        for name, content in self.FILES.items():
            (reference / name).parent.mkdir(parents=True, exist_ok=True)
            (reference / name).write_bytes(content)
        dep = {'name': 'Dep', 'revision': REV, 'url': 'https://example.invalid/owner/Dep.git',
               'provenance': f'.egp-data/cache/dep-provenance/{REV}.json',
               'source': f'.egp-data/cache/dep/{REV}',
               'archive': f'.egp-data/cache/dep-archives/{REV}/Dep.tar.gz',
               'archive_sha256': hashlib.sha256(good).hexdigest(),
               'source_tree_sha256': provenance.source_receipt(reference)['sha256'],
               'file_count': len(self.FILES), 'cmake_option': 'CPM_Dep_SOURCE'}
        if seed:
            path = data / 'cache/dep-archives' / REV / 'Dep.tar.gz'
            path.parent.mkdir(parents=True)
            path.write_bytes(good if archive is None else archive)
        return root, data, dep, good

    def test_seeded_archive_is_extracted_offline_and_qualifies(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(acquire.urllib.request, 'urlopen', side_effect=AssertionError('network')):
            root, data, dep, _ = self.fixture(temporary)
            report = acquire.materialize(root, data, dep)
            self.assertEqual(report['action'], 'extracted-cached-archive')
            source, qualified = provenance.verify_dependency(root, data, dep)
            self.assertEqual(source, data / 'cache/dep' / REV)
            self.assertEqual((source / 'CMakeLists.txt').read_bytes(), self.FILES['CMakeLists.txt'])
            self.assertTrue(qualified['archive_qualified'])
            self.assertFalse(qualified['clean_git_verified'])
            proof = (data / 'cache/dep-provenance' / f'{REV}.json').read_text()
            self.assertNotIn(str(Path(temporary)), proof)
            self.assertEqual(acquire.materialize(root, data, dep)['action'], 'present')
            self.assertEqual([p.name for p in (data / 'cache/dep').iterdir()], [REV])

    def test_source_root_cache_archive_is_read_and_output_stays_generated(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, data, dep, good = self.fixture(temporary, seed=False)
            seeded = root / dep['archive']
            seeded.parent.mkdir(parents=True); seeded.write_bytes(good)
            acquire.materialize(root, data, dep)
            self.assertTrue((data / 'cache/dep' / REV).is_dir())
            self.assertFalse((root / dep['source']).exists())
            provenance.verify_dependency(root, data, dep)

    def test_missing_archive_fails_offline_with_instructions(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(acquire.urllib.request, 'urlopen', side_effect=AssertionError('network')):
            root, data, dep, _ = self.fixture(temporary, seed=False)
            with self.assertRaisesRegex(ValueError, 'builds never download.*--fetch-dependencies'):
                acquire.materialize(root, data, dep)
            self.assertFalse((data / 'cache/dep').exists())

    def refused(self, archive, pattern, repin=False):
        with tempfile.TemporaryDirectory() as temporary:
            root, data, dep, _ = self.fixture(temporary, archive=archive)
            if repin:
                dep['archive_sha256'] = hashlib.sha256(archive).hexdigest()
            with self.assertRaisesRegex(ValueError, pattern):
                acquire.materialize(root, data, dep)
            self.assertFalse((data / 'cache/dep' / REV).exists())
            self.assertFalse((data / 'cache/dep-provenance').exists())
            self.assertEqual(list((data / 'cache').rglob('*.tmp')), [])
            self.assertFalse((Path(temporary) / 'escape').exists())

    def test_refuses_wrong_archive_digest(self):
        self.refused(make_archive({**self.FILES, 'extra': b'1'}), 'archive sha256 mismatch')

    def test_refuses_wrong_tree(self):
        self.refused(make_archive({**self.FILES, 'src/a.cpp': b'int b;\n'}), 'source tree mismatch', repin=True)

    def test_refuses_wrong_recorded_commit(self):
        self.refused(make_archive(self.FILES, comment='b' * 40), 'records commit', repin=True)
        self.refused(make_archive(self.FILES, comment=None), 'records commit', repin=True)

    def test_refuses_members_outside_top_directory_and_links(self):
        escape = tarfile.TarInfo(f'Dep-{REV}/../../../../escape'); escape.size = 1
        self.refused(make_archive(self.FILES, extra=[escape]), 'outside', repin=True)
        other = tarfile.TarInfo('Other/file'); other.size = 1
        self.refused(make_archive(self.FILES, extra=[other]), 'outside', repin=True)
        link = tarfile.TarInfo(f'Dep-{REV}/link'); link.type = tarfile.SYMTYPE; link.linkname = '/etc/passwd'
        self.refused(make_archive(self.FILES, extra=[link]), 'unsupported', repin=True)

    def test_fetch_downloads_only_pinned_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, data, dep, good = self.fixture(temporary, seed=False)
            seen = []

            def opener(payload):
                def urlopen(url, timeout=None):
                    seen.append(url)
                    return io.BytesIO(payload)
                return urlopen
            with mock.patch.object(acquire.urllib.request, 'urlopen', opener(b'not the archive')):
                with self.assertRaisesRegex(ValueError, 'downloaded archive sha256 mismatch'):
                    acquire.materialize(root, data, dep, network=True)
            self.assertEqual(list((data / 'cache').rglob('*.*')) if (data / 'cache').exists() else [], [])
            with mock.patch.object(acquire.urllib.request, 'urlopen', opener(good)):
                report = acquire.materialize(root, data, dep, network=True)
            self.assertEqual(report['action'], 'downloaded-and-extracted')
            self.assertEqual(seen, [f'https://example.invalid/owner/Dep/archive/{REV}.tar.gz'] * 2)
            provenance.verify_dependency(root, data, dep)

    def test_receipt_must_equal_recipe_pins(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, data, dep, _ = self.fixture(temporary)
            acquire.materialize(root, data, dep)
            with self.assertRaisesRegex(ValueError, 'differs from the pinned recipe value'):
                provenance.verify_dependency(root, data, {**dep, 'archive_sha256': '0' * 64})

    def test_fastsimd_recipe_and_inventory_carry_the_same_pins(self):
        here = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(here / 'recipes'))
        import optional
        dep = optional.recipes()['fastnoise2']['requires'][0]
        for field in acquire.PIN_FIELDS:
            self.assertTrue(dep.get(field), field)
        catalog = json.loads((here / 'inventory.json').read_text())
        row = next(r for r in catalog['libraries'] if r['id'] == 'fastnoise2')
        self.assertEqual(row['recipe']['requires'], [dep])
        external = next(r for r in catalog['external_pinned_inputs'] if r['id'] == 'fastsimd')
        self.assertEqual(external['archive_sha256'], dep['archive_sha256'])
        self.assertEqual(external['source_tree_sha256'], dep['source_tree_sha256'])
        self.assertEqual(external['archive_url'], acquire.archive_url(dep))


if __name__ == '__main__':
    unittest.main()
