#!/usr/bin/env python3
"""One entry point for every EGP build stage, the same on Linux and Windows.

    python -B egp-tools/xmake/build/egp_build.py <stage> [options]
    python -B egp-tools/xmake/build/egp_build.py <stage> @my-machine.args     (options read from a file, one per line)

Stages: release, release-addons, templates, debug, debug-addons, tests, package, release-set,
release-native-tests, debug-native-tests, and "all" (the first six in that order, stopping at the first failure;
--from <stage> starts the sequence there). "package" stages one platform and writes its transport file
(<package folder>.tar and .tar.sha256.txt); "release-set", run once on one platform after both packages, takes
the other platform's transport file (--peer-package) and runs egp-tools/xmake/release/release_stage.py on both
parts: the eight-asset set with its notices, SHA256SUMS, provenance and every check of the set.

Every path is an option, so this file names no machine. A stage prints nothing that has to be captured. It
appends to the summary file:
    == <stage>: started <UTC time>
    == ended after <S> s <UTC time>
    WARNINGS <NAME> <n> distinct: <log>.warnings.txt                     (one per log the stage wrote)
    WARNINGS <NAME> TOOL LOGS <n> distinct in <k> logs: <file>           (C# and glue logs in the output roots)
    STAGE <NAME> DONE <receipt>      or      STAGE <NAME> FAILED ...      or      STAGE <NAME> INTERRUPTED ...
    BUILD OK <UTC time> WARNINGS <n> or      BUILD FAILED: <stage>          (stage "all" only)
                                     or      BUILD FAILED: WARNINGS <n>     (--warnings enforce and n > 0)
    BUILD INTERRUPTED: <stage>                                              (stopped by a signal)
When a stage fails, the first distinct error lines of its log are written to <log>.errors.txt. A stage the
previous driver left open (killed outright) is marked INTERRUPTED when the driver next starts on the summary.
Standard library only.
"""
import argparse
import os
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'validation'))
import job_storage  # noqa: E402
import core  # noqa: E402
import receipts  # noqa: E402


def platform_module(name):
    if name == "windows":
        import platform_windows
        return platform_windows
    import platform_linux
    return platform_linux


class Interrupted(BaseException):
    """Raised in the driver when it is asked to stop, so the running stage still writes its markers."""


def stop_on_signals():
    def stop(number, _frame):
        raise Interrupted(signal.Signals(number).name)
    # SIGTERM: kill, systemd, nerdctl stop; SIGHUP: the session ended; SIGBREAK: Ctrl-Break or a console close on
    # Windows. "taskkill /F" and SIGKILL cannot be caught: close_open_stage marks those at the next start.
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                fromfile_prefix_chars="@")
    p.add_argument("stage", choices=[*core.ORDER, "package", "release-set", "release-native-tests", "debug-native-tests",
                                         "release-fbx2gltf", "debug-fbx2gltf", "all"])
    p.add_argument("--platform", choices=["linux", "windows"], default="windows" if os.name == "nt" else "linux")
    p.add_argument("--name", required=True, help="label of this build, used in the summary and package folder names")
    p.add_argument("--src", required=True, help="the EnhancedGodotProject checkout")
    p.add_argument("--out-release", required=True, help="output root of the release build (must not exist for a cold build)")
    p.add_argument("--out-debug", required=True, help="output root of the debug build")
    p.add_argument("--logs", required=True, help="folder for logs, receipts and the summary")
    p.add_argument("--summary", help="summary file (default <logs>/build-<name>.summary.txt)")
    p.add_argument("--from", dest="first", choices=core.ORDER, help='with "all": the stage to start at')
    p.add_argument("--jobs", type=int, help="job count; default min(processors, memory / GB per job)")
    p.add_argument("--git", default="git")
    p.add_argument("--dotnet-root", help="folder of the pinned .NET SDK; put first on PATH")
    p.add_argument("--path-prepend", action="append", help="tool folder to put on PATH (repeatable)")
    p.add_argument("--vcvars", help="windows: path of vcvars64.bat")
    p.add_argument("--preflight", help="preflight script run as step 0 of every stage")
    p.add_argument("--ignore-dirty", action="append", help="path fragment left out of the dirty-file list (repeatable)")
    p.add_argument("--warnings-target", help="addon pass: also rebuild this target with warnings shown, to its own file")
    p.add_argument("--pkg", help="package: parent folder for the package output")
    p.add_argument("--release-tools", help="package, release-set: folder of stage_build.py and its checks "
                                           "(default egp-tools/xmake/release in --src)")
    p.add_argument("--private-patterns", help="release-set: file of the private names no asset may carry (kept outside source)")
    p.add_argument("--peer-package", help="release-set: the other platform's package transport file (<name>.tar, "
                                          "with <name>.tar.sha256.txt beside it)")
    p.add_argument("--release-version", help="package: version in the asset names, e.g. 0.1.0")
    p.add_argument("--incremental", action="store_true",
                   help="release, debug, templates: build into an output root an earlier build used, reusing its xmake "
                        "cache and objects (receipt: cold: incremental, and the receipt it builds on); without it a used "
                        "root is refused")
    p.add_argument("--fbx2gltf-cache", help="release-fbx2gltf, debug-fbx2gltf (Windows): read-only folder of the pinned "
                                             "archives of egp-tools/fbx2gltf/dependencies.json (default <out>/.egp-data/cache/fbx2gltf)")
    p.add_argument("--keep-going", action="store_true",
                   help="release, debug: when the engine fails to compile, build each vendor library and each part of "
                        "the engine's own sources on its own, so one run shows every part's errors; the stage still fails")
    p.add_argument("--warnings", choices=["report", "enforce"], default="report",
                   help="report: count distinct warnings per stage and in the end line; "
                        "enforce: also fail the build when any warning is left")
    return p


def main(argv=None):
    settings = parser().parse_args(argv)
    platform = platform_module(settings.platform)
    limit = platform.MAX_OUTPUT_ROOT_LENGTH
    for root in (settings.out_release, settings.out_debug):
        if limit and len(root) > limit:
            raise SystemExit(f"output root {root} is longer than {limit} characters; vendor builds overflow the path limit")
    logs = Path(settings.logs)
    logs.mkdir(parents=True, exist_ok=True)
    with job_storage.workflow(logs) as storage_owner:
        summary = Path(settings.summary) if settings.summary else logs / f"build-{settings.name}.summary.txt"
        build = core.Build(settings, platform)

        def say(line):
            with summary.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")

        core.close_open_stage(summary)
        stop_on_signals()
        say(f"BUILD {platform.NAME} {settings.name} stage {settings.stage} started {receipts.utc_iso()}")
        stages = [settings.stage] if settings.stage != "all" else core.ORDER[core.ORDER.index(settings.first) if settings.first else 0:]
        try:
            for stage in stages:
                if core.run_stage(build, stage, summary) != 0:
                    say(f"BUILD FAILED: {stage}")
                    return 1
        except (Interrupted, KeyboardInterrupt) as stop:
            say(f"BUILD INTERRUPTED: {stage} ({type(stop).__name__} {stop})")
            return 130
        if settings.warnings == "enforce" and build.warnings:
            say(f"BUILD FAILED: WARNINGS {build.warnings} (distinct, summed over the stages; see the WARNINGS lines)")
            return 1
        if settings.stage == "all":
            say(f"BUILD OK {receipts.utc_iso()} WARNINGS {build.warnings}")
        storage_owner.complete(0)
        return 0


if __name__ == "__main__":
    sys.exit(main())
