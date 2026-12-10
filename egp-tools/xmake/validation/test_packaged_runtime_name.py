"""run-test-matrix.ps1 -PackagedRuntime: which exported executables map to which separate PCK.

Run: python -B -m unittest test_packaged_runtime_name -v   (from this folder; no PowerShell needed)
The script derives the PCK with one PowerShell -replace. This test reads that exact line from the script and
applies its pattern the way -replace does (.NET regex, case-insensitive), so the script's own text is what is tested.
"""
from pathlib import Path
import re
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'run-test-matrix.ps1'
LINE = re.compile(r"^\s*\$pack = \$engine -replace '([^']+)', '\.pck'\s*$", re.M)


class PackagedRuntimeNameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        text = SCRIPT.read_text(encoding='utf-8-sig')
        found = LINE.findall(text)
        if len(found) != 1:
            raise AssertionError(f'expected one $pack = $engine -replace line in {SCRIPT.name}, found {len(found)}')
        # PowerShell -replace is case-insensitive; the pattern uses only syntax that .NET and Python share.
        cls.pattern = re.compile(found[0], re.I)

    def pack(self, engine):
        return self.pattern.sub('.pck', engine)

    def test_windows_executable(self):
        self.assertEqual(self.pack(r'C:\work\export\package\game.exe'), r'C:\work\export\package\game.pck')

    def test_windows_console_launcher_maps_to_the_same_pack(self):
        self.assertEqual(self.pack(r'C:\work\export\package\game.console.exe'), r'C:\work\export\package\game.pck')

    def test_linux_executable(self):
        self.assertEqual(self.pack('/work/export/package/game.x86_64'), '/work/export/package/game.pck')

    def test_extension_case_is_ignored_like_powershell(self):
        self.assertEqual(self.pack(r'C:\export\GAME.EXE'), r'C:\export\GAME.pck')

    def test_other_files_keep_their_name_and_are_refused(self):
        # The script refuses the run when the derived pack equals the input ($engine -eq $pack).
        for name in ('/work/export/game.sh', '/work/export/game.x86_64.bak', r'C:\export\game.exe.config',
                     '/work/export/game.pck', '/work/export/game'):
            self.assertEqual(self.pack(name), name, name)

    def test_only_the_last_extension_is_replaced(self):
        self.assertEqual(self.pack('/work/my.game.x86_64'), '/work/my.game.pck')


if __name__ == '__main__':
    unittest.main()
