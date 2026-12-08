#!/usr/bin/env python3
"""Bounded GPUI qualification regression; run on dev-server, never compiles.

--runner can select the preserved predecessor while support imports remain from
the current dependency directory. Every output belongs to a TemporaryDirectory.
"""
import argparse
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
DEPENDENCIES = Path(__file__).resolve().parents[1]
PIN = '5cbbc675f13067ae2113b2ccacbdd05db2595496'
NOTICES = ('QuickJS Javascript Engine\nCopyright (c) 2017-2026 Fabrice Bellard\n'
           'Permission is hereby granted, free of charge, to any person obtaining a copy\n'
           'The above copyright notice and this permission notice shall be included.\n'
           'THE SOFTWARE IS PROVIDED "AS IS".\n\n'
           'QuickJS C atomics definitions\nCopyright (c) 2023 Marcin Kolny\n'
           'Permission is hereby granted; preserve every bundled notice.\n'
           'Non-ASCII metadata control: Saúl Ibarra Corretgé\n')


def header(notices=NOTICES):
    return ('#ifndef GPUI_QUICKJS_NG_VENDOR_METADATA\n'
            '#define GPUI_QUICKJS_NG_VENDOR_METADATA 1\n'
            '#define GPUI_QUICKJS_NG_VENDOR_REPOSITORY "https://github.com/quickjs-ng/quickjs"\n'
            '#define GPUI_QUICKJS_NG_VENDOR_VERSION "v0.16.2-9-g5cbbc67"\n'
            '#define GPUI_QUICKJS_NG_VENDOR_SHA1 "' + PIN + '"\n#if 0\n' +
            '\n'.join(json.dumps(s, ensure_ascii=False) for s in notices.splitlines(keepends=True)) +
            '\n#endif\n#endif\n')


class GpuiNoticeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='egp-gpui-notices-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/'vendor'
        (self.source/'quickjs').mkdir(parents=True)
        (self.source/'gpui.cpp').write_text('/* fixture only, never compiled */\n')
        (self.source/'gpui.h').write_text('/* fixture header */\n')
        (self.source/'quickjs/quickjs.c').write_text('/* fixture VM */\n')
        (self.source/'quickjs/quickjs.h').write_bytes(header().replace('\n', '\r\n').encode())
        (self.source/'readme.md').write_text('Declared amalgam revision fixture-revision\nUnicode notice only\n')
        self.support = self.root/'support'
        self.support.mkdir()
        self.catalog = {'libraries': [{'source': 'vendor', 'source_sha256':
                                      RUNNER.source_receipt(self.source)['sha256']}]}
        self.save_catalog()
        self.recipe = {'source': 'vendor', 'backend': 'qualified-source',
                       'options': {}, 'required_sources': ['gpui.cpp', 'gpui.h',
                            'quickjs/quickjs.c', 'quickjs/quickjs.h'],
                       'revision_document': 'readme.md', 'license_document': 'readme.md',
                       'declared_source_revision': 'fixture-revision',
                       'headers': ['include/gpui.h', 'include/quickjs/quickjs.h'],
                       'libraries': [], 'native_owner': 'fixture-native-owner'}
        self.args = SimpleNamespace(root=str(self.root), data_root=None, result=None,
                    library='gpui', plan=False, plat='linux', arch='x86_64',
                    precision='single', mode='debug', runtime='MultiThreaded',
                    cc=None, cxx=None, cflags=None, cxxflags=None, define=[],
                    archive=None, disable_simd=False, jobs=1, cmake='cmake')
        for item in (patch.object(RUNNER, '__file__', str(self.support/'runner.py')),
                     patch.object(RUNNER, 'recipes', return_value={'gpui': self.recipe}),
                     patch.object(RUNNER, 'adapter_hash', return_value=RUNNER_HASH)):
            item.start()
            self.addCleanup(item.stop)

    def save_catalog(self):
        (self.support/'inventory.json').write_text(json.dumps(self.catalog))

    def execute(self, plan=False):
        self.args.plan = plan
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            RUNNER.execute(self.args)
        return json.loads(output.getvalue()) if plan else Path(output.getvalue().strip())

    def test_qualified_prefix_retains_all_quickjs_notices(self):
        before = RUNNER.source_receipt(self.source)
        prefix = self.execute()
        notice = prefix/'licenses/QuickJS-NG.txt'
        self.assertTrue(notice.is_file(), 'known QuickJS notice omitted from qualifier output')
        self.assertIn(NOTICES, notice.read_text(encoding='utf-8'))
        self.assertIn(PIN, notice.read_text(encoding='utf-8'))
        self.assertEqual((prefix/'licenses/GPUI-README.md').read_bytes(), (self.source/'readme.md').read_bytes())
        receipt = json.loads((prefix.parent/'receipt.json').read_text())
        self.assertEqual(receipt['quickjs_notice']['notice_sha256'], hashlib.sha256(notice.read_bytes()).hexdigest())
        self.assertEqual(receipt['quickjs_notice']['sha1'], PIN)
        self.assertIn(str(notice), receipt['license_files'])
        self.assertFalse(receipt['native_compiled'])
        self.assertEqual(receipt['commands'], [])
        self.assertEqual(before, RUNNER.source_receipt(self.source))

    def test_plan_names_both_notice_outputs_without_writing(self):
        plan = self.execute(plan=True)
        self.assertEqual({Path(p).name for p in plan['license_files']},
                         {'GPUI-README.md', 'QuickJS-NG.txt'})
        self.assertFalse((self.root/'.egp-data').exists())

    def test_actual_pinned_header_entire_notice_block_survives(self):
        if HEADER is None:
            self.skipTest('pass --header with frozen canonical quickjs.h for actual pin coverage')
        raw = HEADER.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '069968583a25bc1f9873160d4bcedb5e71ceee1e5295b1f16f03ed43bb4b2b11')
        # Independent literal concatenation oracle for the complete original
        # metadata block, including every individual notice and Unicode text.
        block = raw.decode('utf-8').replace('\r\n', '\n').split('#if 0\n', 1)[1].split('\n#endif', 1)[0]
        expected = ast.literal_eval('(' + block + ')')
        self.assertIn('Copyright (c) 2023 Marcin Kolny', expected)
        self.assertIn('Copyright © 1991-2026 Unicode, Inc.', expected)
        self.assertIn('Saúl Ibarra Corretgé', expected)
        (self.source/'quickjs/quickjs.h').write_bytes(raw)
        self.catalog['libraries'][0]['source_sha256'] = RUNNER.source_receipt(self.source)['sha256']
        self.save_catalog()
        prefix = self.execute()
        notice = (prefix/'licenses/QuickJS-NG.txt').read_text(encoding='utf-8')
        self.assertTrue(notice.endswith(expected))
        self.assertIn(PIN, notice)

    def test_adapter_change_keeps_source_abi_prefix_and_records_new_qualifier(self):
        prefix = self.execute()
        first = json.loads((prefix.parent/'receipt.json').read_text())
        # Model a preserved older prefix whose notice output was incomplete.
        (prefix/'licenses/QuickJS-NG.txt').unlink(missing_ok=True)
        with patch.object(RUNNER, 'adapter_hash', return_value='successor-adapter-control'):
            self.assertEqual(prefix, self.execute())
        receipt = json.loads((prefix.parent/'receipt.json').read_text())
        self.assertEqual(receipt['adapter_sha256'], 'successor-adapter-control')
        self.assertEqual(receipt['source_sha256'], first['source_sha256'])
        self.assertFalse(receipt['native_compiled'])
        self.assertTrue((prefix/'licenses/QuickJS-NG.txt').is_file())
        self.assertFalse((prefix.parent/'build.lock').exists())

    def test_missing_metadata_rejected_even_for_qualified_fixture_bytes(self):
        (self.source/'quickjs/quickjs.h').write_text('/* metadata missing */\n')
        self.catalog['libraries'][0]['source_sha256'] = RUNNER.source_receipt(self.source)['sha256']
        self.save_catalog()
        with self.assertRaisesRegex(ValueError, 'QuickJS'):
            self.execute()

    def test_vendor_mutation_still_fails_source_pin(self):
        (self.source/'quickjs/quickjs.h').write_text(header() + '/* unqualified */\n')
        with self.assertRaisesRegex(ValueError, 'source hash mismatch'):
            self.execute()

    def test_live_lock_remains_owned(self):
        plan = self.execute(plan=True)
        lock = Path(plan['receipt']).parent/'build.lock'
        lock.parent.mkdir(parents=True)
        lock.write_text('{"pid":123,"token":"existing-owner"}')
        before = lock.read_bytes()
        with self.assertRaisesRegex(ValueError, 'already owned'):
            self.execute()
        self.assertEqual(lock.read_bytes(), before)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', type=Path, default=DEPENDENCIES/'runner.py')
    parser.add_argument('--header', type=Path, help='frozen canonical pinned quickjs.h, hash checked')
    args, remaining = parser.parse_known_args()
    HEADER = args.header
    sys.path.insert(0, str(DEPENDENCIES))
    spec = importlib.util.spec_from_file_location('gpui_runner_under_test', args.runner)
    RUNNER = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RUNNER)
    RUNNER_HASH = hashlib.sha256(args.runner.read_bytes()).hexdigest()
    unittest.main(argv=[sys.argv[0], *remaining])
