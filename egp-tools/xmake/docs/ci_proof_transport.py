"""Portable proof metadata helpers. Captured proof bytes and labels are immutable."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath


def relative(value):
    if not isinstance(value, str) or not value or value != PurePosixPath(value).as_posix():
        raise ValueError('noncanonical CI input member')
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or '\\' in value or ':' in value or value == '.':
        raise ValueError('unsafe CI input member: ' + value)
    return p


def proof_map(manifest):
    files = {r['path']: r for r in manifest['files']}
    rows = manifest.get('proof_files', [])
    seen = set()
    for row in rows:
        logical = row['logical_path']
        # Windows absolute names remain meaningful on a Linux materializer.
        if not (Path(logical).is_absolute() or (len(logical)>2 and logical[1:3] in (':/', ':\\'))):
            raise ValueError('proof logical path must be absolute')
        relative(row['path'])
        if logical in seen or row['path'] not in files or files[row['path']]['sha256'] != row['sha256']:
            raise ValueError('duplicate/missing/hash-invalid proof mapping')
        seen.add(logical)
    return copy.deepcopy(rows)


def relocate(manifest, inputs, base):
    request = copy.deepcopy(manifest['request'])
    declared = {r['path'] for r in manifest['files']}
    def path(value, directory=False):
        rel = str(relative(value))
        if not (any(p.startswith(rel+'/') for p in declared) if directory else rel in declared):
            raise ValueError('request input absent from explicit manifest: '+rel)
        p = inputs/rel
        if not p.resolve().is_relative_to(inputs.resolve()):
            raise ValueError('request input escapes materialized root')
        return str(p.resolve())
    for key in ('editor','sdk_receipt','template','console','dotnet','compatibility_receipt'):
        if request.get(key) is not None:
            request[key]['path'] = path(request[key]['path'])
    for key in ('licenses','native_receipts','source_identity_evidence'):
        for row in request.get(key, []):
            row['path'] = path(row['path'])
    request['project']['root'] = path(request['project']['root'], True)
    request['nuget_feed'] = path(request['nuget_feed'], True)
    request['data_root'] = str(base/'.egp-data')
    rows = proof_map(manifest)
    mapping = None
    if rows:
        mapping = (json.dumps(dict(schema=1,kind='egp-proof-artifact-map',root=str(inputs.resolve()),files=rows),sort_keys=True,indent=2)+'\n').encode()
        request['compatibility_transport'] = dict(path=str(base/'proof-map.json'),sha256=hashlib.sha256(mapping).hexdigest())
    elif 'compatibility_transport' in request:
        raise ValueError('transport descriptor must be generated from explicit proof_files')
    return request, mapping


def load_backend(path):
    """Load the selected backend without a global sibling import or sys.path edit.

    The backend owns loading and validating its own adjacent verifier.
    """
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location('egp_ci_export_'+hashlib.sha256(str(path).encode()).hexdigest(), path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
