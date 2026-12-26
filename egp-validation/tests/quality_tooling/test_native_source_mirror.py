"""Inert typed-object fixtures only; no Git commands or physical materialization."""
from dataclasses import replace
import hashlib
import importlib.util
from pathlib import Path
import sys
import unittest

PATH = Path(__file__).resolve().parents[3] / "egp-tools/xmake/native_source_mirror.py"
SPEC = importlib.util.spec_from_file_location("native_source_mirror", PATH)
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
SPEC.loader.exec_module(m)


def oid(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


class FakeReader:
    def __init__(self):
        self.calls = []
        self.payload = b'#include "next.h"\n'  # No inferred closure from this text.
        self.header = b"// inert header\n"
        self.trees = {
            ("", "1" * 40): (m.Entry("egp-engine", "2" * 40, "160000"),),
            ("egp-engine", "2" * 40): (m.Entry("main.cpp", oid(self.payload), "100644"),
                                         m.Entry("next.h", oid(self.header), "100644")),
        }
        self.blobs = {("egp-engine", oid(self.payload)): self.payload,
                      ("egp-engine", oid(self.header)): self.header}

    def tree(self, mount, commit):
        self.calls.append(("tree", mount, commit))
        return self.trees[mount, commit]

    def blob(self, mount, blob):
        self.calls.append(("blob", mount, blob))
        return self.blobs[mount, blob]


class MirrorTests(unittest.TestCase):
    def setUp(self):
        self.reader = FakeReader()
        repos = (m.Repository("", "1" * 40), m.Repository("egp-engine", "2" * 40))
        self.request = m.Request(repos, repos,
            (m.Input("egp-engine/main.cpp", "authored", ("jpeg-8", "jpeg-12")),),
            configuration_id="a" * 64)

    def run_projection(self, **changes):
        return m.describe(replace(self.request, **changes), self.reader, action="project")

    def test_default_skip_has_zero_reader_calls(self):
        self.assertEqual(m.describe(None, self.reader).status, "skipped")
        self.assertEqual(self.reader.calls, [])
        with self.assertRaises(ValueError):
            m.describe(self.request, self.reader, action="write")

    def test_exact_blob_and_shared_roles_without_closure_claim(self):
        result = self.run_projection()
        self.assertEqual(result.files[0].data, self.reader.payload)
        self.assertEqual(result.files[0].roles, ("jpeg-8", "jpeg-12"))
        self.assertEqual(result.files[0].commit, "2" * 40)
        self.assertEqual(result.files[0].sha256, hashlib.sha256(self.reader.payload).hexdigest())
        self.assertFalse(result.header_closure_known or result.compile_eligible
                         or result.product_enabled or result.materialized)
        self.assertEqual(len(result.files), 1)  # Include text is never traversed.

    def test_explicit_header_and_generated_origins_stay_separate(self):
        header = m.Input("egp-engine/next.h", "header", ("include:main.cpp",))
        generated = (m.Generated("egp-engine/core/generated.gen.h", "core"),
                     m.Generated("compression/generated.gen.h", "compression-stage"))
        result = self.run_projection(inputs=self.request.inputs + (header,), generated=generated)
        self.assertEqual(result.files[1].origin, "header")
        self.assertEqual(result.generated, generated)
        self.assertEqual(len([c for c in self.reader.calls if c[0] == "blob"]), 2)
        self.assertFalse(result.header_closure_known)

    def test_nested_gitlink_exact_owner_and_no_parent_fallback(self):
        engine_key = ("egp-engine", "2" * 40)
        self.reader.trees[engine_key] += (m.Entry("vendor", "3" * 40, "160000"),)
        self.reader.trees["egp-engine/vendor", "3" * 40] = ()
        repos = self.request.repositories + (m.Repository("egp-engine/vendor", "3" * 40),)
        missing = (m.Input("egp-engine/vendor/main.cpp", "authored", ("vendor",)),)
        with self.assertRaises(ValueError):
            self.run_projection(repositories=repos, expected=repos, inputs=missing)
        self.assertFalse(any(c[0] == "blob" for c in self.reader.calls))
        self.reader.trees["egp-engine/vendor", "3" * 40] = (m.Entry("main.cpp", oid(self.reader.payload), "100755"),)
        self.reader.blobs["egp-engine/vendor", oid(self.reader.payload)] = self.reader.payload
        result = self.run_projection(repositories=repos, expected=repos, inputs=missing)
        self.assertEqual(result.files[0].repository, "egp-engine/vendor")
        self.assertEqual(result.files[0].mode, "100755")

    def test_tuple_and_parent_edge_drift_refused(self):
        with self.assertRaises(ValueError):
            self.run_projection(expected=(m.Repository("", "4" * 40),))
        self.reader.trees["", "1" * 40] = (m.Entry("egp-engine", "4" * 40, "160000"),)
        with self.assertRaises(ValueError): self.run_projection()
        self.assertFalse(any(c[0] == "blob" for c in self.reader.calls))

    def test_incomplete_unknown_and_empty_inputs_refused(self):
        for changes in ({"unresolved": ("missing-header",)}, {"inputs": ()},
                        {"inputs": (m.Input("egp-engine/main.cpp", "configured", ("x",)),)},
                        {"generated": (m.Generated("x", "unknown"),)},
                        {"configuration_id": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.run_projection(**changes)

    def test_paths_aliases_and_origin_overlap_preflight(self):
        for path in ("../x", "/x", "egp-engine/../x", "C:/x", "egp-engine\\x",
                     "egp-engine/.egp-data/x", "egp-engine/CON.txt", "egp-engine/x.",
                     "egp-engine/source-mirror.json", "egp-engine/x:y", "egp-engine//x"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.run_projection(inputs=(m.Input(path, "authored", ("x",)),))
        for path in ("egp-engine/main.cpp", "EGP-ENGINE/MAIN.CPP", "egp-engine/main.cpp/child"):
            with self.subTest(overlap=path), self.assertRaises(ValueError):
                self.run_projection(generated=(m.Generated(path, "system"),))
        self.assertFalse(any(c[0] == "blob" for c in self.reader.calls))

    def test_unknown_regular_file_and_symlink_refused(self):
        for mode in ("120000", "160000", "unknown"):
            self.reader.trees["egp-engine", "2" * 40] = (m.Entry("main.cpp", oid(self.reader.payload), mode),)
            with self.subTest(mode=mode), self.assertRaises(ValueError): self.run_projection()
        with self.assertRaises(ValueError):
            self.run_projection(inputs=(m.Input("egp-engine/untracked.h", "header", ("x",)),))
        self.assertFalse(any(c[0] == "blob" for c in self.reader.calls))

    def test_missing_or_changed_blob_never_returns_success(self):
        self.reader.blobs.clear()
        with self.assertRaises(KeyError): self.run_projection()
        self.reader.blobs["egp-engine", oid(self.reader.payload)] = b"changed"
        with self.assertRaisesRegex(ValueError, "identity mismatch"): self.run_projection()

    def test_tree_alias_collision_and_repeated_mount_refused(self):
        self.reader.trees["egp-engine", "2" * 40] += (m.Entry("MAIN.CPP", oid(self.reader.payload), "100644"),)
        with self.assertRaises(ValueError): self.run_projection()
        repos = self.request.repositories + (m.Repository("EGP-ENGINE", "2" * 40),)
        with self.assertRaises(ValueError): self.run_projection(repositories=repos, expected=repos)


if __name__ == "__main__":
    unittest.main()
