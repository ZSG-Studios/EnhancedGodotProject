#!/usr/bin/env python3
"""Server-only paired regression of the ScrollContainer boundary helper's oracle.

Compiles actual extracted source through each supplied helper. Mutants change
only device-0 touch/drag acceptance or wheel acceptance. This does not qualify
native product behavior. Inputs and every case output remain under a new --work.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observations(text):
    lines = text.splitlines()
    expected = [
        r"device=0 scroll=(\d+(?:\.\d+)?) started=(\d+) ended=(\d+) pass=([01])",
        r"device=-1 scroll=(\d+(?:\.\d+)?) started=(\d+) ended=(\d+) pass=([01])",
        r"wheel-control pass=([01])",
    ]
    if len(lines) != 3:
        raise ValueError("Expected exactly three native/emulated/wheel observations")
    parsed = []
    for line, pattern in zip(lines, expected):
        match = re.fullmatch(pattern, line)
        if not match:
            raise ValueError("Malformed observation: " + line)
        parsed.append(match.groups())
    return parsed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("before-helper", "after-helper", "before-source", "after-source"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--compiler", default="c++")
    args = p.parse_args()
    originals = {name: getattr(args, name).resolve(strict=True) for name in
                 ("before_helper", "after_helper", "before_source", "after_source")}
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    inputs = work / "inputs"
    inputs.mkdir()
    (work / "cases").mkdir()
    logs = work / "driver-logs"
    logs.mkdir()
    frozen = {}
    identities = {}
    for name, source in originals.items():
        target = inputs / (name + source.suffix)
        shutil.copy2(source, target)
        frozen[name] = target
        identities[name] = {"original": str(source), "frozen": str(target), "sha256": sha(target)}
    # Byte replacements retain the entire source and its original line endings.
    after = frozen["after_source"].read_bytes()
    mutations = {
        "native-touch-muted": [
            (b"if (touch.is_valid()) {", b"if (touch.is_valid() && event_device_id != 0) {"),
            (b"if (drag.is_valid()) {", b"if (drag.is_valid() && event_device_id != 0) {"),
        ],
        "wheel-muted": [
            (b"if (mb.is_valid() && event_device_id != InputEvent::DEVICE_ID_EMULATION) {",
             b"if (false && mb.is_valid() && event_device_id != InputEvent::DEVICE_ID_EMULATION) {"),
        ],
    }
    mutant_files = {}
    for name, changes in mutations.items():
        # Validate every predecessor anchor together before constructing any mutation.
        for old, _ in changes:
            if after.count(old) != 1:
                raise ValueError("Mutant source anchor diverged: " + repr(old))
        data = after
        for old, new in changes:
            data = data.replace(old, new)
        target = inputs / (name + ".cpp")
        target.write_bytes(data)
        mutant_files[name] = target
        identities[name] = {"frozen": str(target), "sha256": sha(target),
                            "parent_sha256": sha(frozen["after_source"]),
                            "mutations": [{"before": a.decode(), "after": b.decode()} for a, b in changes]}
    (work / "input-identities.json").write_text(json.dumps(identities, indent=2) + "\n")
    # Case names, wrapper expected exit, product-boundary native/emulated/wheel status.
    specs = [
        ("old-native-mutant", "before_helper", mutant_files["native-touch-muted"], "fail", 0, (0, 1, 1)),
        ("new-native-mutant", "after_helper", mutant_files["native-touch-muted"], "fail", 1, (0, 1, 1)),
        ("old-wheel-mutant", "before_helper", mutant_files["wheel-muted"], "fail", 0, (1, 1, 0)),
        ("new-wheel-mutant", "after_helper", mutant_files["wheel-muted"], "fail", 1, (1, 1, 0)),
        ("new-actual-before", "after_helper", frozen["before_source"], "fail", 0, (1, 0, 1)),
        ("new-actual-after", "after_helper", frozen["after_source"], "pass", 0, (1, 1, 1)),
        ("new-after-wrong-expectation", "after_helper", frozen["after_source"], "fail", 1, (1, 1, 1)),
    ]
    cases = []
    for name, helper_key, source, expect, expected_exit, expected_status in specs:
        case_work = work / "cases" / name
        command = [sys.executable, "-I", "-B", str(frozen[helper_key]), "--source", str(source),
                   "--work", str(case_work), "--compiler", args.compiler, "--expect", expect]
        record = {"name": name, "argv": command, "helper_sha256": sha(frozen[helper_key]),
                  "source_sha256": sha(source), "expect": expect, "expected_exit": expected_exit,
                  "expected_case_status": expected_status, "passed": False}
        try:
            process = subprocess.run(command, capture_output=True, text=True)
            (logs / (name + ".stdout")).write_text(process.stdout)
            (logs / (name + ".stderr")).write_text(process.stderr)
            record["exit"] = process.returncode
            result = json.loads((case_work / "result.json").read_text())
            observed = (case_work / "run.stdout").read_text()
            parsed = observations(observed)
            status = (int(parsed[0][3]), int(parsed[1][3]), int(parsed[2][0]))
            # Validate successful/failed touch details, not just a permissive process exit.
            for item in parsed[:2]:
                scroll, started, ended, passed = float(item[0]), int(item[1]), int(item[2]), int(item[3])
                required = (224.0, 1, 1) if passed else (200.0, 0, 0)
                if (scroll, started, ended) != required:
                    raise ValueError("Unexpected touch trace: " + repr(item))
            checks = {
                "wrapper_exit": process.returncode == expected_exit,
                "compiled_actual_boundary": result.get("compile_exit") == 0,
                "source_identity": result.get("source_sha256") == sha(source),
                "expectation_identity": result.get("expect") == expect,
                "observations_identity": result.get("observations") == observed,
                "exact_case_status": status == expected_status,
                "boundary_exit": result.get("run_exit") == (0 if all(expected_status) else 1),
                "generated_source_identity": result.get("extracted_sha256") == sha(case_work / "boundary.cpp"),
                "compile_stderr_retained": (case_work / "compile.stderr").is_file(),
                "run_stderr_retained": (case_work / "run.stderr").is_file(),
            }
            record.update(checks=checks, observed_case_status=status, passed=all(checks.values()))
        except Exception as error:
            record["error"] = repr(error)
        cases.append(record)
        # Preserve each completed case even if a later compiler/environment check fails.
        (work / "suite-result.json").write_text(json.dumps({"cases": cases, "complete": False}, indent=2) + "\n")
    result = {"schema": "egp-scroll-oracle-pair-1", "complete": True, "passed": all(c["passed"] for c in cases),
              "cases": cases, "input_identities": identities,
              "limits": "Source-bound C++ with maintained stubs; no full engine, Viewport, native ABI, GPU, export or platform qualification."}
    (work / "suite-result.json").write_text(json.dumps(result, indent=2) + "\n")
    (work / "summary.json").write_text(json.dumps({**result, "success": result["passed"]}, indent=2) + "\n")
    print(json.dumps({"passed": result["passed"], "cases": len(cases), "result": str(work / "summary.json")}))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
