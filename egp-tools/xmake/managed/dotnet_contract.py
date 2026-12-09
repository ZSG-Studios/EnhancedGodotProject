"""Strict production .NET 11 selection; no install or fallback to another major."""
import argparse
import hashlib
import io
import zipfile
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

SDK_VERSION = "11.0.101"
RUNTIME_VERSION = "11.0.1"
FRAMEWORK = "net11.0"
# Full reviewed SDK target bytes; refresh only with an explicitly reviewed policy change.
APPROVED_SDK_TARGETS_SHA256 = "fb35087ad749ab1709cf5d5e6461e38ce3af03c01f08f2683ca98700c457fc57"
SDK_POLICY = {"sdk": {"version": SDK_VERSION, "rollForward": "latestPatch", "allowPrerelease": False}}


def sdk_version(text):
    value = text.strip()
    match = re.fullmatch(r"11\.0\.(1\d\d)", value)
    if not match or int(match.group(1)) < 101:
        raise ValueError("Stable .NET 11 SDK 11.0.101/latestPatch (11.0.1xx) required; found " + repr(value))
    return value


def runtime_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"11\.0\.[1-9]\d*", value):
        raise ValueError(".NET 11 runtime 11.0.1 or stable 11.0 patch required; found " + repr(value))
    return value


def runtime_list(text):
    found = []
    for line in text.splitlines():
        match = re.fullmatch(r"Microsoft\.NETCore\.App\s+(\S+)\s+\[([^\]]+)\]\s*", line.strip())
        if match and re.fullmatch(r"11\.0\.\d+", match[1]):
            found.append({"version": runtime_version(match[1]), "path": match[2]})
    if not found:
        raise ValueError("Selected dotnet lacks stable Microsoft.NETCore.App 11.0.x; .NET 11 is not a fallback")
    return found


def probe(dotnet, cwd, env=None):
    env = dict(os.environ if env is None else env)
    env.update(DOTNET_GENERATE_ASPNET_CERTIFICATE="false", DOTNET_EnableDiagnostics="0", DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER="1", DOTNET_CLI_TELEMETRY_OPTOUT="1")
    observations = []
    for flag in ("--version", "--list-runtimes"):
        child = subprocess.run([str(dotnet), flag], cwd=cwd, env=env, capture_output=True, text=True)
        observations.append({"command": [str(dotnet), flag], "exit": child.returncode,
                             "stdout": child.stdout, "stderr": child.stderr})
        if child.returncode:
            raise ValueError(".NET 11 toolchain admission failed: " + flag)
        if flag == "--version":
            selected = sdk_version(child.stdout)
    return {"sdk": selected, "sdk_baseline": SDK_VERSION, "framework": FRAMEWORK,
            "runtime_baseline": RUNTIME_VERSION, "runtimes": runtime_list(observations[-1]["stdout"]),
            "commands": observations, "major_fallback": False}


def pin_sdk(directory):
    path = Path(directory) / "global.json"
    if path.exists() and json.loads(path.read_text()) != SDK_POLICY:
        raise ValueError("Generated SDK selection conflicts with .NET 11 policy; preserve existing namespace: " + str(path))
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(SDK_POLICY, indent=2) + "\n")
    return path


def project_framework(path):
    tree = ET.parse(path)
    frameworks = []
    for element in tree.iter():
        if element.tag.rsplit('}', 1)[-1] in ("TargetFramework", "TargetFrameworks") and element.text:
            frameworks.extend(element.text.split(';'))
    if not frameworks or any(not re.fullmatch(r"net11\.0(?:-windows(?:\d+(?:\.\d+)*)?)?", f.strip()) for f in frameworks):
        raise ValueError("Production consumer requires net11.0 only; .NET 11/mixed/implicit targets rejected: " + str(path))
    return frameworks


def runtime_config(path):
    document = json.loads(Path(path).read_text())
    options = document.get("runtimeOptions", {})
    if not re.fullmatch(r"net11\.0(?:-windows.*)?", options.get("tfm", "")):
        raise ValueError("Production runtimeconfig must target net11.0: " + str(path))
    frameworks = options.get("frameworks", []) + options.get("includedFrameworks", [])
    if "framework" in options:
        frameworks = frameworks + [options["framework"]]
    core = [f for f in frameworks if f.get("name") == "Microsoft.NETCore.App"]
    if len(core) != 1:
        raise ValueError("Runtimeconfig needs one .NET 11 Microsoft.NETCore.App declaration: " + str(path))
    for framework in frameworks:
        runtime_version(framework.get("version"))
    if options.get("rollForward") not in (None, "Disable", "LatestPatch") or options.get("rollForwardOnNoCandidateFx") not in (None, 0):
        raise ValueError("Runtime major/minor roll-forward is not allowed: " + str(path))
    return {"path": str(path), "framework": FRAMEWORK, "version": core[0]["version"],
            "self_contained": bool(options.get("includedFrameworks"))}



def validate_sdk_targets(targets):
    """Admit only the reviewed SDK policy, without executing package-provided MSBuild."""
    digest = hashlib.sha256(targets).hexdigest()
    if digest != APPROVED_SDK_TARGETS_SHA256:
        raise ValueError("Godot SDK package lacks the reviewed .NET11 admission policy: Sdk.targets SHA256 mismatch")
    return digest


def package_inputs(feed, version):
    """Bind the shipped Godot package family and effective SDK policy to bytes."""
    feed = Path(feed)
    packages = []
    sdk_targets_hash = None
    for name in ("Godot.NET.Sdk", "Godot.SourceGenerators", "GodotSharp", "GodotSharpEditor"):
        filename = f"{name}.{version}.nupkg"
        path = feed / filename
        data = path.read_bytes()
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if name == "Godot.NET.Sdk":
                targets = archive.read("Sdk/Sdk.targets")
                sdk_targets_hash = validate_sdk_targets(targets)
            elif name in ("GodotSharp", "GodotSharpEditor"):
                if f"lib/net11.0/{name}.dll" not in archive.namelist():
                    raise ValueError("Godot API package lacks its net11.0 product: " + filename)
            elif "analyzers/dotnet/cs/Godot.SourceGenerators.dll" not in archive.namelist():
                raise ValueError("Godot generator package lacks its compiler-host analyzer")
        packages.append({"id": name, "file": filename, "sha256": hashlib.sha256(data).hexdigest()})
    return {"schema": 1, "framework": FRAMEWORK, "sdk": SDK_VERSION, "runtime": RUNTIME_VERSION,
            "version": version, "packages": packages, "sdk_targets_sha256": sdk_targets_hash}


def sdk_receipt(receipt):
    contract = receipt.get("dotnet_contract", {})
    if contract.get("framework") != FRAMEWORK or contract.get("sdk_baseline") != SDK_VERSION or contract.get("runtime_baseline") != RUNTIME_VERSION:
        raise ValueError("SDK receipt lacks the .NET 11 production contract; old receipts are not relabeled")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dotnet", required=True)
    parser.add_argument("--cwd", required=True)
    args = parser.parse_args()
    print(json.dumps(probe(args.dotnet, args.cwd)))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        print(".NET 11 admission: " + str(error), file=sys.stderr)
        sys.exit(1)
