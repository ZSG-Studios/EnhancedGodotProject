#!/usr/bin/env python3
"""Receipt-bound isolated desktop Mono export; never launch a desktop editor."""
import argparse
import configparser
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import subprocess
import zipfile


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked_artifact(row):
    path = Path(row['path'])
    if not path.is_absolute() or not path.is_file() or path.is_symlink() or sha(path) != row['sha256']:
        raise ValueError('Missing/changed physical artifact: ' + str(path))
    return path


def relative(value):
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or '..' in p.parts or '\\' in value or ':' in value:
        raise ValueError('Unsafe project input: ' + value)
    return Path(*p.parts)


def _compatibility_verifier():
    """Load this cohort's physical sibling, independent of sys.path/cache."""
    sibling = Path(__file__).resolve(strict=True).with_name('source_compatibility.py')
    if sibling.is_symlink() or not sibling.is_file():
        raise ValueError('Physical compatibility verifier sibling is required')
    source = sibling.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    spec = importlib.util.spec_from_file_location('_egp_mono_verifier_' + digest, sibling)
    if spec is None:
        raise ValueError('Cannot identify compatibility verifier sibling')
    module = importlib.util.module_from_spec(spec)
    # Execute exactly the captured source, not a possibly stale bytecode cache.
    # Do not register the fresh module or alter import search paths.
    exec(compile(source, str(sibling), 'exec', dont_inherit=True), module.__dict__)
    if sha(sibling) != digest:
        raise ValueError('Compatibility verifier sibling changed during loading')
    if (getattr(module, 'VERIFIER_API', None) != 2
            or not callable(getattr(module, 'verify', None))
            or not callable(getattr(module, 'ArtifactResolver', None))):
        raise ValueError('Compatibility verifier sibling/cohort API differs')
    return module


def plan(request):
    r = json.loads(Path(request).read_text())
    if r.get('schema') != 1:
        raise ValueError('Export request schema must be 1')
    target_platform=r.get('target_platform','windows')
    if target_platform not in ('linux','windows'):raise ValueError('Supported export targets are Linux and Windows')
    editor, template = checked_artifact(r['editor']), checked_artifact(r['template'])
    if r['template'].get('platform',target_platform)!=target_platform:raise ValueError('Template platform differs from requested export')
    if r['editor']['platform'] != 'linux':
        raise ValueError('Windows desktop editor import/export is ineligible; supply eligible Linux editor')
    if not r['editor'].get('source_identity'):
        raise ValueError('Editor authored source identity is required')
    # Labels alone do not establish a Mono editor/template relation, including
    # same-platform inputs. Every candidate carries its artifact-bound proof.
    _compatibility_verifier().verify(r)
    sdk_path=checked_artifact(r['sdk_receipt'])
    sdk=json.loads(sdk_path.read_text())
    if sdk.get('editor_sha256')!=r['editor']['sha256'] or sdk.get('native_xmake_provenance') is not True:
        raise ValueError('SDK receipt must bind the matching xmake editor')
    if not r.get('licenses'):
        raise ValueError('Receipt-bound engine/SDK redistribution notices required')
    notice_names=set()
    for row in r['licenses']:
        checked_artifact(row)
        name=relative(row['install_name'])
        if name.as_posix() in notice_names:raise ValueError('Duplicate redistribution notice')
        notice_names.add(name.as_posix())
    variant = r['template']['variant']
    if variant not in ('template_debug', 'template_release') or r['template'].get('tools') is not False:
        raise ValueError('A genuine tools-disabled template receipt is required')
    mode = variant.removeprefix('template_')
    if r['project']['mode'] != mode:
        raise ValueError('Project addon profile must match template mode')
    console = checked_artifact(r['console']) if target_platform=='windows' else None
    if console and r['console'].get('source_identity') != r['template']['source_identity']:
        raise ValueError('Console launcher source identity differs')
    data = Path(r['data_root'])
    if not data.is_absolute() or data.name != '.egp-data' or data.parent == data.parent.parent:
        raise ValueError('Absolute isolated .egp-data output root required')
    source = Path(r['project']['root'])
    if not source.is_absolute() or not source.is_dir() or source.is_symlink():
        raise ValueError('Physical prepared scratch project required')
    rows = r['project']['files'];seen = set()
    for row in rows:
        rel = relative(row['path'])
        if rel.as_posix() in seen or any(p in ('.git','.godot') for p in rel.parts) or rel.parts[0] in ('obj','bin'):
            raise ValueError('Duplicate/private/generated cache project input: '+str(rel))
        seen.add(rel.as_posix())
        checked_artifact(dict(path=str(source/rel),sha256=row['sha256']))
    input_hashes={row['path']:row['sha256'] for row in rows}
    native=[]
    for row in r.get('native_receipts',[]):
        checked_artifact(row);receipt=json.loads(Path(row['path']).read_text())
        if receipt.get('platform')==target_platform and receipt.get('mode')==mode:
            native.append(receipt)
    for name in sorted(seen):
        if not name.endswith('.gdextension'):continue
        cfg=configparser.ConfigParser(interpolation=None);cfg.read(source/name)
        key=target_platform+'.'+mode+'.x86_64'
        if not cfg.has_option('libraries',key):raise ValueError('Missing actual native '+key+' mapping: '+name)
        library=cfg['libraries'][key].strip().strip('"')
        if not library.startswith('res://') or '.template_'+mode+'.' not in library:
            raise ValueError('Native filename/profile mismatch: '+library)
        rel=relative(library[6:]).as_posix()
        if rel not in input_hashes:raise ValueError('Mapped native library missing from input manifest: '+rel)
        if not any(any(k.replace('\\','/')==rel and v==input_hashes[rel] for k,v in receipt.get('files',{}).items()) for receipt in native):
            raise ValueError('Native library lacks matching platform/mode producer receipt: '+rel)
    projects=[x for x in sorted(seen) if x.endswith('.csproj') and '/' not in x]
    if 'project.godot' not in seen or len(projects)!=1:
        raise ValueError('Mono project settings and one root project input required')
    settings=(source/'project.godot').read_text()
    if not re.search(r'window/size/no_focus\s*=\s*true',settings):
        raise ValueError('Scratch project must explicitly set display/window/size/no_focus=true')
    assembly=re.search(r'project/assembly_name\s*=\s*"([^"]+)"',settings)
    if not assembly or not re.fullmatch(r'[A-Za-z0-9_.-]+',assembly.group(1)):
        raise ValueError('Explicit safe Mono assembly name required')
    dotnet=checked_artifact(r['dotnet'])
    feed=Path(r['nuget_feed'])
    if not feed.is_absolute() or not feed.is_dir() or not any(feed.glob('*.nupkg')):
        raise ValueError('Exact offline package feed required')
    if not r.get('nuget_files'):
        raise ValueError('Frozen offline package hash manifest required')
    package_names=set()
    for row in r['nuget_files']:
        rel=relative(row['path'])
        if len(rel.parts)!=1 or rel.suffix!='.nupkg' or rel.name in package_names:
            raise ValueError('Invalid/duplicate offline package input')
        package_names.add(rel.name)
        checked_artifact(dict(path=str(feed/rel),sha256=row['sha256']))
    if {p.name for p in feed.glob('*.nupkg')}!=package_names:
        raise ValueError('Unmanifested offline package input')
    identity=hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()[:24]
    base=data/'tests'/'exported-packages'/identity
    return r,dict(identity=identity,mode=mode,assembly=assembly.group(1),csproj=projects[0],editor=str(editor),template=str(template),console=str(console) if console else None,target_platform=target_platform,preset='Windows' if target_platform=='windows' else 'Linux',executable='consumer.exe' if target_platform=='windows' else 'consumer.x86_64',dotnet=str(dotnet),source=str(source),base=str(base),project=str(base/'project'),package=str(base/'package'),archive=str(base/'package.zip'),execute_host='linux',windows_editor_launch=False)


def execute(request):
    r,p=plan(request)
    if platform.system()!='Linux':
        raise ValueError('Editor-mode cross-export execution requires the approved Linux scratch runner')
    base=Path(p['base'])
    if base.exists():
        raise ValueError('Export candidate already exists; preserve prior result and use a new qualified request')
    base.mkdir(parents=True)
    project=Path(p['project']);package=Path(p['package']);project.mkdir();package.mkdir()
    for row in r['project']['files']:
        rel=relative(row['path']);dest=project/rel;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(Path(p['source'])/rel,dest)
        if sha(dest)!=row['sha256']:raise ValueError('Project changed during capture: '+str(rel))
    feed=base/'feed';feed.mkdir()
    for row in r['nuget_files']:
        dest=feed/row['path'];shutil.copyfile(Path(r['nuget_feed'])/row['path'],dest)
        if sha(dest)!=row['sha256']:raise ValueError('Offline package changed during capture: '+row['path'])
    from xml.sax.saxutils import escape
    (project/'NuGet.Config').write_text('<configuration><packageSources><clear/><add key="frozen" value="'+escape(str(feed),{'"':'&quot;'})+'"/></packageSources></configuration>\n')
    def cfg(value):return json.dumps(str(value))
    presets='[preset.0]\nname='+cfg(p['preset'])+'\nplatform='+cfg('Windows Desktop' if p['target_platform']=='windows' else 'Linux')+'\nrunnable=true\nexport_filter="all_resources"\ninclude_filter=""\nexclude_filter=""\nexport_path=""\n[preset.0.options]\ncustom_template/debug='+cfg(p['template'])+'\ncustom_template/release='+cfg(p['template'])+'\nbinary_format/architecture="x86_64"\nbinary_format/embed_pck=false\ndotnet/embed_build_outputs=false\n'
    if p['target_platform']=='windows':presets+='application/modify_resources=false\n'
    (project/'export_presets.cfg').write_text(presets)
    env=dict(os.environ, DOTNET_EnableDiagnostics='0',DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1',MSBUILDDISABLENODEREUSE='1',DOTNET_ROOT=str(Path(p['dotnet']).parent),NUGET_PACKAGES=str(base/'nuget'),HOME=str(base/'home'),XDG_DATA_HOME=str(base/'userdata'),XDG_CONFIG_HOME=str(base/'config'))
    env['PATH']=str(Path(p['dotnet']).parent)+os.pathsep+env.get('PATH','')
    commands=[]
    def run(label,args):
        out=base/(label+'.stdout.log');err=base/(label+'.stderr.log')
        with out.open('wb') as stdout,err.open('wb') as stderr:
            proc=subprocess.run(args,cwd=project,env=env,stdout=stdout,stderr=stderr,timeout=600)
        row=dict(stage=label,command=args,exit=proc.returncode,stdout=str(out),stderr=str(err));commands.append(row)
        (base/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        text=out.read_text(errors='replace')+'\n'+err.read_text(errors='replace')
        if proc.returncode or re.search(r'^(?:SCRIPT )?ERROR:|error (?:NU|NETSDK|MSB|CS)\d+',text,re.M):
            raise RuntimeError('Export phase failed: '+label+'; see '+str(base))
    run('dotnet-version',[p['dotnet'],'--version'])
    if not (base/'dotnet-version.stdout.log').read_text().strip().startswith('10.'):
        raise ValueError('Matching .NET 10 required')
    run('consumer-build',[p['dotnet'],'build',str(project/p['csproj']),'-c','Debug','--nologo','--disable-build-servers','-p:RestoreSources='+str(feed)])
    common=[p['editor'],'--headless','--rendering-method','dummy','--rendering-driver','dummy','--audio-driver','Dummy','--path',str(project)]
    run('import',common+['--editor','--import'])
    run('export',common+['--export-'+p['mode'],p['preset'],str(package/p['executable'])])
    required=[package/p['executable'],package/'consumer.pck']
    if any(not f.is_file() or not f.stat().st_size for f in required):
        raise ValueError('Export returned success without executable/PCK')
    if sha(required[0])!=r['template']['sha256']:
        raise ValueError('Exported executable differs from unmodified matching template')
    if p['console']:shutil.copyfile(p['console'],package/'consumer.console.exe')
    if p['target_platform']=='linux':required[0].chmod(0o755)
    if not any(package.rglob('GodotSharp.dll')) or not any(package.rglob(p['assembly']+'.dll')) or not any(package.rglob(p['assembly']+'.runtimeconfig.json')):
        raise ValueError('Actual Mono publish/runtime payload missing')
    # Attribution must be physical in the distributable, even when plain text
    # files are omitted by the engine's resource export filter.
    for row in r['project']['files']:
        rel=relative(row['path'])
        if 'licenses' in rel.parts or rel.name.upper().startswith(('LICENSE','COPYING','NOTICE')):
            dest=package/'licenses'/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(project/rel,dest)
    for row in r['licenses']:
        dest=package/'licenses'/relative(row['install_name']);dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():raise ValueError('Redistribution notice collides with addon license')
        shutil.copyfile(row['path'],dest)
        if sha(dest)!=row['sha256']:raise ValueError('Redistribution notice changed during capture')
    files=[dict(path=f.relative_to(package).as_posix(),sha256=sha(f),bytes=f.stat().st_size) for f in sorted(package.rglob('*')) if f.is_file()]
    with zipfile.ZipFile(p['archive'],'x',zipfile.ZIP_DEFLATED) as z:
        for row in files:z.write(package/row['path'],row['path'])
    receipt=dict(schema=1,state='EXPORTED_RUNTIME_PENDING',request_sha256=sha(request),plan=p,commands=commands,files=files,archive_sha256=sha(p['archive']),runtime_accepted=False)
    (base/'package-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('action',choices=('plan','execute'));a.add_argument('--request',type=Path,required=True);args=a.parse_args()
    print(json.dumps(plan(args.request)[1] if args.action=='plan' else execute(args.request),indent=2))

if __name__=='__main__':main()
