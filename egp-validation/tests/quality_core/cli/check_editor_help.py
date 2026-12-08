#!/usr/bin/env python3
"""Frozen dev-server check for CORE-MAIN-001; invoke directly, no test registration.

Run on both the predecessor and repaired editor. The predecessor must expose the
unsupported option; the repaired editor must remove it while retaining the
supported export/help controls. This launches --help only, never an export.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--expect", choices=("predecessor", "repaired"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, help="Frozen main.cpp matching the binary's producer receipt")
    args = parser.parse_args()
    engine = args.engine.resolve(strict=True)
    checks = []
    commands = []
    # --help exits during argument processing, before editor/project startup.
    # Headless avoids any dependency on a graphical desktop for this CPU check.
    command = [str(engine), "--headless", "--help"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        help_text = result.stdout + result.stderr
        commands.append({"argv": command, "exit": result.returncode, "stdout": result.stdout, "stderr": result.stderr})
        checks.append({"name": "help_exit", "pass": result.returncode == 0})
        legacy_present = "--install-android-build-template" in help_text
        checks.append({"name": "unsupported_option_exposure", "pass": legacy_present == (args.expect == "predecessor"), "observed_present": legacy_present})
        for option in ("--export-release", "--export-debug", "--export-pack", "--export-patch", "--patches", "--headless", "--version"):
            checks.append({"name": "supported_control:" + option, "pass": option in help_text})
    except (OSError, subprocess.TimeoutExpired) as error:
        commands.append({"argv": command, "error": str(error)})
        checks.append({"name": "help_execution", "pass": False})
    evidence = {"finding": "CORE-MAIN-001", "expect": args.expect, "engine": str(engine), "checks": checks, "commands": commands,
                "limits": "Help-surface regression only; no native compile, parser behavior, export or platform qualification is implied. Binary/source relationship requires producer receipt."}
    if args.source:
        evidence["source_sha256"] = hashlib.sha256(args.source.read_bytes()).hexdigest()
    evidence["pass"] = all(check["pass"] for check in checks)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pass": evidence["pass"], "checks": len(checks), "output": str(args.output)}))
    return 0 if evidence["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
