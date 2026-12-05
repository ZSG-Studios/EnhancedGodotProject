"""Regression tests use disposable fixtures only under root .egp-data."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('audit', Path(__file__).with_name('audit.py'))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def setUp(self):
        base = Path(__file__).resolve().parents[3] / '.egp-data/tests/xmake-migration/EGP-WORKER-8'
        base.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def put(self, rel, content):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return p

    def test_vendor_does_not_exempt_egp_cpp_fork(self):
        self.assertEqual(audit.category('egp-gde/godot-cpp/CMakeLists.txt'), 'first-party-legacy-graph')
        self.assertTrue(audit.category('egp-gde/gde-opus/opus/CMakeLists.txt').startswith('vendor-'))
        self.assertEqual(audit.category('egp-tools/fbx2gltf/CMakeLists.txt'), 'first-party-legacy-graph')
        self.assertTrue(audit.category('egp-tools/references/example/CMakeLists.txt').startswith('vendor-'))
        self.assertTrue(audit.category('egp-tools/python/example/CMakeLists.txt').startswith('vendor-'))

    def test_generator_helper_is_distinct_from_orchestrator(self):
        self.put('egp-tools/xmake/engine/generate.lua', 'os.execv("python3", {"generate.py"})\n')
        self.put('egp-tools/build.py', 'subprocess.run(["scons", "-j4"])\n')
        inv = audit.inventory(self.root)
        self.assertEqual(len(inv['legacy_references']), 1)
        self.assertEqual(inv['legacy_references'][0]['kind'], 'possible-execution')

    def test_compiler_tools_in_xmake_are_not_legacy_native_orchestrators(self):
        self.put('egp-tools/xmake/docs/ecosystem.lua', 'os.execv("bundle", {"exec", "jekyll", "build"})\n')
        self.put('egp-tools/xmake/managed/xmake.lua', 'os.execv("dotnet", {"build", "Sdk.csproj"})\n')
        inv = audit.inventory(self.root)
        graph = audit.static_graph(self.root, inv)
        self.assertFalse(any(x['kind'] == 'legacy-execution-review' for x in graph['findings']))
        self.assertEqual(inv['legacy_references'][0]['kind'], 'compiler-tool-in-xmake-review-product-metadata')

    def test_scons_generator_runtime_is_visible(self):
        self.put('egp-engine/methods.py', 'from SCons import Script\n')
        inv = audit.inventory(self.root)
        self.assertEqual(inv['legacy_references'][0]['kind'], 'legacy-generator-runtime-import')

    def test_missing_lane_and_target_are_open(self):
        self.put('xmake.lua', 'target("egp-help")\n')
        inv = audit.inventory(self.root)
        graph = audit.static_graph(self.root, inv)
        self.assertIn('missing-lane', {x['kind'] for x in graph['findings']})
        self.assertIn('target-not-statically-declared', {x['kind'] for x in graph['findings']})

    def test_receipt_rechecks_input_and_log_bytes(self):
        source = self.put('egp-engine/a.cpp', 'int a;')
        log = self.put('.egp-data/logs/build.log', 'compiler succeeded')
        artifact = self.put('.egp-data/build/artifact', 'example')
        record = {'check': 'linux-clean-native', 'command': ['xmake', 'egp-engine'],
                  'exit': 0, 'expected_exit': 0,
                  'configuration': {'platform': 'linux', 'arch': 'x86_64', 'mode': 'debug',
                                    'compiler': 'c++', 'graphics': 'vulkan', 'mono': True},
                  'inputs': [{'path': str(source), 'sha256': audit.sha(source)}],
                  'log': {'path': str(log), 'sha256': audit.sha(log)},
                  'artifacts': [{'path': str(artifact), 'sha256': audit.sha(artifact)}]}
        self.assertEqual(audit.validate_receipts(self.root, [record])[0], [])
        source.write_text('changed input')
        self.assertTrue(audit.validate_receipts(self.root, [record])[0])

    def test_platform_graphics_mismatch_is_rejected(self):
        record = {'check': 'linux-clean-native', 'command': ['xmake'], 'exit': 0,
                  'expected_exit': 0, 'configuration': {'platform': 'linux', 'arch': 'x86_64',
                  'mode': 'debug', 'compiler': 'c++', 'graphics': 'd3d12', 'mono': True}}
        errors, _ = audit.validate_receipts(self.root, [record])
        self.assertTrue(any('graphics/platform' in e for e in errors))

    def test_failed_command_and_false_failure_probe_rejected(self):
        record = {'check': 'failure-propagation', 'exit': 0, 'expected_exit': 0}
        errors, _ = audit.validate_receipts(self.root, [record])
        self.assertTrue(any('nonzero' in e for e in errors))
        record.update(exit=7, expected_exit=0)
        errors, _ = audit.validate_receipts(self.root, [record])
        self.assertTrue(any('wrong/missing exit' in e for e in errors))

    def test_generated_output_cannot_escape(self):
        with self.assertRaises(ValueError):
            audit.output_path(self.root, str(self.root / 'source.json'))
        link = self.root / '.egp-data'
        link.mkdir()
        (link/'escape').symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            audit.output_path(self.root, str(link/'escape/source.json'))

    def test_root_build_cache_blocks_locality_without_deleting(self):
        p = self.put('build/.build_cache/object', 'existing-owner-bytes')
        findings = audit.generated_locality(self.root)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]['kind'], 'out-of-contract-generated-path')
        self.assertEqual(p.read_text(), 'existing-owner-bytes')

    def test_compile_database_does_not_claim_all_sources_compiled(self):
        source = self.put('egp-engine/a.cpp', 'int a;')
        self.put('egp-engine/b.cpp', 'int b;')
        db = self.put('.egp-data/compile_commands.json', json.dumps([
            {'file': str(source), 'directory': str(self.root), 'command': 'c++ -c a.cpp'}]))
        result = audit.compile_database(self.root, db, audit.inventory(self.root))
        self.assertEqual(result['covered'], ['egp-engine/a.cpp'])
        self.assertEqual(result['uncovered_candidates_requiring_configuration_review'], ['egp-engine/b.cpp'])

    def test_gate_without_real_evidence_fails(self):
        self.put('xmake.lua', 'target("egp-help")\n')
        out = self.root / '.egp-data/audit.json'
        self.assertEqual(audit.main(['--root', str(self.root), '--out', str(out), '--gate']), 1)
        self.assertEqual(json.loads(out.read_text())['acceptance']['status'], 'OPEN')

    def test_expected_sources_and_abi_defines_detect_mismatch(self):
        source = self.put('egp-engine/a.cpp', 'int a;')
        db = self.put('.egp-data/compile_commands.json', json.dumps([
            {'file': str(source), 'directory': str(self.root),
             'arguments': ['c++', '-DREAL_T_IS_DOUBLE', '-c', str(source)]}]))
        expected = [{'source': 'egp-engine/a.cpp', 'required_defines': ['MONO_ENABLED'],
                     'forbidden_defines': ['REAL_T_IS_DOUBLE']}, {'source': 'egp-engine/missing.cpp'}]
        result = audit.compile_database(self.root, db, audit.inventory(self.root), expected)
        kinds = {x['kind'] for x in result['expected_source_config_mismatches']}
        self.assertEqual(kinds, {'configuration-defines-mismatch', 'expected-source-missing'})

    def test_failed_positive_check_cannot_be_waived_by_expected_exit(self):
        record = {'check': 'linux-clean-native', 'command': ['xmake'], 'exit': 255,
                  'expected_exit': 255, 'configuration': {'platform': 'linux', 'arch': 'x86_64',
                  'mode': 'debug', 'compiler': 'c++', 'graphics': 'vulkan', 'mono': True}}
        errors, _ = audit.validate_receipts(self.root, [record])
        self.assertTrue(any('successful check requires exit 0' in e for e in errors))

    def test_source_variant_coverage_keeps_both_jpeg_compilations(self):
        source = self.put('egp-engine/jpeg.c', 'int jpeg;')
        rows = [{'file': str(source), 'directory': str(self.root),
                 'arguments': ['cc', '-DBITS_IN_JSAMPLE=8', '-c', str(source)]}]
        db = self.put('.egp-data/compile_commands.json', json.dumps(rows))
        expected = [{'source': 'egp-engine/jpeg.c', 'required_defines': ['BITS_IN_JSAMPLE=8']},
                    {'source': 'egp-engine/jpeg.c', 'required_defines': ['BITS_IN_JSAMPLE=12']}]
        inv = audit.inventory(self.root)
        self.assertTrue(audit.compile_database(self.root, db, inv, expected)['expected_source_config_mismatches'])
        rows.append({'file': str(source), 'directory': str(self.root),
                     'arguments': ['cc', '-DBITS_IN_JSAMPLE=12', '-c', str(source)]})
        db.write_text(json.dumps(rows))
        self.assertEqual(audit.compile_database(self.root, db, inv, expected)['expected_source_config_mismatches'], [])

    def test_mutable_alias_is_not_authoritative_evidence(self):
        pointer = self.put('.egp-data/current.json', '{}')
        record = {'check': 'example', 'command': ['xmake'], 'exit': 0, 'expected_exit': 0,
                  'configuration': {'platform': 'linux'},
                  'log': {'path': str(pointer), 'sha256': audit.sha(pointer)},
                  'inputs': [{'path': str(pointer), 'sha256': audit.sha(pointer)}],
                  'artifacts': [{'path': str(pointer), 'sha256': audit.sha(pointer)}]}
        errors, _ = audit.validate_receipts(self.root, [record])
        self.assertTrue(any('mutable alias' in e for e in errors))


if __name__ == '__main__':
    unittest.main()
