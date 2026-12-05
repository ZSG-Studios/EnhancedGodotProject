"""Focused released template/export CI tests; no native/SDK compiler or runtime."""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from unittest import mock
import zipfile
import yaml
sys.dont_write_bytecode=True


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',required=True);a=parser.parse_args()
    root=Path(__file__).resolve().parents[3];out=Path(a.output).resolve()
    if not out.is_relative_to(root/'.egp-data'):parser.error('isolated .egp-data output required')
    out.mkdir(parents=True,exist_ok=False);checks=[]
    def check(name,passed,**evidence):checks.append(dict(name=name,passed=bool(passed),**evidence))
    helper=root/'egp-tools/xmake/docs/ci.py';ci=load('egp_ci',helper)
    graph=out/'plan-workspace';graph.mkdir();(graph/'xmake.lua').write_bytes((root/'xmake.lua').read_bytes())
    executable=root/'.egp-data/cache/xmake/tool/xmake-bundle-v3.1.3.linux.x86_64'
    for platform in ['linux','windows']:
        for mode in ['debug','release']:
            profile=f'{platform}-mono-template-{mode}';variant='template_'+mode
            argv=[sys.executable,str(helper),'native','--workspace',str(graph),'--engine-source',str(root/'egp-engine'),'--xmake',str(executable),'--platform',platform,'--profile',profile,'--target',variant,'--mode',mode,'--plan']
            r=subprocess.run(argv,capture_output=True,text=True);data=json.loads(r.stdout) if r.returncode==0 else {}
            targets=[cmd[-1] for cmd in data.get('commands',[])[1:]]
            expected=['egp-engine','egp-engine-console'] if platform=='windows' else ['egp-engine']
            check(profile+' real CLI plan correct graph/no SDK duplicate',r.returncode==0 and targets==expected and data['settings'].get('egp_engine_target')==variant and data['settings'].get('egp_engine_tests')=='n' and data['mode']==mode and data['artifact_route']=='mono-template',command=argv,exit=r.returncode,stdout=r.stdout,stderr=r.stderr)
            wrong=argv.copy();wrong[wrong.index('--mode')+1]='release' if mode=='debug' else 'debug'
            r=subprocess.run(wrong,capture_output=True,text=True)
            check(profile+' wrong mode rejected before configuration',r.returncode==2,command=wrong,exit=r.returncode,stderr=r.stderr)
            # Synthetic byte fixtures test artifact routing/hash/receipt guards only.
            arch='x64' if platform=='windows' else 'x86_64';base=graph/'.egp-data/build/xmake'/platform/arch/mode/('engine-template-'+mode);(base/'bin').mkdir(parents=True)
            binary=base/'bin'/('godot.exe' if platform=='windows' else 'godot');binary.write_bytes(b'SYNTHETIC ROUTING FIXTURE; NEVER EXECUTE')
            if platform=='windows':(base/'bin/godot.console.exe').write_bytes(b'SYNTHETIC CONSOLE FIXTURE; NEVER EXECUTE')
            (base/'source-snapshot.json').write_text(json.dumps({'authored_files':['version.py'],'sha256':{'version.py':'a'*64}}))
            ci.template_artifact(graph,platform,arch,mode,variant,'277de86547d2db2477cf1c3bc4135c801bb064d0',write=True)
            argv=[sys.executable,str(helper),'verify-artifact','--workspace',str(graph),'--platform',platform,'--mode',mode,'--variant',variant]
            r=subprocess.run(argv,capture_output=True,text=True)
            check(profile+' synthetic artifact CLI verifies separate receipt path',r.returncode==0 and json.loads(r.stdout)['artifact_route']=='mono-template',command=argv,exit=r.returncode,synthetic=True)
            binary.write_bytes(b'CHANGED FIXTURE')
            r=subprocess.run(argv,capture_output=True,text=True)
            check(profile+' changed template rejected',r.returncode==2,command=argv,exit=r.returncode,synthetic=True)
    # New provision plans must not acquire managed packages or require dotnet for native-only templates.
    provision=load('egp_ci_prerequisites',root/'egp-tools/xmake/docs/ci_prerequisites.py')
    for platform in ['linux','windows']:
        for mode in ['debug','release']:
            profile=f'{platform}-mono-template-{mode}';p=provision.plan(graph,root/'egp-engine',platform,profile,mode)
            check(profile+' provision native only and correct mode',p['managed_required'] is False and p['mode']==mode and bool(p['mesa_manifest'])==(platform=='windows'))
    for platform,expected in [('linux',4),('windows',3)]:
        profiles=root/'egp-engine/.github/actions/godot-build/profiles.py';r=subprocess.run([sys.executable,str(profiles),'--platform',platform],capture_output=True,text=True);rows=json.loads(r.stdout)['include']
        check(platform+' supported defaults include both template variants',r.returncode==0 and len(rows)==expected and {row['target'] for row in rows if row.get('template')}=={'template_debug','template_release'})
        workflow=yaml.load((root/f'egp-engine/.github/workflows/{platform}_builds.yml').read_text(),Loader=yaml.BaseLoader);steps=workflow['jobs'][f'build-{platform}']['steps']
        smoke=next(s for s in steps if s['name'].startswith('Native identity smoke'))
        check(platform+' template artifacts/modes wired without runtime smoke', '!matrix.template' in smoke['if'] and next(s for s in steps if s.get('uses')=='./.github/actions/godot-build')['with']['mode']=="${{ matrix.mode || 'debug' }}" and '--variant "${{ matrix.target }}"' in next(s for s in steps if s['name']=='Verify produced artifact')['run'])
    common=['native','--workspace',str(graph),'--xmake',str(executable),'--plan']
    for arguments in [common+['--target','template_release'],common+['--profile','windows-mono-template-debug','--platform','linux','--target','template_debug'],common+['--setting','egp_engine_target=template_debug']]:
        r=subprocess.run([sys.executable,str(helper)]+arguments,capture_output=True,text=True);check('legacy/mismatched/override template guard',r.returncode==2,command=arguments,exit=r.returncode,stderr=r.stderr)
    # Synthetic transport-only fixture: never a product export or compatibility proof.
    export=load('egp_ci_export',root/'egp-tools/xmake/docs/ci_export.py')
    request={key:dict(path='artifacts/'+key,sha256=hashlib.sha256(key.encode()).hexdigest()) for key in ('editor','sdk_receipt','template','dotnet','compatibility_receipt')}
    request.update(target_platform='linux',project=dict(root='project'),nuget_feed='feed',licenses=[],native_receipts=[])
    blobs={'artifacts/'+key:key.encode() for key in request if isinstance(request[key],dict) and key!='project'}
    blobs.update({'project/project.godot':b'SYNTHETIC', 'feed/package.nupkg':b'SYNTHETIC'})
    envelope=dict(schema=1,state='FIXTURE_PLAN_ONLY',synthetic=True,request=request,files=[dict(path=p,sha256=hashlib.sha256(b).hexdigest(),mode=0o644) for p,b in blobs.items()])
    fixture_root=out/'export-workspace';fixture_root.mkdir();bundle=fixture_root/'.egp-data/transfer/export-inputs.zip';bundle.parent.mkdir(parents=True)
    with zipfile.ZipFile(bundle,'w') as z:
        z.writestr('inputs.json',json.dumps(envelope))
        for path,b in blobs.items():z.writestr(path,b)
    digest=hashlib.sha256(bundle.read_bytes()).hexdigest()
    _,hydrated=export.materialize(fixture_root,bundle,digest,'plan')
    hydrated_request=json.loads(hydrated.read_text())
    check('synthetic Linux transport accepts absent console and relocates proof', 'console' not in hydrated_request and Path(hydrated_request['compatibility_receipt']['path']).is_file(),synthetic=True)
    for action,expected_hash,name in [('execute',digest,'synthetic execute refusal'),('plan','0'*64,'ZIP digest rejection')]:
        try:export.materialize(fixture_root,bundle,expected_hash,action);rejected=False
        except ValueError:rejected=True
        check(name,rejected,synthetic=True)
    # Actual standalone plan requires backend AND adjacent verifier source closure.
    for name in ['export.py','export.lua','source_compatibility.py']:
        p=fixture_root/'egp-tools/xmake/packaging'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((root/'egp-tools/xmake/packaging'/name).read_bytes())
    # No obsolete product-proof fixture is accepted as a current backend plan.
    export_workflow=yaml.load((root/'egp-engine/.github/workflows/mono_export.yml').read_text(),Loader=yaml.BaseLoader)
    check('export CI eligible Linux default-plan and exact artifact provisioning',export_workflow['jobs']['export']['runs-on']=='ubuntu-24.04' and export_workflow['on']['workflow_dispatch']['inputs']['action']['default']=='plan' and any(s.get('uses')=='actions/download-artifact@v8' for s in export_workflow['jobs']['export']['steps']))
    result=dict(checks=checks,passed=sum(r['passed'] for r in checks),total=len(checks),native_sdk_template_builds=0,editor_runtime_executed=False,hosted_runs=0,actual_export_executed=False)
    (out/'checks.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='checks'}));return 0 if all(r['passed'] for r in checks) else 1


if __name__=='__main__':sys.exit(main())
