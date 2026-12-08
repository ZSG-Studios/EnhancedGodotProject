#!/usr/bin/env python3
"""Maintained server-only entry point for frozen rendering repair boundaries."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--payload',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--only',choices=['all','vulkan-windows'],default='all',help='Reuse unchanged material/shader evidence after isolated harness corrections')
    a=p.parse_args(); src=a.payload.resolve(); out=a.output.resolve()
    assert not out.is_relative_to(src)
    manifest=json.loads((src/'manifest.json').read_bytes())
    for rel,digest in manifest.items():
        file=src/rel
        assert file.resolve().is_relative_to(src) and hashlib.sha256(file.read_bytes()).hexdigest()==digest,rel
    out.mkdir(parents=True,exist_ok=True)
    rows=[]
    def run(name,args,expected=0):
        command=[sys.executable,'-B',str(src/'tests'/args[0]),*args[1:]]
        r=subprocess.run(command,capture_output=True,text=True)
        (out/(name+'.stdout.log')).write_text(r.stdout)
        (out/(name+'.stderr.log')).write_text(r.stderr)
        rows.append(dict(name=name,argv=command,exit=r.returncode,expected_exit=expected,passed=r.returncode==expected))
    for variant,expected in ([('before',1),('fixed',0)] if a.only=='all' else []):
        run('material-'+variant,['material_regression.py','--source-root',str(src/'inputs'),'--material-source',str(src/'inputs'/('material.'+variant+'.cpp')),'--output',str(out/('material-'+variant))],expected)
    for variant,expected in [('before','predecessor'),('fixed','fixed')]:
        run('vulkan-'+variant,['vulkan_driver_regression.py','--source',str(src/'inputs'/('vulkan.'+variant+'.cpp')),'--work-dir',str(out/('vulkan-'+variant)),'--expect',expected,'--output',str(out/('vulkan-'+variant+'.json'))])
    for variant,expected in [('before','fail'),('qualified069','fail'),('fixed','pass')]:
        run('windows-'+variant,['windows_nofocus.py','--source',str(src/'inputs'/('windows.'+variant+'.cpp')),'--output',str(out/('windows-'+variant)),'--expect',expected])
    extra=src/'shader-commands.json'
    if extra.exists() and a.only=='all':
        for row in json.loads(extra.read_bytes()):
            args=[s.replace('{payload}',str(src)).replace('{output}',str(out)) for s in row['args']]
            run(row['name'],args,row.get('expected_exit',0))
    result=dict(manifest_sha256=hashlib.sha256((src/'manifest.json').read_bytes()).hexdigest(),checks=rows,passed=all(x['passed'] for x in rows))
    (out/'suite-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
