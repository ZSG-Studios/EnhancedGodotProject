"""Exercise native core composition with a bounded trusted plan subset."""

from hashlib import sha256
import importlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_native_core_inputs import COMMIT, INVENTORY, OUTPUT, platform_selection
from test_native_generate import GRAPHICAL_CASES
from test_native_profiles import ENGINE


VERSION = "core/version_generated.gen.h"
COMMIT_HEADER = "core/version_commit.gen.h"
INTERFACE = "core/extension/gdextension_interface_dump.gen.h"
STUB_HEADER = "// Offline fixture header. No GLSL builder was executed.\n"


class NativeFullGenerationTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.enterContext(patch.dict(sys.modules))
        self.core = importlib.import_module("native_core_inputs")
        self.generator = importlib.import_module("generate")
        self.shader = importlib.import_module("native_shader_inputs")
        self.scratch = Path(self.enterContext(TemporaryDirectory(prefix="native-full-test-", dir=OUTPUT.parent)))
        self.selection = platform_selection(*GRAPHICAL_CASES[3], "linux")
        jobs, self.options, self.receipt = self.core.plan(ENGINE, OUTPUT, self.selection, COMMIT, INVENTORY)
        by_name = {job["name"]: job for job in jobs}
        shader = by_name["shader_servers/rendering/renderer_rd/shaders/area_lights_inc.glsl"]
        self.jobs = [by_name["version"], by_name["gdextension_interface_dump"], by_name["version_commit"], shader]
        self.outputs = [Path(name).relative_to(OUTPUT).as_posix() for job in self.jobs for name in job["outputs"]]
        self.shader_path = self.outputs[-1]
        self.enterContext(patch.object(self.core, "plan", side_effect=self.fixture_plan))

    def fixture_plan(self, source, output, selection, commit, inventory):
        jobs = [{**job, "outputs": [str(output / Path(path).relative_to(OUTPUT)) for path in job["outputs"]]}
                for job in self.jobs]
        return jobs, self.options, {**self.receipt, "outputs": self.outputs, "generated_sources": []}

    def stub_shader_builder(self):
        load = self.generator.load

        def write_fixture(filename, shader):
            self.assertEqual(shader, self.jobs[-1]["inputs"][0])
            Path(filename).write_text(STUB_HEADER, encoding="utf-8")

        def load_with_stub(path):
            if path == ENGINE / "glsl_builders.py":
                return SimpleNamespace(**{self.jobs[-1]["function"]: write_fixture})
            return load(path)

        return patch.object(self.generator, "load", side_effect=load_with_stub)

    def run_generation(self, output, *, full):
        return self.core.generate(ENGINE, output, self.selection, COMMIT, INVENTORY, full=full)

    def assert_receipt(self, output, receipt, status, produced):
        disk = json.loads((output / "core-generation.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt, disk)
        self.assertEqual(receipt["generation_status"], status)
        self.assertIs(receipt["product_enabled"], False)
        self.assertEqual(receipt["outputs"], self.outputs)
        self.assertEqual(receipt["produced_outputs"], produced)
        self.assertEqual(receipt["missing_outputs"], [path for path in self.outputs if path not in produced])
        self.assertEqual(receipt["output_sha256"],
                         {path: sha256((output / path).read_bytes()).hexdigest() for path in produced})

    def test_default_and_missing_optional_helpers_preserve_deferrals(self):
        output = self.scratch / "default"
        receipt = self.run_generation(output, full=False)
        self.assert_receipt(output, receipt, "partial", [VERSION, COMMIT_HEADER])
        self.assertIn("requires Zstandard provider", receipt["deferred_jobs"].values())
        self.assertIn("requires engine-relative shader execution", receipt["deferred_jobs"].values())

        output = self.scratch / "missing-helpers"
        with patch.dict(sys.modules, {"native_compression_inputs": None, "native_shader_inputs": None}):
            receipt = self.run_generation(output, full=True)
        self.assert_receipt(output, receipt, "partial", [VERSION, COMMIT_HEADER])
        self.assertEqual(receipt["deferred_jobs"], {
            "gdextension_interface_dump": "missing compression helper",
            self.jobs[-1]["name"]: "missing shader helper",
        })
        self.assertTrue(all(not (output / name).exists() for name in receipt["missing_outputs"]))

    def test_absent_provider_keeps_only_compression_deferred(self):
        output = self.scratch / "missing-provider"
        with (patch.dict(sys.modules, {"compression": None, "compression.zstd": None, "zstandard": None}),
              self.stub_shader_builder()):
            receipt = self.run_generation(output, full=True)
        self.assert_receipt(output, receipt, "partial", [VERSION, COMMIT_HEADER, self.shader_path])
        self.assertEqual(receipt["deferred_jobs"], {"gdextension_interface_dump": "requires Zstandard provider"})
        self.assertFalse((output / INTERFACE).exists())
        self.assertFalse((output / "compression").exists())
        self.assertEqual((output / self.shader_path).read_text(encoding="utf-8"), STUB_HEADER)

    def test_independent_real_compression_closes_hashes_in_plan_order(self):
        try:
            from compression import zstd
        except ImportError:
            try:
                import zstandard as zstd
            except ImportError:
                self.skipTest("No installed Zstandard provider; successful compression remains unverified")
        output = self.scratch / "full"
        with self.stub_shader_builder():
            receipt = self.run_generation(output, full=True)
        self.assert_receipt(output, receipt, "complete", [VERSION, INTERFACE, COMMIT_HEADER, self.shader_path])
        self.assertEqual(receipt["deferred_jobs"], {})
        self.assertEqual(receipt["compression_provider"]["module"], zstd.__name__)
        stage = output / "compression"
        compressed = json.loads((stage / "compression-generation.json").read_text(encoding="utf-8"))
        self.assertEqual(compressed["configuration_id"], receipt["configuration_id"])
        self.assertEqual(compressed["produced_outputs"], [INTERFACE])
        self.assertEqual(compressed["output_sha256"][INTERFACE], receipt["output_sha256"][INTERFACE])
        self.assertEqual((stage / INTERFACE).read_bytes(), (output / INTERFACE).read_bytes())

    def test_tampered_shader_digest_fails_without_claiming_output(self):
        output = self.scratch / "bad-digest"
        actual_generate = self.shader.generate

        def generate_with_bad_digest(*args):
            receipt = actual_generate(*args)
            receipt["output_sha256"][self.shader_path] = "0" * 64
            return receipt

        with (patch.dict(sys.modules, {"native_compression_inputs": None}),
              self.stub_shader_builder(),
              patch.object(self.shader, "generate", side_effect=generate_with_bad_digest)):
            with self.assertRaisesRegex(RuntimeError, "native generation failed: shader") as failure:
                self.run_generation(output, full=True)
        self.assertIn("invalid native shader output", str(failure.exception.__cause__))
        receipt = json.loads((output / "core-generation.json").read_text(encoding="utf-8"))
        self.assert_receipt(output, receipt, "failed", [VERSION, COMMIT_HEADER])
        self.assertEqual(receipt["failed_job"], "shader")
        self.assertIn(self.jobs[-1]["name"], receipt["deferred_jobs"])
        self.assertTrue((output / self.shader_path).is_file())


if __name__ == "__main__":
    unittest.main()
