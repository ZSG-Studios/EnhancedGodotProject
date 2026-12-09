"""CI input guards and recorded xmake calls; compilation belongs to the shared graph."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import urllib.request
import uuid


def exact_ref(value):
    if not re.fullmatch(r'[0-9a-fA-F]{40}', value or ''):
        raise ValueError('egp_workspace_ref must be an explicit full 40-hex reviewed integration commit; no branch/default fallback')
    return value


TEMPLATE_PROFILES = {f'{plat}-mono-template-{mode}': (plat, 'template_'+mode, mode)
                     for plat in ('linux','windows') for mode in ('debug','release')}


def native_configuration(platform, target, options, profile="legacy"):
    plat = {'linuxbsd': 'linux'}.get(platform, platform)
    errors = []
    if profile != 'legacy':
        template = TEMPLATE_PROFILES.get(profile)
        expected = template[0] if template else {'linux-mono-editor':'linux', 'windows-mono-editor':'windows', 'linux-mono-internal-tests':'linux'}.get(profile)
        expected_target = template[1] if template else 'editor'
        if expected != plat or target != expected_target:
            errors.append('explicit Mono profile does not match requested platform/target')
    if plat not in ('linux', 'windows'):
        errors.append('unsupported platform; only Linux and Windows are supported')
    if target != 'editor' and profile not in TEMPLATE_PROFILES:
        errors.append('select an explicit released Mono template profile; non-Mono/minimal/legacy template requirements remain unported')
    settings = {'egp_mono': 'y', 'egp_precision': 'single',
                'egp_engine_tests': 'y' if profile == 'linux-mono-internal-tests' else 'n'}
    settings['egp_engine_target'] = TEMPLATE_PROFILES[profile][1] if profile in TEMPLATE_PROFILES else 'editor'
    # Only fixed, already declared native graph contracts can be translated.
    fixed = {'module_mono_enabled=yes', 'precision=single', 'debug_symbols=no',
             'module_text_server_fb_enabled=yes', 'vulkan=yes', 'opengl3=no'}
    flags = shlex.split(options or '')
    if flags and 'module_mono_enabled=yes' not in flags:
        errors.append('legacy non-Mono profile has no equivalent in the Mono-only engine graph')
    for flag in flags:
        if flag in ('d3d12=yes', 'metal=yes', 'opengl3=yes'):
            errors.append('unsupported platform graphics requirement: '+flag)
        elif flag in fixed:
            continue
        if flag == 'accesskit=no':
            settings['egp_accesskit'] = 'n'
        else:
            errors.append('unported matrix option: ' + flag)
    if errors:
        raise ValueError('; '.join(errors))
    return plat, 'x64' if plat == 'windows' else 'x86_64', settings


def ci_architecture(plat, requested=None):
    if plat not in ('linux', 'windows'):
        raise ValueError('CI graph is qualified only for Linux x86_64 and Windows x64')
    if requested not in (None, 'x86_64', 'x64'):
        raise ValueError('unsupported CI architecture: ' + requested)
    # MSVC/xmake output and bundle ABI metadata use x64, not x86_64.
    return 'x64' if plat == 'windows' else 'x86_64'


def native_artifact(root, plat, arch, mode, internal):
    """Verify distinct native product/test routes without a bare-editor fallback."""
    output = root / '.egp-data/build/xmake' / plat / arch / mode
    if internal:
        binary = output/'engine-tests/bin/godot-tests'
        source = output/'engine-tests/source'
        if not binary.is_file() or not (source/'tests/data').is_dir():
            raise ValueError('internal variant requires godot-tests and generated test source')
        return {'variant':'engine-tests','artifact_route':'internal-test-binary','binary':str(binary),
                'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest(),
                'artifact_dir':str(output/'engine-tests'),'test_source':str(source)}
    base = output/'editor'
    pointer = json.loads((base/'current.json').read_text())
    if pointer.get('native_xmake_provenance') is not True:
        raise ValueError('production CI requires native xmake bundle provenance')
    bundle = Path(pointer['bundle']).resolve()
    if not bundle.is_relative_to(base.resolve()):
        raise ValueError('bundle escapes generated editor root')
    receipt_path = Path(pointer['receipt']).resolve()
    if receipt_path != bundle/'bundle-receipt.json':
        raise ValueError('bundle receipt pointer does not match immutable bundle')
    metadata = json.loads(receipt_path.read_text())
    if (metadata.get('schema') != 1 or metadata.get('native_xmake_provenance') is not True
        or metadata.get('platform') != plat or metadata.get('architecture') != arch or metadata.get('mode') != mode):
        raise ValueError('bundle ABI or native provenance mismatch')
    editor = (bundle/metadata['editor']).resolve()
    if not editor.is_relative_to(bundle) or editor != Path(pointer['editor']).resolve():
        raise ValueError('bundle editor pointer/path mismatch')
    artifacts = metadata.get('artifacts',[])
    names = [row['path'] for row in artifacts]
    expected = {'bin/'+('godot.exe' if plat=='windows' else 'godot'),
                'bin/GodotSharp/Api/Debug/GodotSharp.dll','bin/GodotSharp/Api/Release/GodotSharp.dll',
                'bin/GodotSharp/Tools/GodotTools.dll'}
    if plat=='windows': expected.add('bin/godot.console.exe')
    if not expected.issubset(names) or len(names)!=len(set(names)):
        raise ValueError('bundle is missing matching GodotSharp/tool artifacts or has duplicate paths')
    for row in artifacts:
        file = bundle/row['path']
        if not file.resolve().is_relative_to(bundle) or not file.is_file() or file.is_symlink():
            raise ValueError('bundle artifact missing or escapes bundle: '+row['path'])
        if hashlib.sha256(file.read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('bundle artifact hash mismatch: '+row['path'])
    digest = hashlib.sha256(editor.read_bytes()).hexdigest()
    if digest != metadata['editor_sha256']:
        raise ValueError('bundle editor hash mismatch')
    return {'variant':'engine','artifact_route':'verified-editor-bundle','binary':str(editor),
            'binary_sha256':digest,'editor':str(editor),'editor_sha256':digest,
            'artifact_dir':str(bundle),'bundle_receipt':str(receipt_path),'bundle_artifacts_verified':len(artifacts)}


def template_artifact(root, plat, arch, mode, variant, source_identity=None, write=False):
    if variant not in ('template_debug','template_release') or mode != variant.removeprefix('template_'):
        raise ValueError('template variant/mode mismatch')
    base = root/'.egp-data/build/xmake'/plat/arch/mode/variant.replace('_','-',1).replace('template-','engine-template-',1)
    binary = base/'bin'/('godot.exe' if plat == 'windows' else 'godot')
    files = [binary]
    if plat == 'windows':
        files.append(base/'bin/godot.console.exe')
    if any(not p.is_file() or p.is_symlink() or not p.stat().st_size for p in files):
        raise ValueError('missing physical template/console artifact; no editor fallback')
    snapshot = base/'source-snapshot.json'
    authored = json.loads(snapshot.read_text())
    if not authored.get('sha256') or set(authored['sha256']) != set(authored.get('authored_files',[])):
        raise ValueError('template authored source snapshot receipt missing/incomplete')
    artifacts = [{'path':str(p.relative_to(base)), 'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    metadata = dict(schema=1, platform=plat, architecture=arch, mode=mode, variant=variant,
                    tools=False, source_snapshot_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                    artifacts=artifacts, runtime_accepted=False)
    receipt_path = base/'template-receipt.json'
    if write:
        exact_ref(source_identity)
        metadata.update(source_identity=source_identity, compile_commands_passed=True)
        receipt_path.write_text(json.dumps(metadata,indent=2)+'\n')
    else:
        existing = json.loads(receipt_path.read_text())
        if any(existing.get(k)!=v for k,v in metadata.items()) or existing.get('compile_commands_passed') is not True:
            raise ValueError('template artifact receipt/configuration/hash mismatch')
        exact_ref(existing.get('source_identity'))
        metadata = existing
    return dict(variant=variant,artifact_route='mono-template',binary=str(binary),
                binary_sha256=artifacts[0]['sha256'],template=str(binary),template_receipt=str(receipt_path),
                console=str(files[1]) if plat=='windows' else None,artifact_dir=str(base),
                source_identity=metadata['source_identity'],runtime_accepted=False)


def run(args):
    root = Path(args.workspace).resolve()
    if not (root / 'xmake.lua').is_file():
        raise ValueError('stage the exact shared integration graph before CI build: ' + str(root))
    if not args.xmake:
        raise ValueError('host bootstrap must supply EGP_XMAKE_EXECUTABLE or --xmake')
    native = args.command == 'native'
    plat, arch, settings = native_configuration(args.platform, args.target, args.options, args.profile) if native else (
        {'linuxbsd':'linux'}.get(args.platform,args.platform), None, {})
    arch = ci_architecture(plat, args.arch)
    template = TEMPLATE_PROFILES.get(args.profile) if native else None
    variant = template[1] if template else 'editor'
    args.mode = args.mode or (template[2] if template else 'debug')
    if template and args.mode != template[2]:
        raise ValueError('released template profile requires matching mode: '+template[2])
    internal = native and args.profile == 'linux-mono-internal-tests'
    if internal and (args.mode != 'debug' or arch != 'x86_64'):
        raise ValueError('internal tests profile is qualified only for Linux x86_64 Debug')
    if args.run and (native or args.target == 'egp-engine'):
        raise ValueError('native builds are compile-only; optional internal CPU execution uses internal_cpu.py and explicit filters')
    if not native:
        settings['egp_engine_tests'] = 'n'
        settings['egp_engine_target'] = 'editor'
    provenance_targets = {'egp-editor','egp-sdk','egp-engine-glue','egp-sdk-source-generator-tests'}
    if args.editor and (native or args.target in provenance_targets):
        raise ValueError('native/SDK production CI must use graph defaults, never an egp_editor override')
    source = Path(args.engine_source).resolve() if args.engine_source else None
    if source:
        settings['egp_engine_source'] = str(source)
    if args.editor:
        settings['egp_editor'] = str(Path(args.editor).resolve())
    if template and not args.plan:
        exact_ref(args.engine_ref)
        actual = subprocess.run(['git','-C',str(source or root/'egp-engine'),'rev-parse','HEAD'],capture_output=True,text=True)
        if actual.returncode or actual.stdout.strip().lower()!=args.engine_ref.lower():
            raise ValueError('template source must match explicit current engine40hex')
    output = root / '.egp-data/build/xmake' / plat / arch / args.mode
    configure = [args.xmake, 'f', '-P', str(root), '-p', plat, '-a', arch, '-m', args.mode, '-y']
    configure += [f'--{key}={value}' for key,value in settings.items()]
    target = ('egp-engine' if internal or template else 'egp-editor') if native else args.target
    if not re.fullmatch(r'egp-[a-z0-9-]+', target):
        raise ValueError('invalid namespaced xmake CI target')
    for setting in args.setting:
        if not re.fullmatch(r'egp_[a-z0-9_]+=.+',setting): raise ValueError('invalid explicit xmake setting')
        if setting.startswith('egp_engine_target='):
            raise ValueError('select the explicit native profile; do not override engine target variant')
        if setting.startswith('egp_engine_tests='):
            raise ValueError('select the separate linux-mono-internal-tests profile; do not override variant settings')
        if setting.startswith('egp_editor=') and (native or target in provenance_targets):
            raise ValueError('production native/SDK CI forbids egp_editor overrides')
        configure.append('--'+setting)
    commands = [configure, [args.xmake, 'build', '-P', str(root), '-j' + str(args.jobs), target]]
    if template and plat=='windows':
        commands.append([args.xmake,'build','-P',str(root),'-j'+str(args.jobs),'egp-engine-console'])
    if args.run: commands.append([args.xmake,'run','-P',str(root),target])
    receipt = {'commands': commands, 'workspace': str(root), 'engine_override': str(source) if source else None,
               'platform':plat,'architecture':arch,'mode':args.mode,'target':target,
               'profile':args.profile if native else None,'requested_options':args.options if native else None,'settings':settings,
               'remaining': 'A configured graph/guard is not compiler or platform acceptance.'}
    lane = args.profile if native else 'tools/'+target
    configuration_run = uuid.uuid4().hex
    logdir = root / '.egp-data/logs/xmake/ci' / lane / configuration_run
    receipt['variant'] = variant if template else 'engine-tests' if internal else 'engine' if native else None
    receipt['configdir'] = str(root/'.egp-data/cache/xmake/ci-config'/lane/configuration_run)
    receipt['artifact_route'] = 'mono-template' if template else 'internal-test-binary' if internal else 'verified-editor-bundle' if native else None
    receipt['native_runtime'] = 'not scheduled' if native else None
    logdir.mkdir(parents=True,exist_ok=True)
    record = logdir / (target + '.json')
    receipt['receipt_path'] = str(record)
    if args.plan:
        receipt['state'] = 'PLAN_ONLY';record.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt));return 0
    env = dict(os.environ, XMAKE_CONFIGDIR=receipt['configdir'],
               XMAKE_GLOBALDIR=str(root/'.egp-data/cache/xmake/ci-global'), EGP_BUILD_OWNER='CI',
               XMAKE_COLORTERM='nocolor', NO_COLOR='1')
    receipt.update(state='WORKING', results=[])
    record.write_text(json.dumps(receipt,indent=2)+'\n')
    for index, command in enumerate(commands):
        log = logdir / (target + '-' + str(index) + '.log')
        with log.open('w') as stream:
            child = subprocess.run(command,cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT)
        receipt['results'].append({'command':command,'exit':child.returncode,'log':str(log)})
        record.write_text(json.dumps(receipt,indent=2)+'\n')
        print(log.read_text(),end='')
        if child.returncode:
            receipt.update(state='FAILED_COMMAND', exit=child.returncode)
            record.write_text(json.dumps(receipt,indent=2)+'\n')
            return child.returncode
    if native:
        try:
            artifact = template_artifact(root,plat,arch,args.mode,variant,args.engine_ref,write=True) if template else native_artifact(root, plat, arch, args.mode, internal)
        except (OSError,ValueError,KeyError) as error:
            receipt.update(state='FAILED_ARTIFACT_VERIFICATION',error=str(error))
            record.write_text(json.dumps(receipt,indent=2)+'\n')
            raise
        receipt.update(artifact)
        variables = {'EGP_CI_ARTIFACT_DIR':artifact['artifact_dir']}
        outputs = {'artifact-dir':artifact['artifact_dir']}
        if template:
            variables.update(EGP_CI_TEMPLATE=artifact['template'],EGP_CI_TEMPLATE_RECEIPT=artifact['template_receipt'])
            outputs.update({'template':artifact['template'],'template-receipt':artifact['template_receipt']})
            if artifact['console']:
                variables['EGP_CI_TEMPLATE_CONSOLE']=artifact['console']
                outputs['console']=artifact['console']
        elif internal:
            variables.update(EGP_CI_TEST_BINARY=artifact['binary'], EGP_CI_TEST_SOURCE=artifact['test_source'])
            outputs.update({'test-binary':artifact['binary'],'test-source':artifact['test_source']})
        else:
            variables.update(EGP_CI_EDITOR=artifact['editor'], EGP_CI_BUNDLE_RECEIPT=artifact['bundle_receipt'])
            outputs.update({'editor':artifact['editor'],'bundle-receipt':artifact['bundle_receipt']})
        for key,values in [('GITHUB_ENV',variables),('GITHUB_OUTPUT',outputs)]:
            if os.environ.get(key):
                with open(os.environ[key],'a') as stream:
                    for name,value in values.items():stream.write(f'{name}={value}\n')
    receipt['state']='BUILD_PASSED';record.write_text(json.dumps(receipt,indent=2)+'\n')
    return 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    pin=sub.add_parser('validate-ref');pin.add_argument('--ref',required=True)
    verify=sub.add_parser('verify-artifact',help='Read-only CI bundle/internal artifact verification; never builds or executes it')
    verify.add_argument('--workspace',required=True)
    verify.add_argument('--platform',required=True,choices=['linux','windows'])
    verify.add_argument('--arch')
    verify.add_argument('--mode',default='debug',choices=['debug','release'])
    verify.add_argument('--internal',action='store_true')
    verify.add_argument('--variant',default='editor',choices=['editor','template_debug','template_release'])
    for name in ('native','target'):
        p=sub.add_parser(name);p.add_argument('--workspace',required=True);p.add_argument('--engine-source');p.add_argument('--editor')
        p.add_argument('--platform',default={'win32':'windows'}.get(sys.platform,sys.platform))
        p.add_argument('--profile',default='legacy',choices=['legacy','linux-mono-editor','windows-mono-editor','linux-mono-internal-tests']+list(TEMPLATE_PROFILES))
        p.add_argument('--arch');p.add_argument('--mode',choices=['debug','release']);p.add_argument('--engine-ref')
        p.add_argument('--target',default='editor' if name=='native' else None,required=name=='target');p.add_argument('--options',default='')
        p.add_argument('--xmake',default=os.environ.get('EGP_XMAKE_EXECUTABLE'));p.add_argument('--plan',action='store_true')
        p.add_argument('--setting',action='append',default=[]);p.add_argument('--run',action='store_true')
        p.add_argument('--jobs',type=int,default=4 if name=='native' else 1)
    refs=sub.add_parser('references');refs.add_argument('--workspace',required=True);refs.add_argument('--tags',required=True)
    gate=sub.add_parser('compatibility-gate');gate.add_argument('--workspace',required=True)
    args=parser.parse_args()
    try:
        if args.command=='validate-ref':exact_ref(args.ref);return 0
        if args.command=='verify-artifact':
            if args.internal and args.platform != 'linux':
                raise ValueError('internal test artifact route is Linux only')
            if args.internal and args.variant!='editor':
                raise ValueError('internal tests cannot use template variant')
            artifact=(template_artifact(Path(args.workspace).resolve(),args.platform,ci_architecture(args.platform,args.arch),args.mode,args.variant)
                      if args.variant!='editor' else native_artifact(Path(args.workspace).resolve(),args.platform,ci_architecture(args.platform,args.arch),args.mode,args.internal))
            print(json.dumps(dict(artifact,state='ARTIFACT_VERIFIED',build_executed=False,runtime_executed=False)))
            return 0
        if args.command=='references':
            root=Path(args.workspace).resolve();folder=root/'.egp-data/cache/xmake/ci-compatibility';folder.mkdir(parents=True,exist_ok=True);rows=[]
            for tag in args.tags.split(','):
                if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',tag):raise ValueError('invalid explicit reference tag')
                url=f'https://raw.githubusercontent.com/godotengine/godot-cpp/godot-{tag}/gdextension/extension_api.json'
                with urllib.request.urlopen(url,timeout=60) as response:data=response.read()
                json.loads(data);path=folder/(tag+'.json');path.write_bytes(data)
                rows.append({'name':tag,'path':str(path),'sha256':hashlib.sha256(data).hexdigest(),'url':url})
            (folder/'manifest.json').write_text(json.dumps({'version':1,'references':rows},indent=2)+'\n');return 0
        if args.command=='compatibility-gate':
            root=Path(args.workspace).resolve();folder=root/'.egp-data/build/xmake/linux/x86_64/debug/compatibility'
            result=json.loads((folder/'runtime.json').read_text());expected=json.loads((root/'.egp-data/cache/xmake/ci-compatibility/manifest.json').read_text())['references']
            issues=[]
            names=[row['name'] for row in expected]
            checks=result.get('checks',[])
            if not names or len(set(names))!=len(names) or result.get('total')!=len(names) or result.get('passed')!=len(names):
                issues.append('requested historical reference coverage incomplete')
            if sorted(row.get('reference','') for row in checks)!=sorted(names):
                issues.append('missing, duplicate or unexpected runtime reference evidence')
            if result.get('socket_free') is not True or not result.get('startup','').startswith('non-editor;'):
                issues.append('socket-free non-editor startup contract missing')
            for row in checks:
                event=json.loads((Path(row['logs'])/'check-non-editor.json').read_text())
                transcript=event.get('stdout','')+event.get('stderr','')
                if (row.get('passed') is not True or event.get('exit')!=0 or event.get('timed_out')
                    or event.get('stderr','').strip() or 'Outcome = SUCCESS' not in transcript
                    or 'COMPATIBILITY TEST FINISHED.' not in transcript
                    or re.search(r'(?m)^(?:ERROR:|SCRIPT ERROR:)',transcript)):
                    issues.append(row['reference']+': unqualified non-editor startup')
            (folder/'ci-gate.json').write_text(json.dumps({'api_checks_passed':result.get('passed'),'startup_clean':not issues,'issues':issues},indent=2)+'\n')
            if issues:raise ValueError('; '.join(issues))
            return 0
        if not 1<=args.jobs<=4:raise ValueError('CI parallelism must be 1..4')
        return run(args)
    except (ValueError,OSError,KeyError) as error:
        print('CI xmake prerequisite/unsupported configuration: '+str(error),file=sys.stderr);return 2

if __name__=='__main__':sys.exit(main())
