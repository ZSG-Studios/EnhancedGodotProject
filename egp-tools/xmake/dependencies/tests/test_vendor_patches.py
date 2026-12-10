"""Recorded vendor patches: runner.py applies them to the isolated copy only, and FastNoise2's patch leaves no
warning suppression in the tree the build compiles.

Server: python -B THIS -v   (needs git and the pinned egp-gde/gde-fastnoise2/FastNoise2 checkout)
"""
import importlib.util
import io
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

DEPENDENCIES = Path(__file__).resolve().parents[1]
WORKSPACE = DEPENDENCIES.parents[2]
sys.path.insert(0, str(DEPENDENCIES))
spec = importlib.util.spec_from_file_location('runner_under_test', DEPENDENCIES / 'runner.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
from recipes import optional  # noqa: E402

SUPPRESSION = re.compile(r'/wd\d+|-Wno-[A-Za-z0-9-]+|(?<![A-Za-z0-9_-])-w(?![A-Za-z0-9_-])|#\s*pragma\s+warning\s*\(\s*disable'
                         r'|#\s*pragma\s+(?:GCC|clang)\s+diagnostic\s+ignored')


def pinned_tree(source, destination):
    """The committed bytes of the pinned checkout, as a build checkout holds them. git archive applies the
    caller's core.autocrlf/core.eol, so both are pinned off here: a workstation with core.autocrlf=true would
    otherwise get CRLF files that the build's pinned source hash already rejects."""
    destination.mkdir(parents=True)
    archive = subprocess.run(['git', '-C', str(source), '-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
                              'archive', '--format=tar', 'HEAD'], capture_output=True, check=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
        tar.extractall(destination, filter='data')


def suppressions(tree):
    found = []
    for path in sorted(tree.rglob('*')):
        if path.is_file() and (path.name == 'CMakeLists.txt' or path.suffix in ('.cmake', '.h', '.hpp', '.inl', '.cpp')):
            for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                if SUPPRESSION.search(line):
                    found.append(f'{path.relative_to(tree)}:{number}: {line.strip()}')
    return found


class VendorPatchTests(unittest.TestCase):
    def setUp(self):
        self.recipe = optional.recipes()['fastnoise2']
        self.source = WORKSPACE / self.recipe['source']
        if not (self.source / 'src/CMakeLists.txt').is_file():
            raise AssertionError(f'pinned FastNoise2 checkout required: {self.source}')
        if not shutil.which('git'):
            raise AssertionError('git is required')

    def test_recipe_records_each_patch_with_its_sha256(self):
        rows = runner.recipe_patches(self.recipe)
        self.assertEqual([row['file'] for row in rows], ['patches/fastnoise2/0001-no-warning-suppression.patch'])
        self.assertRegex(rows[0]['sha256'], '^[0-9a-f]{64}$')

    def test_missing_patch_fails(self):
        with self.assertRaisesRegex(ValueError, 'recorded vendor patch missing'):
            runner.recipe_patches({'patches': ['patches/fastnoise2/none.patch']})

    def test_patch_removes_every_suppression_and_leaves_the_pinned_tree_alone(self):
        before = (self.source / 'src/CMakeLists.txt').read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            snapshot = Path(temp) / 'source'
            pinned_tree(self.source, snapshot)
            self.assertTrue(suppressions(snapshot / 'src') + suppressions(snapshot / 'include'),
                            'the pinned tree is expected to carry the suppressions the patch removes')
            commands = []
            with open(Path(temp) / 'patch.log', 'w+', encoding='utf-8') as log:
                runner.apply_patches(snapshot, runner.recipe_patches(self.recipe), log, commands)
            self.assertEqual([c['exit_status'] for c in commands], [0])
            self.assertEqual(suppressions(snapshot / 'src') + suppressions(snapshot / 'include'), [])
            text = (snapshot / 'src/CMakeLists.txt').read_text(encoding='utf-8')
            self.assertIn('PRIVATE /GL- /GS- /permissive-)', text)
            self.assertIn('PRIVATE -fno-stack-protector)', text)
        self.assertEqual((self.source / 'src/CMakeLists.txt').read_bytes(), before)

    def test_patch_changed_after_planning_fails(self):
        rows = [dict(row, sha256='0' * 64) for row in runner.recipe_patches(self.recipe)]
        with tempfile.TemporaryDirectory() as temp:
            with open(Path(temp) / 'patch.log', 'w+', encoding='utf-8') as log:
                with self.assertRaisesRegex(ValueError, 'changed during the build'):
                    runner.apply_patches(Path(temp), rows, log, [])


if __name__ == '__main__':
    unittest.main()
