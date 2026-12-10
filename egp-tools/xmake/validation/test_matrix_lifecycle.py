"""Offline strict matrix visibility/lifecycle/QC controls; no product is launched."""
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / 'egp-tools/xmake/validation/lifecycle.ps1'
RUNNER = ROOT / 'egp-tools/run-test-matrix.ps1'
QC = ROOT / 'egp-tools/check-test-matrix.ps1'
CLEAN = 'Unloading: Disposing tracked instances...\nUnloading: Finished disposing tracked instances.\n'

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MatrixLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pwsh = os.environ.get('EGP_TEST_PWSH') or shutil.which('pwsh')
        if not cls.pwsh:
            raise unittest.SkipTest('PowerShell7.2+ is required for actual offline PS classifier/QC tests')
        data = ROOT / '.egp-data/tests/matrix-lifecycle'
        data.mkdir(parents=True, exist_ok=True)
        cls.scratch = tempfile.TemporaryDirectory(dir=data)
        cls.base = Path(cls.scratch.name)
        cls.number = 0
        cls.driver = cls.base / 'classify.ps1'
        cls.driver.write_text("param([string]$InputPath)\n$ErrorActionPreference='Stop'\n$r=Get-Content -Raw -LiteralPath $InputPath|ConvertFrom-Json -AsHashtable\n. $r.helper\nGet-EgpLifecycleEvidence -LogPath $r.logs -RequireVerbose | ConvertTo-Json -Depth 20\n")
    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()
    def directory(self):
        type(self).number += 1
        p = self.base / str(self.number)
        p.mkdir()
        return p
    def call(self, argv):
        env = dict(os.environ, NO_COLOR='1', POWERSHELL_TELEMETRY_OPTOUT='1')
        return subprocess.run([self.pwsh, '-NoLogo', '-NoProfile', '-NonInteractive', '-File', *map(str, argv)], cwd=ROOT, env=env, capture_output=True, text=True)
    def logs(self, directory, stdout=CLEAN):
        directory.mkdir(parents=True, exist_ok=True)
        paths = [directory / ('local.' + kind + '.log') for kind in ('engine', 'stdout', 'stderr')]
        for path, value in zip(paths, (CLEAN, stdout, '')): path.write_text(value)
        return paths
    def classify(self, paths):
        request = self.base / ('request-' + str(self.number) + '.json')
        request.write_text(json.dumps(dict(helper=str(HELPER), logs=list(map(str, paths)))))
        result = self.call([self.driver, '-InputPath', request])
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)
    def test_clean_requires_real_complete_banners(self):
        evidence = self.classify(self.logs(self.directory()))
        self.assertTrue(evidence['passed']); self.assertTrue(evidence['verboseProof'])
        self.assertEqual(len(evidence['logFiles']), 3)
    def test_orphan_line_fails_without_error_prefix(self):
        evidence = self.classify(self.logs(self.directory(), CLEAN + 'Orphan StringName: Node (static: 0, total: 2)\n'))
        self.assertFalse(evidence['passed']); self.assertEqual(evidence['diagnostics'][0]['kind'], 'orphan-string-name')
    def test_positive_unclaimed_fails_without_orphan_listing(self):
        evidence = self.classify(self.logs(self.directory(), CLEAN + 'StringName: 108 unclaimed string names at exit.\n'))
        self.assertFalse(evidence['passed']); self.assertEqual(evidence['diagnostics'][0]['count'], 108)
    def test_zero_unclaimed_is_not_a_leak(self):
        self.assertTrue(self.classify(self.logs(self.directory(), CLEAN + 'StringName: 0 unclaimed string names at exit.\n'))['passed'])
    def test_ansi_colour_does_not_hide_diagnostics(self):
        evidence = self.classify(self.logs(self.directory(), CLEAN + '\x1b[91mOrphan StringName: Node\x1b[0m\n'))
        self.assertFalse(evidence['passed']); self.assertIn('\x1b', evidence['diagnostics'][0]['raw'])
    def test_missing_log_fails_closed(self):
        paths = self.logs(self.directory()); paths[-1].unlink()
        self.assertFalse(self.classify(paths)['passed'])
    def test_invalid_utf8_fails_closed(self):
        paths = self.logs(self.directory()); paths[-1].write_bytes(b'\xff')
        self.assertFalse(self.classify(paths)['passed'])
    def test_requested_verbose_without_runtime_proof_fails(self):
        paths = self.logs(self.directory(), 'nothing')
        paths[0].write_text('requested --verbose;no runtime banners')
        evidence = self.classify(paths)
        self.assertFalse(evidence['passed']); self.assertFalse(evidence['verboseProof'])
    def test_incomplete_verbose_cleanup_fails(self):
        paths = self.logs(self.directory(), 'Unloading: Disposing tracked instances...\n')
        paths[0].write_text('Unloading: Disposing tracked instances...\n')
        self.assertFalse(self.classify(paths)['passed'])
    def fixture(self, skip=False):
        base = self.directory(); run_id = 'a' * 32
        status = 'skipped' if skip else 'passed'; reason = 'optional fixture unavailable' if skip else None
        result = dict(version=1, caseId='probe', mode='local', role='local', runId=run_id + '-probe-local-1', seed=1729, status=status, elapsedMs=1, passed=0 if skip else 1, failed=0, fingerprint=None, message=reason)
        # Legacy means no candidate join; it still requires physical assertions
        # and the exact final result used by current physical-role-v1 QC.
        stdout = ('' if skip else '[PASS] probe/local: fixture assertion\n')
        stdout += 'EGP_TEST_RESULT ' + json.dumps(result) + '\n' + CLEAN
        paths = self.logs(base / 'probe/local/1', stdout)
        evidence = self.classify(paths)
        role = dict(role='local', exitCode=0, terminated=False, result=result, arguments=['--headless', '--verbose'], lifecycle=evidence)
        row = dict(caseId='probe', mode='local', iteration=1, scene='res://probe.tscn', optional=skip, elapsedMs=1, status=status, reason=reason, fingerprint=None, launchedPort=None, portReleased=None, roles=[role])
        summary = dict(version=1, runId=run_id, seed=1729, status='passed', buildExit=None, lifecyclePolicy='verbose-stringname-v1', lifecycleHelperSha256=sha(HELPER), controllerSha256=sha(RUNNER), runs=[row])
        manifest = base / 'manifest.json'; manifest.write_text(json.dumps(dict(version=1, cases=[dict(id='probe', optional=skip, scene='res://probe.tscn')])))
        return base, paths, manifest, summary
    def qc(self, base, manifest, summary, skip=False):
        path = base / 'summary.json'; path.write_text(json.dumps(summary))
        argv = [QC, '-SummaryPath', path, '-Seed', '1729', '-Mode', 'local', '-Repeat', '1', '-ManifestPath', manifest]
        if skip: argv += ['-AllowOptionalSkip', 'probe']
        return self.call(argv)
    def test_qc_accepts_clean_exact_evidence(self):
        base, paths, manifest, summary = self.fixture()
        result = self.qc(base, manifest, summary)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
    def test_qc_rejects_markerless_legacy_cleanup_only(self):
        base, paths, manifest, summary = self.fixture()
        paths[1].write_text(CLEAN)
        # A fresh, genuinely clean lifecycle receipt cannot supply assertions.
        summary['runs'][0]['roles'][0]['lifecycle'] = self.classify(paths)
        result = self.qc(base, manifest, summary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('physical matrix evidence', result.stderr.lower())
    def test_qc_rejects_physical_counter_mismatch_with_clean_lifecycle(self):
        base, paths, manifest, summary = self.fixture()
        paths[1].write_text(paths[1].read_text().replace('[PASS] probe/local: fixture assertion\n', ''))
        summary['runs'][0]['roles'][0]['lifecycle'] = self.classify(paths)
        result = self.qc(base, manifest, summary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('physical matrix evidence', result.stderr.lower())
    def test_qc_independently_rejects_forged_clean_metadata(self):
        base, paths, manifest, summary = self.fixture()
        paths[1].write_text(CLEAN + 'StringName: 107 unclaimed string names at exit.\n')
        # Preserve a forged pass while even updating its file hash: raw QC must reject it.
        for row in summary['runs'][0]['roles'][0]['lifecycle']['logFiles']:
            if row['name'] == paths[1].name: row.update(sha256=sha(paths[1]), bytes=paths[1].stat().st_size)
        result = self.qc(base, manifest, summary)
        self.assertNotEqual(result.returncode, 0); self.assertIn('failed physical lifecycle logs', result.stderr)
    def test_qc_rejects_missing_or_unreadable_role_log(self):
        base, paths, manifest, summary = self.fixture(); paths[-1].unlink()
        self.assertNotEqual(self.qc(base, manifest, summary).returncode, 0)
    def test_qc_rejects_stale_hash_and_controller_stop(self):
        base, paths, manifest, summary = self.fixture(); summary['runs'][0]['roles'][0]['terminated'] = True
        self.assertNotEqual(self.qc(base, manifest, summary).returncode, 0)
        summary['runs'][0]['roles'][0]['terminated'] = False
        summary['runs'][0]['roles'][0]['lifecycle']['logFiles'][0]['sha256'] = '0' * 64
        self.assertNotEqual(self.qc(base, manifest, summary).returncode, 0)
    def test_qc_preserves_explicit_optional_skip(self):
        base, paths, manifest, summary = self.fixture(skip=True)
        result = self.qc(base, manifest, summary, skip=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
    def test_role_argv_comes_from_actual_shared_source(self):
        directory = self.directory(); script = directory / 'argv.ps1'
        script.write_text("param([string]$Runner)\n$ErrorActionPreference='Stop'\n$tokens=$null;$errors=$null;$ast=[Management.Automation.Language.Parser]::ParseFile($Runner,[ref]$tokens,[ref]$errors)\nif($errors.Count){throw $errors[0]}\n$f=$ast.Find({param($n)$n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq 'Start-Role'},$true)\n$assign=$f.Find({param($n)$n -is [Management.Automation.Language.AssignmentStatementAst] -and $n.Left -is [Management.Automation.Language.VariableExpressionAst] -and $n.Left.VariablePath.UserPath -ceq 'common'},$true)\n$child=@{engineLog='fixture.engine.log'}\nInvoke-Expression $assign.Extent.Text\n$common|ConvertTo-Json\n")
        result = self.call([script, '-Runner', RUNNER]); self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads(result.stdout)
        self.assertEqual(argv.count('--verbose'), 1)
        self.assertEqual([x for x in argv if x != '--verbose'], ['--headless', '--rendering-method', 'dummy', '--rendering-driver', 'dummy', '--audio-driver', 'Dummy', '--max-fps', '120', '--log-file', 'fixture.engine.log'])
    def test_adapter_records_complete_source_closure(self):
        module = load('matrix_adapter', ROOT / 'egp-tools/xmake/validation/matrix.py')
        sources = module.controller_sources(ROOT)
        self.assertEqual(sources['egp-tools/xmake/validation/lifecycle.ps1'], sha(HELPER))
        self.assertEqual(len(sources), 4)
    def test_remote_capture_contains_classifier_and_callers(self):
        snapshot = load('matrix_snapshot', ROOT / 'egp-tools/xmake/remote/snapshot.py')
        base = self.directory(); source = base / 'source'; source.mkdir()
        # Minimal graph fixture: no source generator, compiler or product is evaluated.
        needed = ['egp-tools/xmake/platforms/options.lua','egp-tools/xmake/platforms/spec.lua','egp-tools/xmake/remote/inspect.lua','egp-engine/xmake.lua','egp-engine/xmake/graph.lua','egp-engine/xmake/paths.lua','egp-engine/xmake/vendor.lua','egp-engine/xmake/vendors.lua','egp-engine/xmake/snapshot.py','egp-engine/xmake/generate.py','egp-tools/xmake/dependencies/engine.lua','egp-tools/xmake/dependencies/engine-lists.json','egp-tools/xmake/dependencies/engine_extra.lua','egp-tools/xmake/dependencies/engine_modules.lua','egp-tools/xmake/dependencies/engine-modules.json','xmake.lua','egp-gde/xmake.lua','egp-gde/xmake/addons.lua','egp-tools/xmake/packaging/xmake.lua','egp-tools/xmake/managed/xmake.lua','egp-tools/xmake/validation/xmake.lua','egp-tools/xmake/dependencies/xmake.lua','egp-gde/gde-fixture/xmake.lua','egp-tools/run-test-matrix.ps1','egp-tools/check-test-matrix.ps1','egp-tools/run-test.ps1','egp-tools/run-readiness.ps1','egp-tools/resolve-test-project.ps1','egp-tools/test-matrix.json','egp-tools/xmake/docs/resolve-runtime-editor.ps1','egp-tools/xmake/docs/build-runtime-project.ps1','egp-tools/xmake/validation/lifecycle.ps1', 'egp-tools/xmake/validation/owned_runtime.py', 'egp-tools/xmake/remote/windows_resource.py']
        for name in needed:
            path = source / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(HELPER.read_bytes() if name.endswith('lifecycle.ps1') else b'fixture')
        with patch.object(snapshot, 'fbx_inputs', return_value=[]): files, _ = snapshot.source_plan(source, 'root')
        self.assertIn('egp-tools/xmake/validation/lifecycle.ps1', files)
        self.assertIn('egp-tools/xmake/validation/owned_runtime.py', files)
        self.assertIn('egp-tools/xmake/remote/windows_resource.py', files)
        target = base / 'capture'; target.mkdir()
        manifest = snapshot.capture(source, files, target, 'root')
        rows = manifest['files'] if isinstance(manifest, dict) else json.loads((target / 'source-manifest.json').read_text())['files']
        self.assertEqual(next(row['sha256'] for row in rows if row['path'].endswith('lifecycle.ps1')), sha(HELPER))


    def test_readiness_and_single_scene_reject_lifecycle_false_green(self):
        # The fake editor is a Python script: on Linux an executable with a #! line, on Windows a .cmd that runs
        # the same script with this Python (CreateProcessW starts a .cmd through cmd.exe, inside the runtime Job).
        # No product runtime starts on either platform.
        base = self.directory(); source = base / 'workspace'
        for name in ['egp-tools/run-test.ps1', 'egp-tools/run-readiness.ps1', 'egp-tools/xmake/validation/lifecycle.ps1', 'egp-tools/xmake/validation/owned_runtime.py', 'egp-tools/xmake/remote/windows_resource.py']:
            path = source / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes((ROOT / name).read_bytes())
        (source / 'egp-tools/resolve-test-project.ps1').write_text('param($ProjectPath,[switch]$SkipBuild,[switch]$NoRestore,[switch]$Packaged)\n$ProjectPath\n')
        resolver = source / 'egp-tools/xmake/docs/resolve-runtime-editor.ps1'; resolver.parent.mkdir(parents=True)
        resolver.write_text('param($EditorPath,$Workspace)\n$EditorPath\n')
        project = source / '.egp-data/tests/project'; (project / 'tests').mkdir(parents=True)
        (project / 'tests/test_ecs_physics.tscn').write_text('[gd_scene format=3]')
        script = base / 'fake-editor'
        script.write_text('#!' + sys.executable + '\n' + "import sys,pathlib,json\na=sys.argv[1:];assert a.count('--verbose')==1\nmode=pathlib.Path(__file__).with_suffix('.mode').read_text()\nlog=pathlib.Path(a[a.index('--log-file')+1])\ntext='PASS fixture assertion\\n[ecs-physics] 1/1 passed\\n'\nif mode!='missing':log.write_text(text)\nprint(text,end='')\nif mode!='quiet':print('Unloading: Disposing tracked instances...\\nUnloading: Finished disposing tracked instances.')\nif mode=='leak':print('Orphan StringName: _probe\\nStringName: 108 unclaimed string names at exit.',file=sys.stderr)\nsys.exit(7 if mode=='nativefail' else 0)\n")
        if os.name == 'nt':
            editor = base / 'fake-editor.cmd'
            editor.write_text('@"' + sys.executable + '" "' + str(script) + '" %*\r\n@exit /b %ERRORLEVEL%\r\n')
        else:
            script.chmod(0o755)
            editor = script
        for mode in ['clean', 'leak', 'missing', 'quiet', 'nativefail']:
            with self.subTest(mode=mode):
                script.with_suffix('.mode').write_text(mode)
                result = self.call([source / 'egp-tools/run-readiness.ps1', '-Check', 'ecs-physics', '-SkipBuild', '-ProjectPath', project, '-EditorPath', editor])
                self.assertEqual(result.returncode == 0, mode == 'clean', result.stdout + result.stderr)
                if mode == 'leak': self.assertIn('108 unclaimed', result.stdout)
        # Direct single-scene runner must independently reject the same false-green assertions.
        script.with_suffix('.mode').write_text('leak')
        log = base / 'direct.log'
        result = self.call([source / 'egp-tools/run-test.ps1', '-Scene', 'tests/test_ecs_physics.tscn', '-SkipBuild', '-LogPath', log, '-ProjectPath', project, '-EditorPath', editor])
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        receipt = json.loads(Path(str(log) + '.lifecycle.json').read_text(encoding='utf-8-sig'))
        self.assertEqual(receipt['nativeExit'], 0)
        self.assertFalse(receipt['lifecycle']['passed'])
        self.assertTrue(receipt['sourceStable'])

if __name__ == '__main__': unittest.main()
