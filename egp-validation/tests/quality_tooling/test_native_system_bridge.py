"""Trusted callback controls for the opt-in bridge; no stock generator or Lua run."""
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
GRAPH = ROOT / "egp-tools/xmake/native_profiles.lua"
EXPECTED = "core/script_encryption_key.gen.cpp"


class SystemBridgeTests(unittest.TestCase):
    def setUp(self):
        self.text = GRAPH.read_text(encoding="utf-8-sig")
        self.action = re.search(r"local system_action = \[\[(.*?)\]\]", self.text, re.S)[1]
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.engine = self.base / "engine"
        self.output = self.base / ".egp-data/profile"
        self.output.mkdir(parents=True)
        self.selection = dict(name="native_editor", mode="debug", platform="linux")
        (self.output / "selection.json").write_text(json.dumps(self.selection))
        self.calls = []

    def run_bridge(self, mode="ok"):
        def generate(engine, stage, selection, **keywords):
            self.calls.append(keywords)
            if mode == "refuse":
                raise ValueError("inert configuration refusal")
            path = stage / EXPECTED
            path.parent.mkdir(parents=True)
            path.write_bytes(b"inert callback data\n")
            result = dict(status="complete", policy="stock-unconfigured", **selection,
                enabled=False, product_enabled=False, startup_verified=False,
                outputs=[EXPECTED], produced_outputs=[EXPECTED],
                output_sha256={EXPECTED:hashlib.sha256(path.read_bytes()).hexdigest()})
            if mode == "bad_hash": result["output_sha256"][EXPECTED] = "0" * 64
            if mode == "wrong_profile": result["name"] = "wrong"
            (stage / "system-generation.json").write_text(json.dumps(result))
            return result
        executor = SimpleNamespace(validate_output_root=lambda p: p,
                                   validate_output_path=lambda p, root: None)
        with patch.dict(sys.modules, {"generate":executor,
                "native_system_inputs":SimpleNamespace(generate=generate)}), \
                patch.object(sys, "argv", ["bridge", str(self.engine), str(self.output)]), \
                patch.object(sys, "path", list(sys.path)):
            exec(compile(self.action, "<trusted-system-bridge>", "exec"), {})
        return json.loads((self.output / "system-inputs.json").read_text())

    def test_default_off_and_existing_manifest_revalidation(self):
        option = self.text.split('option("egp_system_action")', 1)[1].split("option_end()", 1)[0]
        self.assertIn('set_default("skip")', option)
        self.assertIn('set_values("skip", "clean-developer")', option)
        self.assertIn('if system == "clean-developer" then', self.text)
        self.assertLess(self.text.index('if system == "clean-developer" then'),
                        self.text.index('receipt.stage = "source_manifest"'))
        self.assertIn('bridge.describe(engine, selection, spec, output, core)', self.text)

    def test_callback_copies_only_verified_output(self):
        receipt = self.run_bridge()
        self.assertEqual(receipt["status"], "complete")
        self.assertEqual((self.output / EXPECTED).read_bytes(), b"inert callback data\n")
        self.assertEqual(receipt["missing_outputs"], [])
        self.assertFalse(receipt["product_enabled"])
        self.assertEqual(self.calls, [dict(script_key_policy="stock-unconfigured",
                                          developer_context="clean-unconfigured-developer")])

    def test_configuration_refusal_is_failed_not_fallback(self):
        with self.assertRaises(RuntimeError): self.run_bridge("refuse")
        receipt = json.loads((self.output / "system-inputs.json").read_text())
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(receipt["missing_outputs"], [EXPECTED])
        self.assertFalse((self.output / EXPECTED).exists())

    def test_bad_hash_and_wrong_profile_do_not_publish_unit(self):
        for mode in ("bad_hash", "wrong_profile"):
            with self.subTest(mode=mode):
                self.output = self.base / ".egp-data" / mode
                self.output.mkdir()
                (self.output / "selection.json").write_text(json.dumps(self.selection))
                with self.assertRaises(RuntimeError): self.run_bridge(mode)
                self.assertFalse((self.output / EXPECTED).exists())

    def test_existing_unit_is_preserved(self):
        target = self.output / EXPECTED
        target.parent.mkdir()
        target.write_bytes(b"preserve existing data")
        with self.assertRaises(RuntimeError): self.run_bridge()
        self.assertEqual(target.read_bytes(), b"preserve existing data")
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main()
