"""Pure trusted producer-table conversion; no parsing, I/O or qualification."""
from dataclasses import dataclass
import re
import native_source_projection as adapter


@dataclass(frozen=True)
class Profile:
    name: str
    mode: str
    platform: str
    configuration_id: str
    engine_commit: str


@dataclass(frozen=True)
class BoundReceipt:
    profile: Profile
    origin: str
    table: dict


@dataclass(frozen=True)
class Conversion:
    profile: Profile
    inventory: adapter.Inventory
    handoff: adapter.Handoff
    header_diagnostics: tuple


def _freeze(value):
    if isinstance(value, dict): return tuple((k, _freeze(v)) for k, v in sorted(value.items()))
    if isinstance(value, (tuple, list)): return tuple(_freeze(v) for v in value)
    if type(value) in (str, int, bool, type(None)): return value
    raise ValueError("Unsupported diagnostic value")


def _roles(value):
    if not isinstance(value, dict) or not value or any(type(k) is not str or not k or v is not True for k,v in value.items()):
        raise ValueError("Complete true-role map required")
    return tuple(sorted(value))


def convert(profile, inventory, headers, receipts, repositories, expected, host_files):
    """Receipts are explicitly profile-bound by a trusted host, never by counts.

    Raw receipts without profile/configuration fields require a separately
    supplied BoundReceipt context. This context is a declaration, not evidence
    that a receipt or its physical output was authenticated.
    """
    if not isinstance(profile, Profile) or profile.platform not in {"linux","windows"} or profile.mode not in {"debug","release"}:
        raise ValueError("Explicit native profile required")
    if profile.name not in {"native_editor", "native_template_"+profile.mode}:
        raise ValueError("Profile mode differs")
    if not re.fullmatch(r"[0-9a-f]{64}",profile.configuration_id): raise ValueError("Missing configuration")
    def match(table, *, full):
        for key,value in (("name",profile.name),("mode",profile.mode),("platform",profile.platform)):
            if (full or key in table) and table.get(key)!=value: raise ValueError("Profile differs")
        for key in ("configuration_id","core_configuration_id"):
            if key in table and table[key]!=profile.configuration_id: raise ValueError("Configuration differs")
        if full and table.get("core_configuration_id")!=profile.configuration_id: raise ValueError("Missing producer configuration")
        for flag in ("enabled","product_enabled","compile_eligible","header_closure_known"):
            if (full or flag in table) and table.get(flag) is not False: raise ValueError("Unexpected eligibility claim")
    match(inventory,full=True);match(headers,full=True)
    if inventory["engine_commit"]!=profile.engine_commit: raise ValueError("Engine differs")
    tracked=[];by_path={}
    for row in inventory['tracked']:
        item=adapter.Identity(row['workspace_path'],row['repository'],row['commit'],row['relative'],row['blob'],row['mode'],_roles(row['roles']))
        if item.path in by_path: raise ValueError("Repeated authored identity")
        by_path[item.path]=item;tracked.append(item)
    owners={}
    for bound in receipts:
        if not isinstance(bound,BoundReceipt) or bound.profile!=profile or bound.origin not in {'core','system','platform','vendor','compression'}:
            raise ValueError("Unmatched receipt binding")
        table=bound.table;match(table,full=False)
        if table.get('status',table.get('generation_status'))!='complete' or table.get('missing_outputs',[])!=[]:
            raise ValueError("Incomplete receipt")
        produced=table['produced_outputs']; hashes=table['output_sha256']
        if len(set(produced))!=len(produced) or set(hashes)!=set(produced): raise ValueError("Incomplete output identities")
        for rel in produced:
            digest=hashes[rel]
            if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest): raise ValueError("Missing output digest")
            key=(bound.origin,rel)
            if key in owners: raise ValueError("Repeated receipt origin")
            owners[key]=digest
    outputs=[];generated={};staged={}
    for row in inventory['staged']:
        if row['output'] in staged: raise ValueError("Repeated stage")
        staged[row['output']]=row['relative']
    for row in inventory['generated']:
        rel=row['relative']; roles=_roles(row['roles'])
        candidates=[(o,h) for (o,p),h in owners.items() if p==rel and o!='compression']
        if len(candidates)!=1 or rel in generated: raise ValueError("Missing or ambiguous generated origin")
        origin,digest=candidates[0]
        # Producer roles constrain source ownership; header-only roles cannot invent it.
        required={'core':'core','vendor':'vendor','platform':'protocol','system':'firstparty'}[origin]
        if required not in roles: raise ValueError("Generated role differs from receipt origin")
        stage=staged.get(rel,'')
        if stage and (stage!='compression/'+rel or owners.get(('compression',rel))!=digest): raise ValueError("Compression identity differs")
        output=adapter.Output(rel,origin,roles,digest,stage);outputs.append(output);generated[rel]=output
    if set(staged)-set(generated): raise ValueError("Unplanned stage")
    converted_headers=[]
    for row in headers['headers']:
        rel=row['relative'];roles=_roles(row['roles'])
        if row['generated'] is False:
            item=by_path.get('egp-engine/'+rel)
            if item is None or any(row.get(k)!=getattr(item,k) for k in ('repository','commit','blob')):
                raise ValueError("Partial authored header identity")
            if row.get('sha256') or row.get('staged'): raise ValueError("Mixed authored header")
            converted_headers.append(adapter.Header(rel,roles,authored=item))
        elif row['generated'] is True:
            output=generated.get(rel)
            if output is None or row.get('sha256','')!=output.sha256 or row.get('staged','')!=output.staged_relative:
                raise ValueError("Generated header digest or stage differs")
            converted_headers.append(adapter.Header(rel,roles,generated_origin=output.origin,sha256=output.sha256))
        else: raise ValueError("Unknown header origin")
    unresolved=tuple(r['reason']+':'+r['workspace_path'] for r in inventory['unresolved'])
    issues=tuple(r['reason']+':'+r['input'] for r in headers['issues'])
    result=adapter.Inventory(profile.configuration_id,profile.engine_commit,tuple(tracked),tuple(outputs),tuple(converted_headers),unresolved,
                             tuple(inventory['missing_generated']),issues,tuple(headers['groups_without_headers']),inventory['compression_inventory_missing'])
    handoff=adapter.adapt(result,repositories,expected,host_files)
    return Conversion(profile,result,handoff,_freeze(headers))

