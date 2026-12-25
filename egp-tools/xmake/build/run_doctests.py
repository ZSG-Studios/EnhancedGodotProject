#!/usr/bin/env python3
"""Run an engine test binary's doctests with a time limit, a no-progress limit and a console size cap.

One entry point. Writes, in --out:
  doctest.xml   doctest's streaming XML report (one element per line, flushed as each case runs)
  console.txt   the binary's console, cut at --console-cap-mb
  markers.txt   every console line that contains "EGP_" (hash and fixture markers), also past the cap
  receipt.txt   binary hash, working directory, set variables, Vulkan loader hash and the driver the loader picks
  results.txt   one line per test case: PASS, FAIL, CRASH or HANG, then the summary line
  failures.txt  only the FAIL, CRASH and HANG lines
  failed-checks.txt  every failing check of every case, with its values and CAPTUREd/INFO text
  errors.txt    per case, each distinct ERROR/WARNING line (with its "at:" line) and leak report, with counts
  left-out.txt  the cases a --test-case or --test-case-exclude filter left out, by name
and prints the summary line. A case that runs past a limit is recorded as HANG: a failure, never a skip.
doctest runs with --no-skip, so a case marked doctest::skip runs and passes or fails like any other. A case
reported skipped although no filter was given is a FAIL.
Exit status: 0 when every case passed, 1 otherwise, 2 for a usage or start error.
"""
import argparse
import html
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


def stop_tree(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, stdin=subprocess.DEVNULL)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            for _ in range(20):
                if proc.poll() is not None:
                    return
                time.sleep(0.5)
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait()


def running_case(xml_path):
    """Name of the last test case the streaming report has opened."""
    try:
        with open(xml_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 262144))
            # Leave out the self-closing tags of skipped cases: they are listed but never run.
            names = [n for n, rest in re.findall(rb'<TestCase name="([^"]*)"((?:"[^"]*"|[^>"])*)>', f.read())
                     if not rest.rstrip().endswith(b"/") and b'skipped="true"' not in rest]
        return html.unescape(names[-1].decode("utf-8", "replace")) if names else "(before the first test case)"
    except OSError:
        return "(before the first test case)"


class Console(threading.Thread):
    def __init__(self, stream, console_path, markers_path, cap, fail_patterns=(), xml_path=None):
        super().__init__(daemon=True)
        self.stream, self.cap, self.total = stream, cap, 0
        self.console = open(console_path, "wb")
        self.markers = open(markers_path, "wb")
        self.fail_patterns = [re.compile(p.encode()) for p in fail_patterns]
        self.xml_path = xml_path
        self.flagged = {}  # case name -> [count, first matching line]
        self.diagnostics = {}  # case name -> {distinct diagnostic: count}, in first-seen order
        self.last_key = None

    def case_now(self):
        """The running case, reread from the report only when it has grown."""
        if not self.xml_path:
            return "(run)"
        try:
            size = os.path.getsize(self.xml_path)
        except OSError:
            size = -1
        if size != getattr(self, "_case_size", None):
            self._case_size, self._case_name = size, running_case(self.xml_path)
        return self._case_name

    def note_diagnostic(self, text):
        """Count distinct ERROR/WARNING lines (with their "at:" line) and exit-time leak reports per running case."""
        stripped = text.strip()
        if stripped.startswith("at:") and self.last_key:
            case, key = self.last_key
            counts = self.diagnostics[case]
            joined = f"{key} | {stripped}"
            if key in counts and joined != key:
                n = counts.pop(key)
                counts[joined] = counts.get(joined, 0) + n
            self.last_key = None
            return
        self.last_key = None
        if not (stripped.startswith(("ERROR:", "WARNING:", "USER ERROR:", "USER WARNING:", "SCRIPT ERROR:"))
                or LEAK.search(stripped)):
            return
        case = self.case_now()
        counts = self.diagnostics.setdefault(case, {})
        counts[stripped] = counts.get(stripped, 0) + 1
        self.last_key = (case, stripped)

    def run(self):
        tail = b""
        while True:
            chunk = self.stream.read1(65536)  # read() would wait for 64 KB: every line would count for the last case
            if not chunk:
                break
            room = self.cap - self.total
            if room > 0:
                self.console.write(chunk[:room])
                if len(chunk) >= room:
                    self.console.write(b"\n[run_doctests] console cap reached; further output counted, not kept\n")
            self.total += len(chunk)
            lines = (tail + chunk).split(b"\n")
            tail = lines.pop()
            for line in lines:
                if b"EGP_" in line:
                    self.markers.write(line.rstrip(b"\r") + b"\n")
                self.note_diagnostic(line.rstrip(b"\r").decode("utf-8", "replace"))
                if self.fail_patterns and any(p.search(line) for p in self.fail_patterns):
                    entry = self.flagged.setdefault(self.case_now(), [0, line.rstrip(b"\r").decode("utf-8", "replace")])
                    entry[0] += 1
            if len(tail) > 65536:
                tail = b""
        if b"EGP_" in tail:
            self.markers.write(tail + b"\n")
        self.console.close()
        self.markers.close()


LEAK = re.compile(r"instances? leaked|leaked at exit|resources? still in use|orphan|leaked jobs|RID allocations? .*leaked", re.I)

ATTR = re.compile(r'(\w+)="([^"]*)"')


def attrs(tag):
    return {k: html.unescape(v) for k, v in ATTR.findall(tag)}


def parse_cases(xml_text, skipped=None):
    """Read doctest's XML report, also when it was cut off by a crash or a stop. Returns a list of case dicts;
    the names of cases doctest reports skipped (never run) are appended to `skipped` when it is given."""
    cases, case, subcases = [], None, []
    # A quoted attribute value may hold ">" (test names such as "a -> b"), so a tag runs to the first ">" outside quotes.
    for m in re.finditer(r'<(/?)(TestCase|SubCase|Expression|Exception|Original|Expanded|Info|OverallResultsAsserts|Message|Text)\b((?:"[^"]*"|[^>"])*)>([^<]*)', xml_text):
        closing, name, tag, text = m.group(1), m.group(2), m.group(3), html.unescape(m.group(4)).strip()
        if name == "TestCase" and not closing:
            a = attrs(tag)
            if a.get("skipped") == "true" or tag.rstrip().endswith("/"):
                # Listed by doctest, never run: left out by a filter (doctest runs with --no-skip).
                if skipped is not None:
                    skipped.append((a.get("name", "?"), a.get("filename", ""), a.get("line", "")))
                case = None
                continue
            case = {"name": a.get("name", "?"), "file": a.get("filename", ""), "line": a.get("line", ""),
                    "failures": [], "crash": None, "done": False, "ok": None}
            cases.append(case)
            subcases = []
        elif case is None:
            continue
        elif name == "TestCase" and closing:
            case["done"] = True
            case = None
        elif name == "SubCase":
            if closing:
                subcases = subcases[:-1]
            elif not tag.rstrip().endswith("/"):
                subcases.append(attrs(tag).get("name", ""))
        elif name == "Expression" and not closing:
            a = attrs(tag)
            if a.get("success") == "false":
                case["failures"].append({"where": f'{a.get("filename", "")}:{a.get("line", "")}', "type": a.get("type", ""),
                                         "sub": "/".join(subcases), "original": "", "expanded": "", "info": [], "open": True})
        elif name == "Expression" and closing and case["failures"]:
            case["failures"][-1]["open"] = False
        elif name == "Info" and not closing and text and case["failures"] and case["failures"][-1].get("open"):
            case["failures"][-1]["info"].append(text)
        elif name in ("Original", "Expanded") and not closing and case["failures"] and not case["failures"][-1][name.lower()]:
            case["failures"][-1][name.lower()] = text
        elif name == "Exception" and not closing:
            a = attrs(tag)
            if a.get("crash") == "true":
                case["crash"] = text or "crash"
            else:
                case["failures"].append({"where": "", "type": "exception", "sub": "/".join(subcases), "original": text, "expanded": ""})
        elif name == "OverallResultsAsserts":
            case["ok"] = attrs(tag).get("test_case_success") == "true"
    return cases


def sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def write_receipt(path, args, env):
    """Identity of what the run used: binary, working directory, set variables, the Vulkan loader and driver found."""
    lines = [f"started: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
             f"binary: {args.binary}", f"binary sha256: {sha256(args.binary)}", f"cwd: {args.cwd}",
             f"test-case filter: {args.test_case or '(all)'}",
             f"test-case exclude: {args.test_case_exclude or '(none)'}",
             f"limits: run {args.limit_min:g} min, no progress {args.idle_min:g} min, console {args.console_cap_mb:g} MB kept",
             f"fail patterns: {', '.join(args.fail_pattern) or '(none)'}"]
    for item in args.env:
        name, _, value = item.partition("=")
        lines.append(f"env {name}={value}" + (f" (sha256 {sha256(value)})" if os.path.isfile(value) else ""))
    for folder in args.path_prepend:
        lines.append(f"PATH first: {folder}")
        loader = os.path.join(folder, "vulkan-1.dll" if os.name == "nt" else "libvulkan.so.1")
        if os.path.isfile(loader):
            lines.append(f"vulkan loader: {loader} sha256 {sha256(loader)}")
    if not args.env and not args.path_prepend:
        lines.append("env: inherited unchanged (Vulkan loader default search)")
    # Which driver the Vulkan loader picks for this environment, when vulkaninfo is present.
    for tool in ("vulkaninfo",):
        try:
            res = subprocess.run([tool, "--summary"], capture_output=True, encoding="utf-8", errors="replace", env=env,
                                 stdin=subprocess.DEVNULL, timeout=60)
            picked = [l.strip() for l in res.stdout.splitlines() if re.match(r"\s*(deviceName|deviceType|driverName|driverInfo|apiVersion)\b", l)]
            lines += [f"vulkaninfo: {l}" for l in picked] or [f"vulkaninfo: no device (exit {res.returncode})"]
        except (OSError, subprocess.TimeoutExpired) as error:
            lines.append(f"vulkaninfo: not run ({type(error).__name__})")
    if os.name != "nt" and "VK_DRIVER_FILES" not in env and "VK_ICD_FILENAMES" not in env:
        for folder in ("/etc/vulkan/icd.d", "/usr/share/vulkan/icd.d"):
            manifest = os.path.join(folder, "lvp_icd.x86_64.json")
            if os.path.isfile(manifest):
                lines.append(f"lavapipe manifest on the default search: {manifest} sha256 {sha256(manifest)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def short(text, n=220):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 3] + "..."


def base(path):
    return re.split(r"[\\/]source[\\/]", path)[-1].lstrip(".\\/")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--binary", required=True, help="the engine test binary")
    ap.add_argument("--cwd", required=True, help="working directory: the build's generated source tree")
    ap.add_argument("--out", required=True, help="result folder, created; must be new or empty")
    ap.add_argument("--test-case", default="", help="doctest --test-case filter, for example *JoltPhysics*")
    ap.add_argument("--test-case-exclude", default="",
                    help="doctest --test-case-exclude filter: a crash ends the test process, so a second run that leaves out "
                         "the crashed case reports the cases after it; the left-out case stays a CRASH in the first run")
    ap.add_argument("--limit-min", type=float, default=60.0, help="wall-clock limit for the whole run")
    ap.add_argument("--idle-min", type=float, default=5.0, help="limit for one case: no new report element for this long")
    ap.add_argument("--console-cap-mb", type=float, default=200.0)
    ap.add_argument("--label", default="doctests", help="name used in the summary line")
    ap.add_argument("--env", action="append", default=[], metavar="NAME=VALUE",
                    help="set a variable for the test process, e.g. VK_DRIVER_FILES=<lavapipe ICD manifest>; repeatable")
    ap.add_argument("--fail-pattern", action="append", default=[], metavar="REGEX",
                    help="a console line matching REGEX fails the test case running at that moment, even if its checks passed; repeatable")
    ap.add_argument("--path-prepend", action="append", default=[], metavar="DIR",
                    help="put DIR first on PATH for the test process, e.g. the folder of the Vulkan loader; repeatable")
    args = ap.parse_args()
    env = dict(os.environ)
    for item in args.env:
        name, sep, value = item.partition("=")
        if not sep or not name:
            print(f"run_doctests: --env needs NAME=VALUE, got {item!r}", file=sys.stderr)
            return 2
        env[name] = value
    if args.path_prepend:
        env["PATH"] = os.pathsep.join(args.path_prepend + [env.get("PATH", "")])

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        print(f"run_doctests: {out} is not empty", file=sys.stderr)
        return 2
    write_receipt(out / "receipt.txt", args, env)
    xml_path = out / "doctest.xml"
    # --no-skip: cases marked doctest::skip run too; a skip must never hide a case from the results.
    command = [args.binary, "--test", "--no-colors", "--no-skip", "--reporters=xml", f"--out={xml_path}"]
    if args.test_case:
        command.append(f"--test-case={args.test_case}")
    if args.test_case_exclude:
        command.append(f"--test-case-exclude={args.test_case_exclude}")
    if os.name != "nt":
        command = ["nice", "-n", "19"] + command
    started = time.time()
    try:
        proc = subprocess.Popen(command, cwd=args.cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env=env, start_new_session=(os.name != "nt"))
    except OSError as error:
        print(f"run_doctests: cannot start {args.binary}: {error}", file=sys.stderr)
        return 2
    console = Console(proc.stdout, out / "console.txt", out / "markers.txt", int(args.console_cap_mb * 1024 * 1024),
                      args.fail_pattern, xml_path)
    console.start()

    stopped, last_size, last_change = "", -1, time.time()
    while proc.poll() is None:
        time.sleep(2)
        now = time.time()
        size = xml_path.stat().st_size if xml_path.exists() else 0
        if size != last_size:
            last_size, last_change = size, now
        if now - started > args.limit_min * 60:
            stopped = f"run time limit {args.limit_min:g} min"
        elif now - last_change > args.idle_min * 60:
            stopped = f"no progress for {args.idle_min:g} min"
        elif console.total > args.console_cap_mb * 1024 * 1024 * 4:
            stopped = f"console over {args.console_cap_mb * 4:g} MB"
        if stopped:
            stop_tree(proc)
            break
    code = proc.wait()
    console.join(timeout=30)
    minutes = (time.time() - started) / 60

    skipped = []
    cases = parse_cases(xml_path.read_text(encoding="utf-8", errors="replace") if xml_path.exists() else "", skipped)
    lines, counts = [], {"PASS": 0, "FAIL": 0, "CRASH": 0, "HANG": 0}
    filtered = bool(args.test_case or args.test_case_exclude)
    if not filtered:
        # With --no-skip and no filter nothing may be left out; a skipped case here is a failure, by name.
        for name, file, line in skipped:
            counts["FAIL"] += 1
            lines.append(f"FAIL {name} :: {base(file)}:{line} :: reported skipped although no filter was given")
    note = " by the filter" if filtered else (" WITHOUT a filter (each one a FAIL)" if skipped else "")
    (out / "left-out.txt").write_text("".join(f"{name} :: {base(file)}:{line}\n" for name, file, line in skipped)
                                      + f"{len(skipped)} cases left out{note}\n", encoding="utf-8")
    for i, c in enumerate(cases):
        where = f'{base(c["file"])}:{c["line"]}'
        last_open = (i == len(cases) - 1) and not c["done"]
        if c["crash"]:
            kind, detail = "CRASH", c["crash"]
        elif last_open and stopped:
            kind, detail = "HANG", stopped
        elif last_open:
            kind, detail = "CRASH", f"report ends inside this case; exit status {code}"
        elif c["failures"] or c["ok"] is False:
            kind, f = "FAIL", (c["failures"][0] if c["failures"] else None)
            detail = (f'{base(f["where"])} {f["type"]}( {f["original"]} ) values: {f["expanded"]}'
                      + (f' [captured: {"; ".join(f.get("info", []))}]' if f.get("info") else "")
                      + (f' [subcase {f["sub"]}]' if f["sub"] else "")
                      + (f' (+{len(c["failures"]) - 1} more)' if len(c["failures"]) > 1 else "")) if f else "test case failed"
        else:
            kind, detail = "PASS", ""
        if c["name"] in console.flagged:
            n, first = console.flagged.pop(c["name"])
            flag = f"console matched a --fail-pattern {n}x: {first}"
            kind, detail = ("FAIL", flag) if kind == "PASS" else (kind, f"{detail}; {flag}")
        counts[kind] += 1
        lines.append(f'{kind} {c["name"]} :: {where}' + (f" :: {short(detail)}" if detail else ""))
    for name, (n, first) in console.flagged.items():  # matches outside any recorded case
        counts["FAIL"] += 1
        lines.append(f"FAIL {name} :: console matched a --fail-pattern {n}x: {short(first)}")
    if stopped and not (cases and not cases[-1]["done"]):
        counts["HANG"] += 1
        lines.append(f"HANG (between test cases) :: {stopped}")
    if not cases and not stopped and code != 0:
        counts["CRASH"] += 1
        lines.append(f"CRASH (before the first test case) :: exit status {code}")
    checks = []
    for c in cases:
        for f in c["failures"]:
            checks.append(f'{c["name"]}' + (f' [subcase {f["sub"]}]' if f["sub"] else "") + f' :: {base(f["where"])} {f["type"]}( {f["original"]} )'
                          + f' values: {f["expanded"]}' + (f' captured: {"; ".join(f.get("info", []))}' if f.get("info") else ""))
    (out / "failed-checks.txt").write_text("\n".join(checks + [f"{len(checks)} failing checks"]) + "\n", encoding="utf-8")
    diag = []
    for case, found in console.diagnostics.items():
        diag.append(f"CASE {case}")
        diag += [f"  {n}x {short(text, 300)}" for text, n in found.items()]
    (out / "errors.txt").write_text("\n".join(diag + [f"{len(console.diagnostics)} cases printed ERROR/WARNING lines or leak reports "
                                                      "(reported, not failed; see AGENTS.md: exit 0 with ERROR is no pass by itself)"]) + "\n",
                                    encoding="utf-8")
    bad = counts["FAIL"] + counts["CRASH"] + counts["HANG"]
    verdict = "PASSED" if bad == 0 and code == 0 else "FAILED"
    summary = (f"DOCTESTS {verdict} {args.label}: {len(cases)} cases, {counts['PASS']} pass, {counts['FAIL']} fail, {counts['CRASH']} crash, "
               f"{counts['HANG']} hang; {len(skipped)} left out" + (" by the filter" if filtered else "") + "; "
               f"{len(console.diagnostics)} with ERROR/WARNING or leak lines; exit {code}; {minutes:.1f} min; "
               f"console {console.total / 1048576:.0f} MB"
               + (f"; stopped: {stopped}" if stopped else ""))
    (out / "results.txt").write_text("\n".join(lines + [summary]) + "\n", encoding="utf-8")
    (out / "failures.txt").write_text("\n".join([l for l in lines if not l.startswith("PASS ")] + [summary]) + "\n", encoding="utf-8")
    print(summary)
    return 0 if verdict == "PASSED" else 1


if __name__ == "__main__":
    sys.exit(main())
