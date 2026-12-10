"""Exercise real xmake docs/site callbacks with recording external tools.

Run in a build environment (Linux or Windows) only. No Sphinx, Jekyll, compiler, or product
process runs. --ecosystem accepts a frozen predecessor for negative controls.
All generated projects and logs remain below the explicit --scratch directory.
"""
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[4]
OPTIONS = None
WINDOWS = sys.platform == "win32"
# xmake's names for the platform under test and its 64-bit architecture.
PLAT = "windows" if WINDOWS else "linux"
ARCH = "x64" if WINDOWS else "x86_64"
BUILD = "build/xmake/" + PLAT + "/" + ARCH + "/debug"
CACHE = "cache/xmake/{}/" + PLAT + "/" + ARCH + "/debug"


class EcosystemIsolation(unittest.TestCase):
    def setUp(self):
        if OPTIONS is None:
            self.fail("missing prerequisite: run this file directly with --scratch DIR and --xmake PINNED_XMAKE "
                      "(the docs ecosystem gate does); nothing is skipped")

    def fixture(self, generated="override", docs_output=None, docs_options=None,
                development=True):
        self.assertIn(sys.platform, ("linux", "win32"), "Use a Linux or Windows build environment")
        case = OPTIONS.scratch / (self._testMethodName + "-" + uuid.uuid4().hex[:8])
        case.mkdir(parents=True)
        docs = case / "egp-tools/xmake/docs"
        docs.mkdir(parents=True)
        shutil.copyfile(OPTIONS.ecosystem, docs / "ecosystem.lua")
        shutil.copyfile(ROOT / "egp-tools/xmake/layout.lua", docs.parent / "layout.lua")
        # These included graphs are outside this callback boundary.
        for name in ("example.lua", "engine-reference.lua"):
            (docs / name).write_text("-- Focused callback fixture.\n")
        source = case / "egp-docs"
        source.mkdir()
        for name in ("conf.py", "requirements.txt"):
            (source / name).write_text("# fixture\n")
        site = case / "egp-website"
        site.mkdir()
        for name in ("Gemfile", "Gemfile.lock", "_config.yml"):
            (site / name).write_text("# fixture\n")
        (case / "xmake.lua").write_text(
            'set_project("ecosystem-isolation-regression")\n'
            'set_allowedplats("' + PLAT + '")\nset_allowedmodes("debug")\n'
            'option("egp_generated_root") option_end()\n'
            'option("egp_python") option_end()\n'
            'includes("egp-tools/xmake/docs/ecosystem.lua")\n')
        record = case / "record.json"
        capture = case / "capture.py"
        capture.write_text("import json, os, pathlib, sys\n"
                           "args = sys.argv[1:]\n"
                           "record = pathlib.Path(os.environ['EGP_ECOSYSTEM_RECORD'])\n"
                           "if args and (args[0] == '-M' or pathlib.Path(args[0]).name == 'website.py'):\n"
                           "    record.write_text(json.dumps(args))\n"
                           "else:\n"
                           "    with record.with_name('tool-probes.jsonl').open('a') as probes:\n"
                           "        probes.write(json.dumps(args) + '\\n')\n")
        # A stand-in tool the platform can start: a shell script on Linux, a .cmd on Windows.
        if WINDOWS:
            tool = case / "record-tool.cmd"
            tool.write_text('@"' + sys.executable + '" "' + str(capture) + '" %*\r\n', newline="")
        else:
            tool = case / "record-tool"
            tool.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + " " +
                            shlex.quote(str(capture)) + ' "$@"\n')
            tool.chmod(0o755)
        env = dict(os.environ, EGP_ECOSYSTEM_RECORD=str(record), XMAKE_ROOT="y",
                   XMAKE_GLOBALDIR=str(case / ".egp-data/xmake-global"),
                   XMAKE_CONFIGDIR=str(case / ".egp-data/xmake-config"))
        for name in ("SPHINXBUILD", "SPHINXSOURCEDIR", "SPHINXBUILDDIR", "SPHINXOPTS", "SPHINXPAPER", "O", "FILELIST"):
            env.pop(name, None)
        override = case / "isolated/.egp-data"
        args = [OPTIONS.xmake, "f", "-P", str(case), "-y", "-p", PLAT, "-a", ARCH, "-m", "debug",
                "--egp_sphinx=" + str(tool), "--egp_bundle=" + str(tool),
                "--egp_python=" + str(tool), "--egp_minify=" + str(tool),
                "--egp_website_development=" + ("y" if development else "n")]
        if generated == "override":
            args.append("--egp_generated_root=" + str(override))
        elif generated == "invalid":
            args.append("--egp_generated_root=" + str(case / "invalid-output"))
        if docs_output:
            args.append("--egp_docs_output=" + str(case / docs_output))
        if docs_options:
            args.append("--egp_docs_options=" + docs_options.replace("CASE", str(case)))
        self.run_command(case, env, "configure", args)
        return case, env, record, override if generated != "default" else case / ".egp-data"

    def run_command(self, case, env, label, command, success=True):
        child = subprocess.run(command, cwd=case, env=env, capture_output=True, text=True)
        (case / (label + ".json")).write_text(json.dumps({"command": command, "exit": child.returncode,
                                                           "stdout": child.stdout, "stderr": child.stderr}, indent=2))
        if success:
            self.assertEqual(child.returncode, 0, str(case) + "\n" + child.stdout + child.stderr)
        else:
            self.assertNotEqual(child.returncode, 0, "Unsafe callback unexpectedly succeeded: " + str(case))

    def invoke(self, case, env, record, target, success=True):
        record.unlink(missing_ok=True)
        self.run_command(case, env, target, [OPTIONS.xmake, "build", "-P", str(case), target], success)
        if not success:
            self.assertFalse(record.exists(), "External tool ran before rejection")
            return None
        self.assertTrue(record.is_file(), "Recording tool was not invoked")
        return json.loads(record.read_text())

    def check_destinations(self, args, generated, website=False, development=True):
        if website:
            output = Path(args[args.index("--output") + 1])
            cache = Path(args[args.index("--cache") + 1])
            self.assertEqual(output, generated / BUILD /
                             ("website-development" if development else "website"))
            self.assertEqual(cache, generated / CACHE.format("website") /
                             ("development" if development else "production"))
        else:
            self.assertEqual(Path(args[3]), generated / BUILD / "docs")
            cache = Path(args[args.index("-d") + 1])
            self.assertEqual(cache, generated / CACHE.format("docs") / "doctrees/html")
        self.assertTrue(cache.is_relative_to(generated))

    def test_default_callbacks(self):
        case, env, record, generated = self.fixture(generated="default")
        self.check_destinations(self.invoke(case, env, record, "egp-docs"), generated)
        self.check_destinations(self.invoke(case, env, record, "egp-website"), generated, website=True)

    def test_two_distinct_generated_roots(self):
        roots = []
        for _ in range(2):
            case, env, record, generated = self.fixture()
            self.check_destinations(self.invoke(case, env, record, "egp-docs"), generated)
            self.check_destinations(self.invoke(case, env, record, "egp-website"), generated, website=True)
            self.assertFalse((case / ".egp-data/build/xmake").exists())
            self.assertFalse((case / ".egp-data/cache/xmake").exists())
            roots.append(generated)
        self.assertNotEqual(*roots)

    def test_production_website(self):
        case, env, record, generated = self.fixture(development=False)
        args = self.invoke(case, env, record, "egp-website")
        self.check_destinations(args, generated, website=True, development=False)
        self.assertIn("--minify", args)

    def test_custom_docs_output_inside_selected_root(self):
        case, env, record, generated = self.fixture(docs_output="isolated/.egp-data/custom-docs")
        args = self.invoke(case, env, record, "egp-docs")
        self.assertEqual(Path(args[3]), generated / "custom-docs")

    def test_reject_workspace_output_with_override(self):
        case, env, record, _ = self.fixture(docs_output=".egp-data/incorrect-shared-output")
        self.invoke(case, env, record, "egp-docs", success=False)

    def test_reject_workspace_warning_and_doctree_paths(self):
        for flag in ("-d", "-w"):
            case, env, record, _ = self.fixture(docs_options=flag + " CASE/.egp-data/shared-output")
            self.invoke(case, env, record, "egp-docs", success=False)

    def test_reject_invalid_generated_root(self):
        case, env, record, _ = self.fixture(generated="invalid")
        self.invoke(case, env, record, "egp-docs", success=False)
        self.invoke(case, env, record, "egp-website", success=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xmake", default=shutil.which("xmake"))
    parser.add_argument("--ecosystem", type=Path, default=ROOT / "egp-tools/xmake/docs/ecosystem.lua")
    parser.add_argument("--scratch", type=Path, required=True)
    OPTIONS, remaining = parser.parse_known_args()
    if not OPTIONS.xmake or not OPTIONS.scratch.is_absolute():
        parser.error("Explicit available xmake and absolute server scratch directory required")
    OPTIONS.scratch.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[sys.argv[0]] + remaining)
