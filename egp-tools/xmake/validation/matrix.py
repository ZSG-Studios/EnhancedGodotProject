"""Versioned xmake adapter for existing scenario/QC PowerShell controllers."""
import argparse,getpass,hashlib,json,os,subprocess,sys,time,signal
from pathlib import Path
import re
import unicodedata
sys.path.insert(0, str(Path(__file__).resolve().parent))
import job_storage

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

LIFECYCLE_POLICY='verbose-stringname-v1'
CONTROLLERS=('egp-tools/run-test-matrix.ps1','egp-tools/check-test-matrix.ps1','egp-tools/xmake/validation/lifecycle.ps1')
def controller_sources(root):
 return {**{name:sha(root/name) for name in CONTROLLERS},'executing_adapter':sha(Path(__file__)), 'automatic_storage_helper':sha(Path(__file__).with_name('job_storage.py'))}
def candidate_digest(value):
 if not isinstance(value,str) or re.fullmatch(r'[0-9a-f]{64}',value) is None:
  raise ValueError('Candidate SHA256 must be 64 lowercase hexadecimal characters')
 return value

def candidate_path(value):
 if not isinstance(value,str) or not value or not Path(value).is_absolute():
  raise ValueError('Candidate paths must be absolute on the execution host')
 return Path(value)

def candidate_files(root,rows,required=False,physical=False):
 if not isinstance(rows,list) or (required and not rows):
  raise ValueError('Candidate immutable file list must be an array' + (' and nonempty' if required else ''))
 seen=set();resolved_root=root.resolve(strict=physical)
 if physical and not resolved_root.is_dir():raise ValueError('Candidate input root must be a directory')
 for row in rows:
  if not isinstance(row,dict):raise ValueError('Candidate file row must be an object')
  name=row.get('path')
  if (not isinstance(name,str) or not name or '\\' in name or ':' in name
      or any(part in ('','.','..') for part in name.split('/')) or Path(name).is_absolute()):
   raise ValueError('Unsafe candidate relative file path')
  key=os.path.normcase(name)
  if key in seen:raise ValueError('Duplicate candidate relative file path')
  seen.add(key)
  resolved=(root/name).resolve(strict=physical)
  if not resolved.is_relative_to(resolved_root):raise ValueError('Candidate file link/reparse escapes root')
  digest=candidate_digest(row.get('sha256'))
  if physical and (not resolved.is_file() or sha(resolved)!=digest):
   raise ValueError('Candidate immutable input missing/changed: '+name)

def validate_candidate(descriptor,project=None,editor=None,physical=False):
 """Verify a reviewed host-bound manifest; never derive identity from summaries."""
 if not isinstance(descriptor,dict):raise ValueError('Current matrix request requires a candidate descriptor')
 path=candidate_path(descriptor.get('path'));digest=candidate_digest(descriptor.get('sha256'))
 raw=path.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Candidate manifest raw SHA256 mismatch')
 candidate=json.loads(raw)
 if not isinstance(candidate,dict) or type(candidate.get('schema')) is not int or candidate['schema']!=1 or candidate.get('kind')!='egp-validation-candidate':
  raise ValueError('Invalid candidate schema/kind')
 identity=candidate.get('id')
 if not dotnet_nonblank(identity) or '\r' in identity or '\n' in identity:
  raise ValueError('Invalid candidate identity')
 platform=candidate.get('platform');host='windows' if sys.platform=='win32' else 'linux' if sys.platform.startswith('linux') else None
 if platform not in ('linux','windows') or platform!=host or candidate.get('arch')!='x86_64' or candidate.get('mode') not in ('debug','release'):
  raise ValueError('Invalid or nonhost candidate platform/arch/mode')
 engine=candidate.get('engine');prepared=candidate.get('project')
 if not isinstance(engine,dict) or not isinstance(prepared,dict):raise ValueError('Candidate engine/project must be objects')
 engine_path=candidate_path(engine.get('path'));project_root=candidate_path(prepared.get('root'))
 engine_digest=candidate_digest(engine.get('sha256'))
 if physical and (not engine_path.is_file() or sha(engine_path)!=engine_digest):
  raise ValueError('Candidate engine missing/changed')
 if editor is not None and engine_path.resolve(strict=True)!=Path(editor).resolve(strict=True):
  raise ValueError('Candidate does not bind selected engine')
 if project is not None and project_root.resolve(strict=True)!=Path(project).resolve(strict=True):
  raise ValueError('Candidate does not bind prepared project')
 candidate_files(project_root,prepared.get('files'),required=True,physical=physical)
 candidate_files(engine_path.parent,engine.get('files',[]),physical=physical)
 return dict(schema=1,id=identity,sha256=digest,platform=platform,arch=candidate['arch'],mode=candidate['mode'])

def dotnet_nonblank(value):
 """Match String.IsNullOrWhiteSpace, not Python's extra U+001C..001F set."""
 return isinstance(value,str) and bool(value) and any(
  ch not in '\t\n\v\f\r\u0085' and unicodedata.category(ch) not in ('Zs','Zl','Zp') for ch in value)

def request_modes(value):
 if not isinstance(value,list) or not value or any(type(x) is not str or x not in ('local','listen','dedicated') for x in value) or len(set(value))!=len(value):
  raise ValueError('Current matrix modes must be a nonempty array of unique supported mode strings')
 return value

class PosixController:
 def __init__(self,argv,cwd,env,stream):
  self.child=subprocess.Popen(argv,cwd=cwd,env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
  self.pid=self.child.pid
 def wait(self,timeout):return self.child.wait(timeout=timeout)
 def finish(self,timed_out):
  if timed_out:
   try:os.killpg(self.pid,signal.SIGTERM)
   except ProcessLookupError:pass
   try:self.child.wait(timeout=5)
   except subprocess.TimeoutExpired:
    try:os.killpg(self.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    self.child.wait(timeout=5)
  return dict(passed=True,custody='posix-private-session-group',remaining_pids=[])
 def close(self):pass

class WindowsController:
 """A suspended child admitted to this private kill-on-close Job before resume."""
 def __init__(self,argv,cwd,env,stream):
  import ctypes
  import ctypes.wintypes as W
  import importlib.util
  import msvcrt
  helper=Path(__file__).resolve().parents[1]/'remote/windows_resource.py'
  self.helper=helper;self.helper_sha256=sha(helper)
  spec=importlib.util.spec_from_file_location('matrix_windows_resource',helper)
  module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  self.api=api=module.Windows();self.C=module.C;self.W=module.W
  api.k.TerminateJobObject.argtypes=[W.HANDLE,W.UINT];api.k.TerminateJobObject.restype=W.BOOL
  api.k.TerminateProcess.argtypes=[W.HANDLE,W.UINT];api.k.TerminateProcess.restype=W.BOOL
  self.job=None;self.process=None;self.thread=None;self.pid=None;self.last_known_pids=[];self.command=argv
  self.job=api.check(api.k.CreateJobObjectW(None,None))
  try:
   limits=module.LIMIT();limits.BasicLimitInformation.LimitFlags=0x2000
   api.check(api.k.SetInformationJobObject(self.job,9,ctypes.byref(limits),ctypes.sizeof(limits)))
   if api.limits(self.job).BasicLimitInformation.LimitFlags!=0x2000:raise RuntimeError('Controller Job kill-on-close readback mismatch')
   si=module.STARTUP();si.cb=ctypes.sizeof(si);si.dwFlags=0x100
   si.hStdInput=api.k.GetStdHandle(0xfffffff6)
   output=msvcrt.get_osfhandle(stream.fileno());si.hStdOutput=output;si.hStdError=output
   inherited=os.get_handle_inheritable(output);os.set_handle_inheritable(output,True)
   environment=ctypes.create_unicode_buffer('\0'.join(key+'='+value for key,value in sorted(env.items(),key=lambda pair:pair[0].upper()))+'\0\0')
   pi=module.PROCESS();line=ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
   try:
    api.check(api.k.CreateProcessW(None,line,None,None,True,0x08000404,environment,str(cwd),ctypes.byref(si),ctypes.byref(pi)))
    self.process=pi;self.thread=pi.hThread;self.pid=pi.dwProcessId;self.last_known_pids=[self.pid]
   finally:os.set_handle_inheritable(output,inherited)
   try:
    api.check(api.k.AssignProcessToJobObject(self.job,pi.hProcess))
    if not api.member(pi.hProcess,self.job):raise RuntimeError('Controller not in exact private Job before resume')
    if api.k.ResumeThread(pi.hThread)==0xffffffff:api.check(False)
   finally:
    api.check(api.k.CloseHandle(pi.hThread));self.thread=None
  except BaseException as error:
   cleanup=[]
   if self.process:
    try:
     api.check(api.k.TerminateProcess(self.process.hProcess,126))
     if api.k.WaitForSingleObject(self.process.hProcess,5000)!=0:raise RuntimeError('Suspended controller did not terminate')
     self.last_known_pids=[]
    except BaseException as failure:cleanup.append(str(failure))
   try:cleanup.extend(self.close())
   except BaseException as closing:cleanup.append(str(closing))
   failure=RuntimeError('Controller launch failed: '+str(error))
   failure.custody=dict(root_pid=self.pid,remaining_pids=self.last_known_pids,cleanup_errors=cleanup,custody='windows-private-job-before-resume')
   raise failure from error
 def wait(self,timeout):
  deadline=time.monotonic()+timeout
  while True:
   wait=self.api.k.WaitForSingleObject(self.process.hProcess,20)
   if wait==0:
    code=self.W.DWORD();self.api.check(self.api.k.GetExitCodeProcess(self.process.hProcess,self.C.byref(code)));return code.value
   if wait!=258:raise RuntimeError('Controller root wait failed')
   if time.monotonic()>=deadline:raise subprocess.TimeoutExpired(self.command,timeout)
 def finish(self,timed_out):
  errors=[];forced=False;deadline=time.monotonic()+10;remaining=None
  try:
   remaining=self.api.process_ids(self.job);self.last_known_pids=remaining
   if not timed_out:
    settle=min(deadline,time.monotonic()+1)
    while remaining and time.monotonic()<settle:
     time.sleep(.02);remaining=self.api.process_ids(self.job);self.last_known_pids=remaining
   if remaining:
    forced=True;self.api.check(self.api.k.TerminateJobObject(self.job,124 if timed_out else 125))
   while remaining:
    if time.monotonic()>=deadline:raise RuntimeError('Exact owned controller Job did not drain')
    time.sleep(.02);remaining=self.api.process_ids(self.job);self.last_known_pids=remaining
   if self.api.k.WaitForSingleObject(self.process.hProcess,max(0,int((deadline-time.monotonic())*1000)))!=0:raise RuntimeError('Controller root did not signal after Job drain')
   if sha(self.helper)!=self.helper_sha256:raise RuntimeError('Windows Job helper changed during controller custody')
  except BaseException as error:errors.append(str(error))
  finally:
   # Even TerminateJob/query/wait failure must close only our private Job. Its
   # kill-on-close limit is the fallback; never taskkill or kill an unpinned PID.
   errors.extend(self.close())
  return dict(passed=not errors,custody='windows-suspended-before-private-kill-on-close-job',root_pid=self.pid,
              forced=forced,remaining_pids=self.last_known_pids,cleanup_errors=errors,
              membership_unconfirmed=bool(errors),windows_helper_sha256=self.helper_sha256)
 def close(self):
  errors=[]
  if self.job:
   if not self.api.k.CloseHandle(self.job):errors.append('Failed closing private controller Job')
   self.job=None
  if self.thread:
   if not self.api.k.CloseHandle(self.thread):errors.append('Failed closing controller thread handle')
   self.thread=None
  if self.process:
   if not self.api.k.CloseHandle(self.process.hProcess):errors.append('Failed closing controller root handle')
   self.process=None
  return errors

def spawn_controller(argv,cwd,env,stream):
 return WindowsController(argv,cwd,env,stream) if sys.platform=='win32' else PosixController(argv,cwd,env,stream)

def execute_controller(argv,cwd,env,stream,timeout,row,running):
 """Always return bounded terminal failure metadata, including cleanup errors."""
 child=None;code=126
 try:
  child=spawn_controller(argv,cwd,env,stream);row['pid']=child.pid
  running.write_text(json.dumps(row,indent=2)+'\n')
  try:code=child.wait(timeout=timeout)
  except subprocess.TimeoutExpired:row['timed_out']=True;code=124
 except BaseException as error:
  row['controller_error']=str(error)
  if hasattr(error,'custody'):
   row['cleanup']=error.custody
   if error.custody.get('root_pid') is not None:row['pid']=error.custody['root_pid']
 finally:
  if child:
   try:
    cleanup=child.finish(row.get('timed_out',False));row['cleanup']=cleanup
    if not cleanup.get('passed'):code=126
    elif cleanup.get('forced') and not row.get('timed_out'):code=125
   except BaseException as error:
    code=126;row['cleanup']=dict(passed=False,root_pid=child.pid,remaining_pids=getattr(child,'last_known_pids',None),cleanup_errors=[str(error)],membership_unconfirmed=True)
    try:child.close()
    except BaseException as closing:row['cleanup']['cleanup_errors'].append(str(closing))
 return code

def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['run','qc']);p.add_argument('--root',type=Path,required=True);p.add_argument('--request',type=Path,required=True);a=p.parse_args();root=a.root.resolve();a.request.resolve().relative_to(root/'.egp-data');request=json.loads(a.request.read_text());data=Path(request['data_root']).resolve();data.relative_to(root/'.egp-data');assert data.name=='.egp-data'
 modes=request_modes(request.get('modes'))
 candidate=validate_candidate(request.get('candidate'))
 pwsh=Path(request['pwsh']['path']);assert sha(pwsh)==request['pwsh']['sha256'];manifest=Path(request['manifest']);assert sha(manifest)==request['manifest_sha256'];target=data/'logs'/a.action/request['id'];assert not target.exists(),'Preserve completed/in-flight controller evidence';target.mkdir(parents=True)
 with job_storage.workflow(target) as storage_owner:
  (target/'request.json').write_bytes(a.request.read_bytes())
  sources=controller_sources(root);(target/'controller-sources.json').write_text(json.dumps(dict(policy=LIFECYCLE_POLICY,sources=sources),indent=2)+'\n')
  argv=[str(pwsh),'-NoProfile','-NonInteractive','-File']
  if a.action=='run':
   project=Path(request['project']).resolve();project.relative_to(root/'.egp-data/tests');editor=Path(request['editor']['path']);assert sha(editor)==request['editor']['sha256'];argv += [str(root/'egp-tools/run-test-matrix.ps1'),'-ProjectPath',str(project),'-EditorPath',str(editor),'-ManifestPath',str(manifest),'-SkipBuild','-Seed',str(request['seed']),'-Repeat',str(request['repeat']),'-TimeoutSeconds',str(request.get('timeout_seconds',90))]
   validate_candidate(request['candidate'],project=project,editor=editor,physical=True)
   # PowerShell array arguments are supplied by a tiny request-bound invocation
   # script so shell argument splitting cannot change selected IDs or roles.
   if request.get('require_addon_coverage',True):argv.append('-RequireAddonCoverage')
   params={'CandidateManifestPath':str(candidate_path(request['candidate']['path'])),'ProjectPath':str(project),'EditorPath':str(editor),'ManifestPath':str(manifest),'SkipBuild':True,'RequireAddonCoverage':request.get('require_addon_coverage',True),'Seed':request['seed'],'Repeat':request['repeat'],'TimeoutSeconds':request.get('timeout_seconds',90),'Case':request.get('cases',[]),'Mode':modes}
  else:
   argv += [str(root/'egp-tools/check-test-matrix.ps1')];params={'ExpectedCandidateSha256':candidate['sha256'],'SummaryPath':request['summaries'],'Seed':request['seeds'],'Repeat':request['repeat'],'Mode':modes,'ManifestPath':str(manifest),'AllowOptionalSkip':request.get('allow_optional_skip',[])}
  script=target/'invoke.ps1';script.write_text("$ErrorActionPreference='Stop'\n$bound=Get-Content -Raw -LiteralPath '"+str(target/'parameters.json').replace("'","''")+"'|ConvertFrom-Json -AsHashtable\n& '"+argv[4].replace("'","''")+"' @bound\nexit $LASTEXITCODE\n");(target/'parameters.json').write_text(json.dumps(params,indent=2)+'\n');argv=argv[:4]+[str(script)]
  env=dict(os.environ,POWERSHELL_TELEMETRY_OPTOUT='1',DOTNET_EnableDiagnostics='0',DOTNET_EnableDiagnostics_IPC='0',DOTNET_GENERATE_ASPNET_CERTIFICATE='false',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1',HOME=str(data/'home'),XDG_CONFIG_HOME=str(data/'config'),XDG_CACHE_HOME=str(data/'cache'),XDG_DATA_HOME=str(data/'userdata'))
  log=target/'controller.log';start=time.time();row={'owner':os.environ.get('EGP_BUILD_OWNER') or getpass.getuser(),'command':argv,'parameters':params,'cwd':str(root),'request':str(a.request),'request_sha256':sha(a.request),'expected':'Existing canonical scenario/QC controller terminal0 with requested exact coverage;skips remain dispositions','start':start,'lifecycle_policy':LIFECYCLE_POLICY,'controller_sources':sources,'candidate':candidate}
  with log.open('wb') as stream:
   code=execute_controller(argv,root,env,stream,int(request.get('controller_timeout_seconds',21600)),row,target/'running.json')
  try:
   assert controller_sources(root)==sources,'Controller/helper source changed during execution'
   validate_candidate(request['candidate'],project=project if a.action=='run' else None,editor=editor if a.action=='run' else None,physical=a.action=='run')
  except (OSError,AssertionError,ValueError,TypeError,KeyError) as error:
   row.update(child_exit=code,source_guard_error=str(error));code=126 if code==126 else 125
  row.update(exit=code,seconds=time.time()-start,log=str(log));(target/'receipt.json').write_text(json.dumps(row,indent=2)+'\n')
  # Commit terminal evidence before a bounded tail read, even if failed cleanup
  # left a writer whose log is still growing. Never read an unbounded transcript.
  try:
   with log.open('rb') as tail:
    tail.seek(0,os.SEEK_END);tail.seek(max(0,tail.tell()-16384));text=tail.read(16384).decode(errors='replace')
  except OSError as error:text='Unable to read controller log tail: '+str(error)
  print(text[-7000:]);print('scenario controller exit',code);storage_owner.complete(code);return code
if __name__=='__main__':raise SystemExit(main())
