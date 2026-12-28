"""Actual engine generator CLI body with a one-job graph and real image builder.

Run only in an owned scratch directory on the build host. The production CLI AST is executed verbatim;
only broad graph discovery is replaced in memory to avoid a complete engine input
tree. --generator permits a frozen predecessor with matching adjacent helpers.
"""
import argparse
import ast
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
WORKSPACE = Path(__file__).resolve().parents[3]
OPTIONS = None


class GeneratorCliOwnership(unittest.TestCase):
    def setUp(self):
        if OPTIONS is None:
            self.skipTest('Requires an explicit generator and an assigned scratch directory')
        self.script = OPTIONS.generator
        spec = importlib.util.spec_from_file_location('generator_cli_subject', self.script)
        self.generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.generator)
        tree = ast.parse(self.script.read_text(), filename=str(self.script))
        blocks = [node for node in tree.body if isinstance(node, ast.If)
                  and isinstance(node.test, ast.Compare)
                  and isinstance(node.test.left, ast.Name) and node.test.left.id == '__name__']
        self.assertEqual(len(blocks), 1, 'Expected one actual production CLI body')
        self.cli = compile(ast.Module(body=blocks, type_ignores=[]), str(self.script), 'exec')
        self.root = Path(tempfile.mkdtemp(prefix='generator-cli-', dir=OPTIONS.scratch))
        self.source = self.root / 'authored'
        (self.source / 'main').mkdir(parents=True)
        (self.source / 'modules').mkdir()
        for name in ('main_builders.py', 'app_icon.png'):
            shutil.copy2(WORKSPACE / 'egp-engine/main' / name, self.source / 'main' / name)
        self.platform = 'windows' if os.name == 'nt' else 'linuxbsd'
        print('preserved generator CLI fixture:', self.root)

    def graph(self, source, output, platform, modules, tests=False, target='editor'):
        self.assertEqual(platform, self.platform)
        return [dict(name='app_icon', helper='main/main_builders.py', function='make_app_icon',
                     outputs=[str(output / 'main/app_icon.gen.h')],
                     inputs=[str(source / 'main/app_icon.png')], values=None, extra=[])], self.generator.Options(production=False)

    def invoke(self, output, describe=False):
        old_argv, old_cwd = sys.argv, Path.cwd()
        original_graph = self.generator.graph
        original_name = self.generator.__dict__['__name__']
        buffer = io.StringIO()
        try:
            self.generator.graph = self.graph
            self.generator.__dict__['__name__'] = '__main__'
            sys.argv = [str(self.script), '--source', str(self.source), '--output', str(output),
                        '--platform', self.platform, '--target', 'editor']
            if describe:
                sys.argv.append('--describe')
            with contextlib.redirect_stdout(buffer):
                exec(self.cli, self.generator.__dict__)
            return buffer.getvalue()
        finally:
            sys.argv = old_argv
            os.chdir(old_cwd)
            self.generator.graph = original_graph
            self.generator.__dict__['__name__'] = original_name

    def directory_link(self, alias, target):
        if os.name != 'nt':
            alias.symlink_to(target, target_is_directory=True)
            return 'symlink'
        # Always use actual junctions on Windows: this qualifies reparse handling
        # without assuming symlink privilege or silently skipping the boundary.
        # mklink is a Windows cmd builtin. Reject metacharacters in the explicit
        # fixture path before invoking it; no arbitrary command text is accepted.
        if any(c in str(alias) + str(target) for c in '&|<>^%!"\r\n'):
            self.fail('Windows junction fixture paths contain command metacharacters')
        result = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(alias), str(target)],
                                capture_output=True, text=True, shell=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(alias.is_dir(), 'Controlled junction was not created')
        return 'junction'

    def outside_fixture(self):
        outside = self.root / 'outside'
        (outside / 'main').mkdir(parents=True)
        sentinel = outside / 'main/app_icon.gen.h'
        sentinel.write_bytes(b'outside artifact sentinel\n')
        receipt = outside / '.egp-generator-state.json'
        receipt.write_bytes(b'{}\n')
        return outside, sentinel, receipt

    def test_clean_cli_image_generation_and_noop(self):
        output = self.root / 'clean'
        output.mkdir()
        self.invoke(output)
        header = output / 'main/app_icon.gen.h'
        self.assertIn(b'app_icon_png', header.read_bytes())
        before = (header.read_bytes(), header.stat().st_mtime_ns)
        receipt = (output / '.egp-generator-state.json').read_bytes()
        self.invoke(output)
        self.assertEqual((header.read_bytes(), header.stat().st_mtime_ns), before)
        self.assertEqual((output / '.egp-generator-state.json').read_bytes(), receipt)

    def test_cli_root_link_rejected_without_touching_sentinel_or_receipt(self):
        outside, sentinel, receipt = self.outside_fixture()
        before = sentinel.read_bytes(), receipt.read_bytes()
        alias = self.root / 'root-alias'
        print('root alias kind:', self.directory_link(alias, outside))
        with self.assertRaisesRegex(ValueError, 'Unsafe generated output ownership path'):
            self.invoke(alias)
        self.assertEqual((sentinel.read_bytes(), receipt.read_bytes()), before)
        self.assertTrue(alias.is_dir())

    def test_cli_linked_ancestor_rejected_before_new_output(self):
        outside = self.root / 'outside'
        outside.mkdir()
        sentinel = outside / 'keep.txt'
        sentinel.write_bytes(b'preserve ancestor target')
        alias = self.root / 'ancestor-alias'
        print('ancestor alias kind:', self.directory_link(alias, outside))
        with self.assertRaisesRegex(ValueError, 'Unsafe generated output ownership path'):
            self.invoke(alias / 'new-output')
        self.assertFalse((outside / 'new-output').exists())
        self.assertEqual(sentinel.read_bytes(), b'preserve ancestor target')

    def test_cli_describe_rejects_root_link_without_mutation(self):
        outside, sentinel, receipt = self.outside_fixture()
        before = sentinel.read_bytes(), receipt.read_bytes()
        alias = self.root / 'describe-alias'
        self.directory_link(alias, outside)
        with self.assertRaisesRegex(ValueError, 'Unsafe generated output ownership path'):
            self.invoke(alias, describe=True)
        self.assertEqual((sentinel.read_bytes(), receipt.read_bytes()), before)

    def test_direct_execute_rejects_root_and_descendant_links(self):
        outside, sentinel, receipt = self.outside_fixture()
        before = sentinel.read_bytes(), receipt.read_bytes()
        alias = self.root / 'direct-alias'
        self.directory_link(alias, outside)
        jobs, opts = self.graph(self.source, alias, self.platform, [])
        with self.assertRaisesRegex(ValueError, 'Unsafe generated output ownership path'):
            self.generator.execute(self.source, alias, jobs, opts)
        output = self.root / 'clean'
        output.mkdir()
        self.directory_link(output / 'main', outside / 'main')
        jobs, opts = self.graph(self.source, output, self.platform, [])
        with self.assertRaisesRegex(ValueError, 'Unsafe generated output ownership path'):
            self.generator.execute(self.source, output, jobs, opts)
        self.assertEqual((sentinel.read_bytes(), receipt.read_bytes()), before)
        self.assertFalse((output / '.egp-generator-state.json').exists())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generator', type=Path, default=Path(__file__).resolve().parents[1] / 'generate.py')
    parser.add_argument('--scratch', type=Path, required=True)
    OPTIONS, remaining = parser.parse_known_args()
    if not OPTIONS.scratch.is_absolute():
        parser.error('Use an absolute assigned scratch directory')
    OPTIONS.generator = OPTIONS.generator.resolve()
    OPTIONS.scratch.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[sys.argv[0], *remaining])
