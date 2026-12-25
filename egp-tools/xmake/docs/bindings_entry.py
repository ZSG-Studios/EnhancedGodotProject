"""Generated-only compatibility entrypoint for the xmake binding target."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


def prepare(args):
    root = Path(args.workspace).resolve()
    data = Path(args.data_root).resolve() if args.data_root else root / '.egp-data'
    if data.name != '.egp-data' or not data.is_relative_to(root / '.egp-data'):
        raise ValueError('Generated data root must be .egp-data within workspace .egp-data')
    plat = 'windows' if sys.platform == 'win32' else 'linux' if sys.platform == 'linux' else None
    arch = 'x64' if plat == 'windows' else 'x86_64'  # Visual Studio is only found under the name x64
    if not plat:
        raise ValueError('Bindings entrypoint supports Linux/Windows only')
    requested = Path(args.output).resolve() if args.output else None
    prefix = Path(args.prefix).resolve() if args.prefix else requested.parents[3] if requested and len(requested.parents) >= 4 else data/'build/xmake'/plat/arch/args.mode/'install/project'
    output = (prefix / 'addons/gde_shared/csharp/GdeGenerated.cs').resolve()
    if not prefix.is_relative_to(data) or not output.is_relative_to(data) or (requested and requested != output) or (requested and not requested.is_relative_to(data)):
        raise ValueError('Only generated <prefix>/addons/gde_shared/csharp/GdeGenerated.cs is supported; live project writes are prohibited')
    tool = args.xmake or os.environ.get('EGP_XMAKE_EXECUTABLE')
    if not tool:
        tool = json.loads((root/'.egp-data/cache/xmake/tool/receipt.json').read_text())['executable']
    if not Path(tool).is_file() or not (root/'xmake.lua').is_file():
        raise ValueError('Require the isolated host-compatible xmake executable and matching integration graph')
    settings = {'egp_generated_root':str(data), 'egp_install_prefix':str(prefix), 'egp_engine_tests':'n'}
    if args.editor:
        editor = Path(args.editor).resolve()
        if not editor.is_file():raise ValueError('Explicit matching packaged editor is missing')
        settings['egp_editor'] = str(editor)
    configure = [str(tool),'f','-P',str(root),'-p',plat,'-a',arch,'-m',args.mode,'-y',*[f'--{key}={value}' for key,value in settings.items()]]
    commands = [configure,[str(tool),'build','-P',str(root),'-j2','egp-addon-bindings']]
    receipt = {'schema':1,'workspace':str(root),'data_root':str(data),'prefix':str(prefix),'output':str(output),'commands':commands,'state':'PLAN_ONLY','live_writes':False,'runtime_import':False}
    return root,data,output,commands,receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',nargs='?');p.add_argument('--workspace',required=True)
    p.add_argument('--data-root');p.add_argument('--prefix');p.add_argument('--editor');p.add_argument('--xmake')
    p.add_argument('--mode',default='debug',choices=['debug','release']);p.add_argument('--plan',action='store_true')
    args=p.parse_args()
    try:
        root,data,output,commands,receipt=prepare(args)
        if args.plan:print(json.dumps(receipt,indent=2));return 0
        run=data/'logs/xmake/bindings-entry'/uuid.uuid4().hex
        run.mkdir(parents=True)
        env=dict(os.environ,XMAKE_CONFIGDIR=str(data/'cache/xmake/bindings-entry-config'/run.name),XMAKE_GLOBALDIR=str(data/'cache/xmake/bindings-entry-global'),NO_COLOR='1')
        receipt.update(state='WORKING',configuration=env['XMAKE_CONFIGDIR'],results=[])
        def save():(run/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        save()
        for i,cmd in enumerate(commands):
            log=run/(str(i)+'.log');start=time.monotonic()
            with log.open('w') as stream:child=subprocess.run(cmd,cwd=root,env=env,stdout=stream,stderr=subprocess.STDOUT)
            receipt['results'].append({'command':cmd,'exit':child.returncode,'seconds':time.monotonic()-start,'log':str(log)})
            save();print(log.read_text(),end='')
            if child.returncode:
                receipt['state']='FAILED';save();print('Binding entry receipt: '+str(run/'receipt.json'));return child.returncode
        if not output.is_file():raise ValueError('xmake completed without the contracted generated binding output')
        receipt.update(state='DONE',output_sha256=hashlib.sha256(output.read_bytes()).hexdigest());save()
        print('Generated bindings: '+str(output));print('Binding entry receipt: '+str(run/'receipt.json'));return 0
    except (OSError,ValueError,KeyError) as error:
        if 'receipt' in locals() and 'run' in locals():receipt.update(state='FAILED',error=str(error));save()
        print('Bindings xmake entrypoint: '+str(error),file=sys.stderr);return 2


if __name__=='__main__':sys.exit(main())
