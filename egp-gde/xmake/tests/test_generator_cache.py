"""Exercise real generator caching with tiny generator doubles; no engine/compiler."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
HELPERS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HELPERS))
SOURCE = Path(os.environ.get('EGP_GENERATE_SOURCE', HELPERS / 'generate.py')).resolve()
spec = importlib.util.spec_from_file_location('cache_generator_under_test', SOURCE)
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)
# Old-source controls reuse real adjacent helper identities without requiring a copied tree.
generator.__file__ = str(HELPERS / "generate.py")


class GeneratorCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        cpp = self.root / 'egp-gde/godot-cpp'
        for name in ['binding_generator.py', 'build_profile.py', 'make_interface_header.py',
                     'gdextension/gdextension_interface.json']:
            p = cpp / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('{}')
        self.api = self.root / 'api.json'
        self.api.write_text(json.dumps({'header': {'version_major': 4, 'version_minor': 9},
                                        'classes': [{'name': 'Node'}]}))
        self.profile = self.root / 'profile.json'
        self.profile.write_text(json.dumps({'enabled_classes': ['Node']}))
        self.output = self.root / '.egp-data/build/generator'
        self.args = argparse.Namespace(root=str(self.root), data_root=None, output=str(self.output),
                                       editor=None, api=str(self.api), profile=[str(self.profile)],
                                       precision='single', optional_class=[])
        self.calls = 0

        def trim(api, profile):
            return json.loads(Path(api).read_text())

        def generate(api, interface, template, **kwargs):
            self.calls += 1
            for name, content in [('src/node.cpp', '// tiny native output\n'),
                                  ('include/node.hpp', '// tiny header\n')]:
                p = Path(kwargs['output_dir']) / 'gen' / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content)

        self.modules = patch.dict(sys.modules, {
            'build_profile': types.SimpleNamespace(generate_trimmed_api=trim),
            'binding_generator': types.SimpleNamespace(generate_bindings=generate)})
        self.modules.start()
        self.path_before = list(sys.path)

    def tearDown(self):
        self.modules.stop()
        sys.path[:] = self.path_before
        self.temp.cleanup()

    def build(self):
        generator.bindings(self.args)

    def receipt(self):
        return self.output / 'bindings-receipt.json'

    def test_unchanged_hit_preserves_all_bytes_and_mtimes(self):
        self.build()
        before = {p.relative_to(self.output): (p.read_bytes(), p.stat().st_mtime_ns)
                  for p in self.output.rglob('*') if p.is_file()}
        self.build()
        self.assertEqual(self.calls, 1)
        after = {p.relative_to(self.output): (p.read_bytes(), p.stat().st_mtime_ns)
                 for p in self.output.rglob('*') if p.is_file()}
        self.assertEqual(before, after)

    def test_deleted_metadata_regenerates(self):
        for name in ['profile.json', 'extension_api.json', 'profile-availability.json']:
            with self.subTest(name=name):
                self.build()
                p = self.output / name
                expected = p.read_bytes()
                p.unlink()
                calls = self.calls
                self.build()
                self.assertEqual(self.calls, calls + 1)
                self.assertEqual(p.read_bytes(), expected)

    def test_mutated_metadata_regenerates(self):
        for name in ['profile.json', 'extension_api.json', 'profile-availability.json']:
            with self.subTest(name=name):
                self.build()
                p = self.output / name
                expected = p.read_bytes()
                p.write_text('{"wrong": true}')
                calls = self.calls
                self.build()
                self.assertEqual(self.calls, calls + 1)
                self.assertEqual(p.read_bytes(), expected)

    def test_empty_inventory_is_not_a_hit(self):
        self.build()
        receipt = json.loads(self.receipt().read_text())
        receipt['outputs'] = {}
        self.receipt().write_text(json.dumps(receipt))
        self.build()
        self.assertEqual(self.calls, 2)

    def test_old_or_partial_inventory_is_not_a_hit(self):
        self.build()
        receipt = json.loads(self.receipt().read_text())
        for p in list(receipt['outputs']):
            if Path(p).parent == self.output:
                del receipt['outputs'][p]
        self.receipt().write_text(json.dumps(receipt))
        self.build()
        self.assertEqual(self.calls, 2)

    def test_missing_generated_source_and_shard_regenerate(self):
        for relative in ['gen/src/node.cpp', 'shards/bindings_000.cpp']:
            with self.subTest(relative=relative):
                self.build()
                p = self.output / relative
                p.unlink()
                calls = self.calls
                self.build()
                self.assertEqual(self.calls, calls + 1)
                self.assertTrue(p.is_file())

    def test_input_change_invalidates(self):
        self.build()
        self.profile.write_text(json.dumps({'enabled_classes': ['Node'], 'comment': 'changed'}))
        self.build()
        self.assertEqual(self.calls, 2)

    def test_default_profile_has_no_required_availability_metadata(self):
        self.args.profile = []
        self.build()
        self.build()
        self.assertEqual(self.calls, 1)
        tracked = json.loads(self.receipt().read_text())['outputs']
        self.assertIn(str(self.output / 'profile.json'), tracked)
        self.assertIn(str(self.output / 'extension_api.json'), tracked)
        self.assertNotIn(str(self.output / 'profile-availability.json'), tracked)


if __name__ == '__main__':
    unittest.main()
