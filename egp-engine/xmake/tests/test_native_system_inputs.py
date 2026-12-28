"""Pure authored-fixture planner tests; never run a stock builder or read secrets."""
import importlib.util
import hashlib
import json
import sys
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

PATH = Path(__file__).resolve().parents[1] / "native_system_inputs.py"
SPEC = importlib.util.spec_from_file_location("native_system_plan", PATH)
planner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planner)


class NativeSystemPlanTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.source = self.base / "authored"
        self.output = self.base / ".egp-data" / "profile" / "source"
        for name in ("core/core_builders.py", "xmake/generate.py",
                     "xmake/generators/support.py", "xmake/native_system_inputs.py"):
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"# authored fixture, never imported or executed\n")
        self.selection = dict(name="native_editor", mode="debug", platform="linux",
                              enabled=False, product_enabled=False)

    def call(self, **kwargs):
        return planner.plan(self.source, self.output, self.selection,
                            script_key_policy=kwargs.get("policy", planner.POLICY))

    def test_only_stock_no_value_job_and_no_generation(self):
        result = self.call()
        self.assertEqual(result["outputs"], ["core/script_encryption_key.gen.cpp"])
        self.assertEqual(result["jobs"][0]["values"], [None])
        self.assertEqual(result["jobs"][0]["function"], "encryption_key_builder")
        self.assertEqual(result["certificate_status"], "separate-unplanned")
        self.assertEqual(result["status"], "planned")
        self.assertFalse(result["enabled"] or result["product_enabled"])
        self.assertEqual(len(result["input_sha256"]), 4)
        self.assertFalse(self.output.exists())

    def test_explicit_policy_and_native_scope(self):
        for policy in (None, "configured", "automatic"):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                self.call(policy=policy)
        self.selection["name"] = "native_dedicated"
        with self.assertRaises(ValueError):
            self.call()

    def test_missing_input_and_overlap_fail(self):
        (self.source / "core/core_builders.py").unlink()
        with self.assertRaisesRegex(ValueError, "missing authored"):
            self.call()
        with self.assertRaises(ValueError):
            planner.plan(self.source, self.source, self.selection,
                         script_key_policy=planner.POLICY)

    def test_platform_profiles_and_real_input_digest(self):
        for platform in ("linux", "windows"):
            for mode in ("debug", "release"):
                self.selection.update(platform=platform, mode=mode,
                                      name="native_template_" + mode)
                first = self.call()
                source = self.source / "core/core_builders.py"
                source.write_bytes(source.read_bytes() + b"# new authored revision\n")
                self.assertNotEqual(first["input_sha256"]["core/core_builders.py"],
                                    self.call()["input_sha256"]["core/core_builders.py"])
                self.assertFalse(self.output.exists())


    def fixture_executor(self, mode="normal"):
        # All helper APIs below are authored inert doubles. No real builder import.
        calls = []
        def build(targets, values, options):
            calls.append((targets, values[0].value, options))
            if mode == "failure":
                raise ValueError("authored failure detail must not enter receipt")
            Path(targets[0]).write_bytes(b"trusted inert fixture output\n")
            if mode == "extra":
                (self.output / "extra.txt").write_bytes(b"not an expected output")
        builder = SimpleNamespace(__file__=str(self.source / "core/core_builders.py"),
                                  encryption_key_builder=build)
        gen = SimpleNamespace(__file__=str(self.source / "xmake/generate.py"),
            support=SimpleNamespace(__file__=str(self.source / "xmake/generators/support.py")),
            validate_output_root=lambda path: path,
            validate_output_path=lambda target, root: None,
            load=lambda path: builder, Value=lambda value: SimpleNamespace(value=value))
        self.enterContext(patch.dict(sys.modules, {"generate": gen}))
        return gen, calls

    def generation(self, **kwargs):
        return planner.generate(self.source, self.output, self.selection,
            script_key_policy=kwargs.get("policy", planner.POLICY),
            developer_context=kwargs.get("context", "clean-unconfigured-developer"))

    def test_inert_generation_receipt_and_default_value(self):
        gen, calls = self.fixture_executor()
        with patch.object(planner.os, "environ", {}):
            receipt = self.generation()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], (None, {}))
        self.assertEqual(receipt["status"], "complete")
        self.assertEqual(receipt["produced_outputs"], [planner.OUTPUT])
        self.assertEqual(receipt["output_sha256"][planner.OUTPUT],
            hashlib.sha256(b"trusted inert fixture output\n").hexdigest())
        self.assertNotIn("source", receipt)
        self.assertNotIn("jobs", receipt)
        self.assertEqual(json.loads((self.output / "system-generation.json").read_text()), receipt)

    def test_refuses_key_presence_without_reading_values(self):
        class NamesOnly(dict):
            def __getitem__(self, name):
                raise AssertionError("environment values must not be read")
        gen, calls = self.fixture_executor()
        for name in ("SCRIPT_AES256_ENCRYPTION_KEY", "GODOT_SCRIPT_ENCRYPTION_KEY"):
            with self.subTest(name=name), patch.object(planner.os, "environ", NamesOnly({name: object()})):
                with self.assertRaisesRegex(ValueError, "ambiguous"):
                    self.generation()
        self.assertFalse(calls)
        self.assertFalse(self.output.exists())

    def test_refuses_unknown_context_executor_or_policy(self):
        gen, calls = self.fixture_executor()
        with patch.object(planner.os, "environ", {}):
            with self.assertRaises(ValueError):
                self.generation(context="production")
            with self.assertRaises(ValueError):
                self.generation(policy="configured")
            with patch.dict(sys.modules, {"generate": None}):
                with self.assertRaisesRegex(ValueError, "in-tree"):
                    self.generation()
        self.assertFalse(calls)
        self.assertFalse(self.output.exists())

    def test_refuses_existing_output(self):
        gen, calls = self.fixture_executor()
        self.output.mkdir(parents=True)
        marker = self.output / "preserve.txt"
        marker.write_bytes(b"existing owned work")
        with patch.object(planner.os, "environ", {}), self.assertRaises(FileExistsError):
            self.generation()
        self.assertEqual(marker.read_bytes(), b"existing owned work")
        self.assertFalse(calls)

    def test_failure_or_extra_output_is_not_complete(self):
        for mode in ("failure", "extra"):
            with self.subTest(mode=mode):
                self.output = self.base / ".egp-data" / mode / "source"
                gen, calls = self.fixture_executor(mode)
                with patch.object(planner.os, "environ", {}), self.assertRaises(RuntimeError):
                    self.generation()
                text = (self.output / "system-generation.json").read_text()
                receipt = json.loads(text)
                self.assertEqual(receipt["status"], "failed")
                self.assertFalse(receipt["produced_outputs"])
                self.assertNotIn("authored failure detail", text)


if __name__ == "__main__":
    unittest.main()
