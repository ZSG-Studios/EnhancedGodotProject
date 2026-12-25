#!/usr/bin/env python3
"""EGP validation gates: one registry, one entry point.

  run.py list                                   every gate in the registry
  run.py run <platform> <tag> <mode> <gates> --launch <file> [--host <host.json>] [--results <file>]
                                                run gates as the launch file says; rows only after a clean post-test
  run.py parity <results.md> [...]              gate x platform table from recorded rows

The launch file is private to the machine that owns the build environments (commands, scratch folder, the
pre-test and post-test); this file and the registry carry no host name, container name or private path. A
launch entry with a "gates" table is started gate by gate here, under the one host rule (tests/host_identity.py)
and the one pass rule: exit 0, no ERROR line, and the count the data files under tests/expected/ name. After each
gate every text log written under the launch entry's "scan_roots" while it ran is read: any ERROR, WARNING,
Vulkan Debug Report / validation or leak line fails the gate, unless the registry declares that exact line as the
gate's expected output ("expected_lines": an injected fault or a control case, with its reason). A launch
entry with only "command" hands the whole request to an older driver unchanged. Standard library only.
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import time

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
        if "required" in gate:
            raise SystemExit(f"registry.json: {gate['id']}: no gate is optional; a gate kept out of a release names it in left_out")
        left_out = gate.get("left_out")
        if left_out is not None and not (isinstance(left_out, dict) and set(left_out) == {"release", "reason"}
                                         and all(isinstance(v, str) and v.strip() for v in left_out.values())):
            raise SystemExit(f"registry.json: {gate['id']}: left_out needs exactly a release and a reason")
    return registry


def command_list(_args):
    for gate in load_registry()["gates"]:
        print(f"{gate['id']:26} {gate['scope']:13} {','.join(gate['modes']):14} {gate['title']}")
        if gate.get("left_out"):
            print(f"{'':26} LEFT OUT of {gate['left_out']['release']}: {gate['left_out']['reason']}")
        for note in gate.get("notes", []):
            print(f"{'':26} note: {note}")
    return 0


def expected_for(gate, host_kind="editor", platform=None):
    """Expected count of a gate from the data file its registry entry names; None when the entry names none."""
    source = gate.get("expected")
    if not source or "gate" not in source:
        return None, {}
    data = json.loads((HERE.parent / source["from"]).read_text(encoding="utf-8"))
    each = {}
    for row in data["rows"]:
        if row.get("gate") == source["gate"]:
            if "expected_by_host" in row:
                each[row["id"]] = row["expected_by_host"][host_kind]
            elif "expected_by_platform" in row:
                if platform not in row["expected_by_platform"]:
                    raise SystemExit(f"{source['from']}: row {row['id']} gives no count for platform {platform}")
                each[row["id"]] = row["expected_by_platform"][platform]
            else:
                each[row["id"]] = row["expected"]
    if not each:
        raise SystemExit(f"{source['from']}: no row for gate {source['gate']}")
    return (len(each) if source.get("per") == "row" else sum(each.values())), each


def format_row(gate, platform, mode, build, count, result, evidence, note):
    """The one result line: gate | platform | mode | build | count | result | evidence | note."""
    clean = [str(c).replace("|", "/").replace("\n", " ") for c in (gate, platform, mode, build, count, f"**{result}**", evidence, note)]
    return "| " + " | ".join(clean) + " |"


def fill(parts, values):
    return [part.format(**values) for part in parts]


def run_logged(command, log, cwd=None, timeout=None):
    with open(log, "wb") as out:
        try:
            return subprocess.run(command, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, check=False, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            out.write(b"\nGATE TIMED OUT\n")
            return 124
        except OSError as error:
            out.write(f"\nGATE COULD NOT START: {error}\n".encode())
            return 127


# Lines no gate may leave in any log it writes (central log scan; the registry's expected_lines are the only exceptions).
LOG_KINDS = [
    ("ERROR", re.compile(r"^\s*(?:ERROR|FATAL|SCRIPT ERROR|USER ERROR|USER SCRIPT ERROR):|Unhandled exception|: error (?:CS|MSB|NU|NETSDK|CA|IDE)\d+")),
    ("WARNING", re.compile(r"^\s*(?:WARNING|USER WARNING|USER SCRIPT WARNING):|: warning (?:CS|MSB|NU|NETSDK|CA|IDE)\d+")),
    ("DEBUG-REPORT", re.compile(r"Vulkan Debug Report|Loader Message|Validation Error|VUID-")),
    ("LEAK", re.compile(r"\bleaked\b|were never freed|still in use at exit|Pages in use exist at exit|Orphan StringName")),
]
LOG_ZERO = re.compile(r"\b(?:leaked|errors?|warnings?)[=: ]+0\b|\b0 (?:leaked|errors?|warnings?)\b", re.I)
LOG_SUFFIXES = {".log", ".out", ".txt", ".err", ".stdout", ".stderr"}
LOG_SKIP_DIRS = {"nuget", "obj", "bin", "packages", "dotnet-home", "feed", "runtime-packs", ".git"}


def scan_logs(roots, since, skip_files=(), expected=(), exclude=None, platform=None, mode=None):
    """Every ERROR / WARNING / Debug Report / leak line in text logs changed under roots since `since` (epoch seconds),
    minus the declared expected lines. A declared line with "count" is asserted, not only exempted: across the files read it must
    match exactly that many times, or the scan reports an EXPECTED-COUNT finding (missing and extra copies both fail). "count" is a
    number, or an object keyed "<platform>-<mode>" or "<platform>" when the count differs by design; a missing key also fails.
    Where the design bounds a line instead of fixing it (a ruling must say so), "min" and/or "max" take the same forms. A line
    counts toward every rule it matches, so a rule for (a)|(b) together and one for (b) alone can bound the same lines.
    Returns ({kind: [(path, line)]}, files read)."""
    import os
    rules = [(e["kind"], re.compile(e["line"]), re.compile(e.get("path", ""))) for e in expected]
    tally = [0] * len(rules)
    skip = {str(pathlib.Path(s)) for s in skip_files}
    found, seen = {}, set()
    for root in roots:
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in LOG_SKIP_DIRS]
            for name in files:
                path = pathlib.Path(folder) / name
                key = str(path)
                if path.suffix.lower() not in LOG_SUFFIXES or key in seen or key in skip or name.endswith((".logscan.txt", ".fail.txt")):
                    continue
                if exclude and re.search(exclude, key.replace("\\", "/")):
                    continue
                try:
                    if path.stat().st_mtime < since:
                        continue
                    seen.add(key)
                    with open(path, encoding="utf-8", errors="replace") as handle:
                        for line in handle:
                            line = line.rstrip("\r\n")
                            if LOG_ZERO.search(line):
                                continue
                            kind = next((k for k, pattern in LOG_KINDS if pattern.search(line)), None)
                            if not kind:
                                continue
                            slash = key.replace("\\", "/")
                            hits = [i for i, (k, lp, pp) in enumerate(rules) if k == kind and lp.search(line) and pp.search(slash)]
                            for i in hits:
                                tally[i] += 1
                            if hits:
                                continue
                            found.setdefault(kind, []).append((key, line))
                except OSError:
                    continue
    def bound(value):
        return value.get(f"{platform}-{mode}", value.get(str(platform))) if isinstance(value, dict) else value

    for rule, n in zip(expected, tally):
        keys = [k for k in ("count", "min", "max") if k in rule]
        if not keys:
            continue
        values = {k: bound(rule[k]) for k in keys}
        missing = [k for k, v in values.items() if v is None]
        if missing:
            problem = f"has no {'/'.join(missing)} for {platform} {mode}"
        elif "count" in values and n != values["count"]:
            problem = f"matched {n} time(s), the gate expects exactly {values['count']}"
        elif "min" in values and n < values["min"] or "max" in values and n > values["max"]:
            problem = f"matched {n} time(s), the gate expects {values.get('min', 0)} to {values.get('max', 'any')}"
        else:
            continue
        found.setdefault("EXPECTED-COUNT", []).append((rule.get("path", ""), f"{rule['kind']} line {rule['line']} {problem}"))
    return found, len(seen)


def log_clock(folder):
    """The time now on the clock that stamps files under `folder`: later than every earlier write, not later than any following one.
    time.time() runs ahead of that clock (Linux stamps files with a clock that moves once per kernel tick), so a log written
    just after time.time() can carry an older time and would be skipped. Waits for the file clock to move once."""
    stamp = pathlib.Path(folder) / "since.stamp"   # not a LOG_SUFFIXES name: the scan never reads it
    stamp.write_bytes(b"x")
    first = stamp.stat().st_mtime
    for _ in range(5000):
        time.sleep(0.001)
        stamp.write_bytes(b"x")
        now = stamp.stat().st_mtime
        if now > first:
            return now
    raise SystemExit(f"{stamp}: the file time does not move; the gate logs cannot be told apart from older files")


def judge(gate, spec, exit_code, text, expected):
    """One pass rule for every gate: exit 0, no ERROR line, and the reported count equal to the expected one."""
    reasons = []
    if exit_code != 0:
        reasons.append("timed out" if exit_code == 124 else f"exit {exit_code}")
    errors = [line for line in text.splitlines() if line.startswith("ERROR")]
    if errors and not spec.get("error_lines_are_test_output"):
        reasons.append(f"{len(errors)} ERROR line(s), first: {errors[0][:120]}")
    passed = total = None
    if spec.get("count"):
        found = re.findall(spec["count"], text, re.MULTILINE)
        if found:
            last = found[-1] if isinstance(found[-1], tuple) else (found[-1],)
            passed = int(last[0])
            total = int(last[1]) if len(last) > 1 else None
        else:
            reasons.append("no count line in the output")
    want = expected if expected is not None else total
    if passed is not None and want is not None and passed != want:
        reasons.append(f"count {passed}, expected {want}")
    if expected is not None and total is not None and total != expected:
        reasons.append(f"the gate ran {total}, the data file expects {expected}")
    count = "" if passed is None else f"{passed}/{want if want is not None else '?'}"
    return ("PASS" if not reasons else "FAIL"), count, "; ".join(reasons)


HASH_LINE = re.compile(r"^HASH (\S+) ([0-9a-f]+)$", re.MULTILINE)
ROW_HASH = re.compile(r"; hash (\S+)=([0-9a-f]+)")


def read_hashes(gate, text):
    """A gate that declares cross_platform_hashes prints "HASH <name> <lowercase hex>" exactly once per name. Missing, repeated or
    empty values fail the gate; the values go into its row, where parity compares them across platforms."""
    names = gate.get("cross_platform_hashes", [])
    found = {}
    for name, value in HASH_LINE.findall(text):
        found.setdefault(name, []).append(value)
    bad = [f"{name} printed {len(found.get(name, []))} time(s)" for name in names if len(found.get(name, [])) != 1]
    return ({name: found[name][0] for name in names if len(found.get(name, [])) == 1}, "; ".join(bad))


def compare_hashes(gate, rows, platforms):
    """D1 determinism: for each mode, the latest PASS row of every platform must come from the same build tag and carry every
    declared hash with equal values. Returns (ok, lines)."""
    modes = ["debug", "release"] if "both" in gate["modes"] else gate["modes"]
    names, ok, lines = gate["cross_platform_hashes"], True, []
    for mode in modes:
        latest = {}
        for row in rows:
            if row["name"] == gate["id"] and row["mode"] == mode and row["verdict"] == "PASS" and row["platform"] in platforms:
                latest[row["platform"]] = row
        missing = [p for p in platforms if p not in latest]
        if missing:
            ok = False; lines.append(f"DETERMINISM FAIL {gate['id']} {mode}: no PASS row on {', '.join(missing)}"); continue
        tags = {p: latest[p]["build"].split(" ")[0] for p in platforms}
        values = {p: dict(ROW_HASH.findall(latest[p]["note"])) for p in platforms}
        bad = [n for n in names if any(not values[p].get(n) for p in platforms) or len({values[p].get(n) for p in platforms}) != 1]
        good = len(set(tags.values())) == 1 and not bad
        ok = ok and good
        detail = ", ".join(f"{n} " + " ".join(f"{p}={values[p].get(n, 'none')}" for p in platforms) for n in names)
        lines.append(f"DETERMINISM {'PASS' if good else 'FAIL'} {gate['id']} {mode} build {'/'.join(sorted(set(tags.values())))}: {detail}")
    return ok, lines


def command_run(args):
    import datetime
    registry = load_registry()
    by_id = {gate["id"]: gate for gate in registry["gates"]}
    gates = [g for g in args.gates.split(",") if g]
    unknown = [g for g in gates if g not in by_id]
    if unknown:
        print("GATE FAILED: not in the registry: " + ", ".join(unknown))
        return 2
    launch = json.loads(pathlib.Path(args.launch).read_text(encoding="utf-8"))
    entry = launch.get("platforms", {}).get(args.platform)
    if not entry:
        print(f"GATE FAILED: the launch file has no platform {args.platform}")
        return 2
    values = {"platform": args.platform, "tag": args.tag, "mode": args.mode, "gates": ",".join(gates)}
    if "gates" not in entry:   # step 1 form: one command that runs the old driver, unchanged
        return subprocess.run(fill(entry["command"], values), cwd=launch.get("cwd") or None, check=False).returncode

    if not args.host:
        print("GATE FAILED: --host <host.json> is required")
        return 2
    sys.path.insert(0, str(HERE.parent / "tests"))
    import host_identity
    scratch = pathlib.Path(entry["scratch"].format(**values))
    try:
        scratch.mkdir(parents=True, exist_ok=True)
        facts = host_identity.admit(args.host, [scratch])
    except (host_identity.HostRefused, OSError) as error:
        print(f"GATE FAILED: host refused: {error}")
        return 2
    missing = [g for g in gates if g not in entry["gates"]]
    if missing:
        print("GATE FAILED: no launch entry on " + args.platform + " for: " + ", ".join(missing))
        return 2
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_dir = scratch / f"gates-{args.tag}-{args.mode}-{stamp}"
    for n in range(2, 100):   # two runs started in the same second get their own folders
        try:
            run_dir.mkdir(parents=True)
            break
        except FileExistsError:
            run_dir = scratch / f"gates-{args.tag}-{args.mode}-{stamp}-{n}"
    values.update(host=str(pathlib.Path(args.host).resolve()), scratch=str(run_dir), build=f"{args.tag} {args.platform} {args.mode}")
    cwd = entry.get("cwd") or None

    def step(name):
        command = entry.get(name)
        if not command:
            print(f"{name.upper()} SKIPPED: the launch file names none")
            return True
        code = run_logged(fill(command, values), run_dir / f"{name}.out", cwd, entry.get("timeout", 3600))
        print(f"{name.upper()} {'OK' if code == 0 else 'FAILED'}" + ("" if code == 0 else f": exit {code}, see {run_dir / (name + '.out')}"))
        return code == 0

    if not step("pretest"):
        return 1
    rows, failed = [], 0
    for gate_id in gates:
        gate, spec = by_id[gate_id], entry["gates"][gate_id]
        if args.mode not in gate["modes"] and "both" not in gate["modes"]:
            rows.append(format_row(gate_id, args.platform, args.mode, values["build"], "", "NOT RUN", "", f"the registry runs this gate in {', '.join(gate['modes'])} only"))
            failed += 1
            continue
        expected, each = expected_for(gate, spec.get("host_kind", "editor"), args.platform)
        gate_values = dict(values, gate=gate_id, expected="" if expected is None else str(expected))
        log = run_dir / f"{gate_id}-{args.mode}.out"
        since = log_clock(run_dir)   # this gate's logs are the files written from here on; earlier gates' last writes are older
        code = run_logged(fill(spec["command"], gate_values), log, cwd, spec.get("timeout", entry.get("timeout", 3600)))
        text = log.read_text(encoding="utf-8", errors="replace")
        result, count, reason = judge(gate, spec, code, text, expected)
        hashes, hash_reason = read_hashes(gate, text)
        if hash_reason:
            result, reason = "FAIL", "; ".join(x for x in (reason, hash_reason) if x)
        roots = [fill([r], gate_values)[0] for r in entry.get("scan_roots", [])]
        if not roots:
            logs, read, scan_reason = {}, 0, "the launch entry names no scan_roots: the gate's logs were not read"
        else:
            logs, read = scan_logs(roots, since, (), gate.get("expected_lines", []), entry.get("scan_exclude"), args.platform, args.mode)
            scan_reason = "" if read else "no log file was read under scan_roots"
            scan_reason += "; ".join(f"{len(v)} {k} line(s) in its logs, first: {pathlib.Path(v[0][0]).name}: {v[0][1][:120]}" for k, v in logs.items())
            with open(run_dir / f"{gate_id}-{args.mode}.logscan.txt", "w", encoding="utf-8", newline="\n") as out:
                out.write(f"log scan: {read} file(s) under {', '.join(roots)}\n")
                for k, v in logs.items():
                    for path, line in v:
                        out.write(f"{k}\t{path}\t{line}\n")
        if scan_reason:
            result = "FAIL"
            reason = "; ".join(x for x in (reason, scan_reason) if x)
        failed += result != "PASS"
        note = reason or f"exit 0, no ERROR line; logs: {read} file(s), 0 ERROR/WARNING/Debug Report/leak lines"
        if result != "PASS":
            (run_dir / f"{gate_id}-{args.mode}.fail.txt").write_text(reason + "\n", encoding="utf-8")
        note += "".join(f"; hash {name}={value}" for name, value in hashes.items())
        rows.append(format_row(gate_id, args.platform, args.mode, values["build"], count, result, str(log), f"{note}; host {facts['name']} as {facts['user']}"))
    if not step("posttest"):
        print(f"RUN VOID: the post-test failed, {len(rows)} row(s) are not recorded")
        return 1
    for row in rows:
        print(row)
    if args.results:
        with open(args.results, "a", encoding="utf-8", newline="\n") as out:
            out.write("\n".join(rows) + "\n")
    print(f"GATES {'OK' if not failed else 'NOT OK'}: {len(rows) - failed} passed, {failed} not passed; run folder {run_dir}")
    return 1 if failed else 0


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
            rows.append({"name": cells[1], "platform": platform, "mode": cells[3], "build": cells[4], "count": cells[5], "verdict": verdict, "note": cells[8]})
    return rows


def rows_for(gate, platform, rows):
    out = []
    for row in rows:
        if row["platform"] != platform and not (gate.get("single_set") and row["platform"] in ("both", platform)):
            continue
        if any(row["name"].startswith(prefix) for prefix in gate.get("not_rows", [])):
            continue
        # The runner names its row by the gate id; that row belongs to the gate whatever its registry row names are.
        if row["name"] == gate["id"] or any(row["name"].startswith(prefix) for prefix in gate.get("rows", [])):
            out.append(row)
    # A later row replaces earlier ones of the same platform and mode when it has the same name, or when its name is
    # exactly a row name of the registry or the gate id (the runner's own row): the earlier rows stay in the file as history.
    kept = []
    for row in out:
        exact = row["name"] in gate.get("rows", [])
        own = row["name"] == gate["id"]   # the runner's row stands for the whole gate in its platform and mode
        kept = [k for k in kept if not (k["platform"] == row["platform"] and k["mode"] == row["mode"]
                                        and (own or k["name"] == row["name"] or (exact and k["name"].startswith(row["name"]))))]
        kept.append(row)
    return kept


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
    left_out = []
    for gate in registry["gates"]:
        cells = []
        out = gate.get("left_out")
        if out:
            left_out.append(gate["id"])
        for platform in platforms:
            if platform in registry["host_platforms"] and gate["scope"] != platform:
                cells.append("")
                continue
            if gate["scope"] in registry["host_platforms"] and platform != gate["scope"]:
                cells.append("N/A: " + gate.get("na", {}).get(platform, "no written reason"))
                bad += 0 if out or gate.get("na", {}).get(platform) else 1
                continue
            state, note = cell_for(gate, platform, rows, by_id)
            if out:
                # Shown, never counted: the gate is kept out of this release by name and reason, not passed.
                shown = f"{state}: {note}" if note else state
                cells.append(f"LEFT OUT of {out['release']} ({shown})")
                continue
            bad += state in ("FAIL", "NOT RUN", "MISSING")
            cells.append(f"{state}: {note}" if note else state)
        print(f"| {gate['id']}{' (LEFT OUT)' if out else ''} | " + " | ".join(cells) + " |")
    for gate_id in left_out:
        out = by_id[gate_id]["left_out"]
        print(f"LEFT OUT of {out['release']}: {gate_id}: {out['reason']}")
    mismatched = 0
    for gate in registry["gates"]:
        if gate.get("cross_platform_hashes"):
            ok, lines = compare_hashes(gate, rows, registry["platforms"])
            mismatched += not ok
            for line in lines:
                print(line)
    print(f"\nPARITY {'OK' if not bad and not mismatched else 'NOT OK'}: {bad} cell(s) that are FAIL, NOT RUN or MISSING; "
          f"{mismatched} gate(s) whose hashes differ across platforms or lack a row; "
          f"{len(left_out)} gate(s) left out and not counted" + (f" ({', '.join(left_out)})" if left_out else ""))
    return 1 if bad or mismatched else 0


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
    run.add_argument("--host", help="the host.json of this build home (required when the launch file starts gates itself)")
    run.add_argument("--results", help="append the rows to this file")
    run.set_defaults(func=command_run)
    parity = sub.add_parser("parity")
    parity.add_argument("results", nargs="+")
    parity.set_defaults(func=command_parity)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
