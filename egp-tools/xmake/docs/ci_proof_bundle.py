"""Reproducible explicit-manifest CI input assembly; never discover directories.

Usage: python ci_proof_bundle.py --manifest assembly.json --output inputs.zip
Manifest: schema=1,state=RELEASED_EXPORT_INPUTS or FIXTURE_PLAN_ONLY,synthetic=bool,
request=<portable export request>,files=[{path:<ZIP member>,source:<absolute file>,
sha256:<digest>,mode:420 or 493}],proof_files=[{logical_path:<captured absolute
artifact path>,path:<declared ZIP member>,sha256:<original digest>}].
Declare every toolchain/SDK/project/feed/notice file explicitly. Release producers
supply generation/source/command evidence in release_evidence (a nonempty object).
Set actions=["plan"] for inputs whose runtime closure is not qualified.
This assembles qualified immutable inputs; it does not run qualification probes.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import stat
import zipfile

_spec=importlib.util.spec_from_file_location('egp_bundle_transport',Path(__file__).with_name('ci_proof_transport.py'))
_transport=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_transport)


def assemble(manifest, output):
    m=json.loads(Path(manifest).read_text())
    if m.get('schema')!=1 or type(m.get('synthetic')) is not bool:
        raise ValueError('explicit schema/synthetic metadata required')
    if not m['synthetic'] and (m.get('state')!='RELEASED_EXPORT_INPUTS' or not isinstance(m.get('release_evidence'),dict) or not m['release_evidence']):
        raise ValueError('released inputs require generation/source/command evidence')
    staged={};rows=[]
    for row in m['files']:
        member=str(_transport.relative(row['path']))
        if member=='inputs.json' or member in staged or row['mode'] not in (0o644,0o755):
            raise ValueError('duplicate/reserved member or unsupported mode')
        source=Path(row['source'])
        if not source.is_absolute() or source.is_symlink() or not source.is_file():
            raise ValueError('explicit physical source file required')
        data=source.read_bytes()
        if hashlib.sha256(data).hexdigest()!=row['sha256']:
            raise ValueError('assembly source digest mismatch: '+member)
        staged[member]=(data,row['mode']);rows.append({k:row[k] for k in ('path','sha256','mode')})
    m['files']=sorted(rows,key=lambda r:r['path'])
    _transport.proof_map(m)
    # Validate all portable request paths before creating any output.
    _transport.relocate(m,Path('/portable/inputs'),Path('/portable'))
    staged['inputs.json']=((json.dumps(m,sort_keys=True,indent=2)+'\n').encode(),0o644)
    output=Path(output)
    with output.open('xb') as stream:
        with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_STORED) as archive:
            for member,(data,mode) in sorted(staged.items()):
                info=zipfile.ZipInfo(member,date_time=(1980,1,1,0,0,0));info.create_system=3
                info.external_attr=(stat.S_IFREG|mode)<<16
                archive.writestr(info,data)
    return hashlib.sha256(output.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    try:print(json.dumps(dict(path=str(Path(a.output).resolve()),sha256=assemble(a.manifest,a.output))));return 0
    except (OSError,ValueError,KeyError,TypeError) as e:p.exit(2,str(e)+'\n')


if __name__=='__main__':raise SystemExit(main())
