"""The version people see is the engine commit: how the generator reads it and writes it out."""
import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


generate = load("egp_version_generator", ENGINE / "xmake/generate.py")


def git(folder, *args):
    command = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
               "-c", "commit.gpgsign=false", *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


class CommitTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.source = Path(self.folder.name)

    def read(self):
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            return generate.git_commit(self.source), log.getvalue()

    def commit(self):
        git(self.source, "init", "-q")
        (self.source / "a.txt").write_text("a", encoding="utf-8")
        git(self.source, "add", "a.txt")
        git(self.source, "commit", "-q", "-m", "a")
        return git(self.source, "rev-parse", "HEAD")

    def test_names_the_checked_out_commit(self):
        head = self.commit()
        values, log = self.read()
        self.assertEqual(values["git_hash"], head)
        self.assertGreater(values["git_timestamp"], 0)
        self.assertEqual(log, "")

    def test_uncommitted_changes_are_logged_and_keep_the_commit(self):
        head = self.commit()
        (self.source / "a.txt").write_text("changed", encoding="utf-8")
        values, log = self.read()
        self.assertEqual(values["git_hash"], head)
        self.assertIn("uncommitted changes: 1 paths", log)

    def test_source_without_a_commit_fails(self):
        with self.assertRaises(ValueError):
            self.read()
        git(self.source, "init", "-q")
        with self.assertRaises(ValueError):
            self.read()


class DisplayTests(unittest.TestCase):
    def test_display_and_resource_macro_use_nine_characters(self):
        sys.modules.setdefault("methods", generate.support)
        builders = load("egp_version_builders", ENGINE / "core/core_builders.py")
        values = generate.Value({"git_hash": "0123456789abcdef0123456789abcdef01234567", "git_timestamp": 1})
        with tempfile.TemporaryDirectory() as folder:
            source, header = Path(folder) / "hash.gen.cpp", Path(folder) / "commit.gen.h"
            builders.version_hash_builder([str(source)], [values], None)
            builders.version_commit_builder([str(header)], [values], None)
            self.assertIn('GODOT_VERSION_DISPLAY = GODOT_VERSION_NAME " 012345678";', source.read_text())
            self.assertIn('#define GODOT_VERSION_COMMIT "012345678"', header.read_text())


if __name__ == "__main__":
    unittest.main()
