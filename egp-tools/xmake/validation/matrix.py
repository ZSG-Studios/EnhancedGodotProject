"""Versioned xmake adapter for existing scenario/QC PowerShell controllers."""
import argparse,hashlib,json,os,subprocess,sys,time,signal
from pathlib import Path

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

LIFECYCLE_POLICY='verbose-stringname-v1'
CONTROLLERS=('egp-tools/run-test-matrix.ps1','egp-tools/check-test-matrix.ps1','egp-tools/xmake/validation/lifecycle.ps1')
def controller_sources(root):
 return {**{name:sha(root/name) for name in CONTROLLERS},'executing_adapter':sha(Path(__file__))}
def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['run','qc']);p.add_argument('--root',type=Path,required=True);p.add_argument('--request',type=Path,required=True);a=p.parse_args();root=a.root.resolve();a.request.resolve().relative_to(root/'.egp-data');request=json.loads(a.request.read_text());data=Path(request['data_root']).resolve();data.relative_to(root/'.egp-data');assert data.name=='.egp-data'
 pwsh=Path(request['pwsh']['path']);assert sha(pwsh)==request['pwsh']['sha256'];manifest=Path(request['manifest']);assert sha(manifest)==request['manifest_sha256'];target=data/'logs'/a.action/request['id'];assert not target.exists(),'Preserve completed/in-flight controller evidence';target.mkdir(parents=True);(target/'request.json').write_bytes(a.request.read_bytes())
 sources=controller_sources(root);(target/'controller-sources.json').write_text(json.dumps(dict(policy=LIFECYCLE_POLICY,sources=sources),indent=2)+'\n')
 argv=[str(pwsh),'-NoProfile','-NonInteractive','-File']
 if a.action=='run':
  project=Path(request['project']).resolve();project.relative_to(root/'.egp-data/tests');editor=Path(request['editor']['path']);assert sha(editor)==request['editor']['sha256'];argv += [str(root/'egp-tools/run-test-matrix.ps1'),'-ProjectPath',str(project),'-EditorPath',str(editor),'-ManifestPath',str(manifest),'-SkipBuild','-Seed',str(request['seed']),'-Repeat',str(request['repeat']),'-TimeoutSeconds',str(request.get('timeout_seconds',90))]
  # PowerShell array arguments are supplied by a tiny request-bound invocation
  # script so shell argument splitting cannot change selected IDs or roles.
  if request.get('require_addon_coverage',True):argv.append('-RequireAddonCoverage')
  params={'ProjectPath':str(project),'EditorPath':str(editor),'ManifestPath':str(manifest),'SkipBuild':True,'RequireAddonCoverage':request.get('require_addon_coverage',True),'Seed':request['seed'],'Repeat':request['repeat'],'TimeoutSeconds':request.get('timeout_seconds',90),'Case':request.get('cases',[]),'Mode':request.get('modes',['local','listen','dedicated'])}
 else:
  argv += [str(root/'egp-tools/check-test-matrix.ps1')];params={'SummaryPath':request['summaries'],'Seed':request['seeds'],'Repeat':request['repeat'],'Mode':request.get('modes',['local','listen','dedicated']),'ManifestPath':str(manifest),'AllowOptionalSkip':request.get('allow_optional_skip',[])}
 script=target/'invoke.ps1';script.write_text("$ErrorActionPreference='Stop'\n$bound=Get-Content -Raw -LiteralPath '"+str(target/'parameters.json').replace("'","''")+"'|ConvertFrom-Json -AsHashtable\n& '"+argv[4].replace("'","''")+"' @bound\nexit $LASTEXITCODE\n");(target/'parameters.json').write_text(json.dumps(params,indent=2)+'\n');argv=argv[:4]+[str(script)]
 env=dict(os.environ,POWERSHELL_TELEMETRY_OPTOUT='1',DOTNET_EnableDiagnostics='0',DOTNET_EnableDiagnostics_IPC='0',DOTNET_GENERATE_ASPNET_CERTIFICATE='false',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1',HOME=str(data/'home'),XDG_CONFIG_HOME=str(data/'config'),XDG_CACHE_HOME=str(data/'cache'),XDG_DATA_HOME=str(data/'userdata'))
 log=target/'controller.log';start=time.time();row={'owner':'EGP-WORKER-4','command':argv,'parameters':params,'cwd':str(root),'request':str(a.request),'request_sha256':sha(a.request),'expected':'Existing canonical scenario/QC controller terminal0 with requested exact coverage;skips remain dispositions','start':start,'lifecycle_policy':LIFECYCLE_POLICY,'controller_sources':sources}
 with log.open('wb') as stream:
  child=subprocess.Popen(argv,cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True);row['pid']=child.pid;(target/'running.json').write_text(json.dumps(row,indent=2)+'\n')
  try:code=child.wait(timeout=int(request.get('controller_timeout_seconds',21600)))
  except subprocess.TimeoutExpired:
   row['timed_out']=True;os.killpg(child.pid,signal.SIGTERM)
   try:child.wait(timeout=5)
   except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
   code=124
 try:
  assert controller_sources(root)==sources,'Controller/helper source changed during execution'
 except (OSError,AssertionError) as error:
  row.update(child_exit=code,source_guard_error=str(error));code=125
 text=log.read_text(errors='replace');row.update(exit=code,seconds=time.time()-start,log=str(log));(target/'receipt.json').write_text(json.dumps(row,indent=2)+'\n');print(text[-7000:]);print('scenario controller exit',code);return code
if __name__=='__main__':raise SystemExit(main())
