"""CI invocation evidence: python -m unittest discover -s egp-tools/xmake/docs/tests.

Uses the real routing helper with a recording process boundary; no builds run.
EGP_CI_HELPER permits frozen predecessor/successor checks on dev-server.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class InvocationEvidence(unittest.TestCase):
    def setUp(self):
        helper = Path(os.environ.get('EGP_CI_HELPER', Path(__file__).resolve().parents[1] / 'ci.py'))
        spec = importlib.util.spec_from_file_location('ci_invocation_subject', helper)
        self.ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ci)
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / 'xmake.lua').write_text('-- isolated routing fixture\n')

    def args(self, plan=False):
        return SimpleNamespace(workspace=str(self.root), xmake='recording-xmake', command='target',
                               platform='linux', arch=None, target='egp-sdk', options='', profile='legacy',
                               mode='debug', run=False, editor=None, engine_source=None,
                               setting=[], jobs=32, plan=plan)

    def receipts(self):
        return sorted((self.root / '.egp-data/logs/xmake/ci').rglob('egp-sdk.json'))

    def invoke(self, plan=False, exit_code=0, marker='recorded child'):
        calls = []
        def process(command, **kwargs):
            calls.append(command)
            kwargs['stdout'].write(marker + '\n')
            return SimpleNamespace(returncode=exit_code)
        with patch.object(self.ci.subprocess, 'run', side_effect=process), contextlib.redirect_stdout(io.StringIO()):
            result = self.ci.run(self.args(plan))
        return result, calls

    def test_repeated_plans_preserve_both_receipts_without_processes(self):
        result, calls = self.invoke(plan=True)
        self.assertEqual((result, calls), (0, []))
        original = self.receipts()[0]
        original_bytes = original.read_bytes()
        result, calls = self.invoke(plan=True)
        self.assertEqual((result, calls), (0, []))
        self.assertEqual(len(self.receipts()), 2)
        self.assertEqual(original.read_bytes(), original_bytes)
        for path in self.receipts():
            receipt = json.loads(path.read_text())
            self.assertEqual(receipt['state'], 'PLAN_ONLY')
            self.assertEqual(Path(receipt['receipt_path']), path)

    def test_failure_then_success_and_plan_preserve_failure_evidence(self):
        result, calls = self.invoke(exit_code=23, marker='failed configure sentinel')
        self.assertEqual(result, 23)
        self.assertEqual(len(calls), 1)
        original = self.receipts()[0]
        failed = json.loads(original.read_text())
        original_bytes = original.read_bytes()
        log = Path(failed['results'][0]['log'])
        log_bytes = log.read_bytes()
        self.assertIn(b'failed configure sentinel', log_bytes)
        result, calls = self.invoke(marker='successful retry')
        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 2)
        self.invoke(plan=True)
        self.assertEqual(len(self.receipts()), 3)
        self.assertEqual(original.read_bytes(), original_bytes)
        self.assertEqual(log.read_bytes(), log_bytes)
        self.assertEqual(failed['state'], 'FAILED_COMMAND')
        self.assertEqual(failed['exit'], 23)
        states = {json.loads(path.read_text())['state'] for path in self.receipts()}
        self.assertEqual(states, {'FAILED_COMMAND', 'BUILD_PASSED', 'PLAN_ONLY'})


if __name__ == '__main__':
    unittest.main()
