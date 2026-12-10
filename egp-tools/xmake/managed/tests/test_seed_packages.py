"""seed-packages stages only hash-pinned third-party packages into the offline restore feed."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
_spec = importlib.util.spec_from_file_location("egp_managed_metadata_seed", Path(__file__).parents[1] / "metadata.py")
metadata = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(metadata)


class SeedPackages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.out = base / "work/.egp-data/build/xmake/linux/x86_64/release/managed"
        self.out.mkdir(parents=True)
        self.source = base / "packages"
        self.source.mkdir()
        self.data = {"Alpha.Pkg": b"alpha", "beta": b"beta"}
        rows = [{"id": name, "version": "1.0.0-RC", "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
                for name, data in self.data.items()]
        self.lock = base / "lock.json"
        self.lock.write_text(json.dumps({"schema": 1, "origin": "https://example.invalid/flat", "packages": rows}))
        patcher = mock.patch.object(metadata, "THIRD_PARTY_LOCK", str(self.lock))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def args(self, **more):
        return SimpleNamespace(out=self.out, package_source=[self.source], offline=True, **more)

    def fill(self):
        (self.source / "alpha.pkg.1.0.0-rc.nupkg").write_bytes(self.data["Alpha.Pkg"])
        (self.source / "beta.1.0.0-RC.nupkg").write_bytes(self.data["beta"])

    def test_offline_source_is_staged_lowercase_and_recorded(self):
        self.fill()
        with mock.patch.dict("os.environ", {"EGP_MANAGED_PACKAGE_SOURCE": ""}):
            metadata.seed_packages(self.args())
            first = json.loads((self.out / "third-party-feed.json").read_text())
            metadata.seed_packages(self.args())
        self.assertEqual(sorted(p.name for p in (self.out / "feed").iterdir()),
                         ["alpha.pkg.1.0.0-rc.nupkg", "beta.1.0.0-rc.nupkg"])
        again = json.loads((self.out / "third-party-feed.json").read_text())
        self.assertEqual(first["packages"], again["packages"])
        self.assertTrue(all(row["from"] != "feed" for row in again["packages"]))

    def test_missing_package_fails_offline_without_download(self):
        with mock.patch.object(metadata, "_fetch_package", side_effect=AssertionError("no download")), \
                mock.patch.dict("os.environ", {"EGP_MANAGED_PACKAGE_SOURCE": ""}):
            with self.assertRaisesRegex(RuntimeError, "lacks 2 pinned"):
                metadata.seed_packages(self.args())

    def test_tampered_source_and_feed_are_rejected(self):
        self.fill()
        (self.source / "beta.1.0.0-RC.nupkg").write_bytes(b"other")
        with mock.patch.dict("os.environ", {"EGP_MANAGED_PACKAGE_SOURCE": ""}):
            with self.assertRaisesRegex(RuntimeError, "Offline package differs"):
                metadata.seed_packages(self.args())
            self.fill()
            (self.out / "feed").mkdir(exist_ok=True)
            (self.out / "feed/alpha.pkg.1.0.0-rc.nupkg").write_bytes(b"other")
            with self.assertRaisesRegex(RuntimeError, "Staged package differs"):
                metadata.seed_packages(self.args())

    def test_concurrent_replace_collision_is_retried(self):
        self.fill()
        real, calls = metadata.write, []

        def flaky(path, data):
            calls.append(path)
            if len(calls) == 1:
                raise PermissionError(5, "Access is denied")
            return real(path, data)

        with mock.patch.object(metadata, "write", side_effect=flaky), mock.patch("time.sleep"), \
                mock.patch.dict("os.environ", {"EGP_MANAGED_PACKAGE_SOURCE": ""}):
            metadata.seed_packages(self.args())
        self.assertEqual(len(list((self.out / "feed").glob("*.nupkg"))), 2)

    def test_download_must_match_the_lock(self):
        with mock.patch.object(metadata, "_fetch_package", return_value=(b"other", "https://example.invalid/x")), \
                mock.patch.dict("os.environ", {"EGP_MANAGED_PACKAGE_SOURCE": ""}):
            with self.assertRaisesRegex(RuntimeError, "Downloaded package differs"):
                metadata.seed_packages(SimpleNamespace(out=self.out, package_source=None, offline=False))

    def test_committed_lock_is_valid(self):
        lock = json.loads((Path(__file__).parents[1] / "third-party-packages.lock.json").read_text())
        names = [metadata._package_file(row) for row in lock["packages"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse([n for n in names if n.startswith(("godot.", "godotsharp"))])
        self.assertTrue(all(len(row["sha256"]) == 64 for row in lock["packages"]))


if __name__ == "__main__":
    unittest.main()
