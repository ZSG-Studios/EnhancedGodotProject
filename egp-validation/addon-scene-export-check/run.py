#!/usr/bin/env python3
"""Export a project whose scene uses addon types, with the editor, and check that nothing of the scene is lost.

    run.py --editor EDITOR --template-debug TEMPLATE --template-release TEMPLATE --addons ZIP_OR_DIR --work DIR

The editor makes every export, the release one too, and it is a debug program: it loads the debug library of an
addon. With only release libraries in the project it does not know the addon's classes, the export still exits
with 0, and the behavior tree in main.tscn is gone from the exported game. This check fails on that.

ZIP_OR_DIR is the addon zip as a user extracts it (or a folder holding addons/). The project has no C#, so the
addons' .cs files are left out; no .NET package is needed. DIR must not exist. For debug and release: export
with the editor, run the game headless, then require
  - no "ERROR:" line from the import, the export or the game, and exit code 0 of each;
  - main.tscn in the project unchanged;
  - the game's folder holds the eight addon libraries of its own mode, and none of the other.
Exit 0 only when both modes pass. Last line: "ADDON SCENE EXPORT CHECK: n of 2".
"""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
FILES = ("project.godot", "main.tscn", "export_presets.cfg")
ERROR = re.compile(r"^(?:SCRIPT )?ERROR:.*", re.M)
LIBRARIES = 8  # native addons of the zip; each export ships one library of each


def run(args, log):
    done = subprocess.run([str(a) for a in args], capture_output=True, encoding="utf-8", errors="replace", timeout=900)
    text = done.stdout + done.stderr
    log.write_text(text, encoding="utf-8")
    errors = ERROR.findall(text)
    if done.returncode or errors:
        return [f"{log.stem}: exit {done.returncode}, {len(errors)} ERROR lines" + (f", first: {errors[0]}" if errors else "")]
    return []


def check(args, mode):
    work = args.work / mode
    project, game = work / "project", work / "game"
    project.mkdir(parents=True)
    game.mkdir()
    for name in FILES:
        shutil.copyfile(HERE / name, project / name)
    if args.addons.is_dir():
        shutil.copytree(args.addons / "addons", project / "addons")
    else:
        with zipfile.ZipFile(args.addons) as archive:
            archive.extractall(project, [n for n in archive.namelist() if n.startswith("addons/")])
    for source in (project / "addons").rglob("*.cs"):
        source.unlink()  # a project without C# cannot export with C# files in it
    presets = (project / "export_presets.cfg").read_text(encoding="utf-8")
    presets = presets.replace("@TEMPLATE_DEBUG@", args.template_debug.as_posix()).replace("@TEMPLATE_RELEASE@", args.template_release.as_posix())
    (project / "export_presets.cfg").write_text(presets, encoding="utf-8")

    windows = sys.platform == "win32"
    executable = game / ("game.exe" if windows else "game.x86_64")
    editor = [args.editor, "--headless", "--path", project]
    problems = run(editor + ["--import"], work / "import.log")
    problems += run(editor + [f"--export-{mode}", "Windows Desktop" if windows else "Linux", executable], work / "export.log")
    if (project / "main.tscn").read_bytes() != (HERE / "main.tscn").read_bytes():
        problems.append("main.tscn changed")
    libraries = sorted(p.name for p in game.rglob("*") if p.name.startswith(("gde-", "libgde-")) and p.suffix in (".so", ".dll"))
    if len(libraries) != LIBRARIES or any(f".template_{mode}." not in name for name in libraries):
        problems.append(f"the game needs {LIBRARIES} addon libraries, {mode} builds only; it has: {libraries or 'none'}")
    if executable.is_file():
        problems += run([executable, "--headless", "--quit-after", "120"], work / "game.log")
    else:
        problems.append("no game was exported")
    for line in problems:
        print(f"     {mode}: {line}")
    print(f"{'FAIL' if problems else 'ok  '} {mode} export: {len(libraries)} addon libraries shipped")
    return not problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("editor", "template-debug", "template-release", "addons", "work"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    for name in ("editor", "template_debug", "template_release", "addons", "work"):
        setattr(args, name, getattr(args, name).resolve())
    if args.work.exists():
        raise SystemExit(f"{args.work} exists; the check never reuses a folder")
    results = [check(args, mode) for mode in ("debug", "release")]
    print(f"ADDON SCENE EXPORT CHECK: {sum(results)} of 2")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
