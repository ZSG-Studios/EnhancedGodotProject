#!/usr/bin/env python3
"""Tests for gates/run.py that need no build home: a temporary folder is the host root."""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tests"))
import host_identity  # noqa: E402
import run  # noqa: E402
from re import escape as re_escape  # noqa: E402


def say(text, code=0):
    return [sys.executable, "-I", "-B", "-c", f"import sys; print({text!r}); sys.exit({code})"]


RECREATE = "ERROR: Couldn't present to Vulkan queue (VkResult error -5). The swap chain will be recreated."
STOP = "ERROR: Couldn't present to Vulkan queue (VkResult error -5). It failed several times in a row and the swap chain is still broken."
# What a clean run of each gate with counted expected_lines writes: the clean control plants it, so the counts are met exactly.
COUNTED_SAMPLES = {
    "R6-vulkan-present-recovery": {"vulkan-core/logs/runtime.log": [RECREATE] * 3 + [STOP],
                                   "vulkan-core/logs/errors.txt": [RECREATE] * 3 + [STOP],
                                   "vulkan-window-lifecycle/logs/runtime.log": ([RECREATE] * 3 + [STOP]) * 3,
                                   "vulkan-window-lifecycle/logs/errors.txt": ([RECREATE] * 3 + [STOP]) * 3},
    "R6-quality": {"quality/secondary-physical-evidence/probe.log": ["ERROR: genuine physical failure",
                                                                    "ERROR: genuine unexpected fixture diagnostic",
                                                                    "SCRIPT ERROR: genuine unexpected fixture diagnostic"] * 3,
                   "quality/physics-2d/run/logs/run.log": ["ERROR: space_step cannot run inside a step or a physics callback.",
                                                           "ERROR: Damaged Jolt Physics 2D snapshot: its checksum does not match."] * 3},
}


class RunGates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name).resolve()
        self.host = self.root / "host.json"
        self.host.write_text(json.dumps({"schema": 1, "name": "test-home", "platform": host_identity.platform_name(),
                                         "root": str(self.root), "owner": host_identity.current_user()}), encoding="utf-8")
        self.platform = host_identity.platform_name()

    def tearDown(self):
        self.tmp.cleanup()

    def start(self, gates, table, posttest=None, mode="debug"):
        entry = {"scratch": str(self.root / "scratch"), "pretest": say("pre"), "posttest": posttest or say("post"), "gates": table,
                 "scan_roots": [str(self.root / "scratch"), str(self.root / "logs")]}
        launch = self.root / "launch.json"
        launch.write_text(json.dumps({"platforms": {self.platform: entry}}), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", "-B", str(HERE / "run.py"), "run", self.platform, "t1", mode, gates,
                               "--launch", str(launch), "--host", str(self.host)], capture_output=True, text=True, check=False)
        return done.returncode, done.stdout

    def test_pass_needs_exit_zero_count_and_no_error_line(self):
        count = r"(\d+) of (\d+) passed"
        matrix = json.loads((HERE.parents[1] / "egp-tools/test-matrix.json").read_text(encoding="utf-8"))
        expected = len(matrix["cases"]) * 3 * 3 * 2  # Modes, seeds and repeats in R6-matrix.
        code, out = self.start("R6-readiness,R7-wrapper-probe,R6-matrix", {
            "R6-readiness": {"command": say("8 of 8 passed"), "count": count},
            "R7-wrapper-probe": {"command": say("ERROR: something\n32 of 32 passed"), "count": count},
            "R6-matrix": {"command": say(f"{expected - 1} of {expected} passed"), "count": count}})
        self.assertEqual(code, 1)
        self.assertIn("| R6-readiness | " + self.platform + " | debug | t1 " + self.platform + " debug | 8/8 | **PASS** |", out)
        self.assertRegex(out, r"R7-wrapper-probe .*\*\*FAIL\*\* .*1 ERROR line")
        self.assertRegex(out, rf"R6-matrix .*\*\*FAIL\*\* .*count {expected - 1}, expected {expected}")
        self.assertIn("GATES NOT OK: 1 passed, 2 not passed", out)

    def plant(self, line, name="tool.log", gate="R7-wrapper-probe", samples=None):
        """A gate command that writes `line` into a log under the scanned logs folder and reports the gate's expected count as all passed."""
        spec = {g["id"]: g for g in run.load_registry()["gates"]}[gate]
        n = run.expected_for(spec, platform=self.platform)[0] or 1
        target = self.root / "logs" / "inner" / name
        out = "".join([f"{n} of {n} passed"] + [chr(10) + f"HASH {h} 0f" for h in spec.get("cross_platform_hashes", [])])
        # A list of pairs, not a dict: run.py formats each command part with str.format, so the code must hold no braces.
        files = [(str(target), [line])] + [(str(self.root / "logs" / rel), body) for rel, body in (samples or {}).items()]
        code = ("import pathlib\n"
                f"for name, body in {files!r}:\n"
                "    p = pathlib.Path(name); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(''.join(l + chr(10) for l in body))\n"
                f"print({out!r})")
        return {"command": [sys.executable, "-I", "-B", "-c", code], "count": r"(\d+) of (\d+) passed"}

    def test_log_scan_fails_on_each_kind(self):
        for line, kind in (("ERROR: planted engine error", "ERROR"), ("WARNING: planted warning", "WARNING"),
                           ("Vulkan Debug Report: object - 1", "DEBUG-REPORT"), ("ERROR: 3 resources still in use at exit", "ERROR"),
                           ("Leaked instance: 7 ObjectDB instances leaked at exit", "LEAK"),
                           ("a.cs(1,2): warning CS8625: Cannot convert null literal", "WARNING"),
                           ("a.cs(1,2): error CS0246: The type or namespace name 'X' could not be found", "ERROR")):
            with self.subTest(line=line):
                code, out = self.start("R7-wrapper-probe", {"R7-wrapper-probe": self.plant(line)})
                self.assertEqual(code, 1, out)
                self.assertRegex(out, r"R7-wrapper-probe .*\*\*FAIL\*\* .*1 " + kind + r" line\(s\) in its logs")

    def test_log_scan_ignores_zero_counts_and_old_files(self):
        old = self.root / "logs" / "old.log"
        old.parent.mkdir(parents=True)
        old.write_text("ERROR: from an earlier gate\n")
        import os
        os.utime(old, (1, 1))
        code, out = self.start("R7-wrapper-probe", {"R7-wrapper-probe": self.plant("errors=0 warnings: 0 leaked=0 0 errors")})
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"R7-wrapper-probe .*\*\*PASS\*\* .*0 ERROR/WARNING/Debug Report/leak lines")

    def test_quit_check_summary_passes_only_with_no_leaked_reference_lines(self):
        # The wording of quit-crash-check/run.py's last line, against the runner's real leak and zero patterns.
        source = (pathlib.Path(__file__).parents[1] / "quit-crash-check" / "run.py").read_text(encoding="utf-8")
        self.assertEqual(source.count("reference lines leaked: %d'"), 2)
        for leaks, expected in ((0, 0), (1, 1), (10, 1)):
            with self.subTest(leaks=leaks):
                line = "QUIT_CRASH_CHECK PASS (80 runs + import, modes collect, reference lines leaked: %d)" % leaks
                code, out = self.start("R7-wrapper-probe", {"R7-wrapper-probe": self.plant(line)})
                self.assertEqual(code, expected, out)
                if expected:
                    self.assertRegex(out, r"R7-wrapper-probe .*\*\*FAIL\*\* .*1 LEAK line\(s\) in its logs")

    def test_launch_without_scan_roots_fails(self):
        entry = {"scratch": str(self.root / "scratch"), "pretest": say("pre"), "posttest": say("post"),
                 "gates": {"R7-wrapper-probe": {"command": say("1 of 1 passed"), "count": r"(\d+) of (\d+) passed"}}}
        launch = self.root / "launch.json"
        launch.write_text(json.dumps({"platforms": {self.platform: entry}}), encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", "-B", str(HERE / "run.py"), "run", self.platform, "t1", "debug", "R7-wrapper-probe",
                               "--launch", str(launch), "--host", str(self.host)], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 1)
        self.assertIn("names no scan_roots", done.stdout)

    def test_every_registry_gate_fails_on_a_planted_error_line(self):
        """The negative case for each gate: a planted ERROR line in its logs turns it FAIL, whatever its own output says."""
        registry = run.load_registry()
        for gate in registry["gates"]:
            mode = "debug" if "debug" in gate["modes"] or "both" in gate["modes"] else gate["modes"][0]
            with self.subTest(gate=gate["id"]):
                samples = COUNTED_SAMPLES.get(gate["id"])
                code, out = self.start(gate["id"], {gate["id"]: self.plant("engine started, all fine", gate["id"] + ".log", gate["id"], samples)}, mode=mode)
                self.assertEqual(code, 0, out)   # control: the same gate with a clean log passes
                code, out = self.start(gate["id"], {gate["id"]: self.plant("ERROR: planted for " + gate["id"], gate["id"] + ".log", gate["id"], samples)}, mode=mode)
                self.assertEqual(code, 1, out)
                self.assertRegex(out, re_escape(gate["id"]) + r" .*\*\*FAIL\*\* \| [^|]* \| 1 ERROR line\(s\) in its logs")

    def test_counted_lines_have_a_clean_sample_and_fail_when_missing_or_doubled(self):
        """Every gate with counted expected_lines has a clean sample here; without its lines, or with them doubled, it fails."""
        for gate in run.load_registry()["gates"]:
            if not any("count" in rule for rule in gate.get("expected_lines", [])):
                continue
            with self.subTest(gate=gate["id"]):
                self.assertIn(gate["id"], COUNTED_SAMPLES, "add the clean output of this gate to COUNTED_SAMPLES")
                mode = "debug" if "debug" in gate["modes"] or "both" in gate["modes"] else gate["modes"][0]
                doubled = {rel: body * 2 for rel, body in COUNTED_SAMPLES[gate["id"]].items()}
                for samples in ({}, doubled):
                    code, out = self.start(gate["id"], {gate["id"]: self.plant("fine", gate["id"] + ".log", gate["id"], samples)}, mode=mode)
                    self.assertEqual(code, 1, out)
                    self.assertIn("EXPECTED-COUNT line(s) in its logs", out)

    def test_expected_lines_are_exempt_only_where_declared(self):
        registry = run.load_registry()
        for gate in registry["gates"]:
            for rule in gate.get("expected_lines", []):
                for key in ("kind", "line", "path", "reason"):
                    self.assertIn(key, rule, gate["id"])
                self.assertTrue(rule["path"].strip(), gate["id"] + ": an expected line must name the files it may appear in")

    def test_expected_comes_from_the_data_file(self):
        count = r"(\d+) of (\d+) passed"
        data = json.loads((HERE.parent / "tests/expected/addon-counts.json").read_text(encoding="utf-8"))
        addon_rows = sum(row["gate"] == "R7-addon-load" for row in data["rows"])
        code, out = self.start("R9-demo,R7-addon-load", {
            "R9-demo": {"command": say("40 of 40 passed"), "count": count},
            "R7-addon-load": {"command": say(f"{addon_rows} of {addon_rows} passed"), "count": count}})
        self.assertEqual(code, 1)
        self.assertRegex(out, r"R9-demo .*\*\*FAIL\*\* .*count 40, expected 43")
        self.assertRegex(out, rf"R7-addon-load .*{addon_rows}/{addon_rows} \| \*\*PASS\*\*")

    def test_failed_posttest_voids_every_row(self):
        code, out = self.start("R6-readiness", {"R6-readiness": {"command": say("8 of 8 passed"), "count": r"(\d+) of (\d+)"}}, posttest=say("changed", 1))
        self.assertEqual(code, 1)
        self.assertIn("RUN VOID", out)
        self.assertNotIn("| R6-readiness |", out)

    def test_wrong_owner_is_refused_before_anything_runs(self):
        data = json.loads(self.host.read_text(encoding="utf-8"))
        data["owner"] = "someone-else"
        self.host.write_text(json.dumps(data), encoding="utf-8")
        code, out = self.start("R6-readiness", {"R6-readiness": {"command": say("8 of 8 passed")}})
        self.assertEqual(code, 2)
        self.assertIn("GATE FAILED: host refused", out)
        self.assertNotIn("PRETEST", out)

    def test_unknown_gate_and_missing_launch_entry(self):
        self.assertEqual(self.start("NOPE", {})[0], 2)
        code, out = self.start("R6-readiness", {})
        self.assertEqual(code, 2)
        self.assertIn("no launch entry", out)

    def test_expected_for_sums_or_counts_rows(self):
        gates = {g["id"]: g for g in run.load_registry()["gates"]}
        self.assertEqual(run.expected_for(gates["R9-demo"])[0], 43)
        self.assertEqual(run.expected_for(gates["R7-quality-addons"])[0], 42)
        addon_count, addon_checks = run.expected_for(gates["R7-addon-load"])
        self.assertEqual(addon_count, len(addon_checks))
        self.assertGreater(sum(addon_checks.values()), addon_count)
        self.assertEqual(run.expected_for(gates["R6-readiness"])[0], 8)
        self.assertEqual(run.expected_for(gates["R6-vulkan-present-recovery"], platform="linux")[0], 2)
        self.assertEqual(run.expected_for(gates["R6-vulkan-present-recovery"], platform="windows")[0], 4)
        with self.assertRaises(SystemExit):
            run.expected_for(gates["R6-vulkan-present-recovery"], platform="macos")

    def test_every_counting_gate_has_a_fixed_expected_count(self):
        """A gate whose count is checked only against its own total passes a run that silently did fewer cases.
        Exceptions: R6-quality counts the quality registry's entries for the platform (its runner reads them), the
        part_of gates are judged inside R6-quality, and the gpu-* gates are physical-GPU rows outside this pass."""
        for gate in run.load_registry()["gates"]:
            if gate["id"] == "R6-quality" or gate.get("part_of") or gate["id"].startswith("gpu-"):
                continue
            with self.subTest(gate=gate["id"]):
                self.assertIn("gate", gate.get("expected", {}), gate["id"] + " names no expected count")
                for platform in ("linux", "windows"):
                    self.assertIsNotNone(run.expected_for(gate, platform=platform)[0])

    def test_count_below_the_data_file_fails_even_when_the_gate_says_all_passed(self):
        code, out = self.start("R6-readiness", {"R6-readiness": {"command": say("5 of 5 passed"), "count": r"(\d+) of (\d+) passed"}})
        self.assertEqual(code, 1)
        self.assertRegex(out, r"R6-readiness .*\*\*FAIL\*\* .*count 5, expected 8")


class CrossPlatformHashes(unittest.TestCase):
    GATE = "R6-jolt-determinism"
    setUp, tearDown, start = RunGates.setUp, RunGates.tearDown, RunGates.start

    def hashes(self, *lines):
        out = ["2 of 2 passed"] + list(lines)
        code = f"import pathlib; p=pathlib.Path({str(self.root / 'logs' / 'h.log')!r}); p.parent.mkdir(parents=True,exist_ok=True); p.write_text('ok'+chr(10)); print({chr(10).join(out)!r})"
        return {self.GATE: {"command": [sys.executable, "-I", "-B", "-c", code], "count": r"(\d+) of (\d+) passed"}}

    def test_each_declared_hash_printed_once_goes_into_the_row(self):
        code, out = self.start(self.GATE, self.hashes("HASH EGP_JOLT2D_MATH_HASH 1a2b", "HASH EGP_JOLT3D_TDET_STATE_HASH 3c4d"))
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"\*\*PASS\*\* .*; hash EGP_JOLT2D_MATH_HASH=1a2b; hash EGP_JOLT3D_TDET_STATE_HASH=3c4d")

    def test_missing_or_repeated_hash_fails(self):
        for lines, why in ((["HASH EGP_JOLT2D_MATH_HASH 1a2b"], "EGP_JOLT3D_TDET_STATE_HASH printed 0 time"),
                           (["HASH EGP_JOLT2D_MATH_HASH 1a2b", "HASH EGP_JOLT2D_MATH_HASH 1a2b", "HASH EGP_JOLT3D_TDET_STATE_HASH 3c4d"],
                            "EGP_JOLT2D_MATH_HASH printed 2 time"),
                           (["HASH EGP_JOLT2D_MATH_HASH ", "HASH EGP_JOLT3D_TDET_STATE_HASH 3c4d"], "EGP_JOLT2D_MATH_HASH printed 0 time")):
            with self.subTest(why=why):
                code, out = self.start(self.GATE, self.hashes(*lines))
                self.assertEqual(code, 1, out)
                self.assertIn(why, out)


class ExpectedLineCounts(unittest.TestCase):
    RULE = {"kind": "ERROR", "line": r"^ERROR: planted refusal\.$", "path": r"/fixture/", "count": 1, "reason": "test"}

    def scan(self, *lines, rule=None):
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / "fixture" / "run.log"
            log.parent.mkdir()
            log.write_text("".join(l + "\n" for l in lines), encoding="utf-8")
            return run.scan_logs([tmp], 0, (), [rule or self.RULE])[0]

    def test_exactly_the_declared_count_passes(self):
        self.assertEqual(self.scan("ok", "ERROR: planted refusal."), {})

    def test_missing_or_extra_copies_fail(self):
        for lines in ((), ("ERROR: planted refusal.", "ERROR: planted refusal.")):
            with self.subTest(copies=len(lines)):
                found = self.scan("ok", *lines)
                self.assertEqual(list(found), ["EXPECTED-COUNT"], found)
                self.assertIn(f"matched {len(lines)} time(s), the gate expects exactly 1", found["EXPECTED-COUNT"][0][1])

    def test_other_errors_still_fail(self):
        found = self.scan("ERROR: planted refusal.", "ERROR: something else.")
        self.assertEqual([line for _, line in found["ERROR"]], ["ERROR: something else."])

    def test_count_by_platform_and_mode(self):
        rule = dict(self.RULE, count={"linux-release": 2, "linux": 1})
        def scan(platform, mode, *lines):
            with tempfile.TemporaryDirectory() as tmp:
                log = pathlib.Path(tmp) / "fixture" / "run.log"
                log.parent.mkdir()
                log.write_text("".join(l + "\n" for l in lines), encoding="utf-8")
                return run.scan_logs([tmp], 0, (), [rule], None, platform, mode)[0]
        one, two = ["ERROR: planted refusal."], ["ERROR: planted refusal."] * 2
        self.assertEqual(scan("linux", "release", *two), {})
        self.assertEqual(scan("linux", "debug", *one), {})
        self.assertIn("EXPECTED-COUNT", scan("linux", "debug", *two))
        found = scan("windows", "debug", *one)
        self.assertIn("has no count for windows debug", found["EXPECTED-COUNT"][0][1])

    def test_ranges_and_overlapping_rules(self):
        both = {"kind": "ERROR", "line": r"^ERROR: (?:retry|stop)\.$", "path": r"/fixture/", "min": 4, "max": 6, "reason": "t"}
        stop = {"kind": "ERROR", "line": r"^ERROR: stop\.$", "path": r"/fixture/", "min": 1, "reason": "t"}
        def scan(*lines):
            with tempfile.TemporaryDirectory() as tmp:
                log = pathlib.Path(tmp) / "fixture" / "run.log"
                log.parent.mkdir()
                log.write_text("".join(l + "\n" for l in lines), encoding="utf-8")
                return run.scan_logs([tmp], 0, (), [both, stop], None, "linux", "debug")[0]
        self.assertEqual(scan(*["ERROR: retry."] * 3, "ERROR: stop."), {})              # 4 together, 1 stop
        self.assertEqual(scan(*["ERROR: retry."] * 4, "ERROR: stop.", "ERROR: stop."), {})
        self.assertIn("expects 4 to 6", scan(*["ERROR: retry."] * 2, "ERROR: stop.")["EXPECTED-COUNT"][0][1])
        self.assertIn("expects 4 to 6", scan(*["ERROR: retry."] * 6, "ERROR: stop.")["EXPECTED-COUNT"][0][1])
        self.assertIn("expects 1 to any", scan(*["ERROR: retry."] * 5)["EXPECTED-COUNT"][0][1])

    def test_without_count_any_number_is_exempt(self):
        rule = {k: v for k, v in self.RULE.items() if k != "count"}
        self.assertEqual(self.scan("ERROR: planted refusal.", "ERROR: planted refusal.", rule=rule), {})
        self.assertEqual(self.scan("ok", rule=rule), {})


class CompareHashes(unittest.TestCase):
    GATE = {"id": "R6-jolt-determinism", "modes": ["both"], "cross_platform_hashes": ["A", "B"]}

    def row(self, platform, mode, a, b, tag="w5d", verdict="PASS"):
        note = "exit 0" + (f"; hash A={a}" if a else "") + (f"; hash B={b}" if b else "") + "; host h as u"
        return {"name": "R6-jolt-determinism", "platform": platform, "mode": mode, "build": f"{tag} {platform} {mode}", "count": "2/2",
                "verdict": verdict, "note": note}

    def both(self, change=None):
        change, rows = change or {}, []
        for mode in ("debug", "release"):
            for platform in ("linux", "windows"):
                rows.append(self.row(platform, mode, change.get((platform, mode, "A"), "aa"), change.get((platform, mode, "B"), "bb"),
                                     tag=change.get((platform, "tag"), "w5d")))
        return rows

    def test_equal_hashes_from_one_build_pass(self):
        ok, lines = run.compare_hashes(self.GATE, self.both(), ["linux", "windows"])
        self.assertTrue(ok, lines)
        self.assertEqual(len(lines), 2)

    def test_a_differing_hash_fails_that_mode(self):
        ok, lines = run.compare_hashes(self.GATE, self.both({("windows", "release", "B"): "bc"}), ["linux", "windows"])
        self.assertFalse(ok)
        self.assertTrue(lines[0].startswith("DETERMINISM PASS") and lines[1].startswith("DETERMINISM FAIL"), lines)

    def test_missing_value_platform_or_build_fails(self):
        for rows in (self.both({("linux", "debug", "A"): ""}),
                     [r for r in self.both() if r["platform"] != "windows"],
                     self.both({("windows", "tag"): "w5e"}),
                     [dict(r, verdict="FAIL") if r["platform"] == "linux" else r for r in self.both()]):
            with self.subTest(rows=len(rows)):
                ok, lines = run.compare_hashes(self.GATE, rows, ["linux", "windows"])
                self.assertFalse(ok, lines)

    def test_read_rows_keeps_build_and_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "r.md"
            path.write_text(run.format_row("R6-jolt-determinism", "linux", "debug", "w5d linux debug", "2/2", "PASS", "log",
                                           "exit 0; hash A=aa; hash B=bb; host h as u") + "\n", encoding="utf-8")
            row = run.read_rows([path])[0]
        self.assertEqual(row["build"], "w5d linux debug")
        self.assertEqual(dict(run.ROW_HASH.findall(row["note"])), {"A": "aa", "B": "bb"})


class LaterRowReplaces(unittest.TestCase):
    def test_later_row_with_same_name_platform_and_mode_wins(self):
        gate = {"id": "G", "rows": ["G"]}
        rows = [{"name": "G, first driver", "platform": "windows", "mode": "release", "count": "0/2", "verdict": "FAIL"},
                {"name": "G", "platform": "windows", "mode": "debug", "count": "2/2", "verdict": "PASS"},
                {"name": "G", "platform": "windows", "mode": "release", "count": "2/2", "verdict": "PASS"}]
        found = run.rows_for(gate, "windows", rows)
        self.assertEqual(sorted((r["mode"], r["verdict"]) for r in found), [("debug", "PASS"), ("release", "PASS")])
        self.assertEqual(run.cell_for(gate, "windows", rows, {"G": gate})[0], "PASS")

    def test_runner_row_named_by_gate_id_counts_for_the_gate(self):
        gate = {"id": "R8-x", "rows": ["R8 x, debug export", "R8 x, control"]}
        rows = [{"name": "R8 x, debug export", "platform": "linux", "mode": "debug", "count": "0/8", "verdict": "FAIL"},
                {"name": "R8-x", "platform": "linux", "mode": "debug", "count": "8/8", "verdict": "PASS"}]
        found = run.rows_for(gate, "linux", rows)
        self.assertEqual([(r["name"], r["verdict"]) for r in found], [("R8-x", "PASS")])


class LeftOutGates(unittest.TestCase):
    """No gate is optional: a gate kept out of a release names the release and the reason, and parity shows it apart."""
    CORE = {"id": "R1-core", "title": "t", "scope": "core", "modes": ["debug"], "needs": [], "rows": ["R1-core"]}
    GPU = {"id": "gpu-x", "title": "t", "scope": "windows-host", "modes": ["release"], "needs": ["physical-gpu"], "rows": ["gpu-x"],
           "na": {"linux": "no physical GPU host", "windows": "run on the host"}}
    OUT = {"release": "v0.1.0", "reason": "owner's order"}

    def parity(self, gates, rows=""):
        registry = {"schema": 1, "platforms": ["linux", "windows"], "host_platforms": ["windows-host"], "gates": gates}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
            results = tmp / "r.md"
            results.write_text(rows, encoding="utf-8")
            old, run.HERE = run.HERE, tmp
            try:
                from contextlib import redirect_stdout
                import io
                out = io.StringIO()
                with redirect_stdout(out):
                    code = run.command_parity(type("A", (), {"results": [results]})())
            finally:
                run.HERE = old
        return code, out.getvalue()

    def core_rows(self):
        return "".join(run.format_row("R1-core", p, "debug", f"b {p} debug", "1/1", "PASS", "log", "exit 0") + "\n"
                       for p in ("linux", "windows"))

    def test_left_out_gate_is_shown_named_and_not_counted(self):
        code, out = self.parity([self.CORE, dict(self.GPU, left_out=self.OUT)], self.core_rows())
        self.assertEqual(code, 0, out)
        self.assertIn("| gpu-x (LEFT OUT) |", out)
        self.assertIn("LEFT OUT of v0.1.0 (MISSING", out)
        self.assertIn("LEFT OUT of v0.1.0: gpu-x: owner's order", out)
        self.assertIn("1 gate(s) left out and not counted (gpu-x)", out)

    def test_without_left_out_the_same_gate_fails_parity(self):
        code, out = self.parity([self.CORE, self.GPU], self.core_rows())
        self.assertEqual(code, 1, out)
        self.assertIn("PARITY NOT OK: 1 cell(s)", out)

    def test_required_false_and_bad_left_out_are_refused(self):
        for gate in (dict(self.GPU, required=False), dict(self.GPU, left_out={"release": "v0.1.0"}),
                     dict(self.GPU, left_out={"release": "v0.1.0", "reason": " "})):
            with self.subTest(gate=sorted(gate)), self.assertRaises(SystemExit):
                self.parity([self.CORE, gate])

    def test_every_physical_gpu_gate_is_left_out_of_v0_1_0_by_the_owner(self):
        for gate in run.load_registry()["gates"]:
            if "physical-gpu" in gate["needs"]:
                with self.subTest(gate=gate["id"]):
                    self.assertEqual(gate.get("left_out", {}).get("release"), "v0.1.0")
                    self.assertIn("ignore anything to do with real gpu testing", gate["left_out"]["reason"])


if __name__ == "__main__":
    unittest.main()
