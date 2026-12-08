"""Fail-closed dev-server/Fedora WSL adapter; never execute a local build.

The shared server_pipeline owns source synchronization and cross-OS admission.
This adapter accepts its immutable request and hands it to linux_resource.py on
ext4. Provisioning belongs exclusively to DWP-SECONDARY. No distro is installed,
registered, restarted, made default, or selected implicitly here.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess
import sys
import time
import uuid

sys.dont_write_bytecode = True
DISTRO = "DevBuild-Fedora-45"
REMOTE_ROOT = "/srv/devbuild/egp"
SCHEMA = 1


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ext4_path(value, root=REMOTE_ROOT):
    p = PurePosixPath(str(value))
    if not p.is_absolute() or ".." in p.parts or p == PurePosixPath(root) or not p.is_relative_to(root):
        raise ValueError("Explicit isolated path beneath " + root + " required; /mnt/c is forbidden")
    return str(p)


def ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def read_json(path):
    data = Path(path).read_bytes()
    return json.loads(data), digest(data)


def readiness(path, expected_sha256):
    row, sha = read_json(path)
    if sha != expected_sha256:
        raise ValueError("Provisioning handoff hash mismatch")
    if row.get("owner") != "DWP-SECONDARY" or row.get("state") != "READY_EGP_TOOLCHAIN":
        raise ValueError("Explicit DWP-SECONDARY provisioning handoff required")
    if row.get("distro") != DISTRO or row.get("wsl_version") != 2 or row.get("fedora_release") != "45":
        raise ValueError("Only the handed-off Fedora45 WSL2 distro is supported")
    if row.get("package_manager_idle") is not True or row.get("provisioning_complete") is not True:
        raise ValueError("Provisioner must finish and release the sole package-manager writer")
    if type(row.get("uid")) is not int or row["uid"] < 0 or not re.fullmatch(r"[a-z_][a-z0-9_-]*", row.get("user", "")):
        raise ValueError("Verified Linux user/UID required")
    return row, sha


class FedoraWSL:
    def __init__(self, args):
        self.args = args
        if args.ssh_host != "dev-server":
            raise ValueError("Linux compilation and headless execution are dev-server only")
        self.config = Path(args.ssh_config).expanduser().resolve()
        if not self.config.is_file():
            raise ValueError("Existing authenticated SSH config required; no key provisioning")
        self.output = Path(args.receipts).resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        self.run_id = uuid.uuid4().hex
        self.records = []

    def ps(self, script, label, timeout=None):
        prelude = "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);\n"
        encoded = base64.b64encode((prelude + script).encode("utf-16le")).decode("ascii")
        command = ["ssh", "-F", str(self.config), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "dev-server", "powershell -NoProfile -NonInteractive -EncodedCommand " + encoded]
        if len(command[-1])>24000:raise ValueError("Complete encoded SSH command exceeds qualified Windows native-argv limit")
        row = dict(schema=SCHEMA, owner="EGP-PRIMARY", host="dev-server", run_id=self.run_id, command=command, started=time.time(), state="WORKING")
        path = self.output / (self.run_id + "-" + label + ".json")
        path.write_text(json.dumps(row, indent=2) + "\n")
        with (self.output / (self.run_id + "-" + label + ".stdout.log")).open("wb") as out, (self.output / (self.run_id + "-" + label + ".stderr.log")).open("wb") as err:
            proc = subprocess.Popen(command, stdout=out, stderr=err)
            row["ssh_pid"] = proc.pid
            path.write_text(json.dumps(row, indent=2) + "\n")
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                # Loss of SSH is not proof that an owned remote job is dead.
                row.update(state="REMOTE_STATE_UNKNOWN", finished=time.time(), cleanup="Do not remove a remote lease or resubmit; reconcile recorded PID/log first")
                path.write_text(json.dumps(row, indent=2) + "\n")
                raise
            except BaseException as error:
                # An interrupted client has not established remote completion.
                # Retain the exact local transport PID/logs without terminating
                # a possibly healthy remote writer or silently losing custody.
                row.update(state="REMOTE_STATE_UNKNOWN", finished=time.time(),
                           control_error=type(error).__name__,
                           cleanup="Preserve transport/remote processes; reconcile recorded PID/log/terminal before resubmission")
                path.write_text(json.dumps(row, indent=2) + "\n")
                raise
        acknowledgements=[]
        for line in (self.output/(self.run_id+"-"+label+".stdout.log")).read_text(errors="replace").splitlines():
            try:ack=json.loads(line)
            except ValueError:continue
            if isinstance(ack,dict)and ack.get("state")=="WORKING"and ack.get("run_id")and ack.get("controller"):
                acknowledgements.append(ack)
        row["remote_acknowledgements"]=acknowledgements
        unknown=rc==255 and label in ("xmake","run","bootstrap")
        row.update(state="REMOTE_STATE_UNKNOWN"if unknown else("DONE"if rc==0 else"FAILED"),exit=rc,finished=time.time())
        if unknown:row["next"]="Reconcile acknowledged server run/PID/permit/terminal before resubmission; transport exit is not product terminal"
        path.write_text(json.dumps(row, indent=2) + "\n")
        self.records.append(row)
        return rc

    def inventory(self):
        # Listing does not launch, install, unregister, or change a distro.
        return self.ps("$os=Get-CimInstance Win32_OperatingSystem; $cpu=Get-CimInstance Win32_ComputerSystem; $names=@(& wsl.exe --list --quiet)|ForEach-Object { ($_ -replace [char]0,'').Trim() }|Where-Object { $_ }; if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}; [ordered]@{schema=1;host=$env:COMPUTERNAME;logical_cpus=$cpu.NumberOfLogicalProcessors;physical_total_bytes=[int64]$os.TotalVisibleMemorySize*1024;physical_available_bytes=[int64]$os.FreePhysicalMemory*1024;commit_available_bytes=[int64]$os.FreeVirtualMemory*1024;distros=$names;requested_distro='DevBuild-Fedora-45';mutation=$false}|ConvertTo-Json -Depth 5", "inventory", 30)

    def wsl(self, code, label, *, user, timeout=None):
        # A quote-free outer native argv avoids PowerShell5 CRT double-quote loss.
        # Python's single-quoted hex literal survives native Windows argv parsing.
        bootstrap = "exec(bytes.fromhex('" + code.encode("utf-8").hex() + "').decode())"
        if len(bootstrap) > 7000:
            raise ValueError("Control payload too large; source/artifact transfer belongs to git_sync/collect")
        script = "$names=@(& wsl.exe --list --quiet)|ForEach-Object { ($_ -replace [char]0,'').Trim() }; if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}; if(-not ($names -ccontains 'DevBuild-Fedora-45')){throw 'Provisioned Fedora distro absent; no fallback'}; $code=" + ps_quote(bootstrap) + "; & wsl.exe --distribution 'DevBuild-Fedora-45' --user " + ps_quote(user) + " --exec /usr/bin/python3 -I -c $code; exit $LASTEXITCODE"
        return self.ps(script, label, timeout)

    def preflight(self, provision, provision_sha):
        source = r'''import json,os,pathlib,subprocess,platform
def require(value,message):
    if not value:raise RuntimeError(message)
facts=dict(x.split('=',1)for x in pathlib.Path('/etc/os-release').read_text().splitlines()if '='in x)
require(facts.get('ID','').strip('"')=='fedora'and facts.get('VERSION_ID','').strip('"')=='45','Wrong distribution; no Ubuntu fallback')
require('microsoft'in platform.release().lower()and 'wsl2'in platform.release().lower(),'WSL2 kernel required')
require(os.getuid()==EXPECTED_UID,'Provisioned user/UID mismatch')
root=pathlib.Path('/srv/devbuild/egp');probe=root
while not probe.exists():probe=probe.parent
fs=subprocess.check_output(['findmnt','-n','-o','FSTYPE','-T',str(probe)],text=True).strip();require(fs=='ext4','ext4 root required')
cpus=len(os.sched_getaffinity(0));require(cpus==32,'All32 logicalCPUs required')
require(pathlib.Path('/sys/fs/cgroup/cgroup.controllers').is_file(),'cgroupv2 required')
print(json.dumps(dict(schema=1,state='READY_LINUX_PREFLIGHT',distribution=facts,kernel=platform.release(),uid=os.getuid(),user=EXPECTED_USER,root=str(root),filesystem=fs,logical_cpus=cpus,cgroup=pathlib.Path('/proc/self/cgroup').read_text(),systemd=pathlib.Path('/run/systemd/system').is_dir(),provisioning_sha256=PROVISION_SHA)))
'''
        prefix = "EXPECTED_UID=" + str(provision["uid"]) + ";EXPECTED_USER=" + repr(provision["user"]) + ";PROVISION_SHA=" + repr(provision_sha) + "\n"
        return self.wsl(prefix + source, "preflight", user=provision["user"], timeout=45)

    def submit(self, provision, provision_sha):
        request, request_sha = read_json(self.args.request)
        if request.get("schema") != SCHEMA or request.get("platform") != "linux" or request.get("distro") != DISTRO:
            raise ValueError("Pinned Linux/Fedora request schema required")
        owner = request.get("owner")
        if not isinstance(owner, str) or not owner:
            raise ValueError("Explicit bound owner required")
        project_root = "/srv/devbuild/dwp" if owner.startswith("DWP-") else REMOTE_ROOT
        for key in ("source", "output"):
            ext4_path(request[key], project_root)
        if PurePosixPath(request["source"]).is_relative_to(request["output"]) or PurePosixPath(request["output"]).is_relative_to(request["source"]):
            raise ValueError("Source and mutable output must be separate")
        if not isinstance(request.get("candidate"), str) or not request["candidate"] or not re.fullmatch("[0-9a-f]{64}",request.get("source_receipt_sha256", "")):
            raise ValueError("Immutable Git+overlay candidate/source receipt required")
        if not isinstance(request.get("argv"), list) or not request["argv"] or not all(isinstance(x,str) and '\x00' not in x for x in request["argv"]):
            raise ValueError("Explicit argv required; no shell command or local fallback")
        linux = request.get("linux", {})
        if linux.get("user") != provision["user"] or linux.get("uid") != provision["uid"]:
            raise ValueError("Request must bind exact provisioned Linux user/UID")
        if linux.get("provisioning_receipt_sha256") != provision.get("raw_receipt_sha256", provision_sha):
            raise ValueError("Request must retain exact raw provisioner receipt identity")
        ext4_path(linux.get("resource_helper", ""))
        if not re.fullmatch('[0-9a-f]{64}',linux.get("resource_helper_sha256", "")):
            raise ValueError("Exact immutable Linux resource helper SHA256 required")
        for value in (self.args.remote_python,self.args.remote_broker):
            path=PureWindowsPath(value or "")
            if not path.is_absolute() or ".." in path.parts or str(path).startswith("\\\\"):
                raise ValueError("Qualified absolute Windows Python/broker paths required")
        for value in (self.args.remote_python_sha256,self.args.remote_broker_sha256):
            if not re.fullmatch('[0-9a-f]{64}',value or ""):
                raise ValueError("Exact qualified Python/broker SHA256 required; no invented admission")
        # Copy the immutable request once; its exact hash is also the broker
        # permit identity and the Linux controller identity. No self-referential
        # launch argv or caller-provided resource budget is substituted.
        frozen=self.output/(self.run_id+"-request.json")
        data=Path(self.args.request).read_bytes()
        if digest(data)!=request_sha:raise ValueError("Request changed during capture")
        frozen.write_bytes(data)
        destination="C:/DevBuild/pipeline/submissions/"+request_sha+".json"
        rc=self.ps("New-Item -ItemType Directory -Force -Path 'C:/DevBuild/pipeline/submissions'|Out-Null", "submission-parent",30)
        if rc:return rc
        transfer=["scp","-F",str(self.config),"-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",str(frozen),"dev-server:"+destination]
        copied=subprocess.run(transfer,capture_output=True,text=True)
        atomic_transfer=dict(command=transfer,exit=copied.returncode,stdout=copied.stdout,stderr=copied.stderr,request_sha256=request_sha)
        (self.output/(self.run_id+"-transfer.json")).write_text(json.dumps(atomic_transfer,indent=2)+"\n")
        if copied.returncode:return copied.returncode
        script="".join("if((Get-FileHash -LiteralPath "+ps_quote(path)+" -Algorithm SHA256).Hash.ToLowerInvariant() -ne "+ps_quote(expected)+"){throw 'Pinned pipeline input hash mismatch'}; " for path,expected in [(destination,request_sha),(self.args.remote_python,self.args.remote_python_sha256),(self.args.remote_broker,self.args.remote_broker_sha256)])
        script+="& "+ps_quote(self.args.remote_python)+" "+ps_quote(self.args.remote_broker)+" run --request "+ps_quote(destination)+"; exit $LASTEXITCODE"
        return self.ps(script,self.args.action)

    def bootstrap(self, provision, provision_sha):
        path = ext4_path(self.args.bootstrap_script)
        if not self.args.bootstrap_sha256 or not re.fullmatch('[0-9a-f]{64}',self.args.bootstrap_sha256):
            raise ValueError("Exact reviewed bootstrap script hash required")
        receipt=ext4_path(self.args.remote_provisioning_receipt or "")
        raw_sha=provision.get("raw_receipt_sha256",provision_sha)
        argv=["/usr/bin/systemd-run","--scope","--quiet","--unit=egp-bootstrap-"+self.run_id,"/bin/bash",path,"--receipt",receipt,"--receipt-sha256",raw_sha,"--action",self.args.bootstrap_action,"--system-package-stage"]
        code="import hashlib,os,pathlib\np=pathlib.Path("+repr(path)+");q=pathlib.Path("+repr(receipt)+")\nif hashlib.sha256(p.read_bytes()).hexdigest()!="+repr(self.args.bootstrap_sha256)+" or hashlib.sha256(q.read_bytes()).hexdigest()!="+repr(raw_sha)+":raise RuntimeError('Bootstrap hash mismatch')\nargv="+repr(argv)+";os.execv(argv[0],argv)\n"
        return self.wsl(code,"bootstrap",user="root")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["inventory","preflight","bootstrap","xmake","run"])
    p.add_argument("--ssh-host",default="dev-server")
    p.add_argument("--ssh-config",default=str(Path.home()/".ssh/dev-server/ssh_config"))
    p.add_argument("--receipts",required=True)
    p.add_argument("--provisioning-receipt",type=Path)
    p.add_argument("--provisioning-sha256")
    p.add_argument("--request",type=Path)
    p.add_argument("--resource-helper",default=REMOTE_ROOT+"/tools/linux_resource.py")
    p.add_argument("--resource-helper-sha256")
    p.add_argument("--remote-python")
    p.add_argument("--remote-python-sha256")
    p.add_argument("--remote-broker")
    p.add_argument("--remote-broker-sha256")
    p.add_argument("--bootstrap-script",default=REMOTE_ROOT+"/tools/wsl-bootstrap-egp.sh")
    p.add_argument("--bootstrap-sha256")
    p.add_argument("--remote-provisioning-receipt")
    p.add_argument("--bootstrap-cap-bytes",type=int)
    p.add_argument("--bootstrap-action",choices=["plan","apply","verify"],default="verify")
    a=p.parse_args(argv)
    try:
        remote=FedoraWSL(a)
        if a.action=="inventory":return remote.inventory()
        if not a.provisioning_receipt or not a.provisioning_sha256:raise ValueError("Provisioning readiness/hash required; distro bootstrap is separately owned")
        row,sha=readiness(a.provisioning_receipt,a.provisioning_sha256)
        if a.action=="preflight":return remote.preflight(row,sha)
        if remote.preflight(row,sha):return 1
        if a.action=="bootstrap":return remote.bootstrap(row,sha)
        if not a.request:raise ValueError("Immutable request required")
        return remote.submit(row,sha)
    except (ValueError,KeyError,OSError,subprocess.TimeoutExpired) as error:
        print(str(error),file=sys.stderr);return 2

if __name__=="__main__":raise SystemExit(main())
