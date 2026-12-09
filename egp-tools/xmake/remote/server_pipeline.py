#!/usr/bin/env python3
"""Strict SSH client for the fixed dev-server broker10 API; no local execution.

Use run --platform windows|linux --request FILE for exact raw request dispatch.
Xmake automatically selects qualified Windows/Linux tools and the verified
Git+overlay development graph. --profile/EGP_SERVER_PROFILE are optional frozen
overrides. Arguments after -- reach remote xmake without shell parsing.
Updates check/stage pinned archives on invocation; no automatic apply.
A collect command resumes collection only, never resubmits a remote job.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath, PurePosixPath
import re
import subprocess
import sys
import tempfile
import time
import uuid

# Deployment settings. The defaults are the maintainers' build host and its
# roots. Set the environment variables to use another host. The pinned broker
# release enforces its own roots on the server, so a non-default root also needs
# a broker deployed and pinned for that root.
def _setting(name, default, pattern):
    value = os.environ.get(name, default).rstrip("/")
    if not re.fullmatch(pattern, value):
        raise ValueError("Invalid " + name)
    return value


HOST = _setting("EGP_REMOTE_HOST", "dev-server", r"[A-Za-z0-9][A-Za-z0-9._-]*")
WINDOWS_ROOT = _setting("EGP_REMOTE_WINDOWS_ROOT", "C:/DevBuild", r"[A-Za-z]:(?:/[A-Za-z0-9._-]+)+")
LINUX_ROOT = _setting("EGP_REMOTE_LINUX_ROOT", "/srv/devbuild", r"(?:/[A-Za-z0-9._-]+)+")

BROKER = WINDOWS_ROOT + "/pipeline/releases/egp-audit-20261208-custody13-770097bd07fa/server_run.py"
BROKER_SHA = "770097bd07fad99e45d2fb986bd7dfdf51f324b8acbd39a2269dc5ef1c3e290d"
DWP_BROKER = WINDOWS_ROOT + "/pipeline/runs/broker-controls-source11-f07329666d0f/server_run.py"
DWP_BROKER_SHA = "d046d87e74d911ccedd7398fab332f48c4b414f45d3671c97bec5be9c1a139d2"
# Installed early pins; execution remains held until PRIMARY runtime qualification.
DWP_WINDOWS_TERMINAL_BROKER = WINDOWS_ROOT + "/pipeline/terminal-controls-primary01/broker-source12-7c1550f9f0d1/server_run.py"
DWP_WINDOWS_TERMINAL_BROKER_SHA = "7c1550f9f0d1121d9dc41dc371650e2683f4529fc11e355e17ff09fd5f45dec7"
DWP_WINDOWS_TERMINAL_QUALIFIED = True
# Collection compatibility is independent of future new-request default pins.
# These exact released source10 authorities are not launch fallbacks.
EGP_SOURCE10_COLLECTION = {
    "windows": (WINDOWS_ROOT + "/pipeline/server_run.py",
                "4b2fd6a34fefe036a27fda581aff5272064e2fb5b5458878d8408f1b9758e9db"),
    "linux": (WINDOWS_ROOT + "/pipeline/runs/broker-controls-source10-88f3b14a95/server_run.py",
              "4b2fd6a34fefe036a27fda581aff5272064e2fb5b5458878d8408f1b9758e9db"),
}
PYTHON = "C:/EGPTools/python/python.exe"
PYTHON_SHA = "727b92dc55e1ac0f17a48cbd20557427fdb8d9f50731de0355c4fd4c08d2f473"
ROOT = WINDOWS_ROOT + "/pipeline/submissions/"
FILES = ("submission.json", "result.json", "broker.stdout.log", "broker.stderr.log",
         "controller.stdout.log", "controller.stderr.log", "state.json", "permit.json",
         "broker-request.json", "stdout.log", "stderr.log", "job-cleanup.json", "linux-terminal.json",
         "linux-process.log", "linux-receipt.json", "linux-running.json", "terminal.json")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_json(path, value):
    # Independent platform clients share caches. Publish only this writer's file.
    path = Path(path)
    fd, name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(value, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        for attempt in range(20):
            try:
                os.replace(temp, path)
                break
            except PermissionError as error:
                # NTFS may briefly deny two replacements of the same cache
                # destination. Keep our unpublished file; never unlink theirs.
                if os.name != "nt" or getattr(error, "winerror", None) not in (5, 32, 33) or attempt == 19:
                    raise
                time.sleep(0.01)
    finally:
        temp.unlink(missing_ok=True)


def quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def project_binding(owner, project=None):
    if not isinstance(owner, str):
        raise ValueError("Explicit EGP-/DWP- owner binding required")
    inferred = "dwp" if owner.startswith("DWP-") else "egp" if owner.startswith("EGP-") else None
    if inferred is None or (project is not None and (not isinstance(project, str) or project.lower() != inferred)):
        raise ValueError("Project must match explicit EGP-/DWP- owner prefix")
    return inferred


def broker_binding(request):
    project = project_binding(request["owner"], request.get("project"))
    if request["platform"] not in ("linux", "windows"):
        raise ValueError("Unsupported broker platform")
    if project == "dwp":
        if request["platform"] == "windows":
            if not DWP_WINDOWS_TERMINAL_BROKER or not DWP_WINDOWS_TERMINAL_BROKER_SHA:
                raise ValueError("DWP Windows route awaits qualified terminal-verifier broker release; no old-broker fallback")
            return DWP_WINDOWS_TERMINAL_BROKER, DWP_WINDOWS_TERMINAL_BROKER_SHA
        return DWP_BROKER, DWP_BROKER_SHA
    if request["platform"] == "linux":
        return BROKER, BROKER_SHA
    return BROKER, BROKER_SHA


def collection_broker_binding(request, meta):
    """Select only an owner/platform-bound recorded collection authority."""
    current = broker_binding(request)  # Validate project/platform before metadata.
    project = project_binding(request["owner"], request.get("project"))
    recorded_path = meta.get("broker_path")
    recorded_sha = meta.get("broker_sha256")
    allowed = {current}
    if project == "egp":
        legacy = EGP_SOURCE10_COLLECTION[request["platform"]]
        allowed.add(legacy)
        # Released schema1 clients predate broker_path. Only this exact legacy
        # hash/platform may infer a path, later joined to fetched terminal state.
        if "broker_path" not in meta and meta.get("schema") == 1 and recorded_sha == legacy[1]:
            recorded_path = legacy[0]
    else:
        # Preserve DWP's current-only route and existing omitted-path format.
        recorded_path = meta.get("broker_path", current[0])
    if (not isinstance(recorded_path, str) or not isinstance(recorded_sha, str)
            or (recorded_path, recorded_sha) not in allowed):
        raise ValueError("Collected broker differs from owner-bound recorded route")
    return recorded_path, recorded_sha


def validate_custody_join(request, meta, result, state, permit, acknowledgements):
    """Crossjoin identities only; terminal authentication is a separate gate."""
    payload = permit.get("payload", {})
    rid = result.get("run_id")
    if (not isinstance(rid, str) or not re.fullmatch("[0-9a-f]{32}", rid)
            or state.get("run_id") != rid or payload.get("run_id") != rid
            or len(acknowledgements) != 1 or acknowledgements[0].get("run_id") != rid):
        raise ValueError("Result/state/permit/ack runID mismatch")
    ack = acknowledgements[0]
    controller = result.get("controller")
    if (not isinstance(controller, dict) or type(controller.get("pid")) is not int
            or controller["pid"] <= 0 or type(controller.get("creation_filetime")) is not int
            or controller["creation_filetime"] <= 0
            or any(row.get("controller") != controller for row in (state, payload, ack))):
        raise ValueError("Result/state/permit/ack controller identity mismatch")
    if any(row.get("request_sha256") != meta["request_sha256"] for row in (result, state, payload)):
        raise ValueError("Joined custody request SHA mismatch")
    if any(row.get("broker_sha256") != meta.get("broker_sha256") for row in (result, state, payload)):
        raise ValueError("Joined custody broker SHA mismatch")
    if (not state.get("broker_path") or not payload.get("broker_path")
            or PureWindowsPath(state["broker_path"]) != PureWindowsPath(payload["broker_path"])):
        raise ValueError("Joined permit/state broker path mismatch")
    for key in ("owner", "candidate", "platform", "kind", "source_receipt_sha256"):
        if payload.get(key) != request.get(key) or state.get(key) != request.get(key):
            raise ValueError("Joined permit/request identity mismatch: " + key)
    for key in ("source", "output"):
        if state.get(key) != request[key]:
            raise ValueError("Joined source/output identity mismatch: " + key)
    return rid


def terminal_verifier_argv(request, meta, run_id):
    if not re.fullmatch("[0-9a-f]{32}", run_id):
        raise ValueError("Exact terminal runID required")
    broker, broker_sha = broker_binding(request)
    if request["platform"] != "windows" or project_binding(request["owner"], request.get("project")) != "dwp":
        raise ValueError("Terminal-v1 is only released for the DWP Windows successor")
    folder = WINDOWS_ROOT + "/pipeline/runs/" + run_id
    return [PYTHON, "-I", "-B", broker, "verify-terminal",
            "--terminal", folder + "/terminal.json", "--request", folder + "/request.json",
            "--request-sha256", meta["request_sha256"], "--run-id", run_id,
            "--owner", request["owner"], "--candidate", request["candidate"],
            "--source", request["source"], "--output", request["output"],
            "--source-receipt-sha256", request["source_receipt_sha256"],
            "--broker-sha256", broker_sha]


def validate_authenticated_terminal(response, request, meta, result, state, received):
    """Join the pinned verifier response to every independently fetched byte."""
    if (response.get("schema") != 1 or response.get("state") != "VERIFIED_AUTHENTICATED_TERMINAL"
            or response.get("verified") is not True or response.get("artifact_hashes_verified") is not True):
        raise ValueError("Authenticated terminal verifier response required")
    received = Path(received)
    envelope_path = received / "terminal.json"
    if envelope_path.is_symlink() or not envelope_path.is_file() or file_sha(envelope_path) != response.get("terminal_sha256"):
        raise ValueError("Authenticated terminal envelope byte mismatch")
    envelope = json.loads(envelope_path.read_text(encoding="utf-8"))
    terminal = response.get("terminal")
    if not isinstance(terminal, dict) or envelope.get("payload") != terminal:
        raise ValueError("Verifier terminal differs from fetched envelope")
    broker, broker_sha = broker_binding(request)
    if (terminal.get("schema") != 1 or terminal.get("record_type") != "egp-server-terminal-v1"
            or terminal.get("broker_sha256") != broker_sha
            or PureWindowsPath(terminal.get("broker_path", "")) != PureWindowsPath(broker)):
        raise ValueError("Authenticated terminal domain/broker mismatch")
    if terminal.get("run_id") != result.get("run_id") or terminal.get("run_id") != state.get("run_id"):
        raise ValueError("Authenticated terminal runID mismatch")
    if terminal.get("request_sha256") != meta["request_sha256"]:
        raise ValueError("Authenticated terminal raw request mismatch")
    for key in ("owner", "candidate", "platform", "kind", "source", "output", "source_receipt_sha256"):
        if terminal.get(key) != request.get(key) or terminal.get(key) != state.get(key):
            raise ValueError("Authenticated terminal request/state mismatch: " + key)
    for key in ("controller", "child", "job_assigned", "job_name", "job_cleanup_proof", "state", "exit", "resource_policy", "finished_unix"):
        if terminal.get(key) != state.get(key):
            raise ValueError("Authenticated terminal custody mismatch: " + key)
    if terminal.get("controller") != result.get("controller") or terminal.get("exit") != result.get("exit"):
        raise ValueError("Authenticated terminal result mismatch")
    code = terminal.get("exit")
    if type(code) is not int or terminal.get("state") != ("DONE" if code == 0 else "FAILED"):
        raise ValueError("Authenticated terminal state/exit mismatch")
    child = terminal.get("child")
    if (not isinstance(child, dict) or type(child.get("pid")) is not int or child["pid"] <= 0
            or type(child.get("creation_filetime")) is not int or child["creation_filetime"] <= 0):
        raise ValueError("Authenticated terminal child identity missing")
    job_name = "Local\\EGP.ServerRun." + terminal["run_id"]
    proof = terminal.get("job_cleanup_proof", {})
    if (terminal.get("job_assigned") is not True or terminal.get("job_name") != job_name
            or proof.get("job_name") != job_name or type(proof.get("active_processes")) is not int
            or proof["active_processes"] != 0 or proof.get("forced_termination") is not False
            or terminal.get("resource_policy") != "os-managed-uncapped"):
        raise ValueError("Authenticated natural Windows Job custody required")
    artifacts = terminal.get("artifacts")
    names = {"request.json", "state.json", "permit.json", "stdout.log", "stderr.log", "job-cleanup.json"}
    if (not isinstance(artifacts, list) or len(artifacts) != len(names)
            or any(not isinstance(row, dict) for row in artifacts)
            or {row.get("name") for row in artifacts} != names):
        raise ValueError("Authenticated fixed artifact set mismatch")
    for row in artifacts:
        path = received / ("broker-request.json" if row["name"] == "request.json" else row["name"])
        if (type(row.get("bytes")) is not int or row["bytes"] < 0 or path.is_symlink() or not path.is_file()
                or path.stat().st_size != row["bytes"] or file_sha(path) != row.get("sha256")):
            raise ValueError("Authenticated fetched artifact mismatch: " + row["name"])
    return terminal


def validate_request(r, platform, *, new_submission=True):
    if r.get("schema") != 1 or r.get("platform") != platform or r.get("kind") not in ("compile", "headless"):
        raise ValueError("schema1 and matching platform/kind required")
    if not r.get("owner") or not r.get("candidate") or not re.fullmatch("[0-9a-f]{64}", r.get("source_receipt_sha256", "")):
        raise ValueError("Owner, frozen candidate and source receipt SHA256 required")
    if not isinstance(r.get("argv"), list) or not r["argv"] or any(not isinstance(x, str) or "\0" in x for x in r["argv"]):
        raise ValueError("Explicit nonempty argv required")
    if "launch_argv" in r:
        raise ValueError("Caller launch_argv forbidden")
    # Do not silently carry old capped profiles into the new policy.
    if any(k in r for k in ("cap_bytes", "linkjobs", "memory_cap_bytes")):
        raise ValueError("Remove legacy cap/linkjobs fields from uncapped profiles")
    env = r.get("environment", {})
    if not isinstance(env, dict) or any(not isinstance(k, str) or not isinstance(v, str) or "\0" in k + v or "=" in k for k, v in env.items()):
        raise ValueError("Environment must contain explicit strings")
    if any(re.search("(?i)password|secret|private.?key|access.?token", k) for k in env):
        raise ValueError("Secret transport is outside pipeline receipts")
    if new_submission:
        contract = r.get("managed_contract")
        expected = {"SDK": "11.0.101", "runtime": "11.0.1", "framework": "net11.0", "other_major_fallback": False}
        if contract is not None and contract != expected:
            raise ValueError("New managed requests require SDK11.0.101/runtime11.0.1/net11.0 with no other-major fallback")
        selected = [env.get(k, "") for k in ("DOTNET_ROOT", "DOTNET_ROOT_X64", "DOTNET_HOST_PATH")]
        executable = r["argv"][0].replace("\\", "/")
        if PurePosixPath(executable).name.lower() in ("dotnet", "dotnet.exe"):
            selected.append(executable)
            if contract != expected:
                raise ValueError("Explicit CLR11 managed_contract required for a new dotnet command")
        for value in selected:
            if re.search(r"(?:^|[/\\-])(?:sdk-)?10\.\d", value):
                raise ValueError("CLR10 selection is historical only; new managed commands are CLR11-only")
    path_type = PureWindowsPath if platform == "windows" else PurePosixPath
    project = project_binding(r["owner"], r.get("project"))
    if platform == "linux" and r.get("project") is not None and r["project"] not in ("EGP", "DWP"):
        raise ValueError("Signed Linux request project must be uppercase EGP/DWP or omitted for owner binding; raw bytes are never rewritten")
    root = path_type((WINDOWS_ROOT + "/dwp" if project == "dwp" else WINDOWS_ROOT) if platform == "windows" else LINUX_ROOT + "/" + project)
    paths = [path_type(r[k]) for k in ("source", "output")]
    for p in paths:
        if not p.is_absolute() or ".." in p.parts or not p.is_relative_to(root) or p == root:
            raise ValueError("Explicit owned platform source/output paths required")
    if paths[0].is_relative_to(paths[1]) or paths[1].is_relative_to(paths[0]):
        raise ValueError("Source and mutable output must be separate")
    if platform == "linux" and r.get("distro") != "DevBuild-Fedora-45":
        raise ValueError("Exact provisioned Fedora distro required")


class Client:
    def __init__(self, config, folder):
        self.config = Path(config).expanduser().resolve()
        if not self.config.is_file():
            raise ValueError("Existing authenticated dev-server SSH config required")
        self.folder = Path(folder).resolve()
        self.options = ["-F", str(self.config), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                        "-o", "ConnectTimeout=30", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]

    def ps(self, script, label, timeout=None):
        prelude = "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
        encoded = base64.b64encode((prelude + script).encode("utf-16le")).decode("ascii")
        if len(encoded) > 24000:
            raise ValueError("Encoded SSH control command too large")
        return self.command(["ssh", *self.options, HOST, "powershell -NoProfile -NonInteractive -EncodedCommand " + encoded], label, timeout)

    def command(self, argv, label, timeout=None):
        with (self.folder / (label + ".stdout.log")).open("wb") as out, (self.folder / (label + ".stderr.log")).open("wb") as err:
            proc = subprocess.Popen(argv, stdout=out, stderr=err)
            write_json(self.folder / (label + ".transport.json"), dict(argv=argv, pid=proc.pid, state="WORKING"))
            try:
                rc = proc.wait(timeout)
            except subprocess.TimeoutExpired:
                # Only the local ssh client is stopped; the remote job has its own detached controller.
                proc.kill()
                proc.wait()
                write_json(self.folder / (label + ".transport.json"), dict(argv=argv, pid=proc.pid, state="TIMEOUT", timeout_seconds=timeout))
                raise
        write_json(self.folder / (label + ".transport.json"), dict(argv=argv, pid=proc.pid, exit=rc))
        return rc

    def stream_upload(self, source, destination, expected, size, label):
        """Bounded binary SSH input; avoids small Windows SFTP write requests."""
        target = PureWindowsPath(destination)
        if not re.fullmatch(r"[0-9a-f]{64}\.partial-[0-9a-f]{32}", target.name) or str(target.parent).replace("\\", "/") not in (WINDOWS_ROOT + "/egp/source-packets/sha256", WINDOWS_ROOT + "/dwp/source-packets/sha256"):
            raise ValueError("Owned unpublished component destination required")
        code = "from pathlib import Path;import sys,os,hashlib,json,stat\n"
        code += "p=Path(" + repr(destination) + ");expected=" + repr(expected) + ";size=" + str(size) + "\n"
        code += "assert not any(x.is_symlink() or(x.exists()and getattr(x.lstat(),'st_file_attributes',0)&1024)for x in [p,*p.parents]);h=hashlib.sha256();count=0\n"
        code += "with p.open('xb') as f:\n while True:\n  chunk=sys.stdin.buffer.read(1024*1024)\n  if not chunk:break\n  count+=len(chunk);assert count<=size,'Input exceeds frozen size';h.update(chunk);f.write(chunk)\n f.flush();os.fsync(f.fileno())\nassert count==size and h.hexdigest()==expected,'Stream hash/size mismatch'\nprint(json.dumps(dict(state='VERIFIED_BINARY_STREAM',pid=os.getpid(),bytes=count,sha256=h.hexdigest(),path=str(p))))\n"
        bootstrap = "exec(bytes.fromhex('" + code.encode().hex() + "').decode())"
        script = "& " + quote(PYTHON) + " -I -B -c " + quote(bootstrap) + ";exit $LASTEXITCODE"
        encoded = base64.b64encode(script.encode("utf-16le")).decode()
        argv = ["ssh", *self.options, HOST, "powershell -NoProfile -NonInteractive -EncodedCommand " + encoded]
        with Path(source).open("rb") as incoming, (self.folder/(label+".stdout.log")).open("xb") as out, (self.folder/(label+".stderr.log")).open("xb") as err:
            before = os.fstat(incoming.fileno())
            proc = subprocess.Popen(argv, stdin=incoming, stdout=out, stderr=err)
            write_json(self.folder/(label+".transport.json"), dict(pid=proc.pid, state="WORKING", destination=destination, bytes=size, sha256=expected))
            rc = proc.wait()
            after = os.fstat(incoming.fileno())
            if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns) != (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
                raise RuntimeError("Frozen stream input changed")
        write_json(self.folder/(label+".transport.json"), dict(pid=proc.pid, exit=rc, destination=destination, bytes=size, sha256=expected))
        if rc == 0:
            receipt = json.loads((self.folder/(label+".stdout.log")).read_text(encoding="utf-8-sig"))
            if receipt.get("bytes") != size or receipt.get("sha256") != expected:
                raise ValueError("Binary upload receipt mismatch")
        return rc

    def python(self, code, label, remote, platform="windows"):
        local = self.folder / (label + ".remote.py")
        local.write_text(code)
        remote_file = remote + "/" + local.name
        if self.command(["scp", *self.options, str(local), HOST + ":" + remote_file], label + "-source"):
            raise RuntimeError("Control source upload failed")
        execution_file = remote_file if platform == "windows" else "/mnt/c/" + remote_file[3:]
        bootstrap = "from pathlib import Path;import hashlib;p=Path(" + repr(execution_file) + ");b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==" + repr(file_sha(local)) + ";exec(compile(b,str(p),'exec'))"
        argv = [PYTHON, "-I", "-B", "-c", bootstrap] if platform == "windows" else ["wsl.exe", "--distribution", "DevBuild-Fedora-45", "--user", "devbuild", "--exec", "/usr/bin/python3", "-I", "-B", "-c", bootstrap]
        return self.ps("& " + " ".join(quote(x) for x in argv) + ";exit $LASTEXITCODE", label)

    def collect_linux_logs(self, remote, request):
        # Only terminal, request-bound, owned per-run files; no directory crawl.
        mounted = "/mnt/c/" + remote[len("C:/"):]
        code = "from pathlib import Path;import json,hashlib,os,re,stat,shutil\n"
        code += "dest=Path(" + repr(mounted) + ");p=dest/'state.json'\n"
        code += "if not p.exists():raise SystemExit(0)\n"
        code += "state=json.loads(p.read_bytes());request=json.loads((dest/'broker-request.json').read_bytes());rid=state['run_id']\n"
        code += "assert re.fullmatch('[a-f0-9]{32}',rid) and state['state'] in ('DONE','FAILED') and state['request_sha256']==hashlib.sha256((dest/'broker-request.json').read_bytes()).hexdigest();assert state.get('linux_terminal',{}).get('children_absent') is True\n"
        code += "out=Path(request['output']);boundary=Path('" + LINUX_ROOT + "/dwp' if request['owner'].startswith('DWP-') else '" + LINUX_ROOT + "/egp');assert out.is_relative_to(boundary) and out!=boundary and not any(x.is_symlink() for x in [out,*out.parents]);root=out/'linux-resource'/rid\n"
        code += "for name,target in [('process.log','linux-process.log'),('receipt.json','linux-receipt.json'),('running.json','linux-running.json')]:\n"
        code += " src=root/name\n if not src.exists():continue\n assert not any(x.is_symlink() for x in [src,*src.parents]) and stat.S_ISREG(src.stat().st_mode);dst=dest/target;expected=hashlib.file_digest(src.open('rb'),'sha256').hexdigest()\n if dst.exists():assert hashlib.file_digest(dst.open('rb'),'sha256').hexdigest()==expected;continue\n assert shutil.disk_usage(dest).free>=src.stat().st_size;tmp=dest/(target+'.partial')\n with src.open('rb') as a,tmp.open('xb') as b:\n  shutil.copyfileobj(a,b,1024*1024)\n assert hashlib.file_digest(tmp.open('rb'),'sha256').hexdigest()==expected;os.replace(tmp,dst)\n"
        encoded = base64.b64encode(code.encode()).decode()
        argv = ["wsl.exe", "--distribution", "DevBuild-Fedora-45", "--user", "devbuild", "--exec", "/usr/bin/python3", "-I", "-c", "exec(__import__('base64').b64decode('" + encoded + "'))"]
        script = "& " + quote(argv[0]) + " " + " ".join(quote(x) for x in argv[1:]) + "; exit $LASTEXITCODE"
        if self.ps(script, "linux-log-stage"):
            raise RuntimeError("Linux terminal log collection failed; keep custody and collect again")

    def authenticate_terminal(self, request, meta, result, state, received):
        if not DWP_WINDOWS_TERMINAL_QUALIFIED:
            raise RuntimeError("DWP Windows terminal authority installed but PRIMARY runtime qualification is pending")
        argv = terminal_verifier_argv(request, meta, result["run_id"])
        broker, expected = broker_binding(request)
        script = "if((Get-FileHash -LiteralPath " + quote(broker) + " -Algorithm SHA256).Hash.ToLowerInvariant() -cne " + quote(expected) + "){throw 'Terminal broker pin mismatch'}; "
        script += "if((Get-FileHash -LiteralPath " + quote(PYTHON) + " -Algorithm SHA256).Hash.ToLowerInvariant() -cne " + quote(PYTHON_SHA) + "){throw 'Terminal Python pin mismatch'}; "
        script += "& " + " ".join(quote(x) for x in argv) + ";exit $LASTEXITCODE"
        if self.ps(script, "verify-terminal"):
            raise RuntimeError("Pinned terminal verifier rejected collection; no live-verifier fallback")
        response = json.loads((self.folder / "verify-terminal.stdout.log").read_text(encoding="utf-8-sig"))
        terminal = validate_authenticated_terminal(response, request, meta, result, state, received)
        proof = dict(schema=1, state="AUTHENTICATED_TERMINAL_JOINED", argv=argv,
                     response=response, product_exit=terminal["exit"], live_admission_claim=False)
        write_json(self.folder / "terminal-verification.json", proof)
        return proof

    def collect(self, meta):
        remote = ROOT + meta["submission_id"]
        request_file = self.folder / "request.json"
        if sha(request_file.read_bytes()) != meta["request_sha256"]:
            raise ValueError("Local raw request changed before collection")
        request = json.loads(request_file.read_bytes())
        validate_request(request, request["platform"], new_submission=False)
        selected_broker, selected_sha = collection_broker_binding(request, meta)
        if any(meta.get(key) != request[key] for key in ("owner", "candidate", "source", "output")):
            raise ValueError("Collection metadata/request identity mismatch")
        if request["platform"] == "linux":
            self.collect_linux_logs(remote, request)
        # Remote manifest is an allowlist of files, never recursive control/key collection.
        rc = self.ps("$root=" + quote(remote) + "; $names=" + "@(" + ",".join(quote(x) for x in FILES) + "); @($names|Where-Object {Test-Path -LiteralPath ($root+'/'+$_)}|ForEach-Object { [ordered]@{name=$_;sha256=(Get-FileHash -LiteralPath ($root+'/'+$_) -Algorithm SHA256).Hash.ToLowerInvariant()} })|ConvertTo-Json -Compress", "collection-manifest")
        if rc:
            raise RuntimeError("Remote collection manifest unavailable; preserve custody and collect again")
        rows = json.loads((self.folder / "collection-manifest.stdout.log").read_text(encoding="utf-8-sig"))
        if isinstance(rows, dict):
            rows = [rows]
        received = self.folder / "received"
        received.mkdir(exist_ok=True)
        for row in rows:
            name = row["name"]
            if name not in FILES or not re.fullmatch("[0-9a-f]{64}", row["sha256"]):
                raise ValueError("Invalid remote collection manifest")
            target = received / name
            rc = self.command(["scp", *self.options, HOST + ":" + remote + "/" + name, str(target)], "collect-" + name)
            if rc or file_sha(target) != row["sha256"]:
                raise RuntimeError("Receipt transport/hash failure: " + name)
        result = json.loads((received / "result.json").read_text(encoding="utf-8-sig"))
        if result.get("request_sha256") != meta["request_sha256"] or result.get("broker_sha256") != meta.get("broker_sha256", BROKER_SHA):
            raise ValueError("Remote result identity mismatch")
        if result.get("state") != "TERMINAL":
            raise RuntimeError("Remote controller did not prove terminal; inspect receipts before retry")
        state_path = received / "state.json"
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8-sig"))
            request = json.loads((self.folder / "request.json").read_bytes())
            if sha((received / "broker-request.json").read_bytes()) != meta["request_sha256"]:
                raise ValueError("Broker request raw-byte hash mismatch")
            for key in ("candidate", "source_receipt_sha256", "owner", "platform", "source", "output"):
                if state.get(key) != request[key]:
                    raise ValueError("Broker receipt mismatch: " + key)
            if state.get("request_sha256") != meta["request_sha256"] or state.get("broker_sha256") != meta.get("broker_sha256", BROKER_SHA) or state.get("exit") != result["exit"]:
                raise ValueError("Broker terminal identity/exit mismatch")
            if PureWindowsPath(state.get("broker_path", "")) != PureWindowsPath(selected_broker):
                raise ValueError("Broker terminal path differs from selected authority")
            if state.get("state") not in ("DONE", "FAILED") or state.get("resource_policy") != "os-managed-uncapped" or state.get("cap_bytes") is not None:
                raise RuntimeError("Broker terminal custody/policy unproven")
            permit = json.loads((received / "permit.json").read_text(encoding="utf-8-sig"))
            acknowledgements = []
            for line in (received / "broker.stdout.log").read_text(encoding="utf-8-sig").splitlines():
                try:
                    ack = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ack, dict) and ack.get("state") == "WORKING":
                    acknowledgements.append(ack)
            validate_custody_join(request, meta, result, state, permit, acknowledgements)
            if request["platform"] == "windows":
                proof = state.get("job_cleanup_proof", {})
                if proof.get("active_processes") != 0 or proof.get("forced_termination") is not False:
                    raise RuntimeError("Natural Windows descendant cleanup unproven")
            elif not state.get("linux_terminal", {}).get("children_absent"):
                raise RuntimeError("Natural Linux descendant cleanup unproven")
            if request["platform"] == "windows" and project_binding(request["owner"], request.get("project")) == "dwp":
                self.authenticate_terminal(request, meta, result, state, received)
        elif result.get("exit") == 0 or not result.get("rejected_before_run"):
            raise RuntimeError("Missing broker terminal state; success cannot claim pre-run rejection")
        meta.update(state="DONE" if result["exit"] == 0 else "FAILED", remote_exit=result["exit"], result=str(received / "result.json"))
        write_json(self.folder / "client.json", meta)
        print(json.dumps(meta))
        return result["exit"]


def workspace_root():
    return Path(os.environ.get("EGP_WORKSPACE_ROOT", Path(__file__).resolve().parents[3])).resolve()


def load_defaults():
    path = workspace_root() / ".egp-data/cache/server-pipeline/defaults.json"
    if not path.is_file():
        raise ValueError("Server defaults are not qualified yet: " + str(path) + "; explicit profiles remain optional overrides, not a local fallback")
    row = json.loads(path.read_bytes())
    if row.get("schema") != "egp-server-defaults-1":
        raise ValueError("Unknown server default configuration")
    return row


def update_control_failure(action, error):
    """Keep original helper exception custody without inferring remote exit."""
    failure = dict(action=action, state="FAILED_ADVISORY", applied=False,
                   error=str(error), error_type=type(error).__name__)
    for name in ("remote_namespace", "remote_state", "control_phase",
                 "worker_submission_attempted", "control_returncode", "recovery_action"):
        failure[name] = getattr(error, name, None)
    failure["remote_work_cancelled"] = False
    if isinstance(error, subprocess.TimeoutExpired):
        failure["timeout_seconds"] = error.timeout
        if failure["remote_state"] is None:
            failure["remote_state"] = "UNKNOWN_UPDATE_CONTROL"
    for name in ("failure_receipt", "diagnostic_error"):
        if getattr(error, name, None) is not None:
            failure[name] = getattr(error, name)
    return failure


def update_command(args, *, automatic=False):
    import importlib.util
    settings = load_defaults().get("updates", {})
    helper = Path(__file__).with_name("update_helper.py")
    if not helper.is_file() or sha(helper.read_bytes()) != settings.get("helper_sha256"):
        raise ValueError("Qualified updater helper missing or changed")
    spec = importlib.util.spec_from_file_location("egp_server_updater", helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    manifest = args.manifest or Path(__file__).with_name("update-packages.json")
    digest = args.manifest_sha256 if args.manifest else settings.get("manifest_sha256")
    if not digest:
        raise ValueError("An explicit manifest requires its expected --manifest-sha256")
    folder = Path(args.receipts).resolve() / uuid.uuid4().hex
    folder.mkdir(parents=True, exist_ok=False)
    try:
        receipt = module.run_update(args.command, manifest, digest, ssh_config=args.ssh_config,
                                    existing_archive=args.existing_archive)
    except BaseException as error:
        failure = update_control_failure(args.command, error)
        error.control_failure = failure
        evidence = folder / ("update-timeout.json" if isinstance(error, subprocess.TimeoutExpired)
                             else "update-control-failure.json")
        try:
            write_json(evidence, failure)
        except Exception as diagnostic_error:
            error.diagnostic_error = str(diagnostic_error)
            failure["diagnostic_error"] = str(diagnostic_error)
            print("Update failure diagnostic publication unavailable: " + json.dumps(failure), file=sys.stderr)
        else:
            error.failure_receipt = str(evidence)
        raise
    write_json(folder / "update-receipt.json", receipt)
    print(json.dumps({"action": args.command, "receipt": str(folder / "update-receipt.json"),
                      "applied": receipt.get("applied"), "automatic": automatic}))
    return receipt


def verified_source_root():
    settings = load_defaults()
    receipt = workspace_root() / settings["checkout_receipt"]
    row = json.loads(receipt.read_bytes())
    if row.get("state") != "READY_VERIFIED_DEV_CHECKOUT" or row.get("root_head") != settings["root_head"]:
        raise ValueError("Selected development checkout successor is not verified yet; previous checkout is preserved")
    source = Path(row["source"]).resolve()
    if not source.is_relative_to(workspace_root() / ".egp-data/dev") or not (source / ".git").exists():
        raise ValueError("Genuine development source must remain within owned .egp-data/dev")
    components = row.get("components", [])
    if not components:
        raise ValueError("Verified recursive component custody is missing")
    pinned = {component["path"]: component["head"] for component in components}
    if len(pinned) != len(components) or pinned.get(".") != settings["root_head"]:
        raise ValueError("Development component receipt set is invalid")
    discovered = {"."}
    for component in components:
        relative = PurePosixPath(component["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Development component traversal forbidden")
        path = source if component["path"] == "." else source / component["path"]
        head = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
        if head != component["head"]:
            raise ValueError("Explicit component pin changed: " + component["path"])
        tree = subprocess.check_output(["git", "-C", str(path), "ls-tree", "-rz", "HEAD"])
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            meta, name = entry.split(b"\t", 1)
            mode, kind, oid = meta.decode().split()
            if kind == "commit":
                child = os.fsdecode(name) if component["path"] == "." else component["path"] + "/" + os.fsdecode(name)
                if pinned.get(child) != oid:
                    raise ValueError("Development gitlink differs from selected component: " + child)
                discovered.add(child)
    if discovered != set(pinned):
        raise ValueError("Development component graph has unbound repositories")
    return source


def prepare_default_output(request, args):
    validate_request(request, args.platform)
    folder = Path(args.receipts).resolve() / ("output-preflight-" + uuid.uuid4().hex)
    folder.mkdir(parents=True, exist_ok=False)
    client = Client(args.ssh_config, folder)
    root = request["output"]
    identity = {key: request[key] for key in ("owner", "candidate", "platform", "source", "output")}
    code = "from pathlib import Path;import os,json,stat\n"
    code += "root=Path(" + repr(root) + ");identity=" + repr(identity) + "\n"
    code += "assert not any(p.is_symlink() or (os.name=='nt' and p.exists() and getattr(p.lstat(),'st_file_attributes',0)&1024) for p in [root,*root.parents]),'Output link/reparse forbidden'\n"
    code += "root.mkdir(parents=True,exist_ok=True);marker=root/'.pipeline-owner.json'\n"
    code += "if marker.exists():assert json.loads(marker.read_bytes())==identity,'Output owner/candidate mismatch'\n"
    code += "else:\n with marker.open('x') as f:json.dump(identity,f,sort_keys=True)\n"
    code += "for name in ['config','temp','cache/xmake-global','cache/dotnet','cache/nuget']:\n p=root/name;assert not any(x.is_symlink() or (os.name=='nt' and x.exists() and getattr(x.lstat(),'st_file_attributes',0)&1024)for x in [p,*p.parents]);p.mkdir(parents=True,exist_ok=True)\n"
    code += "print(json.dumps(identity))\n"
    bootstrap = "exec(bytes.fromhex('" + code.encode().hex() + "').decode())"
    argv = [PYTHON, "-I", "-B", "-c", bootstrap] if args.platform == "windows" else ["wsl.exe", "--distribution", "DevBuild-Fedora-45", "--user", "devbuild", "--exec", "/usr/bin/python3", "-I", "-B", "-c", bootstrap]
    if client.ps("& " + " ".join(quote(x) for x in argv) + ";exit $LASTEXITCODE", "prepare-output"):
        raise RuntimeError("Owned default output preflight failed: " + str(folder))


def graph_stamp(root, module):
    inventory = module._graph_inventory(root, {})
    rows = []
    for component in inventory:
        path = root if component["path"] == "." else root / component["path"]
        status = module._status(path)
        snapshot = module._graph_snapshot(path, module._gitlinks(path))
        rows.append(dict(component=component, status_sha256=sha(status), dirty_identity=snapshot))
    return sha(json.dumps(rows, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode())


def capture_default_graph(root, module):
    # Capture/cache bookkeeping is shared across Windows and Linux callers.
    import fcntl
    cache = workspace_root() / ".egp-data/cache/server-pipeline"
    cache.mkdir(parents=True, exist_ok=True)
    with (cache / "capture.lock").open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        return _capture_default_graph_locked(root, module)


def _capture_default_graph_locked(root, module):
    cache = workspace_root() / ".egp-data/cache/server-pipeline"
    key = cache / ("graph-" + sha(os.fsencode(root)) + ".json")
    stamp = graph_stamp(root, module)
    implementation = file_sha(Path(module.__file__))
    if key.is_file():
        old = json.loads(key.read_bytes())
        if old.get("stamp") == stamp and old.get("implementation") == implementation:
            capture = old["capture"]
            packet = Path(capture["packet"]["path"])
            if packet.is_file() and packet.stat().st_size == capture["packet"]["bytes"] and graph_stamp(root, module) == stamp:
                return capture
    destination = cache / "captures" / uuid.uuid4().hex
    launch = cache / "capture-current.json"
    write_json(launch, dict(state="WORKING_SOURCE_CAPTURE", pid=os.getpid(), source=str(root), output=str(destination),
        stamp=stamp, compilation=False, canonical_metadata_mutation=False))
    capture = module.capture_graph(root, destination)
    if graph_stamp(root, module) != stamp:
        raise RuntimeError("Development graph changed during capture; preserved snapshot, do not dispatch it")
    write_json(key, dict(stamp=stamp, implementation=implementation, capture=capture))
    write_json(launch, dict(state="DONE_SOURCE_CAPTURE", pid=os.getpid(), source=str(root), candidate=capture["candidate_id"], output=str(destination)))
    return capture


def default_request(args):
    """Select qualified server tools; project builds capture the genuine graph."""
    import copy
    settings = load_defaults()
    seed = settings["platforms"][args.platform]
    if not args.argv or args.argv[0] != "--" or len(args.argv) < 2:
        raise ValueError("xmake requires -- followed by argv")
    tail = args.argv[1:]
    metadata = tail in (["--help"], ["-h"], ["--version"], ["-v"])
    boundary = seed["output_boundary"]
    if metadata:
        output = boundary + "/secondary/pipeline-defaults/metadata/" + uuid.uuid4().hex
        source = seed["source_toolroot"]
        candidate = "qualified-tool-" + seed["executable_sha256"]
        receipt_sha = seed["executable_sha256"]
    else:
        import git_sync
        checkout_file = workspace_root() / settings["checkout_receipt"]
        checkout = json.loads(checkout_file.read_bytes())
        if checkout.get("state") != "READY_VERIFIED_DEV_CHECKOUT" or checkout.get("root_head") != settings["root_head"]:
            raise ValueError("Development checkout is not verified for the selected source; preserve prior checkout and complete its owned successor")
        root = verified_source_root()
        if subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip() != settings["root_head"]:
            raise ValueError("Development HEAD diverged from explicitly selected source; no automatic pin change")
        capture = capture_default_graph(root, git_sync)
        candidate = capture["candidate_id"]
        remote = seed["source_boundary"] + "/source-snapshots/" + candidate
        sync_args = argparse.Namespace(platform=args.platform, root=root, base=settings["root_head"],
            graph=True, pin_overlay=None, project="egp", owner="EGP-SECONDARY/default-pipeline",
            remote_source=remote, receipts=str(workspace_root() / ".egp-data/remote/default-source"),
            ssh_config=args.ssh_config, capture_override=capture, reuse=True)
        if sync_source(sync_args):
            raise RuntimeError("Source materialization failed; preserved transfer evidence")
        source = sync_args.sync_result["result"]["source"]
        receipt_sha = sha(json.dumps(sync_args.sync_result["result"], sort_keys=True, separators=(",", ":")).encode())
        output = boundary + "/secondary/pipeline-defaults/build/" + candidate
    environment = dict(seed["environment"])
    environment.update({key: value.replace("{output}", output) for key, value in seed["per_output_environment"].items()})
    request = dict(schema=1, platform=args.platform, kind="compile", owner="EGP-SECONDARY/default-pipeline",
        candidate=candidate, source_receipt_sha256=receipt_sha, source=source, output=output,
        argv=[seed["executable"]], jobs=32, resource_policy="os-managed-uncapped",
        environment=environment, toolchain=copy.deepcopy(seed["toolchain"]))
    request["managed_contract"] = {"SDK":"11.0.101", "runtime":"11.0.1", "framework":"net11.0", "other_major_fallback":False}
    if args.platform == "linux":
        request.update(distro=seed["distro"], linux=copy.deepcopy(seed["linux"]))
    else:
        request["windows_cwd"] = source
    prepare_default_output(request, args)
    if not metadata:
        # Configuration is a separate, receipted command; requested argv remains intact.
        config_key = workspace_root() / ".egp-data/cache/server-pipeline/configured" / args.platform / (candidate + ".json")
        if not config_key.is_file():
            config_key.parent.mkdir(parents=True, exist_ok=True)
            profile = config_key.with_suffix(".profile.json")
            write_json(profile, request)
            configure = ["f", "-y", "-p", args.platform, "-a", "x64" if args.platform == "windows" else "x86_64",
                         "-m", "debug", "-o", output + "/build", "--egp_generated_root=" + output + "/.egp-data",
                         "--egp_mono=y", "--egp_graphics=vulkan", "--egp_python=" + (PYTHON if args.platform == "windows" else "/usr/bin/python3")]
            config_args = argparse.Namespace(command="xmake", platform=args.platform, request=None, profile=profile,
                argv=["--", *configure], receipts=args.receipts, ssh_config=args.ssh_config)
            rc = submit(config_args)
            if rc:
                raise RuntimeError("Default project configure failed; preserved exact receipt, no compiler launched")
            write_json(config_key, dict(candidate=candidate, source=source, output=output, configured=True))
    return request


def automatic_updates(args):
    """Invocation-triggered check/stage; never select or apply a new version."""
    path = workspace_root() / ".egp-data/cache/server-pipeline/last-update.json"
    settings = load_defaults()
    identity = settings["updates"]
    diagnostics = []
    raw = None
    try:
        raw = path.read_bytes()
        old = json.loads(raw)
        if not isinstance(old, dict):
            raise ValueError("Optional update cache must be a JSON object")
        timestamp = old.get("time")
        if type(timestamp) not in (int, float) or not math.isfinite(timestamp):
            raise ValueError("Optional update cache timestamp must be finite numeric data")
        age = time.time() - timestamp
        if not math.isfinite(age) or age < 0:
            raise ValueError("Optional update cache age must be finite and nonnegative")
        if old.get("pins") == identity and old.get("complete") is True and age < 600:
            return
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError, OverflowError) as error:
        diagnostic = dict(state="OPTIONAL_CACHE_MISS", path=str(path), error=str(error),
                          error_type=type(error).__name__, cache_sha256=sha(raw) if raw is not None else None,
                          cache_bytes=len(raw) if raw is not None else None)
        diagnostics.append(diagnostic)
        print("Automatic update cache unavailable: " + json.dumps(diagnostic), file=sys.stderr)
    rows = []
    for action in ("update-check", "update-stage"):
        update_args = argparse.Namespace(command=action, manifest=None, manifest_sha256=None, existing_archive=None,
            ssh_config=args.ssh_config, receipts=str(workspace_root() / ".egp-data/remote/updates"))
        try:
            receipt = update_command(update_args, automatic=True)
            rows.append(dict(action=action, receipt=receipt))
        except Exception as error:
            failure = update_control_failure(action, error)
            if getattr(error, "control_failure", None) is not None:
                failure["control_failure"] = error.control_failure
            rows.append(failure)
            print("Automatic update staging unavailable: " + str(error), file=sys.stderr)
    record = dict(time=time.time(), pins=identity, actions=rows, applied=False,
                  complete=all("receipt" in row for row in rows), cache_diagnostics=diagnostics)
    try:
        write_json(path, record)
    except OSError as error:
        record["publication_error"] = dict(path=str(path), error=str(error), error_type=type(error).__name__)
        # Preserve inline evidence even if the independent diagnostic path also
        # cannot be written. Optional cache persistence never gates a build.
        print("Automatic update cache publication unavailable: " + json.dumps(record), file=sys.stderr)
        try:
            folder = workspace_root() / ".egp-data/remote/updates" / uuid.uuid4().hex
            folder.mkdir(parents=True, exist_ok=False)
            write_json(folder / "update-cache-diagnostic.json", record)
        except OSError as diagnostic_error:
            print("Automatic update cache diagnostic unavailable: " + str(diagnostic_error), file=sys.stderr)


def prepare(args):
    request_path = args.request or args.profile or os.environ.get("EGP_SERVER_PROFILE")
    if not request_path:
        if args.command != "xmake":
            raise ValueError("run requires an explicit frozen --request; xmake has automatic qualified defaults")
        automatic_updates(args)
        r = default_request(args)
        raw = json.dumps(r, sort_keys=True).encode()
    else:
        raw = Path(request_path).read_bytes()
        r = json.loads(raw)
    tail = args.argv
    if args.command == "xmake":
        if not tail or tail[0] != "--" or len(tail) == 1 or not isinstance(r.get("argv"), list) or len(r["argv"]) != 1:
            raise ValueError("xmake requires a one-executable profile and -- followed by unmodified argv")
        if PureWindowsPath(r["argv"][0]).name.lower() not in ("xmake", "xmake.exe"):
            raise ValueError("Profile must pin an xmake executable")
        r["argv"] = [r["argv"][0], *tail[1:]]
        r["kind"] = "compile"
        raw = json.dumps(r, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    elif tail:
        if tail[0] != "--" or len(tail) == 1:
            raise ValueError("run argv must follow --")
        r["argv"] = tail[1:]
        raw = json.dumps(r, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    validate_request(r, args.platform)
    return r, raw


WAIT_POLL_SECONDS = 15
WAIT_PROBE_TIMEOUT_SECONDS = 90
WAIT_TRANSPORT_FAILURES = 40


def wait_probe_script(remote):
    """One short remote check: TERMINAL, WORKING or LOST. It never waits on the server."""
    return ("$root=" + quote(remote) + "; $r=$root+'/result.json'; if(Test-Path -LiteralPath $r){'TERMINAL'; exit 0}; "
            "$s=Get-Content -Raw -LiteralPath ($root+'/submission.json')|ConvertFrom-Json; $p=Get-Process -Id $s.pid -ErrorAction SilentlyContinue; "
            "if($p -and $p.StartTime.ToUniversalTime().ToFileTimeUtc() -eq $s.creation_filetime){'WORKING'; exit 0}; "
            # The controller writes result.json last, so look once more before calling it lost.
            "Start-Sleep -Milliseconds 500; if(Test-Path -LiteralPath $r){'TERMINAL'}else{'LOST'}")


def wait_for_terminal(client, remote, *, sleep=time.sleep):
    """Poll with short connections until the remote job is terminal.

    No SSH session is held between polls, so a long job costs the server one
    brief connection per interval. A failed or timed-out poll is retried; the
    remote job is unaffected by it.
    """
    script = wait_probe_script(remote)
    failures = 0
    while True:
        try:
            code = client.ps(script, "wait", timeout=WAIT_PROBE_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            code = -1
        state = (client.folder / "wait.stdout.log").read_text(encoding="utf-8-sig", errors="replace").strip() if code == 0 else ""
        if state == "TERMINAL":
            return
        if state == "LOST":
            raise RuntimeError("Controller lost without terminal; custody unknown")
        if state == "WORKING":
            failures = 0
        else:
            failures += 1
            if failures >= WAIT_TRANSPORT_FAILURES:
                raise RuntimeError("Wait transport failed; preserve remote custody and use collect")
        sleep(WAIT_POLL_SECONDS)


def submit(args):
    request, raw = prepare(args)
    selected_broker, selected_broker_sha = broker_binding(request)
    if request["platform"] == "windows" and project_binding(request["owner"], request.get("project")) == "dwp" and not DWP_WINDOWS_TERMINAL_QUALIFIED:
        raise RuntimeError("DWP Windows route held for PRIMARY qualified terminal broker handoff; no probe/game dispatch")
    folder = Path(args.receipts).resolve() / uuid.uuid4().hex
    folder.mkdir(parents=True, exist_ok=False)
    client = Client(args.ssh_config, folder)
    sid = "secondary-dispatch-" + folder.name
    remote = ROOT + sid
    frozen = folder / "request.json"
    frozen.write_bytes(raw)
    launcher = Path(__file__).with_name("windows-launch.ps1").read_bytes()
    (folder / "windows-launch.ps1").write_bytes(launcher)
    meta = dict(schema=1, submission_id=sid, host=HOST, state="PREPARED", request_sha256=sha(raw), broker_sha256=selected_broker_sha, broker_path=selected_broker,
                owner=request["owner"], candidate=request["candidate"], source=request["source"], output=request["output"],
                toolchain=request.get("toolchain"), receipts=str(folder), namespace=remote)
    write_json(folder / "client.json", meta)
    try:
        if client.ps("if(Test-Path -LiteralPath " + quote(remote) + "){throw 'Submission namespace already exists'}; New-Item -ItemType Directory -Path " + quote(remote) + "|Out-Null", "namespace"):
            raise RuntimeError("Cannot create new owned submission namespace")
        for name in ("request.json", "windows-launch.ps1"):
            if client.command(["scp", *client.options, str(folder / name), HOST + ":" + remote + "/" + name], "upload-" + name):
                raise RuntimeError("Immutable input upload failed")
        meta["state"] = "SUBMITTING"
        write_json(folder / "client.json", meta)
        # Start a detached server controller. SSH/client death never proves broker death.
        script = "$root=" + quote(remote) + "; "
        script += "if((Get-FileHash -LiteralPath ($root+'/windows-launch.ps1') -Algorithm SHA256).Hash.ToLowerInvariant() -ne " + quote(sha(launcher)) + "){throw 'Launcher hash mismatch'}; "
        script += "& ($root+'/windows-launch.ps1') -Root $root -RequestSha256 " + quote(sha(raw)) + " -Detach; exit $LASTEXITCODE"
        if client.ps(script, "launch"):
            raise RuntimeError("Launch transport failed; remote custody unknown; do not resubmit")
        acknowledgement = json.loads((folder / "launch.stdout.log").read_text(encoding="utf-8-sig"))
        if acknowledgement.get("request_sha256") != meta["request_sha256"] or acknowledgement.get("root") != remote:
            raise ValueError("Remote controller acknowledgement identity mismatch")
        meta.update(state="WORKING", remote_controller=acknowledgement,
                    remote_log=remote + "/broker.stdout.log")
        write_json(folder / "client.json", meta)
        print(json.dumps(meta), flush=True)
        wait_for_terminal(client, remote)
        return client.collect(meta)
    except BaseException as error:
        meta.update(state="REMOTE_STATE_UNKNOWN" if meta["state"] in ("SUBMITTING", "WORKING") else "FAILED_BEFORE_LAUNCH", error=str(error), next="Use collect --submission <client.json>; never blindly resubmit")
        write_json(folder / "client.json", meta)
        raise


def stage_graph_components(client, remote, capture, platform, project, owner):
    # One writer to the shared component cache; no compiler/resource allocation.
    import fcntl
    lock = workspace_root() / (".egp-data/cache/server-pipeline/transport-" + project + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        return _stage_graph_components(client, remote, capture, platform, project, owner)


def _stage_graph_components(client, remote, capture, platform, project, owner):
    """Transfer only missing immutable component ZIPs; never resend a full graph."""
    local = Path(capture["packet"]["path"]).parent
    graph = capture["graph"]
    cas = WINDOWS_ROOT + "/" + project + "/source-packets/sha256"
    windows_header = WINDOWS_ROOT + "/" + project + "/source-packets/assembled/" + client.folder.name
    rows = list({component["packet"]["sha256"]: component["packet"] for component in graph["components"]}.values())
    code = "from pathlib import Path;import os,json,hashlib,stat\n"
    code += "root=Path(" + repr(cas) + ");rows=" + repr(rows) + "\n"
    code += "def safe(p):\n assert not any(x.is_symlink() or(x.exists()and getattr(x.lstat(),'st_file_attributes',0)&1024)for x in [p,*p.parents]),'CAS reparse/link forbidden'\n"
    code += "safe(root);root.mkdir(parents=True,exist_ok=True);missing=[]\n"
    code += "header=Path(" + repr(windows_header) + ");safe(header);header.mkdir(parents=True,exist_ok=False)\n"
    code += "for row in rows:\n p=root/(row['sha256']+'.zip');safe(p)\n if p.exists():\n  with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()\n  assert stat.S_ISREG(p.stat().st_mode) and p.stat().st_size==row['bytes'] and h==row['sha256'],'Existing CAS corruption; preserve it'\n else:missing.append(row['sha256'])\nprint(json.dumps(missing))\n"
    if client.python(code, "component-cache-probe", remote):
        raise RuntimeError("Component CAS verification failed")
    missing = set(json.loads((client.folder / "component-cache-probe.stdout.log").read_text(encoding="utf-8-sig")))
    for index, row in enumerate(rows):
        if row["sha256"] not in missing:
            continue
        source = local / row["path"]
        if file_sha(source) != row["sha256"] or source.stat().st_size != row["bytes"]:
            raise ValueError("Frozen component packet changed")
        partial = cas + "/" + row["sha256"] + ".partial-" + uuid.uuid4().hex
        if client.stream_upload(source, partial, row["sha256"], row["bytes"], "upload-component-" + str(index)):
            raise RuntimeError("Component transfer interrupted; partial namespace retained")
        destination = cas + "/" + row["sha256"] + ".zip"
        script = "$partial=" + quote(partial) + ";$target=" + quote(destination) + ";if((Get-Item -LiteralPath $partial).Length -ne " + str(row["bytes"]) + " -or (Get-FileHash -LiteralPath $partial -Algorithm SHA256).Hash.ToLowerInvariant() -cne " + quote(row["sha256"]) + "){throw 'Component transfer mismatch'};if(Test-Path -LiteralPath $target){if((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -cne " + quote(row["sha256"]) + "){throw 'CAS race mismatch'};Remove-Item -LiteralPath $partial}else{Move-Item -LiteralPath $partial -Destination $target}"
        if client.ps(script, "publish-component-" + str(index)):
            raise RuntimeError("Component publication failed; no source mutation")
    helper = Path(__file__).with_name("source_transport.py")
    inputs = [(local / "graph.json", "graph.json"), (local / graph["manifest"]["path"], graph["manifest"]["path"]), (helper, "source_transport.py")]
    for source, name in inputs:
        if client.command(["scp", *client.options, str(source), HOST + ":" + windows_header + "/" + name], "upload-" + name):
            raise RuntimeError("Graph header/helper transport failed")
        if client.ps("if((Get-FileHash -LiteralPath " + quote(windows_header + "/" + name) + " -Algorithm SHA256).Hash.ToLowerInvariant() -cne " + quote(file_sha(source)) + "){throw 'Header/helper transport mismatch'}", "verify-" + name):
            raise RuntimeError("Graph header/helper transport identity failed")
    header = windows_header
    packet = windows_header + "/source.zip"
    executable = [PYTHON, "-I", "-B", windows_header + "/source_transport.py"]
    if platform == "linux":
        mounted = "/mnt/c/" + windows_header[3:]
        destination = LINUX_ROOT + "/" + project + "/cache/source-packets"
        native_cas = destination + "/sha256"
        header = destination + "/assembled/" + client.folder.name
        bridge = "from pathlib import Path;import shutil,hashlib,os,stat\n"
        bridge += "src=Path(" + repr("/mnt/c/" + cas[3:]) + ");cas=Path(" + repr(native_cas) + ");header=Path(" + repr(header) + ");control=Path(" + repr(mounted) + ");rows=" + repr(rows) + "\n"
        bridge += "def safe(p):\n assert not any(x.is_symlink()for x in [p,*p.parents]),'Ext4 cache link forbidden'\n"
        bridge += "safe(cas);safe(header);cas.mkdir(parents=True,exist_ok=True);header.mkdir(parents=True,exist_ok=False)\n"
        bridge += "for row in rows:\n target=cas/(row['sha256']+'.zip');safe(target)\n if target.exists():\n  with target.open('rb') as f:assert target.stat().st_size==row['bytes'] and hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']\n  continue\n source=src/(row['sha256']+'.zip');safe(source);before=source.stat();tmp=target.with_name(target.name+'.partial-'+str(os.getpid()))\n with source.open('rb') as a,tmp.open('xb') as b:shutil.copyfileobj(a,b,1024*1024)\n after=source.stat();assert(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)\n with tmp.open('rb') as f:assert tmp.stat().st_size==row['bytes'] and hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']\n if target.exists():\n  with target.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==row['sha256']\n  tmp.unlink()\n else:tmp.chmod(0o444);os.rename(tmp,target)\n"
        bridge += "for name in ['graph.json'," + repr(graph["manifest"]["path"]) + ",'source_transport.py']:\n source=control/name;safe(source);shutil.copyfile(source,header/name)\n"
        if client.python(bridge, "stage-ext4-components", remote, platform="linux"):
            raise RuntimeError("Bounded ext4 component stage failed; preserve partials")
        cas = native_cas
        packet = header + "/source.zip"
        executable = ["wsl.exe", "--distribution", "DevBuild-Fedora-45", "--user", "devbuild", "--exec", "/usr/bin/python3", "-I", "-B", header + "/source_transport.py"]
    command = [*executable, "--header-dir", header, "--cas-dir", cas, "--output", packet,
               "--candidate", capture["candidate_id"], "--platform", platform, "--project", project, "--owner", owner]
    if client.ps("& " + " ".join(quote(x) for x in command) + ";exit $LASTEXITCODE", "assemble-components"):
        raise RuntimeError("Bound component graph assembly failed")
    write_json(client.folder / "component-transfer.json", dict(candidate=capture["candidate_id"], platform=platform,
        transferred_components=len(missing), reused_components=len(rows)-len(missing),
        transferred_bytes=sum(row["bytes"] for row in rows if row["sha256"] in missing), assembled_packet=packet))
    return packet


def load_source_result(path, descriptor):
    """Verify an owned fetched UTF-8 receipt before consuming its identities."""
    path = Path(path)
    size, expected = descriptor.get("result_bytes"), descriptor.get("result_sha256")
    if (type(size) is not int or not 0 < size <= 64 * 1024 * 1024
            or not isinstance(expected, str) or not re.fullmatch("[0-9a-f]{64}", expected)
            or path.is_symlink() or not path.is_file() or path.stat().st_size != size
            or file_sha(path) != expected):
        raise ValueError("Fetched source receipt hash/size mismatch")
    return json.loads(path.read_text(encoding="utf-8"))


def sync_source(args):
    import git_sync
    import zipfile
    path_type = PureWindowsPath if args.platform == "windows" else PurePosixPath
    remote_source = path_type(args.remote_source)
    owner = args.owner or ("EGP-SECONDARY" if args.project in (None, "egp") else None)
    project = project_binding(owner, args.project)
    owned = path_type(WINDOWS_ROOT + "/" + project if args.platform == "windows" else LINUX_ROOT + "/" + project)
    if not remote_source.is_absolute() or not remote_source.is_relative_to(owned) or remote_source == owned or ".." in remote_source.parts:
        raise ValueError("New absolute owned platform source namespace required")
    folder = Path(args.receipts).resolve() / uuid.uuid4().hex
    folder.mkdir(parents=True, exist_ok=False)
    graph = getattr(args, "graph", False)
    if graph:
        capture = getattr(args, "capture_override", None) or git_sync.capture_graph(Path(args.root), folder / "capture", getattr(args, "pin_overlay", None))
        packet = Path(capture["packet"]["path"])
    else:
        capture = git_sync.capture(Path(args.root), folder / "capture", args.base)
        packet = folder / "source.zip"
        with zipfile.ZipFile(packet, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted((folder / "capture").rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(folder / "capture").as_posix())
    client = Client(args.ssh_config, folder)
    remote = ROOT + "secondary-sync-" + folder.name
    meta = dict(state="CAPTURED", candidate_id=capture["candidate_id"], head=capture["head"],
                project=project, owner=owner, remote_source=str(remote_source), namespace=remote, receipts=str(folder))
    write_json(folder / "sync.json", meta)
    if client.ps("if(Test-Path -LiteralPath " + quote(remote) + "){throw 'Existing sync namespace'}; New-Item -ItemType Directory -Path " + quote(remote) + "|Out-Null", "namespace"):
        raise RuntimeError("Cannot create immutable transfer namespace")
    reuse = False
    if graph and getattr(args, "reuse", False):
        if args.platform == "windows":
            probe = "Test-Path -LiteralPath " + quote(str(remote_source))
        else:
            probe = "& wsl.exe --distribution DevBuild-Fedora-45 --user devbuild --exec /usr/bin/test -e " + quote(str(remote_source)) + "; if($LASTEXITCODE -eq 0){'True'}else{'False'}"
        if client.ps(probe, "reuse-probe"):
            raise RuntimeError("Cannot determine immutable source existence")
        reuse = (folder / "reuse-probe.stdout.log").read_text(encoding="utf-8-sig").strip() == "True"
    graph_packet = stage_graph_components(client, remote, capture, args.platform, project, owner) if graph and not reuse else None
    receiver = Path(__file__).with_name("git_sync.py")
    inputs = [(receiver, "git_sync.py")] if graph else [(packet, "source.zip"), (receiver, "git_sync.py")]
    for path, name in inputs:
        expected = file_sha(path)
        if client.command(["scp", *client.options, str(path), HOST + ":" + remote + "/" + name], "upload-" + name):
            raise RuntimeError("Source transfer failed; preserve partial namespace")
        if client.ps("if((Get-FileHash -LiteralPath " + quote(remote + "/" + name) + " -Algorithm SHA256).Hash.ToLowerInvariant() -cne " + quote(expected) + "){throw 'Source transport hash mismatch'}", "verify-" + name):
            raise RuntimeError("Source transport hash mismatch")
    argv = [PYTHON, "-I", "-B", remote + "/git_sync.py", "receive", "--packet", remote + "/source.zip",
            "--output", str(remote_source), "--candidate", capture["candidate_id"]]
    if args.platform == "linux":
        mounted = "/mnt/c/" + remote[len("C:/"):]
        argv = ["wsl.exe", "--distribution", "DevBuild-Fedora-45", "--user", "devbuild", "--exec",
                "/usr/bin/python3", "-I", "-B", mounted + "/git_sync.py", "receive", "--platform", "linux",
                "--packet", mounted + "/source.zip", "--output", str(remote_source),
                "--candidate", capture["candidate_id"]]
    if graph:
        argv[argv.index("receive")] = "receive-graph"
        if graph_packet is not None:
            argv[argv.index("--packet") + 1] = graph_packet
        if reuse:
            argv[argv.index("receive-graph")] = "verify-graph"
            index = argv.index("--packet")
            del argv[index:index + 2]
    argv.extend(["--project", project, "--owner", owner])
    script = "& " + quote(argv[0]) + " " + " ".join(quote(x) for x in argv[1:]) + "; exit $LASTEXITCODE"
    if graph and args.platform == "windows":
        # Keep the complete receipt out of the Windows PowerShell native stdout
        # channel. Only its bounded descriptor crosses that channel; SCP fetches
        # the exact UTF-8 bytes into this new owned namespace afterwards.
        result_file = remote + "/materialize-result.json"
        code = "from pathlib import Path;import hashlib,importlib.util,json,os\n"
        code += "helper=Path(" + repr(remote + "/git_sync.py") + ");assert hashlib.sha256(helper.read_bytes()).hexdigest()==" + repr(file_sha(receiver)) + "\n"
        code += "spec=importlib.util.spec_from_file_location('source_receiver',helper);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)\n"
        if reuse:
            code += "result=g.verify_graph(Path(" + repr(str(remote_source)) + ")," + repr(capture["candidate_id"]) + ",'windows'," + repr(project) + "," + repr(owner) + ")\n"
        else:
            code += "result=g.materialize_graph(Path(" + repr(graph_packet) + "),Path(" + repr(str(remote_source)) + ")," + repr(capture["candidate_id"]) + ",'windows'," + repr(project) + "," + repr(owner) + ")\n"
        code += "raw=(json.dumps(result,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\\n').encode('utf-8');dest=Path(" + repr(result_file) + ")\n"
        code += "with dest.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())\n"
        code += "print(json.dumps(dict(state='SOURCE_RECEIPT_FILE_READY',pid=os.getpid(),result_bytes=len(raw),result_sha256=hashlib.sha256(raw).hexdigest())))\n"
        rc = client.python(code, "materialize", remote)
    else:
        rc = client.ps(script, "materialize")
    if rc:
        meta.update(state="FAILED_PRESERVED", exit=rc)
        write_json(folder / "sync.json", meta)
        return rc
    if graph and args.platform == "windows":
        descriptor = json.loads((folder / "materialize.stdout.log").read_text(encoding="utf-8-sig"))
        if descriptor.get("state") != "SOURCE_RECEIPT_FILE_READY":
            raise ValueError("Source receipt descriptor missing")
        fetched = folder / "materialize-result.json"
        if client.command(["scp", *client.options, HOST + ":" + result_file, str(fetched)], "fetch-source-result"):
            raise RuntimeError("Completed source receipt fetch failed; preserve source and namespace")
        result = load_source_result(fetched, descriptor)
        meta["receipt_transport"] = descriptor
    else:
        result = json.loads((folder / "materialize.stdout.log").read_text(encoding="utf-8-sig"))
    actual_head = result.get("head", result.get("repositories", {}).get(".", {}).get("head"))
    if result.get("candidate_id") != capture["candidate_id"] or actual_head != capture["head"]:
        raise ValueError("Materialized source identity mismatch")
    meta.update(state="DONE_SYNC_ONLY", result=result)
    args.sync_result = meta
    write_json(folder / "sync.json", meta)
    print(json.dumps({k: meta[k] for k in ("state", "candidate_id", "head", "remote_source", "receipts")}))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("source-root", help="verify and print genuine selected local development checkout")
    for name in ("xmake", "run"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--platform", choices=("linux", "windows"), required=True)
        cmd.add_argument("--request", type=Path)
        cmd.add_argument("--profile", type=Path)
        cmd.add_argument("--ssh-config", default=str(Path.home() / ".ssh" / HOST / "ssh_config"))
        cmd.add_argument("--receipts", default=".egp-data/remote/dispatcher")
        cmd.add_argument("argv", nargs=argparse.REMAINDER)
    for name in ("update-check", "update-stage"):
        cmd = sub.add_parser(name, help="check or stage pinned updates on dev-server; never apply")
        cmd.add_argument("--manifest", type=Path)
        cmd.add_argument("--manifest-sha256")
        cmd.add_argument("--existing-archive")
        cmd.add_argument("--receipts", default=".egp-data/remote/updates")
        cmd.add_argument("--ssh-config", default=str(Path.home() / ".ssh" / HOST / "ssh_config"))
    cmd = sub.add_parser("collect", help="collect an existing submission without running it again")
    cmd.add_argument("--submission", required=True, type=Path)
    cmd.add_argument("--ssh-config", default=str(Path.home() / ".ssh" / HOST / "ssh_config"))
    cmd = sub.add_parser("sync", help="capture genuine Git + dirty overlay and materialize a new server source")
    cmd.add_argument("--platform", choices=("linux", "windows"), required=True)
    cmd.add_argument("--root", required=True, type=Path)
    cmd.add_argument("--graph", action="store_true", help="capture and verify exact child repositories too")
    cmd.add_argument("--pin-overlay", type=Path, help="explicit documented child-pin changes, never inferred")
    cmd.add_argument("--base")
    cmd.add_argument("--remote-source", required=True)
    cmd.add_argument("--project", choices=("egp", "dwp"))
    cmd.add_argument("--owner", help="Explicit EGP-/DWP- owner; DWP never inferred from a path")
    cmd.add_argument("--receipts", default=".egp-data/remote/sync")
    cmd.add_argument("--ssh-config", default=str(Path.home() / ".ssh" / HOST / "ssh_config"))
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "source-root":
            print(verified_source_root())
            return 0
        if args.command in ("update-check", "update-stage"):
            update_command(args)
            return 0
        if args.command == "sync":
            return sync_source(args)
        if args.command == "collect":
            meta = json.loads(args.submission.read_bytes())
            if not re.fullmatch("secondary-dispatch-[0-9a-f]{32}", meta.get("submission_id", "")):
                raise ValueError("Invalid owned submission identity")
            return Client(args.ssh_config, args.submission.resolve().parent).collect(meta)
        if args.command == "xmake" and not (args.request or args.profile or os.environ.get("EGP_SERVER_PROFILE")):
            import fcntl
            lock = workspace_root() / (".egp-data/cache/server-pipeline/default-" + args.platform + ".lock")
            lock.parent.mkdir(parents=True, exist_ok=True)
            with lock.open("a+") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise RuntimeError("An owned default " + args.platform + " command is active; preserve its output and collect its terminal")
                return submit(args)
        return submit(args)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print("server_pipeline: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
