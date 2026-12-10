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
        code, out = self.start("R6-readiness,R7-wrapper-probe,R6-matrix", {
            "R6-readiness": {"command": say("8 of 8 passed"), "count": count},
            "R7-wrapper-probe": {"command": say("ERROR: something\n32 of 32 passed"), "count": count},
            "R6-matrix": {"command": say("341 of 342 passed"), "count": count}})
        self.assertEqual(code, 1)
        self.assertIn("| R6-readiness | " + self.platform + " | debug | t1 " + self.platform + " debug | 8/8 | **PASS** |", out)
        self.assertRegex(out, r"R7-wrapper-probe .*\*\*FAIL\*\* .*1 ERROR line")
        self.assertRegex(out, r"R6-matrix .*\*\*FAIL\*\* .*count 341, expected 342")
        self.assertIn("GATES NOT OK: 1 passed, 2 not passed", out)

    def plant(self, line, name="tool.log", gate="R7-wrapper-probe"):
        """A gate command that writes `line` into a log under the scanned logs folder and reports the gate's expected count as all passed."""
        n = run.expected_for({g["id"]: g for g in run.load_registry()["gates"]}[gate], platform=self.platform)[0] or 1
        target = self.root / "logs" / "inner" / name
        code = f"import pathlib,sys; p=pathlib.Path({str(target)!r}); p.parent.mkdir(parents=True,exist_ok=True); p.write_text({line!r}+chr(10)); print('{n} of {n} passed')"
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
                code, out = self.start(gate["id"], {gate["id"]: self.plant("engine started, all fine", gate["id"] + ".log", gate["id"])}, mode=mode)
                self.assertEqual(code, 0, out)   # control: the same gate with a clean log passes
                code, out = self.start(gate["id"], {gate["id"]: self.plant("ERROR: planted for " + gate["id"], gate["id"] + ".log", gate["id"])}, mode=mode)
                self.assertEqual(code, 1, out)
                self.assertRegex(out, re_escape(gate["id"]) + r" .*\*\*FAIL\*\* \| [^|]* \| 1 ERROR line\(s\) in its logs")

    def test_expected_lines_are_exempt_only_where_declared(self):
        registry = run.load_registry()
        for gate in registry["gates"]:
            for rule in gate.get("expected_lines", []):
                for key in ("kind", "line", "path", "reason"):
                    self.assertIn(key, rule, gate["id"])
                self.assertTrue(rule["path"].strip(), gate["id"] + ": an expected line must name the files it may appear in")

    def test_expected_comes_from_the_data_file(self):
        count = r"(\d+) of (\d+) passed"
        code, out = self.start("R9-demo,R7-addon-load", {
            "R9-demo": {"command": say("40 of 40 passed"), "count": count},
            "R7-addon-load": {"command": say("9 of 9 passed"), "count": count}})
        self.assertEqual(code, 1)
        self.assertRegex(out, r"R9-demo .*\*\*FAIL\*\* .*count 40, expected 43")
        self.assertRegex(out, r"R7-addon-load .*9/9 \| \*\*PASS\*\*")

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
        self.assertEqual(run.expected_for(gates["R7-addon-load"])[0], 9)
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


if __name__ == "__main__":
    unittest.main()
