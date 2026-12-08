"""Offline source-extracted candidate producer controls; no native role/build launch.
Run on dev-server: python test_cohort_producer.py --runner run-test-matrix.ps1
--scratch OWNED --pwsh PWSH. Retained predecessor must fail missing guard contract.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

DRIVER = r'''param([string]$Request)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$r=Get-Content -LiteralPath $Request -Raw|ConvertFrom-Json -AsHashtable
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile($r.runner,[ref]$tokens,[ref]$errors)
if($errors.Count){throw $errors[0]}
foreach($name in @('Get-CandidateFileDigest','Assert-CandidatePhysicalPath','Test-CandidateAbsolutePath','Assert-CandidateFiles','Get-ValidatedCandidate')){
 $node=$ast.Find({param($n)$n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq $name},$true)
 if(!$node){throw "Producer candidate function absent: $name"}
 Invoke-Expression $node.Extent.Text
}
$pre=$ast.Find({param($n)$n -is [Management.Automation.Language.IfStatementAst] -and $n.Extent.Text.Contains('$summary.candidate = Get-ValidatedCandidate')},$true)
$post=$ast.Find({param($n)$n -is [Management.Automation.Language.IfStatementAst] -and $n.Extent.Text.Contains('$terminalCandidate = Get-ValidatedCandidate')},$true)
$start=$ast.Find({param($n)$n -is [Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -ceq 'Start-Role'},$true)
$build=$ast.Find({param($n)$n -is [Management.Automation.Language.AssignmentStatementAst] -and $n.Extent.Text -ceq '$project = $runtimeBuild.RuntimeProject'},$true)
$loop=$ast.Find({param($n)$n -is [Management.Automation.Language.ForEachStatementAst] -and $n.Extent.Text.StartsWith('foreach ($id in $Case)') -and $n.Extent.Text.Contains('Invoke-Case')},$true)
$status=$ast.Find({param($n)$n -is [Management.Automation.Language.AssignmentStatementAst] -and $n.Extent.Text.StartsWith('$summary.status = $failed')},$true)
if(!$pre -or !$post -or !$start -or !$build -or !$loop -or !$status -or
   $pre.Extent.StartOffset -le $build.Extent.EndOffset -or $pre.Extent.EndOffset -ge $start.Extent.StartOffset -or
   $post.Extent.StartOffset -le $loop.Extent.EndOffset -or $post.Extent.EndOffset -ge $status.Extent.StartOffset){throw 'Producer candidate guards are not at final pre-role/post-terminal boundaries.'}
$CandidateManifestPath=$r.manifest;$candidateDigest=$r.digest;$engine=$r.engine;$project=$r.project;$requiredCandidatePackage=$r.package
$summary=[ordered]@{status='running';candidate=$null};$savedStatus=$null
function Save-Summary {$script:savedStatus=$summary.status}
if($r.link){
 $type=if([OperatingSystem]::IsWindows()){'Junction'}else{'SymbolicLink'}
 New-Item -ItemType $type -Path $r.link.path -Target $r.link.target|Out-Null
}
$accepted=$false;$errorMessage=$null
try{
 Invoke-Expression $pre.Extent.Text
 if($r.after){[IO.File]::AppendAllText($r.after,"`nchanged-after-terminal")}
 Invoke-Expression $post.Extent.Text
 $accepted=$true
}catch{$errorMessage=$_.Exception.Message}
[ordered]@{accepted=$accepted;candidate=$summary.candidate;status=$summary.status;savedStatus=$savedStatus;error=$errorMessage;windows=[OperatingSystem]::IsWindows()}|ConvertTo-Json -Depth 6 -Compress
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runner', type=Path, required=True)
    p.add_argument('--scratch', type=Path, required=True)
    p.add_argument('--pwsh', default='pwsh')
    a = p.parse_args()
    a.scratch.mkdir(parents=True, exist_ok=True)
    rows = []
    with tempfile.TemporaryDirectory(prefix='cohort-producer-', dir=a.scratch) as temp:
        base = Path(temp)
        driver = base / 'classify.ps1'; driver.write_text(DRIVER)

        def case(name, alter=None, *, changed=None, after=None, expected=False, package=False, link=False, digest_suffix=''):
            work=base/str(len(rows));project=work/'project';engine_dir=work/'engine'
            project.mkdir(parents=True);engine_dir.mkdir()
            engine=engine_dir/'godot.exe';engine.write_bytes(b'editor')
            files=[]
            for rel in ('project.godot','managed/Consumer.dll','tests/probe.tscn','addons/probe.dll'):
                path=project/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(rel.encode())
                files.append(dict(path=rel,sha256=digest(path)))
            pack=engine_dir/'app.pck';pack.write_bytes(b'package')
            candidate=dict(schema=1,kind='egp-validation-candidate',id='reviewed-control',platform='windows' if os.name=='nt' else 'linux',arch='x86_64',mode='debug',engine=dict(path=str(engine),sha256=digest(engine),files=[]),project=dict(root=str(project),files=files))
            if package:candidate['engine']['files']=[dict(path=pack.name,sha256=digest(pack))]
            if alter:alter(candidate,work)
            manifest=work/'candidate.json';manifest.write_text(json.dumps(candidate))
            expected_digest=digest(manifest)
            if changed:
                path=manifest if changed=='manifest' else engine if changed=='engine' else pack if changed=='package' else project/changed
                path.write_bytes(path.read_bytes()+b'changed-before-launch')
            config=dict(runner=str(a.runner.resolve()),manifest=str(manifest),digest=expected_digest+digest_suffix,engine=str(engine),project=str(project),package=str(pack) if package else '',after=None)
            if after:config['after']=str(manifest if after=='manifest' else engine if after=='engine' else pack if after=='package' else project/after)
            if link:
                outside=work/'outside';outside.mkdir();(outside/'input.bin').write_bytes(b'outside')
                candidate['project']['files'].append(dict(path='linked/input.bin',sha256=digest(outside/'input.bin')))
                manifest.write_text(json.dumps(candidate));config['digest']=digest(manifest)
                config['link']=dict(path=str(project/'linked'),target=str(outside))
            request=work/'request.json';request.write_text(json.dumps(config))
            child=subprocess.run([a.pwsh,'-NoProfile','-NonInteractive','-File',str(driver),'-Request',str(request)],capture_output=True,text=True,encoding='utf-8')
            if child.returncode:raise AssertionError(f'{name}: source driver failed: {child.stdout}\n{child.stderr}')
            result=json.loads(child.stdout)
            if result['accepted'] != expected:raise AssertionError(f'{name}: expected {expected}: {result}')
            if not expected and (result['status']!='candidate-failed' or result['savedStatus']!='candidate-failed'):
                raise AssertionError(f'{name}: rejection did not persist terminal status: {result}')
            if expected and result['candidate'] != {k:candidate[k] for k in ('schema','id','platform','arch','mode')}|{'sha256':expected_digest}:
                raise AssertionError(f'{name}: wrong additive summary identity: {result}')
            rows.append(dict(name=name,expected=expected,result=result))

        case('valid immutable editor',expected=True)
        case('valid actual PCK closure',package=True,expected=True)
        case('optional engine files omitted',lambda c,w:c['engine'].pop('files'),expected=True)
        for changed in ('manifest','engine','managed/Consumer.dll','tests/probe.tscn','addons/probe.dll'):
            case('pre-launch changed '+changed,changed=changed)
            case('post-terminal changed '+changed,after=changed)
        case('pre-launch changed package',package=True,changed='package')
        case('post-terminal changed package',package=True,after='package')
        case('actual package omitted',lambda c,w:c['engine'].update(files=[]),package=True)
        case('wrong selected engine',lambda c,w:c['engine'].update(path=str(w/'other.exe')))
        case('wrong prepared project',lambda c,w:c['project'].update(root=str(w/'other-project')))
        for field,value in [('schema',True),('schema','1'),('schema',1.0),('schema',None),('kind',True),('kind','other'),('id',''),('id','line\nbreak'),('id',1),('platform',True),('platform','LINUX'),('arch','arm64'),('mode','Release')]:
            case('malformed '+field+' '+repr(value),lambda c,w,k=field,v=value:c.update({k:v}))
        for which in ('engine','project'):
            case('scalar '+which,lambda c,w,k=which:c.update({k:True}))
        for which,field in [('engine','path'),('project','root')]:
            for value in ('relative/path',True):
                case('bad root '+which+' '+repr(value),lambda c,w,k=which,f=field,v=value:c[k].update({f:v}))
        for value in (None,{},True,'files',[]):
            case('bad project array '+repr(value),lambda c,w,v=value:c['project'].update(files=v))
        for value in (None,{},True,'files'):
            case('bad engine array '+repr(value),lambda c,w,v=value:c['engine'].update(files=v))
        for rel in ('','/root','C:drive','a\\b','a//b','./project.godot','../outside','a/../project.godot','a/./b','project.godot\n','project.godot\r\n'):
            case('unsafe relative '+repr(rel),lambda c,w,v=rel:c['project']['files'][0].update(path=v))
        for value in (' ', '\t','\u00a0','\u2003'):
            case('blank ID '+repr(value),lambda c,w,v=value:c.update(id=v))
        for value in ('\x1c','\x1d','\x1e','\x1f','\u200b'):
            case('dotnet nonblank ID '+repr(value),lambda c,w,v=value:c.update(id=v),expected=True)
        for value in (True,None,'A'*64,'bad','a'*64+'\n','a'*64+'\r\n'):
            case('bad file hash '+repr(value),lambda c,w,v=value:c['project']['files'][0].update(sha256=v))
            case('bad engine hash '+repr(value),lambda c,w,v=value:c['engine'].update(sha256=v))
        case('duplicate relative',lambda c,w:c['project']['files'].append(copy.deepcopy(c['project']['files'][0])))
        case('descriptor digest LF',digest_suffix='\n')
        case('descriptor digest CRLF',digest_suffix='\r\n')
        case('scalar file row',lambda c,w:c['project']['files'].append(True))
        case('parent reparse escape',link=True)
        if os.name=='nt':
            case('filesystem case duplicate',lambda c,w:c['project']['files'].append(dict(path='PROJECT.GODOT',sha256=c['project']['files'][0]['sha256'])))
            for rel in ('project.godot.','project.godot ','NUL'):
                case('Windows alias '+rel,lambda c,w,v=rel:c['project']['files'][0].update(path=v))
        result=dict(status='PASS',checks=len(rows),scope='offline actual producer functions/pre-post AST hooks; no physical roles/compiler/engine',runner_sha256=digest(a.runner),rows=rows)
        (a.scratch/'cohort-producer-result.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
