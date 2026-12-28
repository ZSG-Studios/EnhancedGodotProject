"""Windows shader dispatch, real generated symbols, and node-wrapper parity."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import shutil
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'generate.py'
WORKSPACE = SCRIPT.parents[2]
ENGINE = WORKSPACE / 'egp-engine'
spec = importlib.util.spec_from_file_location('egp_shader_generate', SCRIPT)
generate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generate)


class ShaderPathRegression(unittest.TestCase):
    def test_windows_and_posix_dispatch_identical(self):
        shaders = sorted((ENGINE / 'servers/rendering/renderer_rd/shaders').rglob('*.glsl'))
        for name in ('betsy', 'lightmapper_rd'):
            shaders += sorted((ENGINE / 'modules' / name).glob('*.glsl'))
        for shader in shaders:
            relative = shader.relative_to(ENGINE).as_posix()
            expected = 'build_raw_header' if relative.startswith('modules/') or shader.name.endswith('_inc.glsl') else 'build_rd_header'
            for root in (PurePosixPath('/source'), PureWindowsPath('C:/isolated/source'), PureWindowsPath('//host/share/source')):
                with self.subTest(shader=relative, root=str(root)):
                    self.assertEqual(generate.shader_identity(root / relative, root), (relative, expected))

    def test_real_windows_selected_generators_and_symbols(self):
        scratch = WORKSPACE / '.egp-data/tests/xmake-migration/worker-1'
        scratch.mkdir(parents=True, exist_ok=True)
        output = Path(tempfile.mkdtemp(prefix='windows-shaders-', dir=scratch))
        jobs, opts = generate.graph(ENGINE, output, 'windows', ['betsy', 'lightmapper_rd'])
        jobs = [job for job in jobs if job['helper'] == 'glsl_builders.py']
        for job in jobs:
            relative = Path(job['inputs'][0]).relative_to(ENGINE).as_posix()
            rel, builder = generate.shader_identity(PureWindowsPath('C:/source') / relative, PureWindowsPath('C:/source'))
            job.update(name='shader_' + rel, function=builder, outputs=[str(output / (rel + '.gen.h'))])
        capture = io.StringIO()
        with contextlib.chdir(ENGINE), contextlib.redirect_stdout(capture):
            generate.execute(ENGINE, output, jobs, opts)
        raw_count = rd_count = 0
        for job in jobs:
            shader = Path(job['inputs'][0])
            text = Path(job['outputs'][0]).read_text()
            if job['function'] == 'build_raw_header':
                raw_count += 1
                self.assertIn('static const char ' + shader.name.replace('.glsl', '_shader_glsl') + '[]', text)
            else:
                rd_count += 1
                classname = shader.name.replace('.glsl', '').title().replace('_', '').replace('.', '') + 'ShaderRD'
                self.assertIn('class ' + classname, text)
        self.assertGreater(raw_count, 5)
        self.assertGreater(rd_count, 0)
        noop = io.StringIO()
        with contextlib.chdir(ENGINE), contextlib.redirect_stdout(noop):
            generate.execute(ENGINE, output, jobs, opts)
        self.assertEqual(json.loads(noop.getvalue())['regenerated'], [])
        (output / 'regression.json').write_text(json.dumps(dict(generation=json.loads(capture.getvalue()), raw=raw_count, rd=rd_count, noop=json.loads(noop.getvalue())), indent=2) + '\n')
        print('shader evidence: ' + str(output))

    def test_existing_raw_node_wrapper_parity(self):
        scratch = WORKSPACE / '.egp-data/tests/xmake-migration/worker-1'
        scratch.mkdir(parents=True, exist_ok=True)
        root = Path(tempfile.mkdtemp(prefix='shader-node-parity-', dir=scratch))
        builder = generate.load(ENGINE / 'glsl_builders.py')

        class Environment:
            def NoCache(self, targets):
                pass

        for module in ('betsy', 'lightmapper_rd'):
            source = root / module
            shutil.copytree(ENGINE / 'modules' / module, source, ignore=shutil.ignore_patterns('*.cpp', '*.h', '__pycache__'))
            direct = root / 'direct' / module
            direct.mkdir(parents=True)
            for shader in sorted(source.glob('*.glsl')):
                node = generate.Input(str(shader))
                self.assertEqual(node.abspath, str(shader.resolve()))
                self.assertEqual(node.name, shader.name)
                self.assertEqual(node.path, str(shader))
                builder.build_raw_headers([], [node], Environment())
                target = direct / (shader.name + '.gen.h')
                builder.build_raw_header(str(target), str(shader))
                self.assertEqual(target.read_bytes(), Path(str(shader) + '.gen.h').read_bytes())


if __name__ == '__main__':
    unittest.main()
