"""Common Windows-host admission broker for NTFS Windows and Fedora WSL jobs.

API v1: run --request FILE; verify --permit FILE --request-sha256 SHA;
verify-terminal --terminal FILE --request FILE --request-sha256 SHA --run-id RID
--owner OWNER --candidate CANDIDATE --source SOURCE --output OUTPUT
--source-receipt-sha256 SHA --broker-sha256 SHA; status; host-facts.
Executes only on dev-server Windows. Requests are immutable,
OS-managed uncapped resources; one writer per mutable output. No resource admission or heavy-compiler exclusivity.
No local fallback, distro provisioning, host settings changes or live-lock removal.
"""
from __future__ import annotations
import argparse
import contextlib
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import json
import os
from pathlib import Path, PureWindowsPath
import re
import secrets
import subprocess
import sys
import time
import uuid

SCHEMA = 1
CONTROL = Path('C:/DevBuild/pipeline/control')
RUNS = Path('C:/DevBuild/pipeline/runs')
GIB = 1024**3


def require_host():
    if os.name != 'nt' or os.environ.get('COMPUTERNAME','').upper() != 'DEV-SERVER-WIN':
        raise RuntimeError('Common admission executes only on DEV-SERVER-WIN Windows; no local fallback')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',',':')).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, value):
    path = Path(path)
    temp = path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    with temp.open('xb') as f:
        f.write(json.dumps(value,indent=2).encode()+b'\n');f.flush();os.fsync(f.fileno())
    deadline=time.monotonic()+2
    while True:
        try:os.replace(temp,path);break
        except PermissionError:
            if time.monotonic()>=deadline:raise
            time.sleep(.02)


def process_identity(pid):
    kernel = ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    h=kernel.OpenProcess(0x1000,False,int(pid))
    if not h:
        error=ctypes.get_last_error()
        if error in (87,1168):return None
        raise OSError(error,'Cannot prove process custody')
    try:
        kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        code=wintypes.DWORD();assert kernel.GetExitCodeProcess(h,ctypes.byref(code))
        if code.value!=259:return None
        values=[wintypes.FILETIME()for _ in range(4)]
        kernel.GetProcessTimes.argtypes=[wintypes.HANDLE,*[ctypes.POINTER(wintypes.FILETIME)]*4]
        if not kernel.GetProcessTimes(h,*[ctypes.byref(v)for v in values]):raise ctypes.WinError(ctypes.get_last_error())
        return dict(pid=int(pid),creation_filetime=(values[0].dwHighDateTime<<32)|values[0].dwLowDateTime)
    finally:kernel.CloseHandle(h)


def host_facts():
    class Memory(ctypes.Structure):
        _fields_=[('length',wintypes.DWORD),('load',wintypes.DWORD),('physical_total',ctypes.c_ulonglong),('physical_available',ctypes.c_ulonglong),('commit_limit',ctypes.c_ulonglong),('commit_available',ctypes.c_ulonglong),('virtual_total',ctypes.c_ulonglong),('virtual_available',ctypes.c_ulonglong),('extended',ctypes.c_ulonglong)]
    k=ctypes.WinDLL('kernel32',use_last_error=True);m=Memory();m.length=ctypes.sizeof(m)
    if not k.GlobalMemoryStatusEx(ctypes.byref(m)):raise ctypes.WinError(ctypes.get_last_error())
    # Windows allocation/commit facts, not caller-supplied claimed capacity.
    cpus=os.cpu_count()
    if cpus!=32:raise RuntimeError(f'Expected32 native logicalCPUs; observed{cpus}')
    return dict(schema=SCHEMA,host=os.environ['COMPUTERNAME'],logical_cpus=cpus,physical_total_bytes=m.physical_total,physical_available_bytes=m.physical_available,commit_limit_bytes=m.commit_limit,commit_available_bytes=m.commit_available,captured_unix=time.time())


@contextlib.contextmanager
def ledger_lock():
    import msvcrt
    CONTROL.mkdir(parents=True,exist_ok=True)
    with (CONTROL/'ledger.lock').open('a+b')as f:
        if f.seek(0,2)==0:f.write(b'0');f.flush()
        deadline=time.monotonic()+30
        while True:
            f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);break
            except OSError:
                if time.monotonic()>deadline:raise RuntimeError('Live admission ledger lock busy; never delete it')
                time.sleep(.05)
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def key():
    p=CONTROL/'admission.key'
    try:
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb')as f:f.write(secrets.token_bytes(32));f.flush();os.fsync(f.fileno())
    except FileExistsError:pass
    b=p.read_bytes()
    if len(b)!=32:raise RuntimeError('Admission signing key malformed; never replace it automatically')
    return b


def sign(payload):
    return dict(payload=payload,hmac_sha256=hmac.new(key(),canonical(payload),hashlib.sha256).hexdigest())


def state():
    p=CONTROL/'ledger.json'
    return json.loads(p.read_text())if p.exists()else dict(schema=SCHEMA,runs={})


def save(d):atomic(CONTROL/'ledger.json',d)


def output_key(row):
    # Compare path components, including older ledger rows whose signed request
    # spelling may contain repeated separators or dot components. Keep raw
    # request bytes intact for permit/terminal identity.
    from pathlib import PurePosixPath
    platform = row['platform']
    path = PureWindowsPath(row['output']) if platform == 'windows' else PurePosixPath(row['output'])
    if platform == 'windows':
        # Existing signed ledger rows may predate Win32 alias rejection. Win32
        # removes trailing spaces/dots in components; never release an aliased
        # writer merely because its raw request used a different spelling.
        return platform, tuple(part.rstrip(' .').casefold() for part in path.parts if part.rstrip(' .'))
    return platform, path.parts


def outputs_overlap(row, other):
    platform, parts = output_key(row)
    other_platform, other_parts = output_key(other)
    return platform == other_platform and (
        parts[:len(other_parts)] == other_parts or other_parts[:len(parts)] == parts)


def live_rows(d):
    rows=[]
    for run_id,row in d['runs'].items():
        if row['state']!='WORKING':continue
        observed=process_identity(row['controller']['pid'])
        if observed==row['controller']:rows.append(row);continue
        if row['platform']=='linux' or not row.get('job_assigned',False):
            # A dead Windows wsl.exe/SSH controller does NOT prove Linux exit.
            row['state']='CUSTODY_UNKNOWN';row['next']='Verify exact owned controller/process-tree terminal receipt; no automatic lease recovery'
            rows.append(row)
        else:
            proof=dead_job_proof(row)
            if proof is None:
                row['state']='CUSTODY_UNKNOWN';row['next']='Named Windows Job has no proven zero-member terminal; preserve allocation';rows.append(row)
            else:
                row['state']='RECOVERED_DEAD_WINDOWS_CONTROLLER_ZERO_JOB';row['recovered_unix']=time.time();row['job_cleanup_proof']=proof
    rows.extend(r for r in d['runs'].values()if r['state']in ('LINUX_CUSTODY_UNKNOWN','CUSTODY_UNKNOWN')and r not in rows)
    return rows


def unmanaged_compilers(rows):
    # Existing pre-broker jobs (including xmake9840) must not be ignored.
    script=r"$ErrorActionPreference='Stop'; @(Get-CimInstance Win32_Process|Where-Object { ($_.Name -eq 'xmake.exe' -and $_.CommandLine -notmatch '(?i)\sservice\s+--distcc') -or $_.Name -match '^(cl|link|gcc|g\+\+|cc1|cc1plus|rustc|ninja|MSBuild|csc)\.exe$' -or ($_.Name -eq 'dotnet.exe' -and $_.CommandLine -match '(?i)(\s(build|publish|test|msbuild)\s|csc\.dll|Roslyn)') }|Select-Object ProcessId,ParentProcessId,Name)|ConvertTo-Json -Compress"
    p=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',script],capture_output=True,text=True,timeout=30)
    if p.returncode:raise RuntimeError('Could not measure existing Windows compiler custody')
    raw=json.loads(p.stdout)if p.stdout.strip()else[]
    if isinstance(raw,dict):raw=[raw]
    # An already admitted compile would be rejected by the heavy lease first.
    # Never invent ownership for unregistered compilers or terminate them.
    return raw


def compiler_command(argv):
    """Recognize supported compiler CLIs; declared profiles remain trusted input,
    not a claim that arbitrary program/script internals are compiler-free."""
    parts=[str(x).replace(chr(92),'/').lower()for x in argv]
    commands={'build','b','publish','restore','msbuild','pack','clean'}
    for i,value in enumerate(parts):
        name=value.rsplit('/',1)[-1]
        tail=parts[i+1:]
        if name in ('dotnet','dotnet.exe','dotnet.dll'):
            # Real production factory: dotnet exec <sdk>/dotnet.dll build ...
            if tail and tail[0]=='exec':
                if any(x.rsplit('/',1)[-1]in ('csc.dll','vbc.dll','msbuild.dll')for x in tail):return True
                for j,x in enumerate(tail):
                    if x.rsplit('/',1)[-1]=='dotnet.dll':tail=tail[j+1:];break
            if tail and tail[0]in commands:return True
            if tail and tail[0]in ('run','test')and '--no-build'not in tail:return True
        if name in ('xmake','xmake.exe')and tail and tail[0]in ('build','b','f','config','configure','run','r'):return True
        if name in ('csc.dll','vbc.dll','msbuild.dll'):return True
        if name in ('cl','cl.exe','link','link.exe','gcc','gcc.exe','g++','g++.exe','clang','clang.exe','clang++','clang++.exe','rustc','rustc.exe','msbuild','msbuild.exe','ninja','ninja.exe','make','make.exe','cmake','cmake.exe','cargo','cargo.exe'):
            if len(tail)==1 and tail[0]in ('--version','-dumpversion','--help'):continue
            return True
    return False


def request_file(path):
    data=Path(path).read_bytes();r=json.loads(data)
    if r.get('schema')!=SCHEMA or r.get('platform')not in ('linux','windows')or r.get('kind')not in ('compile','headless'):
        raise ValueError('schema1/platformlinux|windows/kindcompile|headless required')
    if not r.get('owner')or not r.get('candidate')or not re.fullmatch('[0-9a-f]{64}',r.get('source_receipt_sha256','')):
        raise ValueError('Owner/frozen candidate/source receipt SHA256 required')
    if not isinstance(r.get('argv'),list)or not r['argv']or any(not isinstance(x,str)or '\0'in x for x in r['argv']):raise ValueError('Explicit argv required; no shell string')
    if not isinstance(r.get('environment',{}),dict)or any(not isinstance(k,str)or not isinstance(v,str)for k,v in r.get('environment',{}).items()):raise ValueError('Environment must contain only strings')
    if any(re.search('(?i)password|secret|private.?key|access.?token',k)for k in r.get('environment',{})):raise ValueError('Secret transport is outside admission receipts')
    if r['platform']=='windows':
        for name in ('source','output'):
            p=PureWindowsPath(r[name]);root=PureWindowsPath('C:/DevBuild')
            if not p.is_absolute()or '..'in p.parts or not p.is_relative_to(root)or p==root:raise ValueError('Owned NTFS C:/DevBuild source/output required')
            if any(part.rstrip(' .') != part for part in p.parts[1:]):
                raise ValueError('Windows source/output components must not end in a dot or space (Win32 alias)')
    else:
        from pathlib import PurePosixPath
        if r.get('distro')!='DevBuild-Fedora-45':raise ValueError('Exact Fedora distro required; no Ubuntu fallback')
        for name in ('source','output'):
            p=PurePosixPath(r[name]);root=PurePosixPath('/srv/devbuild/dwp' if r['owner'].startswith('DWP-') else '/srv/devbuild/egp')
            if not p.is_absolute()or '..'in p.parts or not p.is_relative_to(root)or p==root:raise ValueError('EGP ext4 source/output required')
    if r['source']==r['output']:raise ValueError('Separate source/output required')
    if r['kind']=='headless'and compiler_command(r['argv']):
        raise ValueError('Compiler command cannot claim headless/nonexclusive admission')
    if 'launch_argv'in r:raise ValueError('Caller cannot replace the declared product argv with a different launcher')
    if r['platform']=='linux':
        linux=r.get('linux',{})
        if not re.fullmatch('[a-z_][a-z0-9_-]*',linux.get('user',''))or type(linux.get('uid'))is not int:raise ValueError('Provisioned Linux user/UID required')
        if not re.fullmatch('[0-9a-f]{64}',linux.get('resource_helper_sha256',''))or not re.fullmatch('[0-9a-f]{64}',linux.get('provisioning_receipt_sha256','')):raise ValueError('Pinned helper/provisioner SHA256 required')
        from pathlib import PurePosixPath
        hp=PurePosixPath(linux.get('resource_helper',''))
        if not hp.is_absolute()or '..'in hp.parts or not hp.is_relative_to('/srv/devbuild/egp'):raise ValueError('Pinned EGP Linux resource helper required')
    return r,data


class WindowsJob:
    def __init__(self,cap,run_id):
        # Job membership tracks descendants only. No Memory/CPU/working-set
        # limits, no KILL_ON_JOB_CLOSE, and no forced termination on close.
        self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        self.k.CreateJobObjectW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR];self.k.CreateJobObjectW.restype=wintypes.HANDLE
        self.name='Local'+chr(92)+'EGP.ServerRun.'+run_id;self.handle=self.k.CreateJobObjectW(None,self.name)
        self.k.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE];self.k.CloseHandle.argtypes=[wintypes.HANDLE]
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
    def assign_resume(self,p):
        if not self.k.AssignProcessToJobObject(self.handle,wintypes.HANDLE(int(p._handle))):raise ctypes.WinError(ctypes.get_last_error())
        n=ctypes.WinDLL('ntdll');n.NtResumeProcess.argtypes=[wintypes.HANDLE];n.NtResumeProcess.restype=ctypes.c_long
        if n.NtResumeProcess(wintypes.HANDLE(int(p._handle)))!=0:raise RuntimeError('Could not resume owned suspended child')
    def active(self):
        return active_job(self.k,self.handle)
    def close(self):
        if self.handle:self.k.CloseHandle(self.handle);self.handle=None


def active_job(kernel,handle):
    class Accounting(ctypes.Structure):
        _fields_=[('user',ctypes.c_longlong),('kernel',ctypes.c_longlong),('period_user',ctypes.c_longlong),('period_kernel',ctypes.c_longlong),('faults',wintypes.DWORD),('total',wintypes.DWORD),('active',wintypes.DWORD),('terminated',wintypes.DWORD)]
    kernel.QueryInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p]
    info=Accounting()
    if not kernel.QueryInformationJobObject(handle,1,ctypes.byref(info),ctypes.sizeof(info),None):raise ctypes.WinError(ctypes.get_last_error())
    return info.active


def dead_job_proof(row):
    name=row.get('job_name')
    if name!=('Local'+chr(92)+'EGP.ServerRun.'+row['run_id'])or not row.get('job_assigned'):return None
    k=ctypes.WinDLL('kernel32',use_last_error=True);k.OpenJobObjectW.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.LPCWSTR];k.OpenJobObjectW.restype=wintypes.HANDLE;k.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=k.OpenJobObjectW(4,False,name)
    if not handle:
        error=ctypes.get_last_error()
        return dict(job_name=name,active_processes=0,recorded_zero_member_proof=row['job_cleanup_proof'],checked_unix=time.time())if error==2 and row.get('job_cleanup_proof',{}).get('active_processes')==0 else None
    try:
        count=active_job(k,handle)
        return dict(job_name=name,active_processes=count,checked_unix=time.time())if count==0 else None
    finally:k.CloseHandle(handle)


def verify(path,expected):
    p=Path(path).resolve()
    if not p.is_relative_to(RUNS.resolve())or p.name!='permit.json':raise ValueError('Broker-owned permit path required')
    envelope=json.loads(p.read_text());payload=envelope['payload']
    signature=hmac.new(key(),canonical(payload),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(envelope['hmac_sha256'],signature):raise ValueError('Forged or changed admission permit')
    if payload['schema']!=SCHEMA or payload['request_sha256']!=expected:raise ValueError('Permit/request mismatch')
    if payload['expires_unix']<time.time():raise ValueError('Expired admission permit; reconcile owner rather than forge refresh')
    observed=process_identity(payload['controller']['pid'])
    if observed!=payload['controller']:raise ValueError('Permit controller absent/reused; custody not live')
    with ledger_lock():
        d=state();row=d['runs'].get(payload['run_id'])
        if not row or row['state']!='WORKING'or row['request_sha256']!=expected or row['controller']!=observed:raise ValueError('Permit lacks actual active ledger allocation')
    return dict(schema=SCHEMA,state='VERIFIED_ACTUAL_ADMISSION',verified=True,permit=payload,verified_unix=time.time())


TERMINAL_TYPE = 'egp-server-terminal-v1'
TERMINAL_ARTIFACTS = ('request.json','state.json','permit.json','stdout.log','stderr.log','job-cleanup.json')
TERMINAL_FIELDS = ('run_id','request_sha256','owner','candidate','platform','kind','source','output',
                   'source_receipt_sha256','broker_path','broker_sha256','controller','child',
                   'job_assigned','job_name','job_cleanup_proof','state','exit','resource_policy','finished_unix')


def terminal_need(value,message):
    if not value:raise ValueError(message)


def existing_key():
    # Terminal verification must never call key(): absence is not permission to create.
    value=(CONTROL/'admission.key').read_bytes()
    terminal_need(len(value)==32,'Existing admission signing key malformed')
    return value


def authenticated_payload(raw,secret):
    envelope=json.loads(raw)
    terminal_need(isinstance(envelope,dict)and isinstance(envelope.get('payload'),dict),'Signed envelope required')
    signature=envelope.get('hmac_sha256')
    terminal_need(isinstance(signature,str)and re.fullmatch('[0-9a-f]{64}',signature),'HMAC-SHA256 required')
    payload=envelope['payload']
    terminal_need(hmac.compare_digest(signature,hmac.new(secret,canonical(payload),hashlib.sha256).hexdigest()),'Forged or changed signed record')
    return payload


def archive_file(path):
    path=Path(path)
    terminal_need(path.is_absolute(),'Absolute archived file path required')
    for part in (path,*path.parents):
        info=part.lstat()
        terminal_need(not part.is_symlink()and not(getattr(info,'st_file_attributes',0)&0x400),'Archived path symlink/reparse forbidden')
    terminal_need(path.is_file(),'Physical archived file required')
    return path.resolve(strict=True)


def terminal_artifacts(folder):
    contents={name:archive_file(folder/name).read_bytes()for name in TERMINAL_ARTIFACTS}
    rows=[dict(name=name,bytes=len(contents[name]),sha256=sha(contents[name]))for name in TERMINAL_ARTIFACTS]
    return contents,rows


def join_terminal(payload,contents,secret):
    import math
    terminal_need(payload.get('schema')==SCHEMA and type(payload.get('schema'))is int and payload.get('record_type')==TERMINAL_TYPE,'Windows terminal-v1 schema/domain required')
    terminal_need(payload.get('platform')=='windows'and payload.get('kind')in ('compile','headless'),'Windows-only terminal record required')
    rid=payload.get('run_id')
    terminal_need(isinstance(rid,str)and re.fullmatch('[0-9a-f]{32}',rid),'Exact32hex runID required')
    terminal_need(payload.get('resource_policy')=='os-managed-uncapped','Terminal ownership policy mismatch')
    rc=payload.get('exit');terminal_need(type(rc)is int,'Integer product exit required')
    terminal_need(payload.get('state')==('DONE'if rc==0 else'FAILED'),'Terminal state/exit mismatch')
    finished=payload.get('finished_unix')
    terminal_need(type(finished)in (int,float)and math.isfinite(finished)and finished>0,'Terminal timestamp required')
    for name in ('controller','child'):
        identity=payload.get(name)
        terminal_need(isinstance(identity,dict)and set(identity)=={'pid','creation_filetime'}and all(type(identity[k])is int and identity[k]>0 for k in identity),'Exact PID/creation identity required: '+name)
    job_name='Local'+chr(92)+'EGP.ServerRun.'+rid
    terminal_need(payload.get('job_assigned')is True and payload.get('job_name')==job_name,'Actual named Job assignment required')
    cleanup=payload.get('job_cleanup_proof')
    terminal_need(isinstance(cleanup,dict)and cleanup.get('job_name')==job_name and type(cleanup.get('active_processes'))is int and cleanup['active_processes']==0 and cleanup.get('forced_termination')is False,'Natural named Job zero/no-force proof required')
    elapsed=cleanup.get('natural_drain_seconds')
    terminal_need(type(elapsed)in (int,float)and math.isfinite(elapsed)and elapsed>=0,'Natural drain accounting required')
    request=json.loads(contents['request.json']);state_row=json.loads(contents['state.json']);permit=authenticated_payload(contents['permit.json'],secret)
    terminal_need(all(isinstance(x,dict)for x in (request,state_row)),'Archived request/state objects required')
    terminal_need(type(request.get('schema'))is int and request['schema']==SCHEMA,'Request schema mismatch')
    terminal_need(sha(contents['request.json'])==payload.get('request_sha256'),'Original raw request SHA mismatch')
    for name in ('owner','candidate','platform','kind','source','output','source_receipt_sha256'):
        terminal_need(isinstance(payload.get(name),str)and request.get(name)==payload[name],'Terminal/raw request mismatch: '+name)
    for name in TERMINAL_FIELDS:
        terminal_need(state_row.get(name)==payload.get(name),'Terminal/state mismatch: '+name)
    terminal_need(type(state_row.get('child_pid'))is int and state_row['child_pid']==payload['child']['pid'],'Archived child PID mismatch')
    terminal_need(type(permit.get('schema'))is int and permit['schema']==SCHEMA,'Archived permit schema mismatch')
    for name in ('run_id','request_sha256','owner','candidate','platform','kind','source_receipt_sha256','broker_path','broker_sha256','controller','resource_policy'):
        terminal_need(permit.get(name)==payload.get(name),'Terminal/archived permit mismatch: '+name)
    terminal_need(permit.get('controller_pid')==payload['controller']['pid']and permit.get('controller_creation_time')==payload['controller']['creation_filetime'],'Archived permit controller mismatch')
    terminal_need(json.loads(contents['job-cleanup.json'])==cleanup,'Archived Job cleanup mismatch')
    return request


def write_terminal(folder,row,request_bytes):
    # Only reached after the real child and every Job descendant naturally drained.
    terminal_need(row.get('platform')=='windows'and row.get('state')in ('DONE','FAILED')and row.get('job_assigned')is True,'No clean terminal for unstarted/unknown custody')
    contents,artifacts=terminal_artifacts(folder)
    terminal_need(contents['request.json']==request_bytes,'Request archive changed before terminal freeze')
    payload=dict(schema=SCHEMA,record_type=TERMINAL_TYPE,**{name:row[name]for name in TERMINAL_FIELDS},artifacts=artifacts)
    secret=existing_key();join_terminal(payload,contents,secret)
    atomic(folder/'terminal.json',dict(payload=payload,hmac_sha256=hmac.new(secret,canonical(payload),hashlib.sha256).hexdigest()))


def verify_terminal(args):
    rid=args.run_id
    terminal_need(isinstance(rid,str)and re.fullmatch('[0-9a-f]{32}',rid),'Expected32hex runID required')
    folder=archive_file(RUNS/rid/'request.json').parent
    terminal_path=archive_file(args.terminal);request_path=archive_file(args.request)
    terminal_need(terminal_path.parent==folder and terminal_path.suffix.lower()=='.json','Terminal must be a JSON file in exact broker run folder')
    terminal_need(request_path==folder/'request.json','Request must be exact same-run request.json')
    raw=terminal_path.read_bytes();secret=existing_key();payload=authenticated_payload(raw,secret)
    for name,expected in (('run_id',rid),('owner',args.owner),('candidate',args.candidate),('source',args.source),('output',args.output),('source_receipt_sha256',args.source_receipt_sha256),('request_sha256',args.request_sha256),('broker_sha256',args.broker_sha256)):
        terminal_need(isinstance(expected,str)and expected and payload.get(name)==expected,'Expected terminal identity mismatch: '+name)
    for name in ('source_receipt_sha256','request_sha256','broker_sha256'):
        terminal_need(re.fullmatch('[0-9a-f]{64}',payload[name]),'Expected SHA256 required: '+name)
    current=Path(__file__).resolve(strict=True)
    terminal_need(payload.get('broker_path')==str(current)and payload['broker_sha256']==sha(current.read_bytes()),'Terminal origin differs from pinned verifier source/path')
    contents,artifacts=terminal_artifacts(folder)
    terminal_need(payload.get('artifacts')==artifacts,'Archived six-artifact names/bytes/hashes mismatch')
    join_terminal(payload,contents,secret)
    return dict(schema=SCHEMA,state='VERIFIED_AUTHENTICATED_TERMINAL',verified=True,terminal=payload,terminal_sha256=sha(raw),artifact_hashes_verified=True,verified_unix=time.time())


def linux_launch(r,folder):
    linux=r['linux'];control='/mnt/c/DevBuild/pipeline/runs/'+folder.name+'/request.json'
    code="import hashlib,json,os,pathlib,sys,subprocess\ndef need(value,message):\n if not value:raise RuntimeError(message)\nq=pathlib.Path("+repr(control)+");data=q.read_bytes();need(hashlib.sha256(data).hexdigest()==os.environ['EGP_SERVER_REQUEST_SHA256'],'Request bytes changed');r=json.loads(data);need(os.getuid()==r['linux']['uid'],'Provisioned UID mismatch');root=pathlib.Path('/srv/devbuild/egp');hp=pathlib.Path(r['linux']['resource_helper']);src=pathlib.Path(r['source']);out=pathlib.Path(r['output'])\nfor p in [root,hp,src,out]:\n need(p.is_absolute()and '..'not in p.parts,'Absolute canonical paths required');need(not any(x.is_symlink()for x in [p,*p.parents]),'Symlink source/helper/output forbidden');need(str(p.resolve())==str(p),'Resolved path mismatch');probe=p\n while not probe.exists():probe=probe.parent\n need(subprocess.check_output(['findmnt','-n','-o','FSTYPE','-T',str(probe)],text=True).strip()=='ext4','Actual ext4 required before writes')\nneed(src.is_dir(),'Pinned source worktree absent');h=hp.read_bytes();need(hashlib.sha256(h).hexdigest()==r['linux']['resource_helper_sha256'],'Helper hash mismatch');c=root/'cache/controllers'/r['linux']['resource_helper_sha256'];need(not any(x.is_symlink()for x in [c,*c.parents]),'Controller cache symlink forbidden');c.mkdir(parents=True,exist_ok=True);p=c/'linux_resource.py'\nif p.exists():need(p.read_bytes()==h,'Immutable controller changed')\nelse:\n f=c/('linux_resource.'+str(os.getpid())+'.tmp');f.write_bytes(h);f.chmod(0o500);os.replace(f,p)\nos.execv(sys.executable,[sys.executable,'-I','-B',str(p),'run','--request',str(q)])\n"
    bootstrap="exec(bytes.fromhex('"+code.encode().hex()+"').decode())"
    return ['wsl.exe','--distribution','DevBuild-Fedora-45','--user',linux['user'],'--exec','/usr/bin/python3','-I','-c',bootstrap]


def run(path):
    r,data=request_file(path);identity=process_identity(os.getpid());rid=uuid.uuid4().hex;folder=RUNS/rid
    with ledger_lock():
        d=state();others=live_rows(d);facts=host_facts()
        # Latest explicit user policy: OS-managed resources, no reservations,
        # RAM/commit admission, exclusive heavy allocation or small cap default.
        # One writer per mutable output remains an ownership constraint.
        conflicts=[x for x in others if outputs_overlap(x,r)]
        if conflicts:save(d);raise RuntimeError('Mutable output already owned by '+','.join(x['run_id']for x in conflicts))
        safety=0;reserved=0
        folder.mkdir(parents=True,exist_ok=False);(folder/'request.json').write_bytes(data)
        payload=dict(schema=SCHEMA,run_id=rid,owner=r['owner'],platform=r['platform'],kind=r['kind'],candidate=r['candidate'],request_sha256=sha(data),source_receipt_sha256=r['source_receipt_sha256'],controller=identity,cap_bytes=None,resource_policy='os-managed-uncapped',ignored_legacy_cap_bytes=r.get('cap_bytes'),host=facts,host_safety_bytes=safety,other_reserved_bytes=reserved,logical_cpus=32,linkjobs=None,created_unix=time.time(),expires_unix=time.time()+45,broker_path=str(Path(__file__).resolve()),broker_sha256=sha(Path(__file__).read_bytes()))
        payload.update(controller_pid=identity['pid'],controller_creation_time=identity['creation_filetime'],safety_bytes=safety,host_physical_available_bytes=facts['physical_available_bytes'],host_commit_available_bytes=facts['commit_available_bytes'],heavy_lease_id=None)
        row=dict(payload,state='WORKING',output=r['output'],permit=str(folder/'permit.json'),source=r['source'],log=str(folder/'stdout.log'));d['runs'][rid]=row;save(d);atomic(folder/'permit.json',sign(payload));atomic(folder/'state.json',row)
    print(json.dumps(dict(schema=SCHEMA,state='WORKING',run_id=rid,controller=identity,permit=str(folder/'permit.json'),stdout=str(folder/'stdout.log'),stderr=str(folder/'stderr.log'),cap_bytes=None,resource_policy='os-managed-uncapped',ignored_legacy_cap_bytes=r.get('cap_bytes'),host=facts)),flush=True)
    env=dict(os.environ,**r.get('environment',{}));env.update(EGP_SERVER_PERMIT=str(folder/'permit.json'),EGP_SERVER_REQUEST_SHA256=sha(data),EGP_SERVER_BROKER=str(Path(__file__).resolve()),EGP_SERVER_PYTHON=sys.executable,EGP_SERVER_STATE_ROOT=str(CONTROL),EGP_SERVER_LINUX_TERMINAL=str(folder/'linux-terminal.json'))
    if r['platform']=='linux':
        keys=['EGP_SERVER_PERMIT','EGP_SERVER_REQUEST_SHA256','EGP_SERVER_BROKER','EGP_SERVER_PYTHON','EGP_SERVER_STATE_ROOT','EGP_SERVER_LINUX_TERMINAL'];env['WSLENV']=':'.join([x for x in env.get('WSLENV','').split(':')if x]+keys)
    job=None;p=None;rc=None;terminal=False
    try:
        with (folder/'stdout.log').open('wb')as out,(folder/'stderr.log').open('wb')as err:
            argv=linux_launch(r,folder)if r['platform']=='linux'else r['argv']
            if r['platform']=='windows':job=WindowsJob(None,rid)
            p=subprocess.Popen(argv,cwd=r.get('windows_cwd',str(folder)),env=env,stdout=out,stderr=err,creationflags=(0x4 if job else 0))
            if job:
                try:
                    # Capture the actual identity before the suspended child can exit.
                    child_identity=process_identity(p.pid)
                    if child_identity is None:raise RuntimeError('Suspended Windows child identity unavailable')
                    job.assign_resume(p)
                except BaseException:p.kill();p.wait();raise
            row['child']=child_identity if job else process_identity(p.pid);row['job_assigned']=bool(job);atomic(folder/'state.json',row)
            with ledger_lock():
                live=state();live['runs'][rid].update(child=row['child'],job_assigned=bool(job),job_name=None if job is None else job.name);save(live)
            while p.poll()is None:
                payload['expires_unix']=time.time()+45;atomic(folder/'permit.json',sign(payload));time.sleep(.5)
            rc=p.wait();terminal=True
            if job:
                drain_started=time.time();reported=False
                while job.active():
                    # Retain the Job/permit and healthy descendants. Never close
                    # KILL_ON_JOB_CLOSE merely because the primary wrapper ended.
                    payload['expires_unix']=time.time()+45;atomic(folder/'permit.json',sign(payload))
                    if not reported and time.time()-drain_started>=5:
                        atomic(folder/'draining.json',dict(state='WAITING_NATURAL_DESCENDANT_DRAIN',run_id=rid,active_processes=job.active(),controller=identity));reported=True
                    time.sleep(.1)
                row['job_cleanup_proof']=dict(job_name=job.name,active_processes=0,natural_drain_seconds=time.time()-drain_started,forced_termination=False)
                atomic(folder/'job-cleanup.json',row['job_cleanup_proof'])
                with ledger_lock():
                    latest=state();latest['runs'][rid]['job_cleanup_proof']=row['job_cleanup_proof'];save(latest)
                atomic(folder/'state.json',row)
    finally:
        if job:job.close()
        with ledger_lock():
            d=state();row=d['runs'][rid]
            # For WSL, external client failure is not natural Linux custody proof.
            linux_proof=None
            if r['platform']=='linux'and (folder/'linux-terminal.json').is_file():
                linux_proof=json.loads((folder/'linux-terminal.json').read_text())
                if linux_proof.get('schema')!=1 or linux_proof.get('run_id')!=rid or linux_proof.get('request_sha256')!=sha(data) or linux_proof.get('children_absent')is not True or linux_proof.get('exit')!=rc or linux_proof.get('resource_policy')!='os-managed-uncapped':linux_proof=None
            windows_proof=row.get('job_cleanup_proof')
            windows_clean=bool(windows_proof and windows_proof.get('active_processes')==0 and windows_proof.get('forced_termination')is False)
            clean=(p is None)or(terminal and((r['platform']=='windows'and windows_clean)or(r['platform']=='linux'and linux_proof is not None)))
            row['linux_terminal']=linux_proof
            row.update(state=('DONE'if rc==0 else'FAILED')if clean else'CUSTODY_UNKNOWN',exit=rc,finished_unix=time.time(),child_pid=None if p is None else p.pid,linux_cleanup='WSL resource-controller terminal must be verified; nonzero client exit retains conservative reservation'if r['platform']=='linux'and not clean else'owned controller terminal')
            save(d);atomic(folder/'state.json',row)
        if r['platform']=='windows'and terminal and windows_clean and row.get('job_assigned')is True and row.get('state')in ('DONE','FAILED'):
            write_terminal(folder,row,data)
        print(json.dumps(row),flush=True)
    return rc if rc is not None else 2


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['run','verify','verify-terminal','status','host-facts']);p.add_argument('--request',type=Path);p.add_argument('--permit',type=Path);p.add_argument('--request-sha256');p.add_argument('--terminal',type=Path);p.add_argument('--run-id');p.add_argument('--owner');p.add_argument('--candidate');p.add_argument('--source');p.add_argument('--output');p.add_argument('--source-receipt-sha256');p.add_argument('--broker-sha256');a=p.parse_args(argv)
    try:
        require_host()
        if a.action=='run':
            if not a.request:raise ValueError('--request required')
            return run(a.request)
        if a.action=='verify':
            if not a.permit or not a.request_sha256:raise ValueError('--permit/--request-sha256 required')
            print(json.dumps(verify(a.permit,a.request_sha256)));return 0
        if a.action=='verify-terminal':
            if not a.terminal or not a.request:raise ValueError('--terminal/--request required')
            print(json.dumps(verify_terminal(a)));return 0
        if a.action=='host-facts':print(json.dumps(host_facts()));return 0
        with ledger_lock():d=state();live_rows(d);save(d)
        print(json.dumps(d,indent=2));return 0
    except (ValueError,RuntimeError,OSError,KeyError,subprocess.TimeoutExpired)as e:
        print(json.dumps(dict(schema=SCHEMA,state='REJECTED',reason=str(e))),file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
