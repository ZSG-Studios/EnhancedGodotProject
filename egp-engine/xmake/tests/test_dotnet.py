"""Changed-boundary SDK admission and formatter failure checks; no compiler."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = Path(__file__).resolve().parents[2]
DOTNET = load("dotnet_contract_test", ROOT / "xmake/dotnet.py")
FORMAT = load("dotnet_format_test", ROOT / "misc/scripts/dotnet_format.py")


class Admission(unittest.TestCase):
    def invoke(self, sdk, runtimes):
        def run(arguments, **kwargs):
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["env"]["DOTNET_ROLL_FORWARD"], "LatestPatch")
            self.assertEqual(kwargs["env"]["DOTNET_ROLL_FORWARD_TO_PRERELEASE"], "0")
            return subprocess.CompletedProcess(arguments, 0, sdk if arguments[-1] == "--version" else runtimes)
        with patch.object(DOTNET.shutil, "which", return_value="/qualified/dotnet"), patch.object(DOTNET.subprocess, "run", side_effect=run):
            return DOTNET.admit_dotnet("/qualified/dotnet")

    def test_exact_contract_and_older_side_by_side(self):
        executable, env = self.invoke("11.0.101\n", "Microsoft.NETCore.App 10.0.0 [/old]\nMicrosoft.NETCore.App 11.0.1 [/qualified]\n")
        self.assertEqual(executable, "/qualified/dotnet")
        self.assertEqual(env["DOTNET_ROLL_FORWARD"], "LatestPatch")

    def test_sdk10_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "no fallback"):
            self.invoke("10.0.115", "Microsoft.NETCore.App 11.0.1 [/qualified]")

    def test_other_patch_sdk_accepted(self):
        self.invoke("11.0.101", "Microsoft.NETCore.App 11.0.1 [/qualified]")

    def test_preview_sdk_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "no fallback"):
            self.invoke("11.0.101-preview.1", "Microsoft.NETCore.App 11.0.1 [/qualified]")

    def test_runtime10_only_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "Missing stable major 11 runtime"):
            self.invoke("11.0.101", "Microsoft.NETCore.App 10.0.0 [/old]")

    def test_runtime_patch_and_wrong_framework_rejected(self):
        for runtimes in ["Microsoft.NETCore.App 11.0.1-preview.1 [/other]", "Microsoft.AspNetCore.App 11.0.1 [/other]"]:
            with self.subTest(runtimes=runtimes), self.assertRaisesRegex(RuntimeError, "Missing stable major 11 runtime"):
                self.invoke("11.0.101", runtimes)

    def test_sdk12_and_older11_rejected(self):
        for sdk in ["12.0.100", "11.0.99"]:
            with self.subTest(sdk=sdk), self.assertRaisesRegex(RuntimeError, "no fallback"):
                self.invoke(sdk, "Microsoft.NETCore.App 11.0.1 [/qualified]")

    def test_missing_host_rejected(self):
        with patch.object(DOTNET.shutil, "which", return_value=None), self.assertRaisesRegex(RuntimeError, "Missing .NET host"):
            DOTNET.admit_dotnet("/missing")

    def test_failed_sdk_command_rejected(self):
        with patch.object(DOTNET.shutil, "which", return_value="/qualified/dotnet"), patch.object(DOTNET.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "dotnet")), self.assertRaisesRegex(RuntimeError, "Unable to qualify"):
            DOTNET.admit_dotnet()

    def test_formatter_never_invokes_format_on_sdk10(self):
        with patch.object(DOTNET.shutil, "which", return_value="/old/dotnet"), patch.object(DOTNET.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "10.0.115")) as run:
            self.assertEqual(FORMAT.main(["sample.cs"]), 1)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][-1], "--version")


if __name__ == "__main__":
    unittest.main()
