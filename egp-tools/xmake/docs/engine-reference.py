"""Direct engine XML/RST/Doxygen orchestration with generated-only outputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
import uuid


def contained(path, data):
    path = Path(path).resolve()
    if not path.is_relative_to(data):
        raise ValueError('Output/cache/log path escapes selected generated root: ' + str(path))
    return path


def paths(value, fallback, root):
    selected = json.loads(value) if value else fallback
    if not isinstance(selected, list) or not selected or not all(isinstance(x, str) for x in selected):
        raise ValueError('Input paths must be a nonempty JSON string array')
    result = [(root / item).resolve() for item in selected]
    if not all(p.exists() for p in result):
        raise ValueError('Input path missing: ' + ', '.join(str(p) for p in result if not p.exists()))
    return result


def options(text):
    raw = shlex.split(text or '')
    result = []
    i = 0
    while i < len(raw):
        arg = raw[i]
        if arg in ('--color', '--verbose'):
            result.append(arg)
        elif arg == '--filter':
            i += 1
            if i >= len(raw):raise ValueError('--filter requires a pattern')
            re.compile(raw[i]);result.extend([arg,raw[i]])
        elif arg.startswith('--filter='):
            re.compile(arg.split('=',1)[1]);result.append(arg)
        else:
            raise ValueError('Unsupported/conflicting TOOLSOPT option: '+arg+'; output/language/dry-run are explicit target inputs')
        i += 1
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task',choices=['rst','xml-check','doxygen','rstjs'])
    parser.add_argument('--workspace',required=True);parser.add_argument('--data-root');parser.add_argument('--output')
    parser.add_argument('--platform',default='linux');parser.add_argument('--arch',default='x86_64');parser.add_argument('--mode',default='debug')
    parser.add_argument('--language');parser.add_argument('--options');parser.add_argument('--inputs-json');parser.add_argument('--doxygen-inputs-json');parser.add_argument('--doxygen')
    args=parser.parse_args()
    receipt=None;logdir=None
    try:
        if args.task=='rstjs':raise ValueError('rstjs is unsupported: web platform was intentionally removed; no npm install or web toolchain fallback')
        root=Path(args.workspace).resolve();engine=root/'egp-engine'
        data=Path(args.data_root).resolve() if args.data_root else root/'.egp-data'
        if data.name!='.egp-data' or data.parent==Path(data.anchor) or data.is_relative_to(engine):
            raise ValueError('Select an isolated .egp-data root outside engine source')
        base=contained(args.output or data/'build/xmake'/args.platform/args.arch/args.mode/'engine-reference',data)
        final=contained(base/args.task,data)
        lang=args.language or os.environ.get('LANGARG') or 'en'
        if not re.fullmatch(r'[A-Za-z0-9_-]+',lang):raise ValueError('Invalid language identifier')
        tools=options(args.options if args.options is not None else os.environ.get('TOOLSOPT',''))
        if args.inputs_json:
            xml=paths(args.inputs_json,[],root)
        elif os.environ.get('CLASSES'):
            xml=paths(json.dumps(shlex.split(os.environ['CLASSES'])),[],engine/'doc')
        else:
            xml=paths(None,[str(engine/'doc/classes'),str(engine/'modules'),str(engine/'platform')],root)
        doxygen_inputs=paths(args.doxygen_inputs_json,[str(engine/'core'),str(engine/'main'),str(engine/'scene')],root)
        generator=engine/'doc/tools/make_rst.py';doxyfile=engine/'doc/Doxyfile'
        if not generator.is_file() or not doxyfile.is_file():raise ValueError('Preserve existing make_rst.py and Doxyfile inputs')
        doxygen=None
        if args.task=='doxygen':
            doxygen=args.doxygen or shutil.which('doxygen')
            if not doxygen or not Path(doxygen).is_file():raise ValueError('Doxygen prerequisite missing; no automatic install')
        # All validation/containment precedes any adapter writes.
        runid=uuid.uuid4().hex
        stage=contained(base/'.runs'/runid,data)
        cache=contained(data/'cache/xmake/engine-reference'/runid,data)
        logdir=contained(data/'logs/xmake/engine-reference'/args.task/runid,data)
        stage.mkdir(parents=True);cache.mkdir(parents=True);logdir.mkdir(parents=True)
        for name in ('tmp','xdg-cache','xdg-config'): (cache/name).mkdir()
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',XDG_CACHE_HOME=str(cache/'xdg-cache'),XDG_CONFIG_HOME=str(cache/'xdg-config'),TMPDIR=str(cache/'tmp'),TMP=str(cache/'tmp'),TEMP=str(cache/'tmp'))
        result=stage/args.task
        if args.task in ('rst','xml-check'):
            command=[sys.executable,str(generator),'-l',lang,*tools,*(['--dry-run'] if args.task=='xml-check' else ['-o',str(result)]),*[str(p) for p in xml]]
        else:
            quote=lambda x:json.dumps(str(x))
            overrides={'OUTPUT_DIRECTORY':quote(result),'INPUT':' '.join(quote(p) for p in doxygen_inputs),
                       'PROJECT_LOGO':quote(engine/'misc/logo/logo.png'),'WARN_LOGFILE':quote(logdir/'warnings.log'),
                       'HTML_OUTPUT':'html','LATEX_OUTPUT':'latex','RTF_OUTPUT':'rtf','MAN_OUTPUT':'man','XML_OUTPUT':'xml','DOCBOOK_OUTPUT':'docbook','GENERATE_TAGFILE':'""'}
            # Preserve the authored config; override only paths in a generated copy.
            text=doxyfile.read_text()
            for key,value in overrides.items():
                pattern=r'(?m)^'+key+r'\s*=.*$'
                if re.search(pattern,text):text=re.sub(pattern,lambda _:key+' = '+value,text)
                else:text+='\n'+key+' = '+value+'\n'
            config=cache/'Doxyfile';config.write_text(text)
            command=[str(doxygen),str(config)]
        receipt={'schema':1,'task':args.task,'command':command,'cwd':str(stage),'selected_data':str(data),'output_base':str(base),'cache':str(cache),'logs':str(logdir),'language':lang,'tools_options':tools,'xml_inputs':[str(p) for p in xml],'doxygen_inputs':[str(p) for p in doxygen_inputs],'generator_sha256':hashlib.sha256(generator.read_bytes()).hexdigest(),'Doxyfile_sha256':hashlib.sha256(doxyfile.read_bytes()).hexdigest(),'state':'WORKING'}
        def save():(logdir/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        save();started=time.monotonic()
        with (logdir/'stdout.log').open('w') as out,(logdir/'stderr.log').open('w') as err:
            child=subprocess.run(command,cwd=stage,env=env,stdout=out,stderr=err)
        receipt.update(exit=child.returncode,seconds=time.monotonic()-started)
        if child.returncode:
            receipt['state']='FAILED';save();print('Engine reference receipt: '+str(logdir/'receipt.json'));return child.returncode
        if args.task!='xml-check':
            required=result/('html/index.html' if args.task=='doxygen' else 'index.rst')
            if not required.is_file():raise ValueError('Compiler exited zero without expected documentation output')
            if final.exists():final.rename(stage/'previous-output')
            result.rename(final)
            files=[{'path':str(p.relative_to(final)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(final.rglob('*')) if p.is_file()]
            receipt.update(output=str(final),files=files)
        receipt['state']='DONE';save();print('Engine reference receipt: '+str(logdir/'receipt.json'));return 0
    except (OSError,ValueError,KeyError,re.error) as error:
        if receipt is not None and logdir is not None:
            receipt.update(state='FAILED',error=str(error));(logdir/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print('Engine reference prerequisite/validation: '+str(error),file=sys.stderr);return 2


if __name__=='__main__':sys.exit(main())
