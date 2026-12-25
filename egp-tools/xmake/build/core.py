"""The EGP build stages, once, for every platform. Standard library only.

A platform module (platform_linux, platform_windows) supplies only what the platform forces: names, the
compiler environment, a few flags and file names. Every path comes from the caller's settings; nothing here
names a machine, a container or a private folder.

Stages
    release, debug            cold build of one mode: native editor, SDK packages, editor bundle, base addons,
                              optional addons (Glaze, FastNoise2), bindings
    release-addons, debug-addons
                              addon pass on a finished cold build: reuse check, addons again, licence check,
                              Box3D integration test, feed aligned to the bundled packages
    templates                 the two export templates
    tests                     the engine test binary (debug)
    package                   one platform's addon zips and staged archives
    release-native-tests, debug-native-tests
                              the native test programs of the addons, built (not run) on a finished addon pass;
                              not part of "all"
    release-fbx2gltf, debug-fbx2gltf
                              Windows only (platform_windows.extra_stages): the FBX to glTF converter and its
                              writer baselines, in that mode's output root; not part of "all"
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path

import receipts
from receipts import Receipt, StepFailed

ORDER = ["release", "release-addons", "templates", "debug", "debug-addons", "tests"]
NATIVE_ADDONS = ["box2d", "box3d", "fastnoise2", "friflo_ecs", "glaze", "limboai", "litenet", "opus"]
# Memory one compile or link job may need, in GB; the job count is min(processors, memory / this).
GB_PER_JOB = {"release": 2.0, "debug": 2.5}
# The native test programs of egp-tools/xmake/validation/xmake.lua. They are not default targets.
NATIVE_TESTS = ["egp-test-box3d-integration", "egp-test-box3d-native",
                *("egp-test-box2d-" + name for name in ("body", "cast", "dynamictree", "joints", "shape",
                                                         "simulation_regression", "world")),
                "egp-test-opus"]
HEADLESS = ["--headless", "--rendering-method", "dummy", "--rendering-driver", "dummy", "--audio-driver", "Dummy"]


def mode_of(stage):
    return "debug" if stage.startswith("debug") or stage == "tests" else "release"


class Build:
    def __init__(self, settings, platform):
        self.receipts_opened = []   # every receipt a stage opens, for its warning count
        self.warnings = 0           # distinct warnings summed over the stages run by this driver
        self.s, self.p = settings, platform
        self.src = Path(settings.src)
        self.logs = Path(settings.logs)
        self.roots = {"release": Path(settings.out_release), "debug": Path(settings.out_debug)}
        self.argv = " ".join(sys.argv)

    # ---- environment and tools -------------------------------------------------------------------------

    def env(self, out, config_dir="config"):
        env = dict(os.environ)
        prepend = list(self.s.path_prepend or [])
        if self.s.dotnet_root:
            env["DOTNET_ROOT"] = self.s.dotnet_root
            prepend.insert(0, self.s.dotnet_root)
        if prepend:
            env["PATH"] = os.pathsep.join(prepend + [env.get("PATH", "")])
        env.update({
            "XMAKE_CONFIGDIR": str(out / config_dir),
            "XMAKE_GLOBALDIR": str(out / self.p.XMAKE_GLOBAL_DIR),
            "DOTNET_MULTILEVEL_LOOKUP": "0",
            "DOTNET_CLI_HOME": str(out / self.p.DOTNET_HOME_DIR),
            "NUGET_PACKAGES": str(out / "nuget"),
            # Temporary files go inside the output root, on the build's own disk: never the system volume
            # (on Windows the container's C:\ is a small system disk; the build folders are a separate data disk).
            # Made on first use (spawn), since a cold build's root must not exist at its preflight.
            "TEMP": str(out / "tmp"), "TMP": str(out / "tmp"), "TMPDIR": str(out / "tmp"),
            "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
            "DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER": "1",
            # MSBuild worker nodes must end with their build; a node that outlives it blocks the next one.
            "MSBUILDDISABLENODEREUSE": "1",
            # Build helpers written in Python must not leave __pycache__ folders in the checkout.
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        if self.s.git:
            # The engine generator reads the commit with the driver's own Git.
            env["EGP_GIT"] = str(self.s.git)
        env = self.p.process_env(env)
        return self.p.compiler_env(env, self.s)

    @staticmethod
    def tool(env):
        """Resolves a tool name on the PATH of the build environment, not on this process's own."""
        return lambda name: shutil.which(name, path=env.get("PATH")) or name

    def jobs(self, mode):
        if self.s.jobs:
            return int(self.s.jobs), "set by --jobs"
        cpus = os.cpu_count() or 1
        memory = self.p.memory_bytes()
        if not memory:
            return cpus, f"{cpus} processors, memory unknown"
        gb = memory / (1 << 30)
        count = max(1, min(cpus, int(gb / GB_PER_JOB[mode])))
        return count, f"min({cpus} processors, {gb:.0f} GB / {GB_PER_JOB[mode]} GB per {mode} job)"

    @staticmethod
    def spawn(env):
        """Makes the build's temporary folder before a tool runs in `env`; returns `env`."""
        Path(env["TMPDIR"]).mkdir(parents=True, exist_ok=True)
        return env

    def run(self, receipt, env, command, cwd=None):
        """Runs one command with its output appended to the stage log. Returns the exit code."""
        self.spawn(env)
        command = [self.tool(env)(command[0]), *map(str, command[1:])]
        receipt.note("$ " + " ".join(command))
        with receipt.log.open("ab") as log:
            return subprocess.run(command, cwd=str(cwd or self.src), env=env, stdout=log,
                                  stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode

    # -v: xmake prints every warning of its own scripts (without it, only the first and "add -v for getting more
    # warnings"); -D: every line of every compiler warning (without it, gcc output is cut after 16 lines per file).
    # Both only add to the log; the stage's warning count (run_stage) reads what they show.
    SHOW_ALL_WARNINGS = ("-v", "-D")

    def xmake_configure(self, receipt, env, out, mode, *extra):
        generated = out / ".egp-data"
        return self.run(receipt, env, ["xmake", "f", *self.SHOW_ALL_WARNINGS, "-y", "-p", self.p.NAME, "-a", self.p.ARCH, "-m", mode,
                                       *self.p.configure_flags(self.s), "-o", out / "build",
                                       "--egp_graphics=vulkan", "--egp_mono=y",
                                       f"--egp_generated_root={generated}",
                                       # NuGet: restore only from the hash-locked package cache in the checkout, never a feed.
                                       "--egp_managed_offline=y",
                                       f"--egp_managed_package_source={self.src / '.egp-data' / 'cache' / 'nuget-packages'}", *extra])

    def xmake_build(self, receipt, env, jobs, target, *flags):
        return self.run(receipt, env, ["xmake", "build", *self.SHOW_ALL_WARNINGS, *flags, f"-j{jobs}", target])

    @staticmethod
    def vendor_targets(shown):
        """The egp-engine-vendor-* targets in the deps of `xmake show -t egp-engine` output."""
        return sorted(set(re.findall(r"-> (egp-engine-vendor-[\w.+-]+)", re.sub(r"\x1b\[[0-9;]*m", "", shown))))

    @staticmethod
    def source_parts(source):
        """The engine's own C and C++ sources split by folder, as (label, [patterns relative to `source`]): each top
        folder's own files, then each of its subfolders with everything under it. thirdparty/ is left out: the vendor
        targets build it."""
        def patterns(base, files, deep):
            suffixes = sorted({f.suffix for f in files if f.suffix in (".c", ".cpp")})
            return [f"{base}/{'**' if deep else '*'}{suffix}" for suffix in suffixes]

        parts = []
        for top in sorted(p for p in source.iterdir() if p.is_dir() and p.name != "thirdparty"):
            own = patterns(top.name, [f for f in top.iterdir() if f.is_file()], False)
            if own:
                parts.append((f"{top.name}/*", own))
            for sub in sorted(p for p in top.iterdir() if p.is_dir()):
                deep = patterns(f"{top.name}/{sub.name}", [f for f in sub.rglob("*") if f.is_file()], True)
                if deep:
                    parts.append((f"{top.name}/{sub.name}/**", deep))
        return parts

    def keep_going(self, receipt, env, out, mode, jobs):
        """After a failed engine build, with --keep-going: xmake stops at its first failed job, so this builds each
        vendor library, then each part of the engine's own sources (source_parts), on its own; one run then shows
        the errors of every part. Only out-of-date objects compile. It reports, and decides nothing: the native
        step fails all the same. Returns the parts that failed."""
        shown = subprocess.run([self.tool(env)("xmake"), "show", "-t", "egp-engine"], cwd=str(self.src),
                               env=self.spawn(env), capture_output=True, text=True, errors="replace",
                               stdin=subprocess.DEVNULL)
        vendors = self.vendor_targets(shown.stdout)
        source = self.engine_bin(out, mode).parent / "source"
        relative = Path(os.path.relpath(source, self.src)).as_posix()
        parts = self.source_parts(source) if source.is_dir() else []
        failed = [name for name in vendors if self.xmake_build(receipt, env, jobs, name, "--shallow") != 0]
        for label, patterns in parts:
            files = ":".join(f"{relative}/{pattern}" for pattern in patterns)
            if self.xmake_build(receipt, env, jobs, "egp-engine", "--shallow", f"--files={files}") != 0:
                failed.append(label)
        receipt.add(f"keep-going: built {len(vendors)} vendor libraries (xmake show exit {shown.returncode}) and "
                    f"{len(parts)} parts of the engine's own sources one by one; failed: {', '.join(failed) or 'none'}")
        return failed

    # ---- layout ----------------------------------------------------------------------------------------

    def managed(self, out, mode):
        return out / ".egp-data" / "build" / "xmake" / self.p.NAME / self.p.ARCH / mode

    def engine_bin(self, out, mode, target="engine"):
        return out / "build" / self.p.NAME / self.p.ARCH / mode / target / "bin"

    def bundles(self, out, mode):
        name = self.p.editor_files(Path("."))[0].name
        editor = self.managed(out, mode) / "editor"
        return sorted(p for p in editor.rglob(name) if p.is_file() and p.parent.name == "bin") if editor.is_dir() else []

    def current_bundles(self, out, mode):
        """The editor bundles holding the native editor this root's build made, byte for byte. An incremental
        build leaves the earlier build's bundle in place (another process may have it loaded), so the bundle
        of this build is found by its editor's content, not by being the only one."""
        native = self.p.editor_files(self.engine_bin(out, mode))[0]
        if not native.is_file():
            return []
        digest = receipts.sha256(native)
        return [p for p in self.bundles(out, mode) if receipts.sha256(p) == digest]

    def build_bundle(self, out, mode):
        """The editor of the bundle the newest OK full build of this mode used: the "bundle:" line its receipt
        names, if that bundle still holds this build's editor. A receipt without the line (older driver) counts
        only when exactly one bundle holds the editor. None when neither gives one bundle."""
        current = self.current_bundles(out, mode)
        try:
            text = self.cold_receipt(mode).read_text(encoding="utf-8", errors="replace")
        except SystemExit:
            return None
        named = re.search(r"^bundle: (.+?)\s*$", text, re.M)
        if named:
            path = Path(named.group(1))
            return next((p for p in current if p.resolve() == path.resolve()), None)
        return current[0] if len(current) == 1 else None

    @staticmethod
    def reported_bundle(log):
        """The editor path in the last JSON line bundle.py printed to the stage log, or None."""
        for line in reversed(log.read_text(encoding="utf-8", errors="replace").splitlines()):
            if line.startswith('{"bundle": '):
                try:
                    return Path(json.loads(line)["editor"])
                except (ValueError, KeyError):
                    return None
        return None

    def expected_version(self):
        """What --version must print: the engine's name and the 9 character commit of its source. None when
        either cannot be read, so that no editor passes."""
        engine = self.src / "egp-engine"
        name = re.search(r'^name\s*=\s*"([^"]+)"', (engine / "version.py").read_text(encoding="utf-8"), re.M)
        head = subprocess.run([self.s.git, "-c", f"safe.directory={engine.resolve().as_posix()}", "-C", str(engine),
                               "rev-parse", "HEAD"], capture_output=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL)
        commit = head.stdout.strip()
        if not name or head.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40,64}", commit):
            return None
        return f"{name.group(1)} {commit[:9]}"

    @staticmethod
    def csharp_build(binary):
        """Whether the C# module is linked into the binary: only that module looks up this .NET host function."""
        marker = b"hostfxr_initialize_for_runtime_config"
        tail = b""
        with Path(binary).open("rb") as handle:
            while block := handle.read(1 << 20):
                if marker in tail + block:
                    return True
                tail = block[-len(marker):]
        return False

    def editor_version(self, binary, env):
        if not Path(binary).is_file():
            return ""
        try:
            self.spawn(env)
            out = subprocess.run([str(binary), *HEADLESS, "--version"], capture_output=True, encoding="utf-8", errors="replace", env=env,
                                 stdin=subprocess.DEVNULL, timeout=300).stdout
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return (out.strip().splitlines() or [""])[-1].strip()

    def version_ok(self, version, binary):
        return bool(version) and version == self.expected_version() and self.csharp_build(binary)

    # ---- receipts --------------------------------------------------------------------------------------

    def open_receipt(self, kind, title, out, mode, cold, env, jobs):
        stamp = receipts.utc_stamp()
        receipt = Receipt(self.logs / f"{kind}-{stamp}.receipt.txt", self.logs / f"{kind}-{stamp}.log")
        self.receipts_opened.append(receipt)
        count, how = jobs
        receipt.add(title,
                    f"platform: {self.p.NAME} {self.p.ARCH}   mode: {mode}   cold: {cold}",
                    f"started: {receipts.utc_iso()}   jobs: {count} ({how})",
                    f"command: {self.argv}",
                    *receipts.source_lines(self.s.git, self.src, self.s.ignore_dirty or ()),
                    "tools: " + " | ".join(self.p.tool_versions(env, self.tool(env)) + ["Python " + sys.version.split()[0]]),
                    f"output: {out}   log: {receipt.log}")
        return receipt

    def compiler_lines(self, env, out, config_dir="config"):
        """Every compiler that built something under this output root, per component, from the build's own
        records: xmake's saved configuration for the engine and addons, CMake's for each vendor build."""
        saved = receipts.xmake_toolchain(out / config_dir, self.p.NAME, self.p.ARCH)
        settings = " ".join(f"{key}={saved[key]}" for key in receipts.XMAKE_KEYS if key in saved) or "no saved setting"
        lines = ["compilers:",
                 f"    engine and addons (xmake: {settings}): {self.p.xmake_compiler(env, self.tool(env), saved)}"]
        for component, found in sorted(receipts.cmake_compilers(out).items()):
            lines.append(f"    vendor {component} (cmake): " + "; ".join(found))
        return lines

    def preflight(self, receipt, env, out):
        """Step 0 of every stage: nothing is built unless the preflight passes in the build's own environment."""
        if not self.s.preflight:
            receipt.add("preflight: none configured (--preflight)")
            return
        writes = [self.logs, *([self.s.pkg] if self.s.pkg else [])]
        # The preflight runs before a cold build's root may exist, so its temporary folder is beside the logs.
        env = self.spawn({**(env if env is not None else os.environ), **{key: str(self.logs / "tmp-preflight") for key in ("TEMP", "TMP", "TMPDIR")}})
        result = subprocess.run([sys.executable, "-B", self.s.preflight, "--platform", self.p.NAME, "--src",
                                 str(self.src), "--out", str(out), "--build-env",
                                 *[arg for folder in writes for arg in ("--write", str(folder))]], capture_output=True, encoding="utf-8", errors="replace",
                                env=env, stdin=subprocess.DEVNULL)
        receipt.add(f"preflight: {self.s.preflight} exit {result.returncode}",
                    *("    " + line for line in (result.stdout + result.stderr).splitlines()))
        if result.returncode != 0:
            # The preflight's own lines go to the stage log too, so the short errors file names what failed.
            with receipt.log.open("a", encoding="utf-8", errors="replace", newline="\n") as handle:
                handle.write(result.stdout + result.stderr)
            self.fail(receipt, "preflight")

    def fail(self, receipt, step, reason=None):
        if reason:
            receipt.note(f"{step}: {reason}")
        receipt.fail(step)
        raise StepFailed(step, receipt)

    def need(self, receipt, step, condition, reason=None):
        if not condition:
            self.fail(receipt, step, reason)

    def finish(self, receipt, env, out, mode, native, bundle):
        managed = self.managed(out, mode)
        addons = managed / "install" / "project" / "addons"
        nupkgs = bundle.parent / "GodotSharp" / "Tools" / "nupkgs"
        natives = sorted(p for p in addons.rglob("*") if p.is_file() and p.suffix in (".so", ".dll"))
        names = sorted({p.name for p in natives if p.suffix in self.p.NATIVE_LIBRARY_SUFFIXES
                        and p.parent.name == self.p.NAME and p.parent.parent.name == "bin"})
        receipt.add(f"finished: {receipts.utc_iso()}", *self.compiler_lines(env, out),
                    "addons: " + " ".join(sorted(p.name for p in addons.iterdir())),
                    "sha256:",
                    *receipts.hash_lines([native, bundle, *sorted((managed / "managed" / "feed").glob("*.nupkg"))]),
                    "bundle package copies and bundle receipt:",
                    *receipts.hash_lines([*sorted(nupkgs.glob("*.nupkg")), *sorted(Path(bundle).parent.parent.rglob("bundle-receipt.json"))]),
                    "addon binaries:",
                    *receipts.hash_lines(natives),
                    f"addon natives: {len(names)} ({', '.join(names)})",
                    "result: OK")

    # ---- the steps shared by the cold build and the addon pass ---------------------------------------

    def addon_steps(self, receipt, env, out, mode, jobs, bundle):
        addons = self.managed(out, mode) / "install" / "project" / "addons"
        receipt.step("base")
        codes = [self.xmake_configure(receipt, env, out, mode, f"--egp_editor={bundle}"),
                 self.xmake_build(receipt, env, jobs, "egp-base")]
        self.need(receipt, "base", codes == [0, 0], f"configure and build exit codes {codes}")
        self.need(receipt, "base", (addons / "gde_friflo_ecs" / "FrifloEcs.References.props").is_file()
                  and (addons / "gde_litenet" / "GodotLiteNet.References.props").is_file()
                  and (addons / "gde_friflo_ln_compat" / "managed" / "FrifloLiteNet.dll").is_file())
        receipt.ok("base")

        receipt.step("optional")
        # egp-vendor-fastnoise2 (a dependency of the addon) builds FastNoise2 for this platform from the cached,
        # pinned FastSIMD archive; nothing here fetches or builds vendor sources on its own.
        codes = [self.xmake_build(receipt, env, jobs, "egp-addon-glaze"),
                 self.xmake_build(receipt, env, jobs, "egp-addon-fastnoise2")]
        self.need(receipt, "optional", codes == [0, 0], f"glaze and fastnoise2 exit codes {codes}")
        self.need(receipt, "optional", (addons / "gde_glaze").is_dir() and (addons / "gde_fastnoise2").is_dir())
        receipt.ok("optional")

        receipt.step("bindings")
        code = self.xmake_build(receipt, env, jobs, "egp-addon-bindings")
        self.need(receipt, "bindings", code == 0, f"xmake exit {code}")
        self.need(receipt, "bindings", (addons / "gde_shared" / "csharp" / "GdeGenerated.cs").is_file())
        receipt.ok("bindings")

    # ---- stages ----------------------------------------------------------------------------------------

    def stage_full(self, mode):
        out = self.roots[mode]
        # An empty folder is accepted: an unprivileged builder may be handed one it could not create itself.
        cold = self.cold_or_incremental(out, out.exists() and (not out.is_dir() or any(out.iterdir())))
        out.mkdir(parents=True, exist_ok=True)
        env, jobs = self.env(out), self.jobs(mode)
        receipt = self.open_receipt(f"full-{mode}", "EGP full build receipt", out, mode, cold, env, jobs)
        self.note_base(receipt, cold, f"full-{mode}-*.receipt.txt", out)
        self.preflight(receipt, env, out)
        count = jobs[0]
        managed = self.managed(out, mode)
        native = self.p.editor_files(self.engine_bin(out, mode))[0]

        receipt.step("native")
        # The exit codes decide, not only the file: a build reusing an output root (--incremental) still has the
        # earlier build's editor when this one fails to compile.
        codes = [self.xmake_configure(receipt, env, out, mode), self.xmake_build(receipt, env, count, "egp-engine")]
        if codes[0] == 0 and codes[1] != 0 and self.s.keep_going:
            self.keep_going(receipt, env, out, mode, count)
        self.need(receipt, "native", codes == [0, 0], f"configure and build exit codes {codes}")
        self.need(receipt, "native", native.is_file())
        version = self.editor_version(native, env)
        self.need(receipt, "native-version", self.version_ok(version, native),
                  f"version output: {version!r}, expected {self.expected_version()!r} from a C# build")
        receipt.add(f"native version: {version}")
        receipt.ok("native")

        receipt.step("sdk")
        codes = [self.xmake_configure(receipt, env, out, mode, f"--egp_editor={native}"),
                 self.xmake_build(receipt, env, count, "egp-sdk")]
        self.need(receipt, "sdk", codes == [0, 0], f"configure and build exit codes {codes}")
        feed = managed / "managed" / "feed"
        self.need(receipt, "sdk", len(list(feed.glob("*.nupkg"))) >= 4, f"fewer than 4 packages in {feed}")
        receipt.ok("sdk")

        receipt.step("bundle")
        code = self.run(receipt, env, [sys.executable, "egp-tools/xmake/packaging/bundle.py", "--root", self.src,
                                       "--editor", native, *self.p.bundle_arguments(native.parent),
                                       "--managed-out", managed / "managed", "--platform", self.p.NAME, "--arch",
                                       self.p.ARCH, "--mode", mode, "--data-root", out / ".egp-data", "--allow-baseline"])
        self.need(receipt, "bundle", code == 0, f"bundle.py exit code {code}")
        # The bundle is the one bundle.py reports. Another bundle may hold the same editor bytes: a cached build
        # whose editor did not change still gets a new bundle when other bundle inputs did, and the earlier one stays.
        reported = self.reported_bundle(receipt.log)
        bundles = self.current_bundles(out, mode)
        reported = next((p for p in bundles if reported is not None and p.resolve() == reported.resolve()), reported)
        self.need(receipt, "bundle", reported is not None and reported in bundles,
                  f"bundle.py reported {reported}, which is not one of the {len(bundles)} bundles holding this build's editor")
        receipt.add(f"bundle: {reported}")
        receipt.ok("bundle")

        self.addon_steps(receipt, env, out, mode, count, reported)

        # The addon pass packs the SDK packages again; keep the cold ones so they can be compared later.
        keep = Path(str(receipt.path).replace(".receipt.txt", ".cold-feed"))
        keep.mkdir()
        for package in sorted(feed.glob("*.nupkg")):
            shutil.copy2(package, keep / package.name)
        receipt.add(f"cold feed copy: {keep} ({len(list(keep.iterdir()))} packages, the bytes of the feed lines below)")
        self.finish(receipt, env, out, mode, native, reported)
        return receipt.path

    def cold_or_incremental(self, out, used):
        """"yes" for a build into a new or empty root; "incremental" when --incremental lets a build reuse the
        root of an earlier one (its xmake cache and objects); otherwise a used root is refused."""
        if not used:
            return "yes"
        if not self.s.incremental:
            raise SystemExit(f"cold build refused: {out} exists and is not empty (--incremental reuses it)")
        return "incremental"

    def note_base(self, receipt, cold, pattern, out):
        """An incremental build names the receipt of the build whose cache it reuses."""
        if cold != "incremental":
            return
        earlier = [p for p in self.logs.glob(pattern) if p != receipt.path and f"output: {out}   " in p.read_text(encoding="utf-8", errors="replace")]
        base = max(earlier, key=lambda p: (p.stat().st_mtime, p.name)) if earlier else None
        receipt.add(f"incremental: reuses the cache of the earlier build in {out}; its receipt here: {base or 'none in ' + str(self.logs)}")

    def cold_receipt(self, mode):
        """The receipt of the newest full build of a mode with result OK: cold, or incremental on an earlier one."""
        out = self.roots[mode]
        found = [p for p in self.logs.glob(f"full-{mode}-*.receipt.txt") if self.is_receipt_of(p, out, cold="(?:yes|incremental)")]
        if not found:
            raise SystemExit(f"no cold {mode} receipt with result OK for {out} in {self.logs}: run stage {mode} first")
        return max(found, key=lambda p: (p.stat().st_mtime, p.name))

    @staticmethod
    def is_receipt_of(path, out, cold=None):
        text = path.read_text(encoding="utf-8", errors="replace")
        return (f"output: {out}   " in text and re.search(r"^result: OK\s*$", text, re.M) is not None
                and (cold is None or re.search(rf"   cold: {cold}\s*$", text, re.M) is not None))

    def stage_addons(self, mode):
        out = self.roots[mode]
        cold = self.cold_receipt(mode)
        native = self.p.editor_files(self.engine_bin(out, mode))[0]
        bundle = self.build_bundle(out, mode)
        if bundle is None:
            raise SystemExit(f"no editor bundle of {native} named by the {mode} build's receipt under {self.managed(out, mode) / 'editor'}")
        env, jobs = self.env(out), self.jobs(mode)
        receipt = self.open_receipt(f"full-{mode}", "EGP full build receipt", out, mode, "addons-rerun", env, jobs)
        receipt.add(f"cold receipt: {cold}")
        self.preflight(receipt, env, out)
        count = jobs[0]
        managed = self.managed(out, mode)
        addons = managed / "install" / "project" / "addons"

        receipt.step("reuse")
        recorded = receipts.recorded_hashes(cold)
        for path in (native, bundle):
            got, want = receipts.sha256(path), recorded.get(str(path).replace("\\", "/").lower())
            receipt.note(f"{'reused unchanged' if got == want else 'NOT the recorded file'}: {path} {got} (receipt {want})")
            self.need(receipt, "reuse", got == want)
        receipt.add(f"native version: {self.editor_version(native, env)}")
        receipt.ok("reuse")

        if self.s.warnings_target:
            # Optional, the same on every platform: a full rebuild of one target with warnings shown, to its own file.
            warnings = self.logs / f"warnings-{mode}-{receipt.path.name.split('.')[0].split('-', 2)[2]}.txt"
            self.xmake_configure(receipt, env, out, mode, f"--egp_editor={bundle}")
            with warnings.open("wb") as handle:
                self.spawn(env)
                subprocess.run([self.tool(env)("xmake"), "build", *self.SHOW_ALL_WARNINGS, "-r", f"-j{count}", self.s.warnings_target],
                               cwd=str(self.src), env=env, stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            receipt.add(f"warnings of {self.s.warnings_target}: {warnings}")

        self.addon_steps(receipt, env, out, mode, count, bundle)

        receipt.step("godot-cpp-license")
        for addon in NATIVE_ADDONS:
            license_file = addons / f"gde_{addon}" / "licenses" / "godot-cpp-LICENSE.md"
            self.need(receipt, "godot-cpp-license", license_file.is_file(), f"missing {license_file}")
        receipt.ok("godot-cpp-license")

        receipt.step("box3d-test")
        self.need(receipt, "box3d-test-build", self.xmake_build(receipt, env, count, "egp-test-box3d-integration") == 0)
        result = Path(str(receipt.path).replace(f"full-{mode}-", f"box3d-integration-{mode}-").replace(".receipt.txt", ".txt"))
        with result.open("wb") as handle:
            self.spawn(env)
            code = subprocess.run([self.tool(env)("xmake"), "run", "egp-test-box3d-integration"], cwd=str(self.src),
                                  env=env, stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        summary = ([line for line in result.read_text(encoding="utf-8", errors="replace").splitlines()
                    if line.startswith("Summary:")] or [""])[-1]
        receipt.add(f"box3d integration test: exit {code}  {summary}  ({result})")
        self.need(receipt, "box3d-test", code == 0 and " 0 failed" in summary)
        receipt.ok("box3d-test")

        receipt.step("align-feed")
        feed, bundled = managed / "managed" / "feed", bundle.parent / "GodotSharp" / "Tools" / "nupkgs"
        packages = sorted(bundled.glob("*.nupkg"))
        self.need(receipt, "align-feed", len(packages) >= 4, f"expected the SDK packages under {bundled}")
        for package in packages:
            target = feed / package.name
            self.need(receipt, "align-feed", target.is_file(), f"{target} is missing")
            if target.read_bytes() == package.read_bytes():
                receipt.add(f"feed equals bundle: {package.name}")
            else:
                self.need(receipt, "align-feed", receipts.package_entries(target) == receipts.package_entries(package),
                          f"feed package {target} differs in content from the bundled {package}")
                shutil.copyfile(package, target)
                receipt.add(f"feed aligned to bundle (contents identical): {package.name}")
        receipt.ok("align-feed")

        self.finish(receipt, env, out, mode, native, bundle)
        return receipt.path

    def stage_templates(self):
        out = self.roots["release"]
        existing = list((out / "build" / self.p.NAME / self.p.ARCH).glob("*/engine-template-*"))
        cold = self.cold_or_incremental(out, bool(existing))
        out.mkdir(parents=True, exist_ok=True)
        env, jobs = self.env(out, "config-tpl"), self.jobs("release")
        receipt = self.open_receipt("templates", "EGP export templates receipt", out, "debug and release", cold, env, jobs)
        self.note_base(receipt, cold, "templates-*.receipt.txt", out)
        self.preflight(receipt, env, out)
        bad = False
        for target, mode in (("template_debug", "debug"), ("template_release", "release")):
            receipt.step(f"configure {target} {mode}")
            configured = self.xmake_configure(receipt, env, out, mode, f"--egp_engine_target={target}")
            code = self.xmake_build(receipt, env, jobs[0], "egp-engine") if configured == 0 else configured
            receipt.note(f"== exit {code} {target} {receipts.utc_clock()}")
            binary = self.p.editor_files(self.engine_bin(out, mode, "engine-" + target.replace("_", "-")))[0]
            version = self.editor_version(binary, env)
            good = code == 0 and self.version_ok(version, binary)
            bad = bad or not good
            receipt.add(f"{target}: {'ok' if good else 'FAILED'}  xmake exit {code}  version '{version}'  {receipts.utc_clock()}")
            if binary.is_file():
                receipt.add(*receipts.hash_lines([binary]))
        receipt.add(f"finished: {receipts.utc_iso()}", *self.compiler_lines(env, out, "config-tpl"),
                    "result: FAILED" if bad else "result: OK")
        if bad:
            raise StepFailed("templates", receipt)
        return receipt.path

    def stage_tests(self):
        out = self.roots["debug"]
        out.mkdir(parents=True, exist_ok=True)
        env, jobs = self.env(out, "config-tests"), self.jobs("debug")
        receipt = self.open_receipt("engine-tests", "EGP engine test binary receipt", out, "debug", "no", env, jobs)
        self.preflight(receipt, env, out)
        receipt.step("configure")
        self.need(receipt, "configure", self.xmake_configure(receipt, env, out, "debug", "--egp_engine_tests=y") == 0)
        # xmake f can exit 0 after a script error in the configure step; the build would then lack the test target.
        self.need(receipt, "configure", "Traceback" not in receipt.log.read_text(encoding="utf-8", errors="replace"),
                  "a Python traceback in the configure output")
        receipt.step("build")
        code = self.xmake_build(receipt, env, jobs[0], "egp-engine")
        binaries = self.p.test_binaries(out / "build" / self.p.NAME / self.p.ARCH / "debug")
        self.need(receipt, "build", code == 0 and bool(binaries), f"xmake exit {code}, test binaries {binaries}")
        tree = binaries[0].parent.parent
        self.p.link_test_data(tree)
        if not (tree / "tests" / "data").exists():
            receipt.add(f"WARNING: test data not found beside {binaries[0].parent}")
        layer = self.present_test_layer(receipt, env, out)
        receipt.add(f"finished: {receipts.utc_iso()}", *self.compiler_lines(env, out, "config-tests"),
                    "sha256:", *receipts.hash_lines([*binaries, *layer]), "result: OK")
        return receipt.path

    def present_test_layer(self, receipt, env, out):
        """The test-only Vulkan layer the present gates load (egp-validation/vulkan-present-test-layer), built with
        the engine's warnings as errors into a new folder of its own, so a gate reading an earlier one is never
        written over. Returns its two files."""
        receipt.step("present-test-layer")
        stamp = receipts.utc_stamp()
        folder, scratch = out / "test-layer" / stamp, out / "tmp" / f"test-layer-{stamp}"
        source = self.src / "egp-validation" / "vulkan-present-test-layer"
        code = self.run(receipt, env, [sys.executable, "-B", source / "build.py", "--compiler", self.p.TEST_LAYER_COMPILER,
                                       "--vulkan-include", self.src / "egp-engine" / "thirdparty" / "vulkan" / "include",
                                       "--output", folder, "--scratch", scratch], cwd=source)
        text = receipt.log.read_text(encoding="utf-8", errors="replace")
        verdict = [line for line in text.splitlines() if line.startswith("EGP_VK_PRESENT_TEST_LAYER BUILD")][-1:]
        receipt.add(f"present test layer: {verdict[0] if verdict else 'no result line'}", f"present test layer folder: {folder}")
        files = sorted(p for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []
        self.need(receipt, "present-test-layer", code == 0 and bool(verdict) and " BUILD PASS " in verdict[0] + " "
                  and len(files) == 2, f"exit {code}, {verdict}, files {files}")
        receipt.ok("present-test-layer")
        return files

    def stage_native_tests(self, mode):
        """Builds every native test program with the configuration of the addon pass. Every target is tried,
        so one that does not build does not hide the others; the stage passes only when all were built."""
        out = self.roots[mode]
        bundle = self.build_bundle(out, mode)
        if bundle is None:
            raise SystemExit(f"native tests need the finished {mode} build: no editor bundle named by its receipt under {out}")
        env, jobs = self.env(out), self.jobs(mode)
        receipt = self.open_receipt(f"native-tests-{mode}", "EGP native test programs receipt", out, mode, "no", env, jobs)
        self.preflight(receipt, env, out)
        receipt.step("configure")
        self.need(receipt, "configure", self.xmake_configure(receipt, env, out, mode, f"--egp_editor={bundle}") == 0)
        # The validation targets build under the configured generated root (--egp_generated_root=<out>/.egp-data),
        # never in the source checkout, so two runs in one checkout cannot share or overwrite them.
        folders = [out / ".egp-data" / "build" / "xmake" / self.p.NAME / self.p.ARCH / mode / "validation"]
        built, bad = [], []
        for target in NATIVE_TESTS:
            receipt.step(target)
            code = self.xmake_build(receipt, env, jobs[0], target)
            found = [p for folder in folders for p in (folder / target, folder / (target + ".exe")) if p.is_file()]
            good = code == 0 and len(found) == 1
            receipt.add(f"{target}: {'ok' if good else 'FAILED'}  xmake exit {code}  "
                        f"{found[0] if len(found) == 1 else f'{len(found)} files found'}  {receipts.utc_clock()}")
            (built if good else bad).append(found[0] if good else target)
        receipt.add(f"finished: {receipts.utc_iso()}", *self.compiler_lines(env, out),
                    f"built: {len(built)} of {len(NATIVE_TESTS)} (xmake build -j{jobs[0]} <target>, one call per target; none is run here)",
                    "sha256:", *receipts.hash_lines(built))
        if bad:
            receipt.add(f"result: FAILED ({', '.join(bad)})")
            raise StepFailed(bad[0], receipt)
        receipt.add("result: OK")
        return receipt.path

    FBX2GLTF = "egp-tools/fbx2gltf"
    FBX2GLTF_TARGETS = ("egp-fbx2gltf", "egp-fbx-writer-baselines")

    def fbx2gltf_missing(self, cache):
        """The archives of egp-tools/fbx2gltf/dependencies.json that are not in `cache` with their pinned sha256."""
        rows = json.loads((Path(self.src) / self.FBX2GLTF / "dependencies.json").read_text(encoding="utf-8"))["dependencies"]
        return [row["archive"] for row in rows
                if not (cache / row["archive"]).is_file() or receipts.sha256(cache / row["archive"]) != row["sha256"]], len(rows)

    def stage_fbx2gltf(self, mode):
        """The FBX to glTF converter and its writer baselines (Windows only), built in this mode's output root
        from the pinned archives of their dependencies; nothing is downloaded, so a missing archive fails the
        stage. Its own xmake project and xmake folders, beside the engine's."""
        out = self.roots[mode]
        if not out.is_dir():
            raise SystemExit(f"fbx2gltf builds in the {mode} output root, which does not exist: {out}")
        env, jobs = self.env(out, config_dir="fc"), self.jobs(mode)
        env["XMAKE_GLOBALDIR"] = str(out / "fg")
        receipt = self.open_receipt(f"fbx2gltf-{mode}", "EGP fbx2gltf receipt", out, mode, "no", env, jobs)
        self.preflight(receipt, env, out)
        data = out / ".egp-data"
        cache = Path(self.s.fbx2gltf_cache) if self.s.fbx2gltf_cache else data / "cache" / "fbx2gltf"

        receipt.step("dependencies")
        missing, total = self.fbx2gltf_missing(cache)
        self.need(receipt, "dependencies", not missing,
                  f"archives missing in {cache} or not of their pinned sha256 (nothing is downloaded): {', '.join(missing)}")
        receipt.add(f"dependency archives: {total} in {cache}, each of its pinned sha256")
        receipt.ok("dependencies")

        receipt.step("configure")
        code = self.run(receipt, env, ["xmake", "f", *self.SHOW_ALL_WARNINGS, "-y", "-P", self.FBX2GLTF, "-p", self.p.NAME,
                                       "-a", self.p.ARCH, "-m", mode, f"--egp_generated_root={data}",
                                       f"--egp_fbx_dependency_cache={cache}"])
        self.need(receipt, "configure", code == 0, f"xmake configure exit {code}")
        receipt.ok("configure")

        built = []
        for target in self.FBX2GLTF_TARGETS:
            receipt.step(target)
            code = self.xmake_build(receipt, env, jobs[0], target, "-P", self.FBX2GLTF)
            found = [p for p in (data / "build").rglob(target + ".exe") if mode in p.parts]
            self.need(receipt, target, code == 0 and len(found) == 1, f"xmake exit {code}, {len(found)} {target}.exe found")
            receipt.add(f"{target}: xmake exit 0  {found[0]}")
            built.append(found[0])
            receipt.ok(target)
        receipt.add(f"finished: {receipts.utc_iso()}", *self.compiler_lines(env, out, "fc"), "sha256:", *receipts.hash_lines(built),
                    "result: OK")
        return receipt.path

    def stage_package(self):
        if not (self.s.pkg and self.s.release_version):
            raise SystemExit("package needs --pkg and --release-version")
        inputs = {}
        for mode in ("release", "debug"):
            found = [p for p in self.logs.glob(f"full-{mode}-*.receipt.txt")
                     if self.is_receipt_of(p, self.roots[mode], cold="addons-rerun")]
            if not found:
                raise SystemExit(f"package needs the {mode} addon-pass receipt: run stage {mode}-addons first")
            inputs[mode] = max(found, key=lambda p: (p.stat().st_mtime, p.name))
        found = [p for p in self.logs.glob("templates-*.receipt.txt") if self.is_receipt_of(p, self.roots["release"])]
        if not found:
            raise SystemExit("package needs the templates receipt: run stage templates first")
        inputs["templates"] = max(found, key=lambda p: (p.stat().st_mtime, p.name))

        work = Path(self.s.pkg) / f"{self.s.name}-{receipts.utc_stamp()}"
        (work / "addons").mkdir(parents=True)  # a new folder every run; an existing one is an error
        env = self.env(self.roots["release"])
        receipt = Receipt(self.logs / f"package-{work.name}.receipt.txt", self.logs / f"package-{work.name}.log")
        self.receipts_opened.append(receipt)
        receipt.add("EGP packaging receipt (one platform: addon zip and staged archives)",
                    f"platform: {self.p.NAME} {self.p.ARCH}   written: {receipts.utc_iso()}",
                    f"command: {self.argv}",
                    *receipts.source_lines(self.s.git, self.src, self.s.ignore_dirty or ()),
                    *(f"inputs: {kind} receipt {path}" for kind, path in inputs.items()),
                    f"output: {work}   log: {receipt.log}")
        addon_zip = work / "addons" / f"EGP-{self.s.release_version}-addons-{self.p.NAME}-x86_64.zip"
        receipt.step("package-addons")
        # package_addons.py wants one flat folder of packages; the build keeps the restored third-party
        # packages in NuGet cache layout, so they are collected here. The release build's copy of a name wins,
        # and a freshly built package wins over a cached one.
        flat = work / "feed"
        flat.mkdir()
        prefixes = {}
        for mode in ("release", "debug"):
            managed = self.managed(self.roots[mode], mode)
            prefixes[mode] = managed / "install" / "project"
            for package in [*sorted((managed / "managed" / "feed").glob("*.nupkg")),
                            *sorted((managed / "managed" / "consumer-packages").rglob("*.nupkg"))]:
                if not (flat / package.name).exists():
                    shutil.copy2(package, flat / package.name)
        self.spawn(env)
        result = subprocess.run([sys.executable, str(self.src / "egp-tools/xmake/packaging/package_addons.py"),
                                 "--prefix-release", str(prefixes["release"]), "--prefix-debug", str(prefixes["debug"]),
                                 "--feed", str(flat), "--platform", self.p.NAME, "--expect-natives", str(len(NATIVE_ADDONS)),
                                 "--out", str(addon_zip)],
                                capture_output=True, encoding="utf-8", errors="replace", env=env, stdin=subprocess.DEVNULL)
        (work / "addons" / "package.json").write_text(result.stdout, encoding="utf-8")
        receipt.note(result.stderr)
        self.need(receipt, "package-addons", result.returncode == 0)
        receipt.ok("package-addons")
        receipt.step("stage-platform")
        code = self.run(receipt, env, [sys.executable, self.release_tools() / "stage_build.py", "platform",
                                       "--platform", self.p.NAME,
                                       "--full-receipt", f"release={inputs['release']}",
                                       "--full-receipt", f"debug={inputs['debug']}",
                                       "--templates-receipt", inputs["templates"],
                                       "--addon-zip", addon_zip,
                                       "--stage", work / "stage", "--meta", work / "meta",
                                       "--engine-source", self.src / "egp-engine", "--git", self.s.git])
        self.need(receipt, "stage-platform", code == 0)
        receipt.ok("stage-platform")

        # One file carries this platform's part to the release-set stage: the staged assets, the meta folder, the
        # receipts they rest on, the cold build's bundle receipt and package feed (for the payload check). Its
        # sha256 is written beside it and checked where it is read.
        receipt.step("transport")
        release = self.managed(self.roots["release"], "release")
        current = self.build_bundle(self.roots["release"], "release")
        bundles = sorted(current.parent.parent.rglob("bundle-receipt.json")) if current is not None else []
        self.need(receipt, "transport", len(bundles) == 1, f"expected one release bundle receipt, found {bundles}")
        carried = {"receipts/cold-release.receipt.txt": self.cold_receipt("release"),
                   "receipts/templates.receipt.txt": inputs["templates"],
                   "receipts/addons-release.receipt.txt": inputs["release"],
                   "receipts/addons-debug.receipt.txt": inputs["debug"],
                   "receipts/bundle-receipt.json": bundles[0],
                   **{"feed/" + p.name: p for p in sorted((release / "managed" / "feed").glob("*.nupkg"))}}
        tar = Path(f"{work}.tar")
        receipts.write_transport(tar, work, ("stage", "meta"), carried)
        receipt.add(f"transport: {tar} {receipts.sha256(tar)}")
        receipt.ok("transport")
        files = sorted(p for folder in ("stage", "addons", "meta") for p in (work / folder).rglob("*") if p.is_file())
        receipt.add(f"finished: {receipts.utc_iso()}", "sha256:", *receipts.hash_lines([*files, tar]), "result: OK")
        return receipt.path

    def release_tools(self):
        """The release scripts (stage_build.py and its checks): --release-tools, else the copy in the source."""
        return Path(self.s.release_tools) if self.s.release_tools else self.src / "egp-tools" / "xmake" / "release"

    def stage_release_set(self):
        """The eight-asset release set from both platforms' package transport files: release_stage.py (combine,
        notices, seal, SHA256SUMS, check_stage, provenance and payload checks) with the unpacked parts."""
        if not (self.s.pkg and self.s.peer_package and self.s.private_patterns):
            raise SystemExit("release-set needs --pkg, --peer-package and --private-patterns")
        found = [p for p in self.logs.glob("package-*.receipt.txt")
                 if re.search(r"^result: OK\s*$", p.read_text(encoding="utf-8", errors="replace"), re.M)]
        if not found:
            raise SystemExit(f"release-set needs this platform's package with result OK in {self.logs}: run stage package first")
        own_receipt = max(found, key=lambda p: (p.stat().st_mtime, p.name))
        line = re.search(r"^transport: (.+) [0-9a-f]{64}$", own_receipt.read_text(encoding="utf-8"), re.M)
        if not line:
            raise SystemExit(f"{own_receipt} names no transport file: package it again with this driver")
        transports = {self.p.NAME: Path(line.group(1)), ("windows" if self.p.NAME == "linux" else "linux"): Path(self.s.peer_package)}
        text = (self.src / "egp-engine" / "version.py").read_text(encoding="utf-8")
        version = ".".join(re.search(rf'^{key}\s*=\s*"?(\w+)"?', text, re.M).group(1) for key in ("major", "minor", "status"))

        work = Path(self.s.pkg) / f"{self.s.name}-release-set-{receipts.utc_stamp()}"
        work.mkdir(parents=True)  # a new folder every run
        env = self.env(self.roots["release"])
        receipt = Receipt(self.logs / f"release-set-{work.name}.receipt.txt", self.logs / f"release-set-{work.name}.log")
        self.receipts_opened.append(receipt)
        receipt.add("EGP release set receipt (both platforms: eight assets, notices, SHA256SUMS, provenance)",
                    f"written: {receipts.utc_iso()}   command: {self.argv}",
                    *receipts.source_lines(self.s.git, self.src, self.s.ignore_dirty or ()),
                    f"inputs: own package receipt {own_receipt}",
                    *(f"inputs: {name} transport {path}" for name, path in sorted(transports.items())),
                    f"output: {work}   log: {receipt.log}")

        parts = {}
        for name, tar in sorted(transports.items()):
            receipt.step(f"transport-{name}")
            try:
                members = receipts.read_transport(tar, work / name)
            except ValueError as refusal:
                receipt.note(str(refusal))
                self.need(receipt, f"transport-{name}", False, str(refusal))
            receipt.add(f"{name} transport: {receipts.sha256(tar)} equal to its .sha256.txt, {len(members)} files")
            parts[name] = work / name
            receipt.ok(f"transport-{name}")

        receipt.step("release-stage")
        tools = self.release_tools()
        def each(flag, path):
            return [arg for name, part in sorted(parts.items()) for arg in (f"--{flag}", f"{name}={part / path}")]
        code = self.run(receipt, env, [sys.executable, "-B", tools / "release_stage.py", "--tools", tools, "--src", self.src,
                                       "--out", work / "set", *each("platform-stage", "stage"), *each("platform-meta", "meta"),
                                       *each("cold-receipt", "receipts/cold-release.receipt.txt"),
                                       *each("templates-receipt", "receipts/templates.receipt.txt"),
                                       *each("bundle-receipt", "receipts/bundle-receipt.json"), *each("cold-feed", "feed"),
                                       "--templates-version", f"{version}.mono", "--private-patterns", self.s.private_patterns])
        staged = work / "set" / "release-stage.receipt.txt"
        if staged.is_file():
            receipt.add("release_stage.py receipt:", *("    " + l for l in staged.read_text(encoding="utf-8").splitlines()))
        self.need(receipt, "release-stage", code == 0)
        receipt.ok("release-stage")
        receipt.add(f"finished: {receipts.utc_iso()}", f"release set: {work / 'set' / 'stage'}", "result: OK")
        return receipt.path

    def stage(self, name):
        if name in ("release", "debug"):
            return self.stage_full(name)
        if name.endswith("-addons"):
            return self.stage_addons(mode_of(name))
        if name == "templates":
            return self.stage_templates()
        if name == "tests":
            return self.stage_tests()
        if name == "package":
            return self.stage_package()
        if name == "release-set":
            return self.stage_release_set()
        if name.endswith("-native-tests"):
            return self.stage_native_tests(mode_of(name))
        extra = self.p.extra_stages().get(name)
        if extra:
            return extra(self)
        raise SystemExit(f"unknown stage {name}")


def run_stage(build, name, summary):
    """Runs one stage and appends its marker lines to the summary. Returns 0 or 1."""
    start = time.time()
    label = name.upper().replace("-", " ")

    def say(line):
        with summary.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")

    say(f"== {name}: started {receipts.utc_clock()}")
    marker = f"STAGE {label} INTERRUPTED (the driver was stopped before the stage returned)"
    opened = len(build.receipts_opened)
    tool_logs = receipts.inner_logs(build.roots.values())
    try:
        proof = build.stage(name)
        marker = f"STAGE {label} DONE {proof}"
        return 0
    except StepFailed as failure:
        step, receipt = failure.args
        marker = f"STAGE {label} FAILED at {step}: {receipt.log} (errors: {receipts.write_errors(receipt.log)})"
        return 1
    except SystemExit as refusal:
        marker = f"STAGE {label} FAILED not started: {refusal}"
        return 1
    except Exception:
        # A fault of the driver itself: keep the traceback, since a detached run has no console to show it.
        fault = summary.parent / f"driver-error-{receipts.utc_stamp()}.txt"
        fault.write_text(traceback.format_exc(), encoding="utf-8")
        marker = f"STAGE {label} FAILED driver error: {fault}"
        return 1
    finally:  # also when the driver is interrupted: the summary never ends on a bare start line
        say(f"== ended after {int(time.time() - start)} s {receipts.utc_clock()}")
        roots = [build.src, *build.roots.values(), Path.home()]
        stage_logs = [receipt.log for receipt in build.receipts_opened[opened:] if receipt.log.is_file()]
        for log in stage_logs:
            count, listing = receipts.write_warnings(log, roots)
            build.warnings += count
            say(f"WARNINGS {label} {count} distinct: {listing}")
        # The C# builds and the glue generation write their own logs inside the output roots; their warnings
        # count too, or a build with C# warnings would pass --warnings enforce.
        inner = sorted(path for path, seen in receipts.inner_logs(build.roots.values()).items() if tool_logs.get(path) != seen)
        if inner:
            anchor = stage_logs[-1] if stage_logs else summary.parent / f"{name}-{receipts.utc_stamp()}.log"
            count, listing = receipts.write_inner_warnings(anchor, inner, roots)
            build.warnings += count
            say(f"WARNINGS {label} TOOL LOGS {count} distinct in {len(inner)} logs: {listing}")
        say(marker)


def close_open_stage(summary):
    """A driver killed outright (SIGKILL, taskkill /F) cannot write its own marker. The next run of the driver
    with the same summary writes it: the last stage that started and has no STAGE line is marked INTERRUPTED."""
    if not summary.is_file():
        return None
    open_stage = None
    for line in summary.read_text(encoding="utf-8", errors="replace").splitlines():
        started = re.match(r"== (\S+): started", line)
        if started:
            open_stage = started.group(1)
        elif line.startswith("STAGE "):
            open_stage = None
    if open_stage:
        with summary.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(f"STAGE {open_stage.upper().replace('-', ' ')} INTERRUPTED (found open at "
                         f"{receipts.utc_clock()}: the driver was stopped before the stage returned)\n")
    return open_stage
