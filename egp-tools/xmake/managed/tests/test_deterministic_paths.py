"""Every process metadata.py run launches gets the deterministic C# PathMap environment."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
_spec = importlib.util.spec_from_file_location("egp_managed_metadata", Path(__file__).parents[1] / "metadata.py")
metadata = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(metadata)


class DeterministicPaths(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "work"
        data = root / ".egp-data"
        out = data / "build/xmake/linux/x86_64/release/managed"
        out.mkdir(parents=True)
        self.a = SimpleNamespace(root=root, data_root=data, out=out)

    def tearDown(self):
        self.tmp.cleanup()

    def sources(self, env):
        return [pair.split("=", 1)[0] for pair in env["PathMap"].split(",")]

    def test_map_most_specific_first(self):
        env = metadata.deterministic_env(self.a)
        self.assertEqual(env["Deterministic"], "true")
        self.assertEqual(env["ContinuousIntegrationBuild"], "true")
        targets = [pair.split("=", 1)[1] for pair in env["PathMap"].split(",")]
        self.assertEqual(targets[0], "/_/egp-build")
        self.assertEqual(targets[-1], "/_/egp")
        self.assertIn(str(self.a.out.resolve()), self.sources(env))
        self.assertIn(str(self.a.root.resolve()), self.sources(env))

    def test_windows_maps_both_separators(self):
        with mock.patch.object(sys, "platform", "win32"):
            sources = self.sources(metadata.deterministic_env(self.a))
        root = str(self.a.root.resolve())
        self.assertIn(root.replace("/", "\\"), sources)
        self.assertIn(root, sources)

    def test_windows_maps_command_line_spelling_of_root(self):
        # MSBuild uses the command-line spelling; Roslyn's PathMap match is case-sensitive.
        root = str(self.a.out.resolve())
        spelled = root.swapcase()
        with mock.patch.object(sys, "platform", "win32"):
            sources = self.sources(metadata.deterministic_env(
                self.a, [spelled, "-p:Out=" + spelled + "/obj/x.pdb", spelled + "-sibling/y"]))
        self.assertIn(spelled, sources)
        self.assertIn(spelled.replace("/", "\\"), sources)
        self.assertNotIn(spelled + "-sibling", sources)

    def test_separator_in_root_rejected(self):
        self.a.root = Path(self.tmp.name) / "a,b"
        with self.assertRaises(RuntimeError):
            metadata.deterministic_env(self.a)


if __name__ == "__main__":
    unittest.main()
