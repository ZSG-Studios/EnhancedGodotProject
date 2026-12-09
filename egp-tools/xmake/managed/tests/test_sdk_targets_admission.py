"""Real MSBuild package-free SDK admission controls; run only on owned dev-server case.

Set EGP_SDK_TARGETS_DOTNET to the pinned host, EGP_SDK_TARGETS_FILE to the
frozen actual Sdk.targets, and EGP_SDK_TARGETS_TEST_ROOT to isolated output.
No restore, compilation, SDK/package upgrade, engine or helper launch occurs.
"""
import json
import os
from pathlib import Path
import subprocess
import unittest
import xml.etree.ElementTree as ET

CASES = [
    ("baseline", "11.0.101", {}, True),
    ("patch", "11.0.102", {}, True),
    ("last_patch", "11.0.199", {}, True),
    ("below_baseline", "11.0.100", {}, False),
    ("below_feature_band", "11.0.99", {}, False),
    ("next_feature_band", "11.0.200", {}, False),
    ("later_feature_band_patch", "11.0.299", {}, False),
    ("four_digit_sdk_patch", "11.0.1100", {}, False),
    ("later_minor", "11.1.100", {}, False),
    ("older_major", "10.0.100", {}, False),
    ("later_major", "12.0.100", {}, False),
    ("preview", "11.0.101-preview.1", {}, False),
    ("four_components", "11.0.101.0", {}, False),
    ("malformed", "garbage", {}, False),
    ("empty", "", {}, False),
    ("leading_zero", "11.0.0100", {}, False),
    ("wrong_runtime", "11.0.101", {"RuntimeFrameworkVersion": "10.0.0"}, False),
    ("major_rollforward", "11.0.101", {"RollForward": "LatestMajor"}, False),
    ("latest_runtime_patch_override", "11.0.101", {"TargetLatestRuntimePatch": "true"}, False),
    ("wrong_runtime_name", "11.0.101", {"RuntimeFrameworkName": "Microsoft.AspNetCore.App"}, False),
    ("wrong_tfm", "11.0.101", {"TargetFramework": "net10.0"}, False),
    ("multiple_tfms", "11.0.101", {"TargetFrameworks": "net11.0;net10.0"}, False),
]

class SdkTargetsAdmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dotnet = Path(os.environ["EGP_SDK_TARGETS_DOTNET"]).resolve(strict=True)
        cls.targets = Path(os.environ["EGP_SDK_TARGETS_FILE"]).resolve(strict=True)
        cls.root = Path(os.environ["EGP_SDK_TARGETS_TEST_ROOT"]).resolve()
        cls.root.mkdir(parents=True, exist_ok=True)

    def check_case(self, name, sdk, overrides, admitted):
        output = self.root / name
        output.mkdir(exist_ok=False)
        project = ET.Element("Project")
        props = ET.SubElement(project, "PropertyGroup")
        values = {"TargetFramework": "net11.0", "NETCoreSdkVersion": sdk,
                  "GodotSdkImportsMicrosoftNetSdk": "false"}
        # TargetFrameworks contains a semicolon: keep it in XML rather than
        # the command line's multi-property separator syntax.
        if "TargetFrameworks" in overrides:
            values["TargetFrameworks"] = overrides["TargetFrameworks"]
        for key, value in values.items():
            ET.SubElement(props, key).text = value
        ET.SubElement(project, "Import", Project=str(self.targets))
        file = output / "Admission.proj"
        ET.ElementTree(project).write(file, encoding="utf-8", xml_declaration=True)
        command = [str(self.dotnet), "msbuild", str(file), "-nologo", "-t:CheckGodotDotNet11",
                   "-p:UseSharedCompilation=false", "-nodeReuse:false"]
        command += ["-p:" + key + "=" + value for key, value in overrides.items() if key != "TargetFrameworks"]
        env = dict(os.environ, DOTNET_GENERATE_ASPNET_CERTIFICATE="false",
                   DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_EnableDiagnostics="0",
                   DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1")
        result = subprocess.run(command, cwd=output, env=env, capture_output=True, text=True, timeout=45)
        (output / "stdout.log").write_text(result.stdout)
        (output / "stderr.log").write_text(result.stderr)
        (output / "receipt.json").write_text(json.dumps({"command":command,"exit":result.returncode,
            "expected_admitted":admitted,"sdk_input":sdk,"overrides":overrides}, indent=2) + "\n")
        if admitted:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("EGP requires", result.stdout + result.stderr)


def make_test(case):
    def test(self):
        self.check_case(*case)
    return test

for case in CASES:
    setattr(SdkTargetsAdmissionTests, "test_" + case[0], make_test(case))

if __name__ == "__main__":
    unittest.main()
