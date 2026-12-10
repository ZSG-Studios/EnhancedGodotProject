"""The NuGet package cache is filled only from packages already on the host, and offline restores use only it."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).parents[1]
sys.path.insert(0, str(HERE))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


package_cache = load("egp_package_cache", "package_cache.py")
metadata = load("egp_managed_metadata_cache", "metadata.py")


class PackageCache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.data = {"Alpha.Pkg": b"alpha", "beta": b"beta", "Test.Only": b"tests"}
        rows = [{"id": name, "version": "1.0.0", "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                for name, data in self.data.items()]
        rows[2]["scope"] = "tests"
        self.lock = base / "lock.json"
        self.lock.write_text(json.dumps({"schema": 1, "origin": "https://example.invalid/flat", "packages": rows}))
        patcher = mock.patch.object(package_cache, "LOCK", self.lock)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.host = base / "host"
        self.cache = base / "cache"

    def place(self, name, data):
        # A NuGet global-packages layout, as earlier restores leave it.
        folder = self.host / "out/nuget-packages" / name.lower() / "1.0.0"
        folder.mkdir(parents=True)
        (folder / f"{name.lower()}.1.0.0.nupkg").write_bytes(data)

    def call(self, *argv):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = package_cache.main(list(argv))
        return code, text.getvalue()

    def test_fill_copies_locked_packages_and_check_covers_build_rows(self):
        self.place("Alpha.Pkg", self.data["Alpha.Pkg"])
        self.place("beta", self.data["beta"])
        code, text = self.call("fill", "--cache", str(self.cache), "--from", str(self.host))
        self.assertEqual(code, 0, text)
        self.assertIn("2 copied", text)
        self.assertIn("MISSING test.only.1.0.0.nupkg", text)
        self.assertTrue(text.splitlines()[-1].startswith("fill: 0 already cached, 2 copied"), text)
        code, text = self.call("check", "--cache", str(self.cache))
        self.assertEqual(code, 0, text)
        self.assertTrue(text.startswith("PASS 2/2 build"), text)
        code, text = self.call("check", "--cache", str(self.cache), "--scope", "all")
        self.assertEqual(code, 1, text)

    def test_fill_refuses_a_package_that_differs_from_the_lock(self):
        self.place("Alpha.Pkg", b"tampered")
        code, text = self.call("fill", "--cache", str(self.cache), "--from", str(self.host))
        self.assertEqual(code, 1, text)
        self.assertIn("REFUSED", text)
        self.assertFalse((self.cache / "alpha.pkg.1.0.0.nupkg").exists())

    def test_check_fails_on_a_missing_build_package(self):
        self.place("Alpha.Pkg", self.data["Alpha.Pkg"])
        self.call("fill", "--cache", str(self.cache), "--from", str(self.host))
        code, text = self.call("check", "--cache", str(self.cache))
        self.assertEqual(code, 1, text)
        self.assertIn("missing 1: beta.1.0.0.nupkg", text)

    def test_offline_nuget_config_lists_only_the_feed_and_the_cache(self):
        out = Path(self.tmp.name) / "managed"
        out.mkdir()
        self.cache.mkdir()
        with mock.patch.dict("os.environ", {"EGP_MANAGED_PACKAGE_SOURCE": ""}):
            metadata.nuget(SimpleNamespace(out=out, offline=True, package_source=[self.cache]))
        config = (out / "NuGet.Config").read_text()
        self.assertNotIn("nuget.org", config)
        self.assertIn(str(self.cache), config)
        self.assertIn("egp-generated", config)



PIN = "aa6d03e548b8d23308905431be6f2273a5c0f363"


class SourcePins(unittest.TestCase):
    """A shipped package's nuspec commit must equal the submodule pin its tests build from."""

    def setUp(self):
        import subprocess, zipfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root, self.cache = base / "workspace", base / "cache"
        repo = self.root / "egp-gde/gde-litenet"
        repo.mkdir(parents=True)
        self.cache.mkdir()
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["init", "-q"], cwd=repo, check=True)
        subprocess.run(git + ["update-index", "--add", "--cacheinfo", f"160000,{PIN},LiteNetLib"], cwd=repo, check=True)
        subprocess.run(git + ["commit", "-q", "-m", "pin"], cwd=repo, check=True)
        self.zipfile = zipfile

    def lock_with(self, commit):
        package = self.cache / "litenetlib.2.1.5.nupkg"
        repository = f'<repository type="git" url="https://example.invalid/LiteNetLib" commit="{commit}" />' if commit else ""
        with self.zipfile.ZipFile(package, "w") as archive:
            archive.writestr("LiteNetLib.nuspec", f"<package><metadata><id>LiteNetLib</id>{repository}</metadata></package>")
        row = {"id": "LiteNetLib", "version": "2.1.5", "sha256": package_cache.sha256(package), "bytes": package.stat().st_size,
               "source": {"repository": "egp-gde/gde-litenet", "path": "LiteNetLib"}}
        lock = Path(self.tmp.name) / "lock.json"
        lock.write_text(json.dumps({"schema": 1, "origin": "https://example.invalid/flat", "packages": [row]}))
        patcher = mock.patch.object(package_cache, "LOCK", lock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_check(self):
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = package_cache.main(["source-pins", "--cache", str(self.cache), "--root", str(self.root)])
        return code, text.getvalue()

    def test_matching_commit_passes(self):
        self.lock_with(PIN)
        code, text = self.run_check()
        self.assertEqual(code, 0, text)
        self.assertTrue(text.startswith("PASS 1/1"), text)

    def test_other_commit_fails(self):
        self.lock_with("0" * 40)
        code, text = self.run_check()
        self.assertEqual(code, 1, text)
        self.assertIn("pin " + PIN, text)

    def test_missing_commit_fails(self):
        self.lock_with(None)
        code, text = self.run_check()
        self.assertEqual(code, 1, text)
        self.assertIn("nuspec commit missing", text)


if __name__ == "__main__":
    unittest.main()
