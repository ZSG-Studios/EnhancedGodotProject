#!/usr/bin/env python3
"""EGP validation gates: one registry, one entry point.

  run.py list                                   every gate in the registry
  run.py run <platform> <tag> <mode> <gates> --launch <file>
                                                run gates through the launcher named in a launch file
  run.py parity <results.md> [...]              gate x platform table from recorded rows

Step 1 of the conversion: `run` wraps the existing runners unchanged. The launch file is private to the machine
that owns the build environments (how to reach them, as which user, where scratch is); this file and the
registry carry no host name, container name or private path. Standard library only.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ORDER = {"FAIL": 0, "NOT RUN": 1, "PASS": 2}


def load_registry():
    registry = json.loads((HERE / "registry.json").read_text(encoding="utf-8"))
    if registry.get("schema") != 1:
        raise SystemExit("registry.json: unknown schema")
    seen = set()
    for gate in registry["gates"]:
        if gate["id"] in seen:
            raise SystemExit(f"registry.json: duplicate gate id {gate['id']}")
        seen.add(gate["id"])
    return registry


def command_list(_args):
    for gate in load_registry()["gates"]:
        print(f"{gate['id']:26} {gate['scope']:13} {','.join(gate['modes']):14} {gate['title']}")
        for note in gate.get("notes", []):
            print(f"{'':26} note: {note}")
    return 0


def command_run(args):
    registry = load_registry()
    known = {gate["id"] for gate in registry["gates"]}
    gates = [g for g in args.gates.split(",") if g]
    unknown = [g for g in gates if g not in known]
    if unknown:
        print("GATE FAILED: not in the registry: " + ", ".join(unknown))
        return 2
    launch = json.loads(pathlib.Path(args.launch).read_text(encoding="utf-8"))
    entry = launch.get("platforms", {}).get(args.platform)
    if not entry:
        print(f"GATE FAILED: the launch file has no platform {args.platform}")
        return 2
    values = {"platform": args.platform, "tag": args.tag, "mode": args.mode, "gates": ",".join(gates)}
    command = [part.format(**values) for part in entry["command"]]
    return subprocess.run(command, cwd=launch.get("cwd") or None, check=False).returncode


def verdict_of(cell):
    text = cell.replace("*", "").strip().upper()
    for word in ("FAIL", "NOT RUN", "NOTRUN", "PASS"):
        if text.startswith(word):
            return "NOT RUN" if word == "NOTRUN" else word
    return None


def read_rows(paths):
    rows = []
    for path in paths:
        for line in pathlib.Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            cells = [c.strip() for c in line.split("|")]
            if len(cells) < 9 or not cells[1] or set(cells[1]) <= {"-"}:
                continue
            verdict = verdict_of(cells[6])
            if verdict is None or "invalid" in cells[6].lower() or "superseded" in cells[6].lower() or "superseded" in cells[8].lower()[:400]:
                continue
            platform = re.sub(r"\s+", "-", cells[2].lower())
            rows.append({"name": cells[1], "platform": platform, "mode": cells[3], "count": cells[5], "verdict": verdict})
    return rows


def rows_for(gate, platform, rows):
    out = []
    for row in rows:
        if row["platform"] != platform and not (gate.get("single_set") and row["platform"] in ("both", platform)):
            continue
        if any(row["name"].startswith(prefix) for prefix in gate.get("not_rows", [])):
            continue
        if any(row["name"].startswith(prefix) for prefix in gate.get("rows", [])):
            out.append(row)
    return out


def cell_for(gate, platform, rows, by_id):
    reason = gate.get("na", {}).get(platform)
    if reason:
        return "N/A", reason
    found = rows_for(gate, platform, rows)
    if not found:
        for key in ("also_in",):
            other = gate.get(key, {}).get(platform)
            if other:
                state, note = cell_for(by_id[other], platform, rows, by_id)
                return state, f"inside {other}"
        if gate.get("part_of") and platform not in gate.get("open", {}):
            state, _ = cell_for(by_id[gate["part_of"]], platform, rows, by_id)
            return state, f"inside {gate['part_of']}"
        return "MISSING", gate.get("open", {}).get(platform, "no row")
    worst = min(found, key=lambda r: ORDER[r["verdict"]])
    counts = ", ".join(sorted({f"{r['mode']} {r['count']}" for r in found}))
    return worst["verdict"], counts


def command_parity(args):
    registry = load_registry()
    by_id = {gate["id"]: gate for gate in registry["gates"]}
    rows = read_rows(args.results)
    platforms = registry["platforms"] + registry["host_platforms"]
    print("| Gate | " + " | ".join(platforms) + " |")
    print("|---|" + "---|" * len(platforms))
    bad = 0
    for gate in registry["gates"]:
        cells = []
        for platform in platforms:
            if platform in registry["host_platforms"] and gate["scope"] != platform:
                cells.append("")
                continue
            if gate["scope"] in registry["host_platforms"] and platform != gate["scope"]:
                cells.append("N/A: " + gate.get("na", {}).get(platform, "no written reason"))
                bad += 0 if gate.get("na", {}).get(platform) else 1
                continue
            state, note = cell_for(gate, platform, rows, by_id)
            bad += state in ("FAIL", "NOT RUN", "MISSING")
            cells.append(f"{state}: {note}" if note else state)
        print(f"| {gate['id']} | " + " | ".join(cells) + " |")
    print(f"\nPARITY {'OK' if not bad else 'NOT OK'}: {bad} cell(s) that are FAIL, NOT RUN or MISSING")
    return 1 if bad else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list").set_defaults(func=command_list)
    run = sub.add_parser("run")
    run.add_argument("platform")
    run.add_argument("tag")
    run.add_argument("mode", choices=["debug", "release"])
    run.add_argument("gates")
    run.add_argument("--launch", required=True)
    run.set_defaults(func=command_run)
    parity = sub.add_parser("parity")
    parity.add_argument("results", nargs="+")
    parity.set_defaults(func=command_parity)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
