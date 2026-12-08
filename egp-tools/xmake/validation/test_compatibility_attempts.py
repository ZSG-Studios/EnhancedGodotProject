"""Synthetic compatibility evidence retention regression; no engine or compiler.

Run on dev-server: python test_compatibility_attempts.py --module <frozen compatibility.py>
  --scratch <owned server .egp-data/tests namespace>
The same test must fail against the retained predecessor.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
MODULE = Path(__file__).with_name('compatibility.py')
SCRATCH = None


class AttemptRetention(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('compatibility_under_test', MODULE)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.temp = tempfile.TemporaryDirectory(prefix='compatibility-attempt-', dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        source = self.root / 'egp-engine/tests/compatibility_test/godot/project.godot'
        source.parent.mkdir(parents=True)
        source.write_text('config_version=5\n')
        self.output = self.root / '.egp-data/output'
        self.output.mkdir(parents=True)
        self.library = self.root / '.egp-data/libcompatibility.so'
        self.library.write_bytes(b'library-one')
        self.editor = self.root / 'fake-editor'
        self.editor.write_bytes(b'editor-one')
        self.editor.chmod(0o755)
        api = self.root / 'api.json'
        api.write_text(json.dumps({
            'classes': [{'name': 'Object', 'methods': [{'name': 'method', 'hash': 1}]}],
            'global_enums': [{'name': 'Variant.Type', 'values': [{'name': 'TYPE_INT', 'value': 2}]}],
            'builtin_classes': [{'name': 'int', 'methods': [{'name': 'method', 'hash': 2}]}],
            'utility_functions': [{'name': 'utility', 'hash': 3}],
        }))
        self.manifest = self.root / 'references.json'
        self.manifest.write_text(json.dumps({'version': 1, 'references': [{
            'name': 'same-reference', 'path': str(api),
            'sha256': hashlib.sha256(api.read_bytes()).hexdigest(),
        }]}))

    def invoke(self, passed):
        def fake_execute(argv, cwd, evidence, phase):
            row = {'exit': 0, 'stdout': ('Outcome = SUCCESS' if passed else 'Outcome = FAILURE')
                   + '\nCOMPATIBILITY TEST FINISHED.\n', 'stderr': ''}
            self.module.record(evidence / (phase + '.json'), row)
            return row
        with patch.object(self.module, 'execute', side_effect=fake_execute):
            if passed:
                self.module.run(self.root, self.output, self.library, self.manifest, self.editor)
            else:
                with self.assertRaises(ValueError):
                    self.module.run(self.root, self.output, self.library, self.manifest, self.editor)
        return json.loads((self.output / 'runtime.json').read_text())

    def test_failed_attempt_and_changed_inputs_survive_success(self):
        failed = self.invoke(False)
        logs = Path(failed['checks'][0]['logs'])
        before = {p: p.read_bytes() for p in logs.parent.rglob('*') if p.is_file()}
        self.library.write_bytes(b'library-two')
        self.editor.write_bytes(b'editor-two')
        passed = self.invoke(True)
        self.assertNotEqual(failed['checks'][0]['logs'], passed['checks'][0]['logs'])
        for p, content in before.items():
            self.assertEqual(p.read_bytes(), content, str(p))
        self.assertEqual(json.loads((Path(failed['attempt']) / 'runtime.json').read_text()), failed)
        self.assertEqual(json.loads((Path(passed['attempt']) / 'runtime.json').read_text()), passed)
        self.assertEqual(passed['editor_sha256'], hashlib.sha256(b'editor-two').hexdigest())

    def test_runtime_does_not_mutate_build_staging(self):
        staged = self.module.stage(self.root, self.output, self.library, self.manifest)
        project = Path(staged['projects'][0]['project'])
        before = {p: p.read_bytes() for p in project.rglob('*') if p.is_file()}
        stage_bytes = (self.output / 'stage.json').read_bytes()
        self.invoke(True)
        self.assertEqual(stage_bytes, (self.output / 'stage.json').read_bytes())
        for p, content in before.items():
            self.assertEqual(p.read_bytes(), content, str(p))
        self.assertFalse((project / 'evidence').exists())

    def test_invalid_stage_retains_attempt_and_invalidates_latest_success(self):
        succeeded = self.invoke(True)
        self.manifest.write_text('{"version": 1, "references": []}')
        with self.assertRaises(ValueError):
            self.module.run(self.root, self.output, self.library, self.manifest, self.editor)
        failed = json.loads((self.output / 'runtime.json').read_text())
        self.assertEqual(failed['state'], 'FAILED')
        self.assertEqual(failed['passed'], 0)
        self.assertNotEqual(failed['attempt'], succeeded['attempt'])
        self.assertEqual(json.loads((Path(succeeded['attempt']) / 'runtime.json').read_text()), succeeded)
        self.assertEqual(json.loads((Path(failed['attempt']) / 'runtime.json').read_text()), failed)


    def assert_main_failure_retains_prior(self, overrides=None, mutate=None, denied_access=False):
        succeeded = self.invoke(True)
        prior = Path(succeeded['attempt'])
        before = {p: p.read_bytes() for p in prior.rglob('*') if p.is_file()}
        values = dict(root=self.root, output=self.output, library=self.library,
                      references=self.manifest, editor=self.editor)
        values.update(overrides or {})
        argv = ['compatibility.py', 'run']
        for key, value in values.items():
            if value is not None:
                argv.extend(['--' + key, str(value)])
        if mutate:
            mutate()
        with patch.object(sys, 'argv', argv), patch.object(self.module, 'execute', side_effect=AssertionError('invalid input must not execute')):
            if denied_access:
                # Windows access(X_OK) cannot represent POSIX execute bits;
                # inject only that OS predicate, still exercising editor_input.
                with patch.object(self.module.os, 'access', return_value=False):
                    code = self.module.main()
            else:
                code = self.module.main()
        self.assertEqual(code, 1)
        failed = json.loads((self.output / 'runtime.json').read_text())
        self.assertEqual(failed['state'], 'FAILED')
        self.assertEqual(failed['passed'], 0)
        self.assertEqual(failed['checks'], [])
        self.assertNotEqual(failed['attempt'], succeeded['attempt'])
        self.assertTrue(failed['error'])
        self.assertEqual(json.loads((Path(failed['attempt']) / 'runtime.json').read_text()), failed)
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content, str(path))

    def test_main_missing_editor_records_terminal_failure(self):
        self.assert_main_failure_retains_prior(dict(editor=None))

    def test_main_nonexistent_editor_records_terminal_failure(self):
        self.assert_main_failure_retains_prior(dict(editor=self.root / 'missing-editor'))

    def test_main_nonexecutable_editor_records_terminal_failure(self):
        if sys.platform == 'win32':
            self.assert_main_failure_retains_prior(denied_access=True)
        else:
            self.assert_main_failure_retains_prior(mutate=lambda: self.editor.chmod(0o644))

    def test_main_missing_library_argument_records_terminal_failure(self):
        self.assert_main_failure_retains_prior(dict(library=None))

    def test_main_nonexistent_library_records_terminal_failure(self):
        self.assert_main_failure_retains_prior(dict(library=self.root / '.egp-data/missing-library.so'))

    def test_main_malformed_reference_root_records_terminal_failure(self):
        original = self.manifest.read_bytes()
        for value in ([], None, 'scalar', 1):
            with self.subTest(root=value):
                self.manifest.write_bytes(original)
                self.assert_main_failure_retains_prior(mutate=lambda: self.manifest.write_text(json.dumps(value)))

    def test_main_malformed_reference_item_records_terminal_failure(self):
        original = self.manifest.read_bytes()
        for value in (None, 'scalar', 1, []):
            with self.subTest(item=value):
                self.manifest.write_bytes(original)
                invalid = json.dumps({'version': 1, 'references': [value]})
                self.assert_main_failure_retains_prior(mutate=lambda: self.manifest.write_text(invalid))

    def test_main_malformed_reference_json_records_terminal_failure(self):
        self.assert_main_failure_retains_prior(mutate=lambda: self.manifest.write_text('{'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--module', type=Path, default=MODULE)
    parser.add_argument('--scratch', type=Path, required=True)
    args, remaining = parser.parse_known_args()
    MODULE = args.module.resolve()
    SCRATCH = args.scratch.resolve()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[sys.argv[0], *remaining])
