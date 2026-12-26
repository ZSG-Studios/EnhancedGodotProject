"""Exercise the full core receipt composer with tiny trusted shader inputs."""

from contextlib import chdir
from hashlib import sha256
import importlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"
RD = "servers/rendering/renderer_rd/shaders/profile_fixture.glsl"
RAW = "modules/betsy/profile_fixture.glsl"
VENDOR = "thirdparty/profile_fixture/value.inc"
CORE = "core/fixture.gen.h"
COMPRESSED = "core/extension/gdextension_interface_dump.gen.h"
MODULE_FILES = {
    "modules/modules_enabled.gen.h": b"#pragma once\n",
    "modules/register_module_types.gen.cpp": b"// registration fixture\n",
}
COMMIT = {"git_hash": "a" * 40, "git_timestamp": 0}


class NativeShaderProfileTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(sys.modules))
        self.enterContext(patch.object(sys, "path", [str(ENGINE / "xmake"), *sys.path]))
        self.enterContext(patch.object(sys, "meta_path", sys.meta_path.copy()))
        self.core = importlib.import_module("native_core_inputs")
        self.shader = importlib.import_module("native_shader_inputs")
        self.generator = importlib.import_module("generate")
        self.temp = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.temp / "engine"
        self.output = self.temp / ".egp-data"
        self.caller = self.temp / "caller"
        self.inventory = self.temp / "inventory.json"
        self.inventory.write_text("{}", encoding="utf-8")
        self.write(self.source / "fixture_builder.py", 'from pathlib import Path\n'
                   'def emit(outputs, inputs, options):\n'
                   '    Path(outputs[0]).write_bytes(b"#pragma once\\n")\n')
        self.write(self.source / RD, '#[compute]\n#version 450\n#include "local.inc"\nvoid main() {}\n')
        self.write((self.source / RD).with_name("local.inc"), f'#include "{VENDOR}"\n')
        self.write(self.source / VENDOR, "const int ENGINE_VENDOR = 72;\n")
        self.write(self.caller / VENDOR, "const int CALLER_VENDOR = 99;\n")
        self.write(self.source / RAW, "const int EDITOR_ONLY = 73;\n")
        self.write(self.source / "fixture-extension.json", "{}")
        self.enterContext(patch.object(self.core, "plan", self.fixture_plan))

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def fixture_plan(self, source, output, selection, commit, inventory):
        # Supply a small trusted plan in the same shape as the real planner.
        # Core execution, receipt composition and both GLSL builders stay real.
        def job(name, helper, function, path, inputs=(), extra=()):
            return dict(name=name, helper=helper, function=function, outputs=[str(output / path)],
                        inputs=list(map(str, inputs)), extra=list(map(str, extra)), values=None)

        def shader(relative):
            path = source / relative
            identity, builder = self.generator.shader_identity(path, source)
            dependencies = sorted(self.generator.shader_dependencies(path, root=source))
            return job("shader_" + identity, "glsl_builders.py", builder, identity + ".gen.h", [path], dependencies)

        # Interleave the deferred and immediate jobs to test original plan ordering.
        jobs = [shader(RD), job("fixture_core", "fixture_builder.py", "emit", CORE)]
        if selection["name"] == "native_editor":
            jobs.append(shader(RAW))
        jobs.append(job("gdextension_interface_dump", "fixture_builder.py", "emit", COMPRESSED,
                        [source / "fixture-extension.json"]))
        names = [Path(j["outputs"][0]).relative_to(output).as_posix() for j in jobs]
        return jobs, {}, {
            **selection, "commit": commit, "product_enabled": False,
            "outputs": names, "generated_sources": [],
        }

    def stage(self, profile, suffix):
        output = self.output / (profile + "-" + suffix)
        for name, content in MODULE_FILES.items():
            path = output / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return output

    def generate(self, output, profile, **options):
        mode = "release" if profile == "native_template_release" else "debug"
        return self.core.generate(
            self.source, output, {"name": profile, "mode": mode, "platform": "linux"},
            COMMIT, self.inventory, **options,
        )

    def compression_fixture(self, source, stage, selection, commit, inventory):
        # Deterministic compression receipt stand-in. No optional provider needed.
        target = stage / COMPRESSED
        self.write(target, "// compressed fixture\n")
        core = json.loads((stage.parent / "core-generation.json").read_text(encoding="utf-8"))
        return {
            "product_enabled": False, "compression_status": "complete",
            "configuration_id": core["configuration_id"], "missing_outputs": [],
            "provider": {"module": "fixture"}, "produced_outputs": [COMPRESSED],
            "output_sha256": {COMPRESSED: sha256(target.read_bytes()).hexdigest()},
        }

    def assert_receipt(self, output, receipt, produced, missing):
        self.assertEqual(receipt, json.loads((output / "core-generation.json").read_text(encoding="utf-8")))
        self.assertIs(receipt["product_enabled"], False)
        self.assertEqual(receipt["produced_outputs"], produced)
        self.assertEqual(receipt["missing_outputs"], missing)
        self.assertEqual(receipt["output_sha256"], {
            name: sha256((output / name).read_bytes()).hexdigest() for name in produced
        })
        for name in missing:
            self.assertFalse((output / name).exists(), name)
        for name, data in MODULE_FILES.items():
            self.assertEqual((output / name).read_bytes(), data)

    def test_full_editor_and_template_keep_real_shader_outputs_in_plan_order(self):
        compression = SimpleNamespace(generate=self.compression_fixture)
        for profile in ("native_editor", "native_template_debug", "native_template_release"):
            with self.subTest(profile=profile), patch.dict(sys.modules, native_compression_inputs=compression):
                output = self.stage(profile, "full")
                with chdir(self.caller):
                    receipt = self.generate(output, profile, full=True)
                    self.assertEqual(Path.cwd(), self.caller)
                shader_paths = [RD + ".gen.h"]
                if profile == "native_editor":
                    shader_paths.append(RAW + ".gen.h")
                    raw_header = (output / shader_paths[1]).read_text(encoding="utf-8")
                    self.assertIn("EDITOR_ONLY = 73", raw_header)
                else:
                    self.assertFalse((output / (RAW + ".gen.h")).exists())
                self.assert_receipt(output, receipt, [shader_paths[0], CORE, *shader_paths[1:], COMPRESSED], [])
                self.assertEqual(receipt["generation_status"], "complete")
                self.assertEqual(receipt["deferred_jobs"], {})
                self.assertEqual((output / COMPRESSED).read_bytes(),
                                 (output / "compression" / COMPRESSED).read_bytes())
                header = (output / shader_paths[0]).read_text(encoding="utf-8")
                array = re.search(r"_code_compressed\[\] = \{([^}]+)\}", header)
                self.assertIsNotNone(array)
                text = zlib.decompress(bytes(map(int, re.findall(r"\d+", array[1]))))
                self.assertIn(b"ENGINE_VENDOR = 72", text)
                self.assertNotIn(b"CALLER_VENDOR", text)
        self.assertFalse(list(self.source.rglob("*.gen.h")))

    def test_default_core_generation_preserves_module_outputs_and_deferrals(self):
        profile = "native_editor"
        output = self.stage(profile, "default")
        receipt = self.generate(output, profile)
        self.assert_receipt(output, receipt, [CORE], [RD + ".gen.h", RAW + ".gen.h", COMPRESSED])
        self.assertEqual(receipt["generation_status"], "partial")
        self.assertEqual(set(receipt["deferred_jobs"]), {"shader_" + RD, "shader_" + RAW,
                                                        "gdextension_interface_dump"})

    def test_missing_shader_helper_leaves_only_shader_jobs_deferred(self):
        profile = "native_template_debug"
        output = self.stage(profile, "no-shader-helper")
        compression = SimpleNamespace(generate=self.compression_fixture)
        with patch.dict(sys.modules, native_shader_inputs=None, native_compression_inputs=compression):
            receipt = self.generate(output, profile, full=True)
        self.assert_receipt(output, receipt, [CORE, COMPRESSED], [RD + ".gen.h"])
        self.assertEqual(receipt["generation_status"], "partial")
        self.assertEqual(receipt["deferred_jobs"], {"shader_" + RD: "missing shader helper"})

    def test_missing_compression_helper_does_not_block_shader_jobs(self):
        profile = "native_editor"
        output = self.stage(profile, "no-compression-helper")
        with patch.dict(sys.modules, native_compression_inputs=None):
            receipt = self.generate(output, profile, full=True)
        self.assert_receipt(output, receipt, [RD + ".gen.h", CORE, RAW + ".gen.h"], [COMPRESSED])
        self.assertEqual(receipt["generation_status"], "partial")
        self.assertEqual(receipt["deferred_jobs"], {"gdextension_interface_dump": "missing compression helper"})

    def test_unavailable_zstandard_provider_preserves_existing_deferral(self):
        profile = "native_template_release"
        output = self.stage(profile, "no-provider")
        with patch.dict(sys.modules, compression=None, zstandard=None):
            receipt = self.generate(output, profile, full=True)
        self.assert_receipt(output, receipt, [RD + ".gen.h", CORE], [COMPRESSED])
        self.assertEqual(receipt["generation_status"], "partial")
        self.assertEqual(receipt["deferred_jobs"], {"gdextension_interface_dump": "requires Zstandard provider"})
        self.assertFalse((output / "compression").exists())

    def test_missing_vendor_include_fails_builder_without_cwd_fallback(self):
        profile = "native_template_debug"
        output = self.stage(profile, "missing-vendor")
        self.write((self.source / RD).with_name("local.inc"), f'#include "{VENDOR}.missing"\n')
        self.write(self.caller / (VENDOR + ".missing"), "const int WRONG_BASE = 91;\n")
        with patch.dict(sys.modules, native_compression_inputs=None), chdir(self.caller):
            with self.assertRaisesRegex(RuntimeError, "native generation failed: shader") as error:
                self.generate(output, profile, full=True)
            self.assertIsInstance(error.exception.__cause__, FileNotFoundError)
            self.assertIn("value.inc.missing", str(error.exception.__cause__))
            self.assertEqual(Path.cwd(), self.caller)
        receipt = json.loads((output / "core-generation.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["failed_job"], "shader")
        self.assertEqual(receipt["generation_status"], "failed")
        self.assert_receipt(output, receipt, [CORE], [RD + ".gen.h", COMPRESSED])

    def test_changed_shader_digest_fails_composition(self):
        profile = "native_template_debug"
        output = self.stage(profile, "bad-digest")
        generate_shader = self.shader.generate

        def mismatched_digest(*args):
            result = generate_shader(*args)
            result["output_sha256"][RD + ".gen.h"] = "0" * 64
            return result

        with patch.dict(sys.modules, native_compression_inputs=None), patch.object(
            self.shader, "generate", mismatched_digest
        ):
            with self.assertRaisesRegex(RuntimeError, "native generation failed: shader") as error:
                self.generate(output, profile, full=True)
        self.assertIn("invalid native shader output", str(error.exception.__cause__))
        receipt = json.loads((output / "core-generation.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["generation_status"], "failed")
        self.assertNotIn(RD + ".gen.h", receipt["output_sha256"])


if __name__ == "__main__":
    unittest.main()
