"""Strict-SSH orchestration for an explicitly handed-off isolated Windows tree.

No listener, global installation, vendor mutation, or chat dispatch. Each invocation
retains command/stdout/stderr/exit receipts under the owning workspace .egp-data.
"""
import argparse
import ast
import base64
import hashlib
import json
import os
import re
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import time
import urllib.request
import zipfile

sys.dont_write_bytecode = True
from snapshot import source_plan, capture, allowed_target

VERSION = "3.1.3"
WINDOWS_ASSET = "xmake-bundle-v3.1.3.win64.exe"
WINDOWS_SHA256 = "f8171a7132e9a7f6bf00e587fc6709266b179d3ada80a5c23a6731eee1af6974"


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def ssh_host(value):
    """Accept an explicit SSH-config alias/DNS name, never options or shell text."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("SSH host must be an alias/DNS name without options or shell syntax")
    return value


def scheduler_jobs(value):
    """Keep explicit integer jobs while accepting automatic native-host capacity."""
    if value == "auto":
        return value
    try:
        jobs = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("jobs must be auto or an integer in 1..32") from None
    if not 1 <= jobs <= 32:
        raise argparse.ArgumentTypeError("jobs must be auto or an integer in 1..32")
    return jobs


class Remote:
    def __init__(self, args):
        self.args = args
        self.owner = getattr(args, "owner", None) or "EGP-WORKER-7"
        self.ssh_host = ssh_host(args.ssh_host)
        self.ssh_config = args.ssh_config.expanduser()
        self.root = args.root.resolve()
        remote = PureWindowsPath(args.remote_workspace)
        if not remote.is_absolute() or len(remote.parts) < 2 or ".." in remote.parts or str(remote).startswith("\\\\"):
            raise ValueError("An explicit isolated Windows workspace below a drive root is required")
        self.remote = str(remote)
        self.data = self.remote + "\\.egp-data"
        output_root = PureWindowsPath(args.output_root or self.remote)
        if not output_root.is_absolute() or len(output_root.parts) < 2 or ".." in output_root.parts:
            raise ValueError("Isolated output root required")
        self.output_data = str(output_root / ".egp-data")
        self.tool = self.data + "\\cache\\xmake\\tool\\" + WINDOWS_ASSET
        self.run = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + str(os.getpid())
        self.logs = self.root / ".egp-data/logs/xmake-migration/EGP-WORKER-7" / self.run
        self.logs.mkdir(parents=True)
        self.receipts = []

    def invoke(self, argv, label, timeout=None):
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        row = dict(command=argv, exit=result.returncode, stdout=result.stdout, stderr=result.stderr)
        self.receipts.append(row)
        (self.logs / (label + ".json")).write_text(json.dumps(row, indent=2) + "\n")
        if result.returncode:
            raise RuntimeError(f"{label} exit {result.returncode}; see {self.logs}")
        return result.stdout

    def ps(self, script, label, timeout=None):
        encoded = base64.b64encode(("$ErrorActionPreference='Stop';\n" + script).encode("utf-16le")).decode()
        return self.invoke(["ssh", "-F", str(self.ssh_config), "-o", "BatchMode=yes",
                            "-o", "StrictHostKeyChecking=yes", self.ssh_host,
                            "powershell -NoProfile -NonInteractive -EncodedCommand " + encoded], label, timeout)

    def transfer(self, source, destination, label):
        # Capture transfer inputs once too; never hash a second read of live bytes.
        folder = self.logs / "transfers"
        folder.mkdir(exist_ok=True)
        frozen = folder / (label + "-" + source.name)
        data = source.read_bytes()
        with frozen.open("xb") as out:
            out.write(data)
        frozen.chmod(0o444)
        expected = hashlib.sha256(data).hexdigest()
        self.ps("New-Item -ItemType Directory -Force -Path " + quote(str(PureWindowsPath(destination).parent)) + " | Out-Null", label + "-mkdir")
        self.invoke(["scp", "-F", str(self.ssh_config), "-o", "BatchMode=yes",
                     "-o", "StrictHostKeyChecking=yes", str(frozen), self.ssh_host + ":" + destination.replace("\\", "/")], label + "-scp")
        self.ps("if ((Get-FileHash -Algorithm SHA256 -LiteralPath " + quote(destination) + ").Hash.ToLowerInvariant() -ne " + quote(expected) + ") {throw 'Transfer SHA256 mismatch'}", label + "-verify")
        (self.logs / (label + "-input.json")).write_text(json.dumps(dict(source=str(source), captured=str(frozen), destination=destination, sha256=expected, bytes=len(data)), indent=2) + "\n")

    def inventory(self):
        return self.ps("Get-Volume | Select DriveLetter,FileSystem,SizeRemaining | ConvertTo-Json; "
                       "Get-CimInstance Win32_Process | Where-Object {$_.Name -match '^(xmake|cl|link|scons)'} | Select ProcessId,Name,CommandLine | ConvertTo-Json", "inventory")

    def bootstrap(self):
        # Exact release asset; no global package manager or installer.
        local = self.root / ".egp-data/cache/xmake/tool" / WINDOWS_ASSET
        if not local.exists():
            with urllib.request.urlopen(f"https://github.com/xmake-io/xmake/releases/download/v{VERSION}/{WINDOWS_ASSET}", timeout=60) as response:
                local.write_bytes(response.read())
        if digest(local) != WINDOWS_SHA256:
            raise ValueError("Pinned Windows xmake release digest mismatch")
        self.transfer(local, self.tool, "xmake-tool")
        self.ps("$env:XMAKE_GLOBALDIR=" + quote(self.data + "\\cache\\xmake\\global") + "; & " + quote(self.tool) + " --version; exit $LASTEXITCODE", "xmake-version")
        # Worker5 acquires Mesa exactly once; consume only the verified local archive.
        folder = self.root / ".egp-data/cache/xmake/dependencies/mesa-nir/25.3.1-3/x86_64-msvc"
        metadata = json.loads((folder / "receipt.json").read_text())
        source = Path(metadata["archive"])
        if digest(source) != metadata["archive_sha256"] or metadata["version"] != "25.3.1-3":
            raise ValueError("Worker5 Mesa receipt mismatch")
        prefix = self.data + "\\cache\\xmake\\dependencies\\mesa-nir\\25.3.1-3\\x86_64-msvc"
        self.transfer(source, prefix + "\\" + source.name, "mesa-archive")
        self.transfer(folder / "receipt.json", prefix + "\\source-receipt.json", "mesa-source-receipt")
        self.ps("$archive=" + quote(prefix + "\\" + source.name) + "; $dest=" + quote(prefix + "\\extracted") + "; "
                "if (!(Test-Path -LiteralPath $dest)) {Expand-Archive -LiteralPath $archive -DestinationPath $dest}; "
                "$r=Get-Content -Raw -LiteralPath " + quote(prefix + "\\source-receipt.json") + " | ConvertFrom-Json; "
                "foreach ($f in $r.files) {if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $dest $f.path)).Hash.ToLowerInvariant() -ne $f.sha256) {throw ('Mesa file mismatch: '+$f.path)}}; "
                "if ((Get-Content -Raw -LiteralPath (Join-Path $dest 'godot-mesa/VERSION.info')).Trim() -ne '25.3.1') {throw 'Mesa source version mismatch'}; "
                "@{archive_sha256=(Get-FileHash $archive -Algorithm SHA256).Hash;version='25.3.1';verified_files=@($r.files).Count;prefix=$dest} | ConvertTo-Json", "mesa-extracted-verify")

    def profile_pointer(self):
        return self.data + "\\cache\\xmake\\profiles\\" + self.args.profile + ".json"

    def stage_duckdb(self):
        # Consume Worker5's exact existing archive and qualified prefix. No
        # acquisition, recipe execution, install callback, or system mutation.
        recipe_file = self.root / "egp-tools/xmake/dependencies/recipes/optional.py"
        recipe_bytes = recipe_file.read_bytes()
        tree = ast.parse(recipe_bytes)
        body = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "recipes")
        mapping = next(n.value for n in body.body if isinstance(n, ast.Return))
        recipe = next(ast.literal_eval(value) for key, value in zip(mapping.keys, mapping.values) if ast.literal_eval(key) == "duckdb")
        archive = self.root / recipe["archive"]
        if not archive.is_file() or digest(archive) != recipe["source_sha256"]:
            raise ValueError("Exact existing DuckDB SDK archive missing/mismatched; owner Worker5, no reacquisition")
        candidates = []
        for prefix in (self.root / ".egp-data/build/xmake/windows/x86_64/debug/vendors/duckdb").glob("*/install"):
            receipt_path = prefix.parent / "receipt.json"
            if receipt_path.is_file():
                receipt = json.loads(receipt_path.read_text())
                if receipt.get("state") == "DONE" and receipt.get("exit_status") == 0 and receipt.get("archive_sha256") == recipe["source_sha256"]:
                    candidates.append((prefix, receipt_path, receipt))
        if len(candidates) != 1:
            raise ValueError("Need exactly one completed qualified Worker5 SDK prefix")
        prefix, original_receipt, owner_receipt = candidates[0]
        expected = {row["path"]: row["sha256"] for row in owner_receipt["artifacts"]}
        files = sorted(p.relative_to(prefix).as_posix() for p in prefix.rglob("*") if p.is_file())
        payload, manifest, captured = capture(prefix, files, self.logs, "duckdb-sdk", receipt_fields={
            "sdk_version":recipe["version"], "upstream_archive_sha256":recipe["source_sha256"],
            "recipe_source_sha256":hashlib.sha256(recipe_bytes).hexdigest(), "owner_receipt_sha256":digest(original_receipt),
            "native_compiled":False, "provenance":"Copied exact qualified pinned SDK bytes; no native SDK/source build claimed"})
        for row in captured["files"]:
            if expected.get(row["path"]) != row["sha256"]:
                raise ValueError("SDK captured bytes differ from completed owner receipt: " + row["path"])
        license_row = next(row for row in captured["files"] if row["path"] == "licenses/DuckDB.txt")
        if license_row["sha256"] != recipe["license_sha256"]:
            raise ValueError("SDK license differs from pinned recipe")
        transport = self.data + "\\cache\\xmake\\transport\\" + self.run
        self.transfer(archive, self.data + "\\cache\\xmake\\dependencies\\duckdb\\" + recipe["version"] + "\\" + archive.name, "duckdb-original-archive")
        self.transfer(payload, transport + "\\sdk.zip", "sdk-archive")
        self.transfer(manifest, transport + "\\sdk.json", "sdk-manifest")
        self.transfer(Path(__file__).with_name("receive.py"), transport + "\\receive.py", "sdk-receiver")
        destination = self.output_data + "\\cache\\xmake\\dependencies\\duckdb\\" + recipe["version"]
        argv = [transport + "\\receive.py", "--archive", transport + "\\sdk.zip", "--manifest", transport + "\\sdk.json",
                "--snapshot-parent", destination + "\\verified", "--pointer", destination + "\\current.json"]
        raw = self.ps("& " + quote(self.args.remote_python) + " " + " ".join(quote(x) for x in argv) + "; exit $LASTEXITCODE", "sdk-verified-copy")
        (self.logs / "sdk-prefix.json").write_text(raw)

    def stage(self):
        files, clearance = source_plan(self.root, self.args.profile, self.args.addon_clearance)
        archive, manifest, captured = capture(self.root, files, self.logs, self.args.profile, clearance)
        transport = self.data + "\\cache\\xmake\\transport\\" + self.run
        remote_zip, remote_manifest = transport + "\\graph-inputs.zip", transport + "\\source-manifest.json"
        self.transfer(archive, remote_zip, "graph-archive")
        self.transfer(manifest, remote_manifest, "graph-manifest")
        receiver = Path(__file__).with_name("receive.py")
        self.transfer(receiver, transport + "\\receive.py", "receiver")
        argv = [transport + "\\receive.py", "--archive", remote_zip, "--manifest", remote_manifest,
                "--snapshot-parent", self.data + "\\tests\\xmake-migration\\source-profiles",
                "--pointer", self.profile_pointer()]
        if self.args.profile in {"engine", "base"} or self.args.engine_baseline:
            baseline = self.args.engine_baseline or self.root / ".egp-data/logs/cross-platform/windows/source-manifest.json"
            if not baseline.is_file():
                raise ValueError("Engine staging requires handed-off source hash receipt via --engine-baseline")
            self.transfer(baseline, transport + "\\engine-baseline.json", "engine-baseline")
            argv += ["--engine-root", self.remote + "\\egp-engine", "--engine-baseline", transport + "\\engine-baseline.json"]
        if self.args.profile == "root" and not self.args.engine_baseline:
            argv += ["--engine-root", self.remote + "\\egp-engine"]
        raw = self.ps("& " + quote(self.args.remote_python) + " " + " ".join(quote(x) for x in argv) + "; exit $LASTEXITCODE", "graph-source-verify")
        result = json.loads(raw)
        (self.logs / "staged-profile.json").write_text(json.dumps(result, indent=2) + "\n")

    def staged(self):
        if getattr(self, "source_profile", None):
            return self.source_profile
        raw = self.ps("Get-Content -Raw -LiteralPath " + quote(self.profile_pointer()), "source-profile")
        profile = json.loads(raw)
        if profile.get("schema") != 2 or profile["profile"] != self.args.profile:
            raise ValueError("Stage a current immutable source profile before configuring/building")
        if not allowed_target(self.args.profile, self.args.target, profile.get("clearance")):
            raise ValueError("Source profile " + self.args.profile + " does not contain cleared sources for " + self.args.target + "; root is graph-only, full addons require coordinator owner-boundary --addon-clearance and --profile base")
        if self.args.profile == "base" and self.args.target not in {"egp-help", "egp-engine", "egp-engine-contract", "egp-engine-generated"} and not self.args.target.startswith("egp-engine-vendor-") and not (self.args.output_root and profile.get("clearance", {}).get("output_root_ready") is True):
            raise ValueError("Cleared addon callbacks require an explicit output root and owner-released output_root_ready clearance")
        verify = "$root=" + quote(profile["snapshot_root"]) + "; $m=Get-Content -Raw -LiteralPath " + quote(profile["manifest"]) + " | ConvertFrom-Json; "
        verify += "if ($m.archive_sha256 -ne " + quote(profile["archive_sha256"]) + ") {throw 'Source profile archive identity changed'}; "
        if profile.get("manifest_sha256"):
            verify += "if ((Get-FileHash -Algorithm SHA256 -LiteralPath " + quote(profile["manifest"]) + ").Hash.ToLowerInvariant() -ne " + quote(profile["manifest_sha256"]) + ") {throw 'Source manifest changed'}; "
        verify += "foreach($f in $m.files) {if ((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $root $f.path)).Hash.ToLowerInvariant() -ne $f.sha256) {throw ('Immutable source changed '+$f.path)}}; "
        verify += "if (@(Get-ChildItem -LiteralPath $root -Recurse -File).Count -ne (@($m.files).Count+1)) {throw 'Unmanifested source file'}; Write-Output ('verified '+@($m.files).Count+' immutable inputs')"
        self.ps(verify, "immutable-inputs-verify")
        self.source_profile = profile
        return profile

    def project(self):
        profile = self.staged()
        source = profile["snapshot_root"].replace("\\", "/")
        variant = getattr(self.args,"engine_target","editor")
        engine_tests = getattr(self.args, "engine_tests", False)
        output_variant = "engine-tests" if engine_tests else variant
        identity_input = source + self.output_data + self.args.profile
        if engine_tests: identity_input += "|engine-tests"
        if variant != "editor": identity_input += "|" + variant
        identity = hashlib.sha256(identity_input.encode()).hexdigest()[:16]
        self.configdir = self.output_data + "\\cache\\xmake\\remote-" + identity
        scratch = self.output_data + "\\tests\\xmake-migration\\remote-" + self.args.profile + "-" + identity
        if self.args.profile == "engine":
            # Keep source paths relative to their direct parent instead of encoding
            # ../../../build/... into every Windows object filename.
            directory = "engine-tests" if engine_tests else {"editor":"engine","template_debug":"engine-template-debug","template_release":"engine-template-release"}[variant]
            scratch = self.output_data + "\\build\\xmake\\windows\\" + (self.args.arch or "x64") + "\\" + self.args.mode + "\\" + directory
        output = self.output_data.replace("\\", "/") + "/build/xmake"
        graph = 'set_project("EGP remote isolated acceptance")\nadd_rules("mode.debug", "mode.release")\n'
        # Older immutable graph snapshots remain immutable. Extend only the
        # generated wrapper when replaying one captured before this shared option.
        declared = self.ps("(Get-Content -Raw -LiteralPath " + quote(source + "/egp-tools/xmake/platforms/options.lua") + ").Contains('egp_generated_root')", "shared-option-check").strip().lower() == "true"
        if not declared:
            graph += 'option("egp_generated_root")\nset_showmenu(true)\noption_end()\n'
        graph += 'set_config("builddir", ' + json.dumps(output) + ')\n'
        graph += 'set_objectdir("$(builddir)/$(plat)/$(arch)/$(mode)/.objs/$(target)")\n'
        graph += 'set_dependir("$(builddir)/$(plat)/$(arch)/$(mode)/.deps/$(target)")\n'
        graph += 'set_targetdir("$(builddir)/$(plat)/$(arch)/$(mode)/bin")\n'
        # A rule runs after each target's on_load, so evaluated native output paths
        # cannot silently remain under its immutable source snapshot.
        graph += 'rule("egp.remote.outputs")\nafter_load(function(target)\n'
        graph += 'local b = ' + json.dumps(output) + '\n'
        graph += 'local d = ' + json.dumps(self.output_data.replace("\\", "/")) + '\n'
        object_root = 'path.join(d,"o")' if output_variant == 'editor' else 'path.join(d,"o",' + json.dumps(output_variant) + ')'
        graph += 'target:set("objectdir",' + object_root + ')\n'
        depend_root = 'path.join(d,"d")' if output_variant == 'editor' else 'path.join(d,"d",' + json.dumps(output_variant) + ')'
        graph += 'target:set("dependir",' + depend_root + ')\n'
        graph += 'if not target:data("egp.engine.bin") then target:set("targetdir",path.join(b,target:plat(),target:arch(),get_config("mode") or "debug","bin")) end\n'
        if getattr(self.args, 'link_symbols', False):
            pdb = "godot-tests.pdb" if engine_tests else "godot.pdb"
            graph += 'if target:name()=="egp-engine" then target:add("ldflags","/DEBUG:FULL","/PDB:"..path.join(target:targetdir(),' + json.dumps(pdb) + '),"/INCREMENTAL:NO","/OPT:REF","/OPT:ICF",{force=true}) end\n'
        graph += 'end)\nrule_end()\nadd_rules("egp.remote.outputs")\n'
        if self.args.profile in {"root", "base"}:
            graph += 'includes(' + json.dumps(source + "/xmake.lua") + ')\n'
        else:
            include = "egp-tools/xmake/validation/xmake.lua" if self.args.profile == "validation" else "egp-engine/xmake.lua"
            graph += 'includes(' + json.dumps(source + "/egp-tools/xmake/platforms/options.lua") + ')\n'
            graph += 'includes(' + json.dumps(source + "/" + include) + ')\n'
        encoded = base64.b64encode(graph.encode()).decode()
        self.project_file = scratch + "\\xmake.lua"
        self.ps("New-Item -ItemType Directory -Force " + quote(scratch) + " | Out-Null; [IO.File]::WriteAllBytes(" + quote(self.project_file) + ",[Convert]::FromBase64String(" + quote(encoded) + "))", "isolated-project")
        return scratch

    def resource_setup(self):
        """Only this isolated run's tool wrappers; strict transfer remains unchanged."""
        helper = Path(__file__).with_name("windows_resource.py")
        identity = digest(helper)[:16]
        directory = self.output_data + "\\cache\\xmake\\resource-" + identity
        remote_helper = directory + "\\windows_resource.py"
        self.transfer(helper, remote_helper, "resource-helper")
        launcher_directory = getattr(self.args, "resource_launcher_root", None) or directory
        if not PureWindowsPath(launcher_directory).is_relative_to(PureWindowsPath(self.output_data)):
            raise ValueError("Resource launcher successor must remain within owned output data")
        for name, kind in (("cl", "compiler"), ("link", "link"), ("lib", "link")):
            actual = ("%VCToolsInstallDir%bin\\Hostx64\\x64\\" + name + ".exe")
            # Actual tools are supplied by the owning VC environment, never a PATH wrapper recursion.
            batch = self.logs / (name + ".cmd")
            batch.write_bytes(("@echo off\r\n\"" + self.args.remote_python + "\" \"" + remote_helper + "\" exec --run \"%EGP_WINDOWS_RESOURCE_RUN%\" --kind " + kind + " -- \"" + actual + "\" %*\r\nexit /b %errorlevel%\r\n").encode())
            self.transfer(batch, launcher_directory + "\\" + name + ".cmd", "resource-" + name)
        return launcher_directory, remote_helper

    def check_job_capacity(self, jobs=None):
        """Read-only native CIM resolution; extended jobs require a capable server."""
        jobs = self.args.jobs if jobs is None else jobs
        automatic = jobs == "auto"
        if not automatic and (type(jobs) is not int or not 1 <= jobs <= 32):
            raise ValueError("Windows scheduler jobs must be auto or in 1..32")
        if not automatic and jobs <= 16:
            return {"requested_jobs": jobs, "extended_server_check": False}
        raw = self.ps("$os=Get-CimInstance Win32_OperatingSystem -ErrorAction Stop; "
                      "$computer=Get-CimInstance Win32_ComputerSystem -ErrorAction Stop; "
                      "@{product_type=[int]$os.ProductType; logical_processors=[int]$computer.NumberOfLogicalProcessors} | ConvertTo-Json -Compress",
                      "job-capacity")
        capacity = json.loads(raw)
        if not isinstance(capacity, dict) or type(capacity.get("product_type")) is not int or type(capacity.get("logical_processors")) is not int:
            raise ValueError("Native Windows CIM capacity identity missing or malformed")
        if capacity["product_type"] not in (1, 2, 3) or capacity["logical_processors"] < 1:
            raise ValueError("Native Windows CIM capacity identity invalid")
        effective = capacity["logical_processors"] if automatic else jobs
        if not 1 <= effective <= 32:
            raise ValueError("Automatic Windows logical processor count must be in 1..32")
        if effective > 16 and capacity["product_type"] not in (2, 3):
            raise ValueError("More than 16 scheduler jobs require actual WindowsServer ProductType 2 or 3")
        if capacity["logical_processors"] < effective:
            raise ValueError("Requested scheduler jobs exceed actual WindowsServer logical processor count")
        if automatic:
            return dict(capacity, requested_jobs="auto", effective_jobs=effective, extended_server_check=effective > 16)
        return dict(capacity, requested_jobs=jobs, extended_server_check=True)

    def compile(self, configure):
        capacity = self.check_job_capacity()
        self.args.jobs = capacity.get("effective_jobs", self.args.jobs)
        variant=getattr(self.args,"engine_target","editor")
        if getattr(self.args, "engine_tests", False) and variant != "editor":
            raise ValueError("Internal tests require the editor engine target")
        if variant != "editor" and self.args.mode != variant.removeprefix("template_"):
            raise ValueError("Template profile/mode mismatch: " + variant)
        if not configure and (self.args.target in {"egp-engine", "egp-engine-contract", "egp-engine-generated", "egp-engine-console"} or self.args.target.startswith("egp-engine-vendor-")) and self.staged().get("verified_engine_files", 0) == 0:
            raise ValueError("Native engine build requires verified engine source profile; stage --profile engine or pass original --engine-baseline to root staging")
        project = self.project()
        resource = self.resource_setup() if getattr(self.args, "memory_admission", False) else None
        arch = self.args.arch or "x64"
        args = ["f", "-P", project, "-p", "windows", "-a", arch, "-m", self.args.mode, "-o", self.output_data + "\\build\\xmake", "-y", "--egp_graphics=d3d12"] if configure else ["build", "-P", project, "-j" + str(self.args.jobs), "--linkjobs=1", self.args.target]
        if not configure and self.args.files:
            args.insert(1, "--files=" + self.args.files)
        if not configure and self.args.verbose:
            args.insert(1, "-vD")
        if getattr(self, "project_file", None):
            args[1:1] = ["-F", self.project_file]
        if configure:
            args.append("--egp_engine_target=" + variant)
            if getattr(self.args, "engine_tests", False):
                args.append("--egp_engine_tests=y")
            args.append("--egp_workspace=" + self.staged()["snapshot_root"])
            args.append("--egp_generated_root=" + self.output_data)
            args.append("--egp_python=" + self.args.remote_python)
            if self.staged().get("engine_root"):
                args.append("--egp_engine_source=" + self.staged()["engine_root"])
                args.append("--egp_mesa_root=" + self.data + "\\cache\\xmake\\dependencies\\mesa-nir\\25.3.1-3\\x86_64-msvc\\extracted")
        if configure and resource:
            for key, name, tool in (("cc", "cl", "cl"), ("cxx", "cl", "cl"), ("ld", "link", "link"), ("ar", "link", "link")):
                args.append("--" + key + "=" + tool + "@" + resource[0] + "\\" + name + ".cmd")
        if configure and self.args.profile == "validation":
            args.append("--egp_native_profile=glaze")
        # MSVC/Windows SDK remain required toolchain inputs; xmake owns graph.
        command = "@echo off\r\ncall " + '"' + self.args.vcvars + '" ' + self.args.sdk + "\r\nif errorlevel 1 exit /b %errorlevel%\r\n"
        command += 'set "XMAKE_GLOBALDIR=' + self.output_data + '\\cache\\xmake\\global"\r\n'
        command += 'set "XMAKE_CONFIGDIR=' + self.configdir + '"\r\n'
        temp = self.output_data + "\\cache\\xmake\\temp"
        command += 'if not exist "' + temp + '" mkdir "' + temp + '"\r\n'
        command += 'set "TEMP=' + temp + '"\r\nset "TMP=' + temp + '"\r\nset "PYTHONDONTWRITEBYTECODE=1"\r\n'
        command += 'set "XMAKE_COLORTERM=nocolor"\r\nset "NO_COLOR=1"\r\ncd /d "' + project + '"\r\n'
        if resource:
            run_dir = self.output_data + "\\logs\\resource\\" + self.run
            command += 'set "EGP_WINDOWS_RESOURCE_RUN=' + run_dir + '"\r\n'
            command += '"' + self.args.remote_python + '" "' + resource[1] + '" init --run "' + run_dir + '" --compiler-mib ' + str(getattr(self.args, 'compiler_reserve_mib', 512)) + ' --link-mib ' + str(getattr(self.args, 'link_reserve_mib', 1024)) + '\r\nif errorlevel 1 exit /b %errorlevel%\r\n'
            launcher = '"' + self.args.remote_python + '" "' + resource[1] + '" top --run "' + run_dir + '" -- "' + self.tool + '" '
        else:
            launcher = '"' + self.tool + '" '
        command += launcher + " ".join('"' + s.replace('"', '') + '"' for s in args) + "\r\nexit /b %errorlevel%\r\n"

        if configure:
            tail = 'exit /b %errorlevel%\r\n'
            command = command[:-len(tail)] + 'if errorlevel 1 exit /b %errorlevel%\r\n'
            inspection = ["lua", "-P", project, "-F", self.project_file,
                          self.staged()["snapshot_root"] + "\\egp-tools\\xmake\\remote\\inspect.lua",
                          self.output_data, self.output_data + "\\logs\\xmake-migration\\" + self.run + "-directories.json"]
            command += '"' + self.tool + '" ' + " ".join('"' + x + '"' for x in inspection) + '\r\n' + tail
        batch = self.logs / "command.cmd"
        batch.write_bytes(command.encode())
        remote_cmd = self.data + "\\logs\\xmake-migration\\EGP-WORKER-7\\" + self.run + ".cmd"
        self.transfer(batch, remote_cmd, "command")
        remote_log = str(PureWindowsPath(remote_cmd).with_suffix(".stdout.log"))
        remote_error = str(PureWindowsPath(remote_cmd).with_suffix(".stderr.log"))
        run_receipt = str(PureWindowsPath(remote_cmd).with_suffix(".run.json"))
        lock_path = self.output_data + "\\cache\\xmake\\remote-build.lock"
        lease = "New-Item -ItemType Directory -Force " + quote(str(PureWindowsPath(lock_path).parent)) + " | Out-Null; "
        lease += "$lease=[IO.File]::Open(" + quote(lock_path) + ",[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None); "
        lease += "$token=" + quote(self.run) + "; $bytes=[Text.Encoding]::UTF8.GetBytes($token); $lease.Write($bytes,0,$bytes.Length); $lease.Dispose(); try {"
        release = "} finally {if ((Get-Content -Raw -LiteralPath " + quote(lock_path) + ") -eq $token) {Remove-Item -LiteralPath " + quote(lock_path) + "}}"
        self.ps(lease + "$run=@{owner=" + quote(self.owner) + ";pid=$PID;command=" + quote(remote_cmd) + ";stdout=" + quote(remote_log) + ";stderr=" + quote(remote_error) + ";state='WORKING'}; "
                "$run | ConvertTo-Json | Set-Content -LiteralPath " + quote(run_receipt) + "; "
                "$nativePreference=$ErrorActionPreference; $ErrorActionPreference='Continue'; & " + quote(remote_cmd) + " 1> " + quote(remote_log) + " 2> " + quote(remote_error) + "; $code=$LASTEXITCODE; $ErrorActionPreference=$nativePreference; "
                "$run.state='FINISHED'; $run.exit=$code; $run | ConvertTo-Json | Set-Content -LiteralPath " + quote(run_receipt) + "; "
                "Get-Content -LiteralPath " + quote(remote_log) + "; Get-Content -LiteralPath " + quote(remote_error) + "; exit $code; " + release, "configure" if configure else "build")

    def collect(self):
        output = self.output_data + "\\build\\xmake\\windows"
        raw = self.ps("$root=" + quote(output) + "; @(Get-ChildItem -LiteralPath $root -File -Recurse | Where-Object {$_.Extension -in '.exe','.dll','.lib','.pdb','.nupkg'} | ForEach-Object {@{path=$_.FullName;bytes=$_.Length;sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash}}) | ConvertTo-Json -Depth 4", "artifact-manifest")
        if self.args.fetch:
            rows = json.loads(raw)
            if isinstance(rows, dict): rows = [rows]
            if self.args.artifact_path:
                requested = PureWindowsPath(self.args.artifact_path)
                if ".." in requested.parts or not requested.is_relative_to(PureWindowsPath(self.output_data)):
                    raise ValueError("Artifact selection must remain below chosen output .egp-data")
                selected = [row for row in rows if PureWindowsPath(row["path"]) == requested]
            else:
                selected = [row for row in rows if PureWindowsPath(row["path"]).name == self.args.target + ".exe"]
            if len(selected) != 1:
                raise ValueError("Select exactly one built --target executable for fetch")
            local = self.root / ".egp-data/build/xmake/windows" / (self.args.arch or "x64") / self.args.mode / "remote" / self.run
            local.mkdir(parents=True)
            row = selected[0]
            destination = local / PureWindowsPath(row["path"]).name
            self.invoke(["scp", "-F", str(self.ssh_config), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", self.ssh_host + ":" + row["path"].replace("\\", "/"), str(destination)], "artifact-fetch")
            if digest(destination) != row["sha256"].lower():
                raise ValueError("Fetched artifact hash mismatch")
            (self.logs / "fetched-artifact.json").write_text(json.dumps(dict(source=row, destination=str(destination), sha256=digest(destination)), indent=2) + "\n")
        backup = self.data + "\\archive\\xmake-migration\\EGP-WORKER-7"
        self.ps("Get-ChildItem -LiteralPath " + quote(backup) + " -Recurse -File | ForEach-Object {@{path=$_.FullName;bytes=$_.Length;sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash}} | ConvertTo-Json -Depth 3", "snapshot-manifest")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["inventory", "bootstrap", "stage", "stage-duckdb", "configure", "build", "collect"])
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    p.add_argument("--remote-workspace", required=True)
    p.add_argument("--output-root", help="Isolated remote output root, preferably NTFS; all generated data remains beneath its .egp-data")
    p.add_argument("--ssh-host", type=ssh_host, required=True, help="Explicit SSH-config alias or DNS host; user/port belong in SSH configuration")
    p.add_argument("--ssh-config", type=Path, required=True, help="Explicit user-owned SSH configuration file; never stored in the source tree")
    p.add_argument("--profile", choices=["root", "engine", "validation", "base"], default="root")
    p.add_argument("--addon-clearance", type=Path, help="Coordinator source-owner safe-boundary receipt for explicit base addon paths/targets")
    p.add_argument("--engine-baseline", type=Path, help="Existing engine source SHA256 receipt; never reconstructed as Git provenance")
    p.add_argument("--remote-python", default="python", help="Existing remote Python interpreter; explicit inventory path permitted")
    p.add_argument("--engine-target",choices=["editor","template_debug","template_release"],default="editor")
    p.add_argument("--engine-tests", action="store_true", help="Opt-in isolated editor internal-test variant; requires separately qualified source and execution host")
    p.add_argument("--target", default="egp-engine")
    p.add_argument("--fetch", action="store_true", help="Collect and hash-verify the selected target executable into isolated local build output")
    p.add_argument("--artifact-path", help="Explicit current remote artifact below output .egp-data when preserved old builds have the same filename")
    p.add_argument("--arch", help="Explicit xmake architecture; engine contract x86_64, MSVC fixture default x64")
    p.add_argument("--mode", choices=["debug", "release"], default="debug")
    p.add_argument("--jobs", type=scheduler_jobs, default="auto", help="Native remote logical processors by default; explicit 1..32, server eligibility required above 16")
    p.add_argument("--owner", help="Explicit run owner for generated receipts")
    p.add_argument("--memory-admission", action="store_true", help="Windows run-local preventive compiler admission and verified Job Object tree cap")
    p.add_argument("--compiler-reserve-mib", type=int, default=512, help="Conservative per-compiler reservation, including prior measured peak margin")
    p.add_argument("--link-reserve-mib", type=int, default=1024, help="Conservative per-link reservation")
    p.add_argument("--resource-launcher-root", help="Owned safe-boundary launcher successor directory; preserve compiler program path for incremental continuation")
    p.add_argument("--link-symbols", action="store_true", help="Isolated link-only full PDB for exact target guard; no /Zi source recompilation")
    p.add_argument("--verbose", action="store_true", help="Capture actual compiler commands and detailed build diagnostics")
    p.add_argument("--files", help="Focused xmake source pattern; normal dependencies remain enabled")
    p.add_argument("--vcvars", default=r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat")
    p.add_argument("--sdk", default="10.0.28000.0")
    a = p.parse_args()
    run = Remote(a)
    try:
        if a.action in ("configure", "build"):
            run.compile(a.action == "configure")
        else:
            getattr(run, a.action.replace("-", "_"))()
        result = 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        result = 1
    (run.logs / "receipt.json").write_text(json.dumps(dict(owner=run.owner, action=a.action, exit=result, commands=run.receipts), indent=2) + "\n")
    print(str(run.logs))
    return result


if __name__ == "__main__":
    sys.exit(main())
