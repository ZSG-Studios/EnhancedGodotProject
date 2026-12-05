"""CI transport adapter for released receipt-only Linux cross-export.

The ZIP contains inputs.json {schema:1,state,synthetic,request,files:[path,
sha256,mode]}. Request artifact paths/root/feed are relative to the ZIP; all
hash/source/variant fields retain Worker7's request contract. Transitive editor,
GodotSharp and .NET SDK files must be supplied by the releasing owner. No build
producer, package discovery or dependency installation is scheduled here.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import platform
import stat
import subprocess
import sys
import uuid
import zipfile
sys.dont_write_bytecode = True


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


_spec=importlib.util.spec_from_file_location('egp_ci_proof_transport',Path(__file__).with_name('ci_proof_transport.py'))
_transport=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_transport)
relative=_transport.relative
load_backend=_transport.load_backend


def materialize(root, bundle, expected, action):
    root=Path(root).resolve()
    if action not in ('plan','execute'):raise ValueError('unsupported CI export action')
    if len(expected)!=64 or any(c not in '0123456789abcdef' for c in expected) or sha(bundle)!=expected:
        raise ValueError('export input ZIP SHA256 mismatch')
    base=root/'.egp-data/tests/ci-export'/expected
    inputs=base/'inputs'
    for candidate in (base, *base.parents):
        if candidate == root:break
        if candidate.is_symlink():raise ValueError('linked CI output ancestor')
    if inputs.is_symlink():raise ValueError('linked CI materialized input root')
    if not base.resolve().is_relative_to((root/'.egp-data').resolve()):
        raise ValueError('export transport output escapes generated namespace')
    with zipfile.ZipFile(bundle) as archive:
        entries=archive.infolist()
        names=[r.filename for r in entries if not r.is_dir()]
        if len(names)!=len(set(names)) or any(stat.S_ISLNK(r.external_attr>>16) for r in entries):
            raise ValueError('duplicate/linked CI export archive input')
        for entry in entries:relative(entry.filename.rstrip('/'))
        manifest=json.loads(archive.read('inputs.json'))
        if manifest.get('schema')!=1 or type(manifest.get('synthetic')) is not bool:
            raise ValueError('explicit release/synthetic CI transport metadata required')
        actions=manifest.get('actions',['plan','execute'])
        if not isinstance(actions,list) or not actions or any(x not in ('plan','execute') for x in actions) or action not in actions:
            raise ValueError('CI action not permitted by input manifest')
        if action=='execute' and (manifest.get('synthetic') is not False or manifest.get('state')!='RELEASED_EXPORT_INPUTS'):
            raise ValueError('synthetic/unreleased export inputs may only be planned, never executed')
        files=manifest['files'];paths=[r['path'] for r in files]
        request,mapping=_transport.relocate(manifest,inputs,base)
        generated={'request.json':(json.dumps(request,indent=2)+'\n').encode()}
        if mapping is not None:generated['proof-map.json']=mapping
        for name,data in generated.items():
            dest=base/name
            if dest.is_symlink() or (dest.exists() and (not dest.is_file() or dest.read_bytes()!=data)):
                raise ValueError('existing generated CI metadata differs')
        if len(paths)!=len(set(paths)) or set(names)!=set(paths)|{'inputs.json'}:
            raise ValueError('unmanifested/missing/duplicate export transport files')
        # Validate the entire incoming set and all predecessors before first write.
        staged=[]
        for row in files:
            rel=relative(row['path']);dest=inputs/str(rel)
            if not dest.resolve().is_relative_to(inputs.resolve()):
                raise ValueError('export transport destination escapes scratch')
            mode=row['mode']
            if mode not in (0o644,0o755):raise ValueError('unsafe/unsupported export input mode')
            b=archive.read(row['path'])
            if hashlib.sha256(b).hexdigest()!=row['sha256']:
                raise ValueError('export input per-file SHA256 mismatch: '+row['path'])
            if dest.exists() and (not dest.is_file() or dest.is_symlink() or sha(dest)!=row['sha256'] or stat.S_IMODE(dest.stat().st_mode)!=mode):
                raise ValueError('existing CI export input diverged; preserve owner state')
            staged.append((dest,b,mode))
        for dest,b,mode in staged:
            if not dest.exists():
                dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b);dest.chmod(mode)
    for name,data in generated.items():
        (base/name).write_bytes(data)
    request_path=base/'request.json'
    return base,request_path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',required=True)
    p.add_argument('--workspace-ref',required=True)
    p.add_argument('--bundle',required=True)
    p.add_argument('--bundle-sha256',required=True)
    p.add_argument('--action',choices=['plan','execute'],default='plan')
    p.add_argument('--xmake',default=os.environ.get('EGP_XMAKE_EXECUTABLE'))
    a=p.parse_args();root=Path(a.workspace).resolve()
    evidence=root/'.egp-data/logs/xmake/ci/export'/uuid.uuid4().hex
    evidence.mkdir(parents=True)
    if os.environ.get('GITHUB_ENV'):
        with open(os.environ['GITHUB_ENV'],'a') as stream:
            stream.write('EGP_CI_EXPORT_EVIDENCE='+str(evidence)+'\n')
    receipt={'state':'FAILED','action':a.action,'commands':[],'producer_builds':False,'runtime_accepted':False}
    record=evidence/'ci-export.json'
    try:
        if platform.system()!='Linux':raise ValueError('CI cross-export requires eligible Linux runner, never Windows editor mode')
        if not a.xmake:raise ValueError('pinned isolated xmake executable required')
        if len(a.workspace_ref)!=40 or any(c not in '0123456789abcdefABCDEF' for c in a.workspace_ref):raise ValueError('reviewed integration full40hex required')
        identity=subprocess.run(['git','-C',str(root),'rev-parse','HEAD'],capture_output=True,text=True)
        if identity.returncode or identity.stdout.strip().lower()!=a.workspace_ref.lower():raise ValueError('export integration identity mismatch')
        bundle=Path(a.bundle).resolve()
        if not bundle.is_relative_to(root/'.egp-data'):raise ValueError('CI transport must be staged in integration .egp-data')
        base,request=materialize(root,bundle,a.bundle_sha256,a.action)
        backend=root/'egp-tools/xmake/packaging/export.py'
        module=load_backend(backend)
        _,plan=module.plan(request)
        driver=base/'driver';driver.mkdir(exist_ok=True)
        declaration='set_project("EGP CI receipt export")\nincludes('+json.dumps(str(root/'egp-tools/xmake/packaging/export.lua'))+')\n'
        entry=driver/'xmake.lua'
        if entry.exists() and entry.read_text()!=declaration:raise ValueError('CI export driver differs; preserve it')
        entry.write_text(declaration)
        env=dict(os.environ,XMAKE_CONFIGDIR=str(base/'config'/evidence.name),XMAKE_GLOBALDIR=str(base/'global'),PYTHONDONTWRITEBYTECODE='1',XMAKE_COLORTERM='nocolor',NO_COLOR='1')
        commands=[[a.xmake,'f','-P',str(driver),'-p','linux','-a','x86_64','-m','debug','-y','--egp_export_request='+str(request)],
                  [a.xmake,'build','-P',str(driver),'-j1','egp-export-'+a.action]]
        receipt.update(input_zip_sha256=a.bundle_sha256,request_sha256=sha(request),workspace_ref=a.workspace_ref,plan=plan)
        for number,cmd in enumerate(commands):
            log=evidence/(str(number)+'.log')
            with log.open('w') as stream:child=subprocess.run(cmd,cwd=driver,env=env,stdout=stream,stderr=subprocess.STDOUT)
            receipt['commands'].append({'command':cmd,'exit':child.returncode,'log':str(log)})
            print(log.read_text(),end='')
            record.write_text(json.dumps(receipt,indent=2)+'\n')
            if child.returncode:return child.returncode
        if a.action=='execute':
            packaged=json.loads((Path(plan['base'])/'package-receipt.json').read_text())
            if packaged.get('state')!='EXPORTED_RUNTIME_PENDING' or packaged.get('request_sha256')!=sha(request) or packaged.get('archive_sha256')!=sha(plan['archive']):raise ValueError('actual package receipt/ZIP identity missing or mismatched')
            receipt['package_receipt']=str(Path(plan['base'])/'package-receipt.json')
            receipt['archive_sha256']=packaged['archive_sha256']
        receipt['state']='EXPORT_PLAN_PASSED' if a.action=='plan' else 'EXPORTED_RUNTIME_PENDING'
        record.write_text(json.dumps(receipt,indent=2)+'\n')
        if os.environ.get('GITHUB_ENV'):
            with open(os.environ['GITHUB_ENV'],'a') as stream:
                stream.write('EGP_CI_EXPORT_EVIDENCE='+str(evidence)+'\n')
                stream.write('EGP_CI_EXPORT_PACKAGE='+plan['archive']+'\n')
        print(json.dumps({'state':receipt['state'],'receipt':str(record),'producer_builds':False,'runtime_accepted':False}))
        return 0
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as error:
        receipt['error']=str(error);record.write_text(json.dumps(receipt,indent=2)+'\n');print('CI export failed: '+str(error),file=sys.stderr);return 2


if __name__=='__main__':sys.exit(main())
