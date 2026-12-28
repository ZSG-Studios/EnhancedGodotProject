"""Existing internal-test source discovery; never evaluates legacy build scripts."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

def discover(engine):
    engine=Path(engine).resolve()
    policy=json.loads((HERE/'internal-tests.json').read_bytes())
    all_cpp=sorted(p.relative_to(engine).as_posix() for p in (engine/'tests').rglob('*.cpp') if '.scu' not in p.parts and '.gen.' not in p.name)
    excluded=policy['removed_feature_exclusions']
    unknown=set(excluded)-set(all_cpp)
    if unknown:raise ValueError('Stale excluded test source: '+', '.join(sorted(unknown)))
    selected=[p for p in all_cpp if p not in excluded]
    force=[Path(p).relative_to('tests').as_posix() for p in selected if Path(p).parent!=Path('tests')]
    for p in force:
        text=(engine/'tests'/p).read_text(encoding='utf-8')
        if 'TEST_FORCE_LINK('+Path(p).stem+')' not in text:
            raise ValueError('Existing force-link source/name mismatch: '+p)
    modules=sorted(p.parent.name for p in (engine/'modules').glob('*/register_types.h') if (p.parent/'config.py').is_file())
    headers=sorted(p.relative_to(engine).as_posix() for m in modules for p in (engine/'modules'/m/'tests').glob('*.h'))
    module_cpp=sorted(p.relative_to(engine).as_posix() for m in modules for p in (engine/'modules'/m/'tests').glob('*.cpp'))
    inlined={}
    for implementation,header in policy.get('inline_implementations',{}).items():
        if header in headers:
            if '#include "'+implementation+'"' not in (engine/header).read_text(encoding='utf-8'):
                raise ValueError('Stale inline implementation registration: '+header)
            if not (engine/implementation).is_file():raise ValueError('Missing inline implementation: '+implementation)
            inlined[implementation]=dict(included_by=header,compiled_in='tests/test_main.cpp through modules/modules_tests.gen.h',reason='Existing test header includes implementation; emit definitions exactly once, no source/test rewrite or case exclusion')
    tracked=sorted(set(all_cpp+headers+module_cpp+list(inlined)+['tests/test_builders.py','modules/modules_builders.py']))
    return dict(all_cpp=all_cpp,cpp=selected,module_cpp=module_cpp,module_headers=headers,force_link=force,inline_implementations=inlined,
                excluded=[dict(path=p,reason=excluded[p]) for p in sorted(excluded)],
                counts=dict(root_cpp=len(all_cpp),compiled_root_cpp=len(selected),excluded_cpp=len(excluded),module_cpp=len(module_cpp),module_headers=len(headers),force_link=len(force)),
                sha256={p:hashlib.sha256((engine/p).read_bytes()).hexdigest() for p in tracked},
                force_link_order='lexicographic relative-to-tests source order, identical declaration/call ordering passed to existing builder',policy=policy)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--engine',type=Path,required=True);a=p.parse_args()
    print(json.dumps(discover(a.engine),indent=2))
