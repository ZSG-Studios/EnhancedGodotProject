"""N0 declared-input and evidence regressions for the native build homes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import quality_fixtures
import run_quality_registry as registry


ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = ROOT / "egp-validation/tests/quality_registry.json"
DEPS = "egp-tools/xmake/dependencies/"
ACQUIRE = DEPS + "acquire.py"
PROVENANCE = DEPS + "provenance.py"
AUDIO = DEPS + "recipes/audio.py"
OPTIONAL = DEPS + "recipes/optional.py"
RETIRED = DEPS + "recipes/physics.py"
WARNINGS = "egp-engine/xmake/warnings.lua"
REPAIRED = {
    "libraries-inventory": (ACQUIRE,),
    "build-adapter-flag-argv": (ACQUIRE, WARNINGS),
    "build-vendor-patches": (PROVENANCE, ACQUIRE, AUDIO),
}
BOUNDARY_INPUTS = {'validation-quality-tooling-pwsh': ('egp-validation/tests/host_identity.py', 'egp-validation/tests/quality_tooling/fixtures.json', 'egp-validation/tests/quality_tooling/registry.json'), 'managed-dotnet-contract': ('egp-tools/xmake/managed/tests/fixtures/sdk11/Sdk.targets',),
 'managed-received-sdk-policy': ('egp-tools/xmake/managed/tests/fixtures/sdk11/Sdk.targets',),
 'secondary-physical-evidence': ('egp-validation/tests/quality_tooling/test_hostguard.py',
                                 'egp-validation/tests/quality_tooling/test_qc_inputs.py'),
 'validation-matrix-lifecycle': ('egp-tools/xmake/validation/lifecycle.ps1',
                                 'egp-tools/run-test-matrix.ps1',
                                 'egp-tools/check-test-matrix.ps1',
                                 'egp-tools/xmake/validation/matrix.py',
                                 'egp-tools/run-test.ps1',
                                 'egp-tools/run-readiness.ps1',
                                 'egp-tools/xmake/validation/owned_runtime.py',
                                 'egp-tools/xmake/remote/windows_resource.py'),
 'validation-matrix-wrapper-candidate': ('egp-tools/xmake/validation/matrix.py',)}
ORIGINAL = b"unchanged input\n"
VERIFY_ONLY = ["{python}", "-B", "-c", "print('synthetic source check')"]
MUTATE = (
    "from pathlib import Path; import sys; "
    "Path(sys.argv[1]).write_bytes(b'changed input\\n')"
)


class RegistryN0Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        host = os.environ.get("EGP_QUALITY_N0_HOST") or quality_fixtures.HOST
        if host is None:
            raise ValueError("Supply the real build-home host.json in EGP_QUALITY_N0_HOST")
        cls.host = Path(host)
        base = Path(os.environ["EGP_QUALITY_OUTPUT"])
        if not cls.host.is_absolute() or not base.is_absolute():
            raise ValueError("Supply absolute host and output paths")
        if ".egp-data" not in base.parts:
            raise ValueError("Supply an output directory beneath .egp-data")
        cls.output = base / ("registry-n0-" + uuid.uuid4().hex)
        registry.host_identity.admit(cls.host, [ROOT, cls.output])
        cls.output.mkdir(parents=True, exist_ok=False)
        cls.entries = {
            row["id"]: row for row in registry.read_registry(REGISTRY_PATH)["entries"]
        }

    def test_repaired_entries_declare_existing_inputs(self):
        for name, added in REPAIRED.items():
            with self.subTest(entry=name):
                entry = self.entries[name]
                self.assertEqual(entry["kind"], "source-check")
                self.assertEqual(set(entry["platforms"]), {"linux", "windows"})
                common = {PROVENANCE, AUDIO, OPTIONAL, DEPS + "runner.py"}
                self.assertLessEqual(common.union(added), set(entry["inputs"]))
                for name_in_root in entry["inputs"]:
                    self.assertTrue((ROOT / name_in_root).is_file(), name_in_root)

        for name, required in BOUNDARY_INPUTS.items():
            with self.subTest(boundary_entry=name):
                entry = self.entries[name]
                self.assertLessEqual(set(required), set(entry["inputs"]))
                for relative in required:
                    self.assertTrue((ROOT / relative).is_file(), relative)
                    self.assertIn(relative, self.entries["n0-registry-inputs"]["inputs"])

    def test_obsolete_physics_recipe_remains_absent(self):
        self.assertFalse((ROOT / RETIRED).exists(), RETIRED)
        for name, entry in self.entries.items():
            with self.subTest(entry=name):
                self.assertNotIn(RETIRED, entry["inputs"])

    def fixture(self, name, *, missing=None, mutate=None):
        source = self.output / uuid.uuid4().hex
        source.mkdir()
        inputs = self.entries[name]["inputs"]
        unrelated = "unrelated.txt"
        for relative in [*inputs, unrelated]:
            if relative == missing:
                continue
            target = source / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(ORIGINAL)

        # Keep the real declared paths. Replace execution with a local Python
        # child so only the registry's preflight and evidence logic is exercised.
        command = VERIFY_ONLY if mutate is None else [
            "{python}", "-B", "-c", MUTATE, "{source}/" + mutate
        ]

        def entry(id, paths, argv):
            return dict(id=id, owner="N0-regression", kind="source-check",
                        platforms=["linux", "windows"], argv=argv, inputs=paths,
                        requirements={"tools": ["python"], "artifacts": []}, env={})

        catalog = source / "synthetic-registry.json"
        catalog.write_text(json.dumps({"schema": 1, "entries": [
            entry(name, inputs, command),
            entry("n0-unrelated", [unrelated], VERIFY_ONLY),
        ]}), encoding="utf-8")
        return argparse.Namespace(
            source_root=source, data_root=source / ".egp-data", host=self.host,
            registry=catalog, output=source / ".egp-data" / "run",
            select=name + ",n0-unrelated", tool=[], inputs=None, plan=False,
        )

    def test_missing_repaired_input_stops_before_receipt(self):
        for name, repaired_paths in REPAIRED.items():
            for path in repaired_paths:
                with self.subTest(entry=name, path=path):
                    args = self.fixture(name, missing=path)
                    with self.assertRaises(ValueError) as raised:
                        registry.execute(args)
                    self.assertEqual(str(raised.exception), "Missing/escaping source: " + path)
                    self.assertFalse(args.output.exists())

    def test_consumed_change_invalidates_only_its_evidence(self):
        original_hash = hashlib.sha256(ORIGINAL).hexdigest()
        for name, repaired_paths in REPAIRED.items():
            for path in repaired_paths:
                with self.subTest(entry=name, path=path):
                    args = self.fixture(name, mutate=path)
                    args.plan = True
                    args.output = args.data_root / "before"
                    self.assertEqual(registry.execute(args), 0)
                    before = json.loads((args.output / "result.json").read_text())
                    args.plan = False
                    args.output = args.data_root / "after"
                    self.assertEqual(registry.execute(args), 1)
                    after = json.loads((args.output / "result.json").read_text())
                    self.assertEqual(after["state"], "FAIL")
                    self.assertEqual((after["executed"], after["failed"]), (2, 1))
                    changed, untouched = after["results"]
                    self.assertTrue(changed["process_started"])
                    self.assertEqual((changed["state"], changed["exit"]), ("FAIL", 0))
                    self.assertEqual(changed["changed_inputs"], [path])
                    self.assertEqual(changed["source_hashes"][path], original_hash)
                    self.assertNotEqual(registry.digest(args.source_root / path), original_hash)
                    self.assertEqual((untouched["state"], untouched["exit"]), ("PASS", 0))
                    self.assertNotIn("changed_inputs", untouched)
                    self.assertEqual(untouched["source_hashes"], before["results"][1]["source_hashes"])
                    self.assertEqual(untouched["source_hashes"], {"unrelated.txt": original_hash})



class PortableGitInputTests(unittest.TestCase):
    """Pure source-list controls; no host admission or registered execution."""
    def rows(self):
        return {r['id']: r for r in json.loads(REGISTRY_PATH.read_text())['entries']}

    def test_complete_declared_git_import_closure(self):
        rows = self.rows()
        lane = 'egp-tools/xmake/managed/'
        closure = {
            'tooling-friflo-patch': ('tests/test_friflo_patch.py', 'metadata.py', 'dotnet_contract.py'),
            'tooling-friflo-patch-source': ('tests/test_patch_source.py', 'tests/test_friflo_patch.py', 'metadata.py', 'dotnet_contract.py'),
            'tooling-package-cache': ('tests/test_package_cache.py', 'package_cache.py', 'metadata.py', 'dotnet_contract.py'),
        }
        for id, paths in closure.items():
            self.assertEqual(rows[id]['requirements']['tools'], ['python', 'git'])
            for rel in paths:
                file = lane + rel
                self.assertIn(file, rows[id]['inputs'])
                self.assertTrue((ROOT / file).is_file(), file)
        for rel in ('metadata.py', 'dotnet_contract.py'):
            self.assertIn(lane + rel, rows['n0-registry-inputs']['inputs'])

    def test_inert_dependency_changes_affect_exact_consumers(self):
        rows = self.rows()
        ids = ('tooling-friflo-patch', 'tooling-friflo-patch-source', 'tooling-package-cache')
        lane = 'egp-tools/xmake/managed/'
        inputs = {id: rows[id]['inputs'] for id in ids}
        inputs['unrelated'] = ['unrelated.py']
        contents = {p: b'inert source bytes' for paths in inputs.values() for p in paths}
        def hashes():
            return {id: {p: hashlib.sha256(contents[p]).hexdigest() for p in paths} for id, paths in inputs.items()}
        before = hashes()
        for path, expected in ((lane+'metadata.py', set(ids)), (lane+'dotnet_contract.py', set(ids)),
                               (lane+'tests/test_friflo_patch.py', set(ids[:2])),
                               (lane+'package_cache.py', {'tooling-package-cache'})):
            original = contents[path]
            contents[path] = b'changed inert dependency'
            after = hashes()
            self.assertEqual({id for id in inputs if before[id] != after[id]}, expected)
            contents[path] = original
        for path in (lane+'metadata.py', lane+'dotnet_contract.py'):
            original = contents.pop(path)
            self.assertEqual({id for id, paths in inputs.items() if any(p not in contents for p in paths)}, set(ids))
            contents[path] = original

def main():
    # The outer quality executor strips inherited EGP_ variables. An explicit
    # host and output can use its existing {host} and {output} placeholders.
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--host", type=Path)
    parser.add_argument("--output", type=Path)
    args, unittest_args = parser.parse_known_args()
    if args.host is not None:
        os.environ["EGP_QUALITY_N0_HOST"] = str(args.host)
    if args.output is not None:
        os.environ["EGP_QUALITY_OUTPUT"] = str(args.output)
    result = unittest.main(argv=[sys.argv[0], *unittest_args], exit=False).result
    if not result.testsRun:
        print("N0 registry regressions selected zero tests", file=sys.stderr)
    return 0 if result.testsRun and result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
