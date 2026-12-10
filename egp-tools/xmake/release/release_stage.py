#!/usr/bin/env python3
"""The two-platform release staging as one stage, in Dev-Linux, after both platforms' package stages.

    release_stage.py --src SRC --out OUT [--tools T] \
        --platform-stage linux=DIR --platform-stage windows=DIR \
        --platform-meta linux=DIR --platform-meta windows=DIR \
        --cold-receipt linux=FULL_RELEASE_RECEIPT --cold-receipt windows=FULL_RELEASE_RECEIPT \
        --templates-receipt linux=R --templates-receipt windows=R \
        --bundle-receipt linux=JSON --bundle-receipt windows=JSON \
        --cold-feed linux=DIR --cold-feed windows=DIR \
        --templates-version 4.8.rc.mono --private-patterns FILE

T is the folder of the staging scripts, by default this one (egp-tools/xmake/release); SRC the source tree
of the build; OUT a new folder (it must not exist). FILE holds the private names no asset may carry
(one regex per line, kept under .egp-data, never in source); see check_no_host_paths.py.
Each DIR/receipt is that platform's output of "stage_build.py platform" and its build, copied into Dev-Linux.
The steps run in order, each with its log in OUT/logs:

  1 collect      the platform stages' files into OUT/stage (eight assets, no name twice)
  2 combine      stage_build.py combine: export-templates.tpz and provenance.json
  3 notices      build_notices.py: EGP-0.1.0-THIRD-PARTY-NOTICES.txt
  4 seal         stage_build.py seal
  5 assets       stage_assets.py: the ten assets against expected.json, SHA256SUMS written
  6 check-stage  check_stage.py
  7 sha256sums   every SHA256SUMS line re-hashed here (as "sha256sum -c")
  8 provenance   check_provenance.py with the source commits read from the receipts' source lines
  9 nupkg-linux, 10 nupkg-windows   check_nupkg_payload.py on each platform's SDK zip and editor archive

One line per step, "step <n> <name>: OK" or "FAILED (exit <n>), see <log>"; the first failure stops the stage.
OUT/release-stage.receipt.txt is written at the end in the build receipts' format: a source line, one line per
step, "result: OK|FAILED" and "<sha256>  <path>" for the ten assets, SHA256SUMS and provenance.json. On failure
OUT/release-stage.failed.txt names the step and the last lines of its log. Exit 0 only when every step is OK.
"""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys

SOURCE = re.compile(r"^source: root ([0-9a-f]{40}) engine ([0-9a-f]{40}) gde ([0-9a-f]{40})\s*$", re.M)
PLATFORMS = ("linux", "windows")


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def per_platform(values, name):
    found = {}
    for value in values or []:
        key, _, path = value.partition("=")
        if key not in PLATFORMS or not path or key in found:
            raise SystemExit(f"release_stage: --{name} takes linux=PATH and windows=PATH once each; got {value!r}")
        found[key] = Path(path)
    if set(found) != set(PLATFORMS):
        raise SystemExit(f"release_stage: --{name} needs both linux= and windows=")
    return found


def source_of(receipts):
    found = set()
    for receipt in receipts:
        match = SOURCE.search(Path(receipt).read_text(encoding="utf-8", errors="replace"))
        if not match:
            raise SystemExit(f"release_stage: {receipt} has no source line")
        found.add(match.groups())
    if len(found) != 1:
        raise SystemExit("release_stage: the receipts name different sources: " + "; ".join(" ".join(s) for s in sorted(found)))
    return found.pop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tools", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--src", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    for name in ("platform-stage", "platform-meta", "cold-receipt", "templates-receipt", "bundle-receipt", "cold-feed"):
        parser.add_argument("--" + name, action="append")
    parser.add_argument("--templates-version", required=True)
    parser.add_argument("--private-patterns", type=Path, required=True)
    args = parser.parse_args(argv)
    stages, metas = per_platform(args.platform_stage, "platform-stage"), per_platform(args.platform_meta, "platform-meta")
    cold, templates = per_platform(args.cold_receipt, "cold-receipt"), per_platform(args.templates_receipt, "templates-receipt")
    bundles, feeds = per_platform(args.bundle_receipt, "bundle-receipt"), per_platform(args.cold_feed, "cold-feed")
    root, engine, gde = source_of(list(cold.values()) + list(templates.values()))
    if args.out.exists():
        raise SystemExit(f"release_stage: {args.out} exists; a stage never reuses or overwrites a folder")
    stage, meta, logs = args.out / "stage", args.out / "meta", args.out / "logs"
    for folder in (stage, meta, logs):
        folder.mkdir(parents=True)
    tool = lambda name: str(args.tools / name)
    python = sys.executable
    lines = []

    def finish(ok, failed=None):
        receipt = [f"EGP release staging receipt\n", f"source: root {root} engine {engine} gde {gde}\n"]
        receipt += [line + "\n" for line in lines]
        receipt.append(f"result: {'OK' if ok else 'FAILED'}\n")
        if ok:
            for path in sorted(stage.iterdir()) + [meta / "provenance.json"]:
                receipt.append(f"{sha(path)}  {path}\n")
        (args.out / "release-stage.receipt.txt").write_text("".join(receipt), encoding="utf-8")
        if failed:
            step, log = failed
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-20:] if log.is_file() else []
            (args.out / "release-stage.failed.txt").write_text(f"failed step: {step}\nlog: {log}\n" + "\n".join(tail) + "\n", encoding="utf-8")
        print(f"RELEASE STAGE: {'OK' if ok else 'FAILED'} receipt {args.out / 'release-stage.receipt.txt'}")
        return 0 if ok else 1

    def step(number, name, command=None, action=None):
        log = logs / f"{number:02d}-{name}.log"
        if command is not None:
            with open(log, "wb") as handle:
                code = subprocess.run([str(c) for c in command], stdout=handle, stderr=subprocess.STDOUT, cwd=str(args.out)).returncode
        else:
            try:
                text = action()
                code = 0
            except (OSError, ValueError) as error:
                text, code = f"ERROR: {error}\n", 1
            log.write_text(text, encoding="utf-8")
        line = f"step {number} {name}: " + ("OK" if code == 0 else f"FAILED (exit {code}), see {log}")
        lines.append(line)
        print(line, flush=True)
        return code == 0, log

    def collect():
        copied = []
        for platform in PLATFORMS:
            for path in sorted(stages[platform].iterdir()):
                if not path.is_file():
                    continue
                target = stage / path.name
                if target.exists():
                    raise ValueError(f"{path.name} comes from both platform stages")
                shutil.copyfile(path, target)
                if sha(target) != sha(path):
                    raise ValueError(f"{path.name} changed while it was copied")
                copied.append(f"{platform} {path.name}")
        if len(copied) != 8:
            raise ValueError(f"expected eight platform assets, found {len(copied)}: {', '.join(copied)}")
        return "\n".join(copied) + "\n"

    def sums():
        rows = [line.split(None, 1) for line in (stage / "SHA256SUMS").read_text(encoding="utf-8").splitlines() if line.strip()]
        bad = [f"{name.lstrip('*')}: {digest} recorded, {sha(stage / name.lstrip('*'))} found" for digest, name in rows
               if sha(stage / name.lstrip("*")) != digest]
        if len(rows) != 10 or bad:
            raise ValueError(f"{len(rows)} lines, {len(bad)} differ: " + "; ".join(bad))
        return "".join(f"{name.lstrip('*')}: OK\n" for _, name in rows)

    def archives(platform):
        return [a for name in sorted(p.name for p in stages[platform].iterdir() if p.is_file())
                if not name.startswith("EGP-0.1.0-addons-") for a in ("--all-in", stage / name)]

    plan = [
        (1, "collect", None, collect),
        (2, "combine", [python, tool("stage_build.py"), "combine", "--meta", metas["linux"], "--meta", metas["windows"],
                        "--stage", stage, "--templates-version", args.templates_version, "--out-meta", meta], None),
        (3, "notices", [python, tool("build_notices.py"), stage, args.src / "egp-engine", args.src,
                        stage / "EGP-0.1.0-THIRD-PARTY-NOTICES.txt", tool("editor-tooling-licenses.json"), tool("upstream-licenses.json")], None),
        (4, "seal", [python, tool("stage_build.py"), "seal", "--stage", stage, "--out-meta", meta], None),
        (5, "assets", [python, tool("stage_assets.py"), stage, meta / "expected.json", "--extra-file", args.private_patterns], None),
        (6, "check-stage", [python, tool("check_stage.py"), stage], None),
        (7, "sha256sums", None, sums),
        (8, "provenance", [python, tool("check_provenance.py"), meta / "provenance.json", "--engine-root", root, "--engine", engine,
                           "--addon-gde", gde] + [a for p in PLATFORMS for a in ("--cold-receipt", cold[p], "--cold-receipt", templates[p])]
                          + [a for p in PLATFORMS for a in ("--bundle-receipt", bundles[p])], None),
        (9, "nupkg-linux", [python, tool("check_nupkg_payload.py"), "--cold-receipt", cold["linux"], "--cold-feed", feeds["linux"]]
                           + archives("linux"), None),
        (10, "nupkg-windows", [python, tool("check_nupkg_payload.py"), "--cold-receipt", cold["windows"], "--cold-feed", feeds["windows"]]
                              + archives("windows"), None),
    ]
    for number, name, command, action in plan:
        ok, log = step(number, name, command, action)
        if not ok:
            return finish(False, (f"{number} {name}", log))
    return finish(True)


if __name__ == "__main__":
    sys.exit(main())
