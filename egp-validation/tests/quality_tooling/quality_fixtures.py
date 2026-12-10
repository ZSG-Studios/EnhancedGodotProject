"""Synthetic physical evidence, backed by actual PS helper/QC calls on dev-server."""
from pathlib import Path
import copy,hashlib,json,os,subprocess,sys,uuid

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import host_identity
HOST=None  # host.json of this build home; run.py sets it from --host.
CATALOG=json.loads((HERE/'fixtures.json').read_text(encoding='utf8'))
CLEAN=CATALOG['lifecycle_clean']
_CANDIDATE_UNSET=object()
CANDIDATE_SHA256='c'*64

def candidate_record(**changes):
    record=dict(schema=1,id='quality-tooling-candidate',sha256=CANDIDATE_SHA256,platform='windows',arch='x86_64',mode='release')
    record.update(changes)
    return record

def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require_server():
    # One rule for both platforms: the build home's declared host file (see ../host_identity.py).
    if HOST is None:raise RuntimeError('Quality controls need the build home host file (--host)')
    try:return host_identity.admit(HOST)
    except host_identity.HostRefused as error:raise RuntimeError('Quality controls execute only on the declared build host: '+str(error))

def result_record(*,skip=False,run_id=None,seed=1729):
    return dict(version=1,caseId='probe',mode='local',role='local',runId=('a'*32 if run_id is None else run_id)+'-probe-local-1',seed=seed,status='skipped' if skip else 'passed',passed=0 if skip else 1,failed=0,elapsedMs=1,fingerprint=None,message=CATALOG['optional_skip_reason'] if skip else None)

def physical_text(result=None,*,assertion=None,tail=CLEAN):
    result=result_record() if result is None else result
    if assertion is None:assertion='' if result['status']=='skipped' else '[PASS] '+result['caseId']+'/'+result['role']+': one physical fixture assertion\n'
    return assertion+'EGP_TEST_RESULT '+json.dumps(result,separators=(',',':'))+'\n'+tail

class Harness:
    def __init__(self):
        require_server()
        if not os.environ.get('EGP_QUALITY_WORKSPACE') or not os.environ.get('EGP_QUALITY_OUTPUT'):raise RuntimeError('Use run.py or supply EGP_QUALITY_WORKSPACE and a fresh EGP_QUALITY_OUTPUT')
        self.root=Path(os.environ['EGP_QUALITY_WORKSPACE']).resolve();self.base=Path(os.environ['EGP_QUALITY_OUTPUT']).resolve()
        self.base.mkdir(parents=True,exist_ok=True)
        # The pinned PowerShell of this container, always given (run.py --pwsh, the registry's {powershell}); never a default path or PATH.
        if not os.environ.get('EGP_QUALITY_PWSH'):raise RuntimeError('EGP_QUALITY_PWSH is required: the absolute path of the pinned PowerShell; no default, no PATH assumption')
        self.pwsh=Path(os.environ['EGP_QUALITY_PWSH'])
        if not self.pwsh.is_absolute() or not self.pwsh.is_file():raise RuntimeError('Explicit qualified PowerShell path required; no PATH assumption')
        self.helper=Path(os.environ.get('EGP_QUALITY_HELPER') or self.root/'egp-tools/xmake/validation/lifecycle.ps1').resolve()
        self.qc_script=Path(os.environ.get('EGP_QUALITY_QC') or self.root/'egp-tools/check-test-matrix.ps1').resolve()
        self.controller=self.root/'egp-tools/run-test-matrix.ps1';self.number=0;self.calls=[]
        self.inputs=[self.helper,self.qc_script,self.controller,self.root/'egp-tools/run-test.ps1',self.root/'egp-tools/run-readiness.ps1']
        for path in self.inputs:
            if not path.is_file():raise RuntimeError('Missing frozen suite input: '+str(path))
        self.source_hashes={str(p):digest(p) for p in self.inputs}
        (self.base/'cases').mkdir(exist_ok=False);(self.base/'calls').mkdir(exist_ok=False)
    def call(self,argv):
        self.number+=1;prefix=self.base/'calls'/('%04d'%self.number)
        args=[str(self.pwsh),'-NoLogo','-NoProfile','-NonInteractive','-File',*map(str,argv)]
        completed=subprocess.run(args,cwd=self.root,env={**os.environ,'NO_COLOR':'1','POWERSHELL_TELEMETRY_OPTOUT':'1'},capture_output=True,text=True,encoding='utf8',errors='replace')
        prefix.with_suffix('.stdout.log').write_text(completed.stdout,encoding='utf8');prefix.with_suffix('.stderr.log').write_text(completed.stderr,encoding='utf8')
        self.calls.append(dict(argv=args,exit=completed.returncode,stdout=str(prefix.with_suffix('.stdout.log')),stderr=str(prefix.with_suffix('.stderr.log'))))
        return completed
    def invoke(self,operation,**params):
        request=self.base/'calls'/('input-'+uuid.uuid4().hex+'.json');request.write_text(json.dumps(dict(helper=str(self.helper),operation=operation,**params)),encoding='utf8')
        output=self.call([HERE/'evidence_driver.ps1','-RequestPath',request])
        if output.returncode:raise AssertionError('PowerShell helper bridge failed, not a classification result:\n'+output.stdout+output.stderr)
        return json.loads(output.stdout.lstrip('\ufeff'))
    def physical(self,paths,matrix=False):return self.invoke('physical',paths=list(map(str,paths)),matrix=matrix,stdout=str(paths[1]))
    def lifecycle(self,paths):return self.invoke('lifecycle',paths=list(map(str,paths)))
    def match(self,physical,recorded):return self.invoke('match',physical=physical,recorded=recorded)['matched']
    def directory(self):
        path=self.base/'cases'/uuid.uuid4().hex;path.mkdir();return path
    def logs(self,*,stdout=None,engine=CLEAN,stderr=''):
        base=self.directory();paths=[base/('local.'+s+'.log') for s in ('engine','stdout','stderr')]
        for path,text in zip(paths,(engine,physical_text() if stdout is None else stdout,stderr)):path.write_text(text,encoding='utf8')
        return paths
    def matrix_fixture(self,*,skip=False,run_id=None,seed=1729,candidate=_CANDIDATE_UNSET):
        return MatrixFixture(self,skip=skip,run_id=run_id,seed=seed,candidate=candidate)
    def qc_many(self,fixtures,*,seeds,expected_candidate_sha256=_CANDIDATE_UNSET,allow_skip=False):
        if not fixtures:raise ValueError('At least one actual summary fixture required')
        invocation=self.directory()
        driver=invocation/'invoke.ps1'
        driver.write_text("param([string]$InputPath)\n$ErrorActionPreference='Stop'\n$r=Get-Content -Raw -LiteralPath $InputPath|ConvertFrom-Json -AsHashtable\n$bound=@{SummaryPath=[string[]]$r.summaries;Seed=[int[]]$r.seeds;Mode=[string[]]@('local');Repeat=1;ManifestPath=[string]$r.manifest}\nif($r.ContainsKey('expectedCandidateSha256')){$bound.ExpectedCandidateSha256=$r.expectedCandidateSha256}\nif($r.allowSkip){$bound.AllowOptionalSkip=[string[]]@('probe')}\n& $r.qc @bound\nexit $LASTEXITCODE\n",encoding='utf8')
        request=dict(qc=str(self.qc_script),summaries=[str(f.write_summary()) for f in fixtures],seeds=list(seeds),manifest=str(fixtures[0].manifest),allowSkip=allow_skip)
        if expected_candidate_sha256 is not _CANDIDATE_UNSET:request['expectedCandidateSha256']=expected_candidate_sha256
        parameters=invocation/'parameters.json';parameters.write_text(json.dumps(request),encoding='utf8')
        return self.call([driver,'-InputPath',parameters])
    def sources_stable(self):return self.source_hashes=={str(p):digest(p) for p in self.inputs}

class MatrixFixture:
    def __init__(self,harness,*,skip=False,run_id=None,seed=1729,candidate=_CANDIDATE_UNSET):
        self.h=harness;self.base=harness.directory();self.directory=self.base/'probe/local/1';self.directory.mkdir(parents=True)
        self.paths=[self.directory/('local.'+s+'.log') for s in ('engine','stdout','stderr')];self.result=result_record(skip=skip,run_id=run_id,seed=seed)
        for path,text in zip(self.paths,(CLEAN,physical_text(self.result),'')):path.write_text(text,encoding='utf8')
        evidence=harness.lifecycle(self.paths);self.policy=evidence['policy']
        self.manifest=self.base/'manifest.json';self.manifest.write_text(json.dumps(dict(version=1,cases=[dict(id='probe',scene='res://probe.tscn',optional=skip)])),encoding='utf8')
        role=dict(role='local',exitCode=0,terminated=False,result=copy.deepcopy(self.result),arguments=['--headless','--verbose'],lifecycle=evidence['evidence'])
        row=dict(caseId='probe',mode='local',iteration=1,scene='res://probe.tscn',optional=skip,elapsedMs=1,status=self.result['status'],reason=self.result['message'],fingerprint=None,launchedPort=None,portReleased=None,roles=[role])
        self.summary=dict(version=1,runId='a'*32 if run_id is None else run_id,seed=seed,status='passed',buildExit=None,lifecyclePolicy=self.policy,lifecycleHelperSha256=digest(harness.helper),controllerSha256=digest(harness.controller),runs=[row])
        if candidate is not _CANDIDATE_UNSET:self.summary['candidate']=copy.deepcopy(candidate)
    @property
    def role(self):return self.summary['runs'][0]['roles'][0]
    def rewrite_stdout(self,record=None,*,assertion=None):self.paths[1].write_text(physical_text(self.result if record is None else record,assertion=assertion),encoding='utf8')
    def hash_consistent_lifecycle(self):
        # Preserve the originally claimed PASS while rebinding every actual byte/hash.
        # A semantic false-pass must fail physical reparsing, not just stale hashes.
        for row in self.role['lifecycle']['logFiles']:
            path=next(p for p in self.paths if p.name==row['name']);row.update(sha256=digest(path),bytes=path.stat().st_size)
    def write_summary(self):
        path=self.base/'summary.json';path.write_text(json.dumps(self.summary),encoding='utf8')
        return path
    def qc(self,*,allow_skip=False,expected_candidate_sha256=_CANDIDATE_UNSET):
        path=self.write_summary()
        args=[self.h.qc_script,'-SummaryPath',path,'-Seed',str(self.summary['seed']),'-Mode','local','-Repeat','1','-ManifestPath',self.manifest]
        if allow_skip:args+=['-AllowOptionalSkip','probe']
        if expected_candidate_sha256 is not _CANDIDATE_UNSET:
            # Splat even a single summary for explicitly-null/empty parameters.
            return self.h.qc_many([self],seeds=[self.summary['seed']],expected_candidate_sha256=expected_candidate_sha256,allow_skip=allow_skip)
        return self.h.call(args)

_HARNESS=None
def harness():
    global _HARNESS
    if _HARNESS is None:_HARNESS=Harness()
    return _HARNESS
