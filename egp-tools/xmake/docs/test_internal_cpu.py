"""Bounded internal CPU manifest controls; run this file on dev-server, no engine launch.

EGP_INTERNAL_CPU_HELPER may select a frozen predecessor for negative controls.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

HELPER = Path(os.environ.get('EGP_INTERNAL_CPU_HELPER', Path(__file__).with_name('internal_cpu.py'))).resolve()
spec = importlib.util.spec_from_file_location('internal_cpu_under_test', HELPER)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


class ManifestContract(unittest.TestCase):
    def test_inventory_without_product_or_workspace(self):
        result = subprocess.run([sys.executable, '-B', str(HELPER), '--list-suites'],
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads(result.stdout)
        self.assertEqual(manifest['suite'], 'internal-cpu-bounded-subsets')
        self.assertEqual(manifest['allowed_filters'], ['[Vector2]*', '[AABB]*', '[Math]*', helper.LIGHTMAP_FILTER])
        self.assertEqual(manifest['selected_filters'], [])
        self.assertFalse(manifest['full_suite_executed'])
        self.assertFalse(manifest['runtime_executed'])
        self.assertEqual(manifest['contract_checks']['command'],
                         'python3 -B egp-tools/xmake/docs/test_internal_cpu.py')
        self.assertEqual(manifest['contract_checks']['product_launches'], 0)

    def test_filters_reject_unbounded_unqualified_and_duplicate_cases(self):
        for value in ('', '*', '[LightmapGI]*', '[Math]*,[Math]*', '[Math]*,',
                      '[Math]*,' + helper.LIGHTMAP_FILTER):
            with self.subTest(value=value), self.assertRaises(ValueError):
                helper.selected_filters(value)

    def exercise(self, probe_exit=0, spawn_error=None, filters='[AABB]*,[Math]*',
                 cases=2, expected_exit=None):
        with tempfile.TemporaryDirectory(prefix='internal-cpu-contract-') as temporary:
            root = Path(temporary)
            cohort = root / '.egp-data/cohort'
            binary = cohort / 'bin/godot-tests'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b'not executable: product must never launch')
            source = cohort / 'source'
            (source / 'tests/data').mkdir(parents=True)
            guard_source = root / 'egp-tools/xmake/validation/compatibility.py'
            guard_source.parent.mkdir(parents=True)
            guard_source.write_bytes(b'# inert frozen fixture; loader and child launch are mocked\n')
            output = root / '.egp-data/result'
            args = argparse.Namespace(workspace=str(root), binary=str(binary), source=str(source),
                                      output=str(output), filters=filters, timeout=10)
            fake_spec = types.SimpleNamespace(loader=types.SimpleNamespace(exec_module=lambda module: None))
            guard = types.SimpleNamespace(socket_filter=lambda: None)
            child = mock.Mock(pid=12345, returncode=0)
            child.communicate.return_value = (
                f'[doctest] test cases: {cases} | {cases} passed | 0 failed | 50 skipped\n'
                '[doctest] assertions: 7 | 7 passed | 0 failed\n'
                '[doctest] Status: SUCCESS!\n', '')
            probe = subprocess.CompletedProcess([], probe_exit, '', '')
            with mock.patch.object(helper.sys, 'platform', 'linux'), \
                 mock.patch.object(helper.ctypes.util, 'find_library', return_value='libseccomp.so'), \
                 mock.patch.object(helper.importlib.util, 'spec_from_file_location', return_value=fake_spec), \
                 mock.patch.object(helper.importlib.util, 'module_from_spec', return_value=guard), \
                 mock.patch.object(helper.subprocess, 'run', return_value=probe), \
                 mock.patch.object(helper.subprocess, 'Popen', return_value=child, side_effect=spawn_error) as start:
                if spawn_error:
                    with self.assertRaises(OSError):
                        helper.run(args)
                else:
                    self.assertEqual(helper.run(args), expected_exit if expected_exit is not None else (1 if probe_exit else 0))
            receipt = json.loads((output / 'receipt.json').read_text())
            if probe_exit:
                start.assert_not_called()
            else:
                self.assertEqual(start.call_count, 1)
                self.assertIs(start.call_args.kwargs['preexec_fn'], guard.socket_filter)
            return receipt

    def test_successful_start_records_actual_execution_and_selected_scope(self):
        receipt = self.exercise()
        manifest = receipt['suite_manifest']
        self.assertTrue(manifest['runtime_executed'])
        self.assertFalse(manifest['full_suite_executed'])
        self.assertEqual(manifest['selected_filters'], ['[AABB]*', '[Math]*'])
        self.assertEqual(receipt['cases'], {'total': 2, 'passed': 2, 'failed': 0, 'unrun': 50})
        self.assertEqual(receipt['state'], 'DONE')

    def test_exact_persistence_case_requires_one_actual_case(self):
        exact = '[LightmapGI] Probe data survives a headless text-to-binary round trip'
        self.assertEqual(helper.selected_filters(exact), [exact])
        receipt = self.exercise(filters=exact, cases=1)
        self.assertEqual(receipt['state'], 'DONE')
        self.assertEqual(receipt['expected_case_count'], 1)
        self.assertEqual(receipt['suite_manifest']['selected_filters'], [exact])
        for wrong in (0, 2):
            rejected = self.exercise(filters=exact, cases=wrong, expected_exit=1)
            self.assertEqual(rejected['state'], 'FAILED')

    def test_probe_failure_does_not_claim_product_execution(self):
        receipt = self.exercise(probe_exit=1)
        self.assertFalse(receipt['suite_manifest']['runtime_executed'])
        self.assertEqual(receipt['state'], 'FAILED')
        self.assertNotIn('pid', receipt)

    def test_spawn_failure_does_not_claim_product_execution(self):
        receipt = self.exercise(spawn_error=OSError('controlled failed start'))
        self.assertFalse(receipt['suite_manifest']['runtime_executed'])
        self.assertEqual(receipt['state'], 'FAILED')
        self.assertNotIn('pid', receipt)


if __name__ == '__main__':
    unittest.main()
