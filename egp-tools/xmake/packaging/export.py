#!/usr/bin/env python3
"""Receipt-bound isolated desktop Mono export; never launch a desktop editor."""
import argparse
import configparser
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "managed"))
import dotnet_contract
import platform
import re
import shutil
import subprocess
import zipfile


def pathmap(root, mapped, seen=()):
    """PathMap pairs for one build root. Roslyn matches prefixes ordinally, while Windows tools
    may spell the root in another case or with the other separator than the resolved path:
    map the given, absolute and resolved spellings and every spelling seen in argv/cwd."""
    spellings = {str(root), os.path.abspath(root), str(Path(root).resolve())}
    if os.name == "nt":
        keys = {s.rstrip("/\\").replace("/", "\\").lower() for s in spellings}
        for value in seen:
            value = str(value)
            for part in {value, value.split("=", 1)[-1]}:
                part = part.strip('"')
                norm = part.replace("/", "\\").lower()
                for key in keys:
                    if norm.startswith(key) and (len(norm) == len(key) or norm[len(key)] == "\\"):
                        spellings.add(part[:len(key)])
        spellings |= {s[0].swapcase() + s[1:] for s in spellings if s[1:2] == ":"}
        spellings |= {s.replace("\\", "/") for s in spellings} | {s.replace("/", "\\") for s in spellings}
    pairs = [s.rstrip("/\\") + "=" + mapped for s in sorted(spellings)]
    if any("," in pair or ";" in pair for pair in pairs):
        raise RuntimeError("Deterministic PathMap roots must not contain ',' or ';'")
    return ",".join(pairs)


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


def _native_eligibility():
    """Load the existing native server reader from this physical source cohort."""
    path = Path(__file__).resolve(strict=True).parents[1] / 'managed/runner_eligibility.py'
    if path.is_symlink() or not path.is_file():
        raise ValueError('Physical native host eligibility reader is required')
    source = path.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    spec = importlib.util.spec_from_file_location('_egp_export_eligibility_' + digest, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(source, str(path), 'exec', dont_inherit=True), module.__dict__)
    if sha(path) != digest or not callable(getattr(module, 'check', None)):
        raise ValueError('Native host eligibility reader changed or lacks API')
    return module, digest


def execution_host(request):
    editor_platform = request['editor']['platform']
    if editor_platform == 'linux':
        return {'platform': 'linux', 'rule': 'existing Linux export route'}
    if editor_platform != 'windows' or request.get('target_platform', 'windows') != 'windows':
        raise ValueError('Editor must use the Linux route or native Windows server Windows export')
    declaration = request.get('execution_host')
    if (not isinstance(declaration, dict) or declaration.get('platform') != 'windows'
            or not isinstance(declaration.get('expected_host'), str) or not declaration['expected_host']):
        raise ValueError('Windows export requires explicit execution_host platform and expected_host')
    reader, digest = _native_eligibility()
    proof = reader.check('windows', declaration['expected_host'])
    return {**proof, 'reader_sha256': digest}


def descriptor(path):
    cfg = configparser.ConfigParser(interpolation=None, strict=True)
    cfg.optionxform = str
    with Path(path).open(encoding='utf-8') as handle:
        cfg.read_file(handle)
    return cfg


def composition_identity(request):
    # Each request already passed the full verifier. Resolve the same physical
    # proof closure here; do not invent a weaker API/SDK compatibility assertion.
    verifier = _compatibility_verifier()
    resolver = verifier.ArtifactResolver(request.get('compatibility_transport'))
    resolver.bind(request)
    proof = resolver.document(request['compatibility_receipt'])
    api = resolver.document(proof['native_binding']['api'])
    sdk = resolver.document(proof['sdk_receipt'])
    mono = resolver.document(proof['mono_relation'])
    if not isinstance(sdk.get('version'), str) or not sdk['version']:
        raise ValueError('Editor import requires an actual SDK version relation')
    # Extension registries can legitimately differ by target mode. Both complete
    # template/native proofs still pass independently; only editor core ABI is
    # shared here, and no generated managed/extension source is copied.
    native_api = dict(api)
    native_api['classes'] = [x for x in api['classes'] if x['api_type'] == 'core']
    return dict(editor_sha256=request['editor']['sha256'],
                editor_source_manifest_sha256=proof['source_relation']['editor_manifest']['sha256'],
                core_api_sha256=hashlib.sha256(json.dumps(native_api,sort_keys=True).encode()).hexdigest(),
                sdk_version=sdk['version'], callbacks=mono['callback_names'],
                extension_classes={x['name']:x for x in api['classes'] if x['api_type'] == 'extension'})


def native_produced_files(request, mode, target_platform='windows'):
    produced = {}
    for row in request.get('native_receipts', []):
        receipt = json.loads(checked_artifact(row).read_text(encoding='utf-8'))
        if receipt.get('platform') != target_platform or receipt.get('mode') != mode: continue
        for name,digest in receipt.get('files', {}).items():
            name = name.replace('\\','/')
            if name in produced and produced[name] != digest:
                raise ValueError('Conflicting native producer identities')
            produced[name] = digest
    return produced


def native_feature_match(key, mode, editor=False, target_platform='windows', exported=False):
    # Export features differ from OS::has_feature: the generated desktop preset
    # has no custom features, notably no runtime-only 64/mono tags.
    features = {target_platform,'pc','x86_64','s3tc','bptc','single',mode}
    if target_platform == 'linux': features.add('linuxbsd')
    if not exported: features.update({'64','x86'})
    if editor:
        features.add('editor')
    else:
        features.update({'template','template_' + mode})
    tags = {tag.strip() for tag in key.split('.')}
    other_platforms = {'linux','linuxbsd','windows','macos','android','ios','web'} - ({'linux','linuxbsd'} if target_platform == 'linux' else {'windows'})
    if tags & (other_platforms | {'x86_32','arm64','arm32','32'}): return False
    known = features | {'debug','release','editor','template','template_debug','template_release','single','double','64','x86'}
    if tags - known: raise ValueError('Unqualified native feature selector: ' + key)
    return tags <= features


def native_library_selection(cfg, mode, editor=False, target_platform='windows', exported=False):
    best = None; specificity = 0
    if not cfg.has_section('libraries'): return None
    for key,value in cfg['libraries'].items():
        if native_feature_match(key,mode,editor,target_platform,exported) and len(key.split('.')) > specificity:
            specificity = len(key.split('.')); best = value.strip().strip('"')
    return best


def native_dependency_selection(cfg, mode, editor=False, target_platform='windows', exported=False):
    """Same first-matching dependency rule as GDExtensionLibraryLoader."""
    if not cfg.has_section('dependencies'): return None
    for key,value in cfg['dependencies'].items():
        if not native_feature_match(key,mode,editor,target_platform,exported): continue
        values = json.loads(value)
        if not isinstance(values, dict): raise ValueError('Explicit dependency mapping required')
        rows = []
        for logical,destination in values.items():
            if not isinstance(logical,str) or not isinstance(destination,str):
                raise ValueError('Unsafe native dependency mapping')
            if destination: relative(destination)
            rows.append(dict(selector=key, value=value, source=logical, target=destination))
        return dict(selector=key,value=value,rows=rows)
    return None


def native_dependencies(cfg, mode, editor=False, target_platform='windows', exported=False):
    selection = native_dependency_selection(cfg,mode,editor,target_platform,exported)
    return selection['rows'] if selection else []


def native_resource(value, descriptor_name):
    if value.startswith('res://'): return relative(value[6:]).as_posix()
    # Godot resolves relative library/dependency paths against the descriptor.
    return relative((Path(descriptor_name).parent / relative(value)).as_posix()).as_posix()


def native_package_contract(request, mode, target_platform):
    """Bind actual export and runtime selections to physical native producers."""
    produced = native_produced_files(request,mode,target_platform)
    files = {row['path']:row['sha256'] for row in request['project']['files']}
    source = Path(request['project']['root'])
    exports = {}
    for name in sorted(files):
        if not name.endswith('.gdextension'): continue
        cfg = descriptor(source/name)
        # Include/exclude tags alter descriptor eligibility, outside this frozen
        # preset contract. Reject rather than assert a payload we did not select.
        for tag_key in ('include_tags','exclude_tags'):
            if cfg.has_option('configuration',tag_key):
                raise ValueError('Unqualified native export tag filter: ' + name)
        library = native_library_selection(cfg,mode,target_platform=target_platform,exported=True)
        runtime_library = native_library_selection(cfg,mode,target_platform=target_platform)
        if not library or library != runtime_library:
            raise ValueError('Native export/runtime library selection differs: ' + name)
        rel = native_resource(library,name)
        if '.template_' + mode + '.' not in rel:
            raise ValueError('Native filename/profile mismatch: ' + rel)
        dependencies = native_dependencies(cfg,mode,target_platform=target_platform,exported=True)
        runtime_dependencies = native_dependencies(cfg,mode,target_platform=target_platform)
        if dependencies != runtime_dependencies:
            raise ValueError('Native export/runtime dependency selection differs: ' + name)
        for native_name,target in [(rel,'')] + [(native_resource(d['source'],name),d['target']) for d in dependencies]:
            valid_type = native_name.endswith('.dll') if target_platform == 'windows' else bool(re.search(r'\.so(?:\.[0-9]+)*$',native_name))
            if not valid_type:
                raise ValueError('Native payload type differs from target platform: ' + native_name)
            if native_name not in files or produced.get(native_name) != files[native_name]:
                raise ValueError('Selected native payload lacks matching platform/mode producer receipt: ' + native_name)
            checked_artifact(dict(path=str(source/native_name),sha256=files[native_name]))
            bind_exported_native(exports,native_name,files[native_name],target,target_platform)
    return sorted(exports.values(),key=lambda row:row['path'])


def native_destination_key(value, target_platform):
    if target_platform not in ('linux','windows'):
        raise ValueError('Native destination requires Linux or Windows target platform')
    value = relative(value).as_posix()
    return value.casefold() if target_platform == 'windows' else value


def verify_native_package(files, expected, target_platform='windows'):
    actual = {}
    for row in files:
        key = native_destination_key(row['path'],target_platform)
        if key in actual: raise ValueError('Case-alias package path collision')
        actual[key] = row['sha256']
    for row in expected:
        if actual.get(native_destination_key(row['path'],target_platform)) != row['sha256']:
            raise ValueError('Selected native export missing/changed at exact destination: ' + row['path'])


def bind_exported_native(exports, source, digest, target='', target_platform='windows'):
    # EditorExportPlatformPC::save_packaged_file: empty target is package root;
    # otherwise target is a directory, with the original source basename appended.
    dest = (relative(target) / Path(source).name).as_posix() if target else Path(source).name
    dest = relative(dest).as_posix(); key = native_destination_key(dest,target_platform)
    if key in exports and exports[key]['sha256'] != digest:
        raise ValueError('Native export destination collision: ' + dest)
    exports[key] = dict(path=dest, sha256=digest)
    return dest


def verify_composed_package(files, composition, target_platform='windows'):
    if not composition: return
    actual = {}
    fold = (lambda value: value.casefold()) if target_platform == 'windows' else (lambda value: value)
    expected = {fold(x['path']):x for x in composition['expected_package_native']}
    forbidden_names = {fold(Path(x['path']).name) for x in composition['imports']}
    forbidden_hashes = {x['sha256'] for x in composition['imports']}
    forbidden_paths = {fold(x) for x in composition['exclude_from_package']}
    for row in files:
        key = fold(relative(row['path']).as_posix())
        if key in actual: raise ValueError('Case-alias package path collision')
        actual[key] = row
        authorized = key in expected and row['sha256'] == expected[key]['sha256']
        if '.template_debug.' in key or (not authorized and
                (key in forbidden_paths or Path(key).name in forbidden_names or row['sha256'] in forbidden_hashes)):
            raise ValueError('Editor-only native payload leaked into Release package: ' + row['path'])
    for key,row in expected.items():
        if key not in actual or actual[key]['sha256'] != row['sha256']:
            raise ValueError('Release native export missing/changed at exact destination: ' + row['path'])


def editor_import_composition(request, allow_composition):
    """Use two fully qualified modes; never reinterpret Release as editor Debug."""
    row = request.get('editor_import_request')
    if row is None:
        return None
    if not allow_composition:
        raise ValueError('Nested editor-import composition is prohibited')
    tp = request.get('target_platform', 'windows')
    if (tp not in ('linux', 'windows') or request['editor']['platform'] != tp
            or request['template']['variant'] != 'template_release' or request['project']['mode'] != 'release'):
        raise ValueError('Editor-import composition requires a native Windows or Linux Release target')
    suffix = '.dll' if tp == 'windows' else '.so'
    debug_path = checked_artifact(row)
    debug_request, debug_plan = plan(debug_path, allow_composition=False)
    if sha(debug_path) != row['sha256']: raise ValueError('Debug import request changed during verification')
    if (debug_plan['target_platform'] != tp or debug_plan['mode'] != 'debug'
            or debug_request['editor']['sha256'] != request['editor']['sha256']
            or debug_request['editor']['platform'] != tp
            or debug_request['dotnet']['sha256'] != request['dotnet']['sha256']):
        raise ValueError('Debug import must bind the same editor/toolchain with a genuine Debug template proof')
    identity = composition_identity(request)
    debug_identity = composition_identity(debug_request)
    target_extensions = identity.pop('extension_classes')
    debug_extensions = debug_identity.pop('extension_classes')
    if debug_identity != identity:
        raise ValueError('Editor import core API/SDK/callback/source compatibility differs')
    if not all(debug_extensions.get(name) == value for name,value in target_extensions.items()):
        raise ValueError('Debug import does not preserve all target extension API contracts')
    identity['required_extension_API_sha256'] = hashlib.sha256(json.dumps(target_extensions,sort_keys=True).encode()).hexdigest()
    identity['required_extension_classes'] = len(target_extensions)
    identity['import_extension_classes'] = len(debug_extensions)
    # Both plan() calls already enforce native producer mode/platform and every
    # artifact/API/SDK/source/host/template guard. Only native imports are added.
    target_root = Path(request['project']['root'])
    debug_root = Path(debug_request['project']['root'])
    target_files = {x['path']:x['sha256'] for x in request['project']['files']}
    debug_files = {x['path']:x['sha256'] for x in debug_request['project']['files']}
    extensions = {x for x in target_files if x.endswith('.gdextension')}
    if not extensions or extensions != {x for x in debug_files if x.endswith('.gdextension')}:
        raise ValueError('Debug import descriptor set must exactly match the Release target')
    debug_produced = native_produced_files(debug_request, 'debug', tp)
    target_produced = native_produced_files(request, 'release', tp)
    import io
    descriptors = []; imports = {}; targets = {}; exports = {}; target_export_sources = set()
    def native(value, mode, files, root, produced=None):
        value = value.strip().strip('"')
        if not value.startswith('res://') or '.template_' + mode + '.' not in value or not value.endswith(suffix):
            raise ValueError('Composition requires genuine mode-specific library filenames')
        rel = relative(value[6:]).as_posix()
        if rel not in files or (produced is not None and produced.get(rel) != files[rel]):
            raise ValueError('Editor import library lacks its exact Debug producer/input binding')
        checked_artifact(dict(path=str(root / rel), sha256=files[rel]))
        return rel
    for name in sorted(extensions):
        if debug_produced.get(name) != debug_files[name]:
            raise ValueError('Debug descriptor lacks a physical native producer identity: ' + name)
        target = descriptor(target_root / name); debug = descriptor(debug_root / name)
        original_release_dependencies = native_dependency_selection(target, 'release', target_platform=tp)
        nonmode = lambda c: {section:dict(c[section]) for section in c.sections() if section not in ('libraries','dependencies')}
        if nonmode(target) != nonmode(debug):
            raise ValueError('Editor/target descriptor configuration differs: ' + name)
        key = tp + '.debug.x86_64'; target_key = tp + '.release.x86_64'
        if not debug.has_option('libraries', key):
            raise ValueError('Debug import descriptor lacks actual debug mapping: ' + name)
        # Generic and unrelated-platform keys are never imported or overwritten.
        library = native(debug['libraries'][key], 'debug', debug_files, debug_root, debug_produced)
        target_library = native(target['libraries'][target_key], 'release', target_files, target_root)
        if native_library_selection(debug,'debug',editor=True,target_platform=tp) != 'res://' + library:
            raise ValueError('Debug editor feature selection differs from bound import library')
        if native_library_selection(target,'release',target_platform=tp) != 'res://' + target_library:
            raise ValueError('Release feature selection differs from bound target library')
        targets[target_library] = target_files[target_library]
        bind_exported_native(exports, target_library, target_files[target_library], target_platform=tp)
        target_export_sources.add(target_library)
        for dependency in native_dependencies(target, 'release', target_platform=tp):
            dependency = dict(dependency, source=native_resource(dependency['source'],name))
            rel = dependency['source']
            if rel not in target_files or target_produced.get(rel) != target_files[rel]:
                raise ValueError('Release dependency lacks exact producer/input binding')
            checked_artifact(dict(path=str(target_root/rel),sha256=target_files[rel]))
            targets[rel] = target_files[rel]
            target_export_sources.add(rel)
            bind_exported_native(exports, rel, target_files[rel], dependency['target'], tp)
        if target.has_option('libraries', key) and target['libraries'][key] != debug['libraries'][key]:
            raise ValueError('Conflicting preexisting editor Debug mapping: ' + name)
        target['libraries'][key] = debug['libraries'][key]
        imports[library] = dict(path=library, source=str(debug_root/library), sha256=debug_files[library])
        selected_debug = native_dependency_selection(debug, 'debug', editor=True, target_platform=tp)
        selected_target_debug = native_dependency_selection(target, 'debug', editor=True, target_platform=tp)
        imported_selectors = {selected_debug['selector']} if selected_debug else set()
        for existing_key in target['dependencies'] if target.has_section('dependencies') else []:
            if {'debug','editor'} & set(existing_key.split('.')) and existing_key not in imported_selectors:
                raise ValueError('Unbound preexisting Debug dependency mapping')
        if not selected_debug and selected_target_debug and selected_target_debug['rows']:
            raise ValueError('Debug dependency absence conflicts with Release-generic dependencies')
        for dependency in native_dependencies(debug, 'debug', editor=True, target_platform=tp):
            dependency = dict(dependency, source=native_resource(dependency['source'],name))
            rel = dependency['source']
            if rel not in debug_files or debug_produced.get(rel) != debug_files[rel]:
                raise ValueError('Debug dependency lacks exact native producer/input binding')
            checked_artifact(dict(path=str(debug_root/rel),sha256=debug_files[rel]))
            imports[rel] = dict(path=rel,source=str(debug_root/rel),sha256=debug_files[rel])
        if selected_debug:
            selector = selected_debug['selector']; value = selected_debug['value']
            if not target.has_section('dependencies'): target.add_section('dependencies')
            if target.has_option('dependencies', selector) and target['dependencies'][selector] != value:
                raise ValueError('Conflicting Debug dependency mapping')
            if not {'debug','editor'} & set(selector.split('.')):
                if not target.has_option('dependencies', selector):
                    raise ValueError('Debug generic dependency would alter Release target')
            else:
                # Dependencies select the first match, unlike library specificity.
                # Put Debug-only selection first; Release skips it and retains its order.
                original = dict(target['dependencies'])
                target.remove_section('dependencies'); target.add_section('dependencies')
                target['dependencies'][selector] = value
                for k,v in original.items():
                    if k != selector: target['dependencies'][k] = v
            target['dependencies'][selector] = value
        # A preexisting generic selector can shadow the imported generic key.
        # Preserve exact first-match identities/rows in both modes or reject;
        # never reorder a shared generic entry at the Release target's expense.
        if native_dependency_selection(target,'debug',editor=True,target_platform=tp) != selected_debug:
            raise ValueError('Composed Debug first-match dependency selection differs from original')
        if native_dependency_selection(target,'release',target_platform=tp) != original_release_dependencies:
            raise ValueError('Composed Release first-match dependency selection differs from original')
        if native_library_selection(target,'debug',editor=True,target_platform=tp) != 'res://' + library or native_library_selection(target,'release',target_platform=tp) != 'res://' + target_library:
            raise ValueError('Composed native library feature selection differs')
        output = io.StringIO(); target.write(output, space_around_delimiters=False)
        content = output.getvalue()
        descriptors.append(dict(path=name, release_sha256=target_files[name], debug_sha256=debug_files[name],
                                content=content, sha256=hashlib.sha256(content.encode()).hexdigest()))
    for name, item in imports.items():
        if any(c in name for c in ',*?[]'): raise ValueError('Exact Debug import export-filter path required')
        if name in target_files and target_files[name] != item['sha256']:
            raise ValueError('Debug import collides with a different Release input: ' + name)
    return dict(kind='egp-qualified-debug-editor-release-target-v1', request=dict(path=str(debug_path),sha256=sha(debug_path)),
                identity=identity, editor_sha256=request['editor']['sha256'],
                target_sdk_receipt=request['sdk_receipt'], import_sdk_receipt=debug_request['sdk_receipt'],
                import_mode='debug', target_mode='release', descriptors=descriptors, imports=list(imports.values()),
                target_libraries=targets, expected_package_native=list(exports.values()),
                exclude_from_package=[x for x in imports if x not in target_export_sources])


def materialize_editor_import(project, composition):
    if not composition: return
    for row in composition['imports']:
        source = checked_artifact(dict(path=row['source'],sha256=row['sha256']))
        dest = project/relative(row['path']); dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():
            if sha(dest) != row['sha256']: raise ValueError('Editor import collision')
        else: shutil.copyfile(source,dest)
        if sha(dest) != row['sha256']: raise ValueError('Editor import changed during capture')
    for row in composition['descriptors']:
        dest = project/relative(row['path'])
        if sha(dest) != row['release_sha256']: raise ValueError('Release descriptor changed before composition')
        dest.write_bytes(row['content'].encode('utf-8'))
        if sha(dest) != row['sha256']: raise ValueError('Composed descriptor identity differs')


def verify_editor_import(project, composition):
    if not composition: return
    for row in composition['descriptors']:
        if sha(project/relative(row['path'])) != row['sha256']: raise ValueError('Composed descriptor changed during editor phase')
    for row in composition['imports']:
        if sha(project/relative(row['path'])) != row['sha256']: raise ValueError('Editor native input changed during editor phase')
    for name, digest in composition['target_libraries'].items():
        if sha(project/relative(name)) != digest: raise ValueError('Target Release input changed during editor phase')


def offline_feed(path, files, seen):
    feed=Path(path)
    if not feed.is_absolute() or not feed.is_dir() or not any(feed.glob('*.nupkg')):
        raise ValueError('Exact offline package feed required')
    if not files:
        raise ValueError('Frozen offline package hash manifest required')
    package_names=set()
    for row in files:
        rel=relative(row['path'])
        if len(rel.parts)!=1 or rel.suffix!='.nupkg' or rel.name.casefold() in seen:
            raise ValueError('Invalid/duplicate offline package input')
        seen.add(rel.name.casefold());package_names.add(rel.name)
        checked_artifact(dict(path=str(feed/rel),sha256=row['sha256']))
    if {p.name for p in feed.glob('*.nupkg')}!=package_names:
        raise ValueError('Unmanifested offline package input')
    return feed


def additional_feeds(request):
    """Optional extra offline feeds, e.g. the .NET runtime packs for the target."""
    rows=request.get('additional_nuget_feeds') or []
    if not isinstance(rows,list) or any(not isinstance(row,dict) or not isinstance(row.get('path'),str) for row in rows):
        raise ValueError('additional_nuget_feeds must list {path, files} feed directories')
    seen={relative(row['path']).name.casefold() for row in request.get('nuget_files') or []}
    return [(offline_feed(row['path'],row.get('files'),seen),row['files']) for row in rows]


def missing_packages(text):
    """Package ids named by NuGet's not-found errors (NU1101/NU1102)."""
    return sorted(set(re.findall(r'Unable to find package ([A-Za-z0-9_.-]+?)(?:\.? No packages exist| with version)',text)))


def with_no_focus(settings):
    """Project settings text with display/window/size/no_focus=true, for a test run on a shared host."""
    lines=settings.splitlines(keepends=True)
    newline='\r\n' if settings.endswith('\r\n') else '\n'
    if lines and not lines[-1].endswith(('\n','\r')):lines[-1]+=newline
    start=next((i for i,line in enumerate(lines) if line.strip()=='[display]'),None)
    if start is None:
        return ''.join(lines)+newline+'[display]'+newline+newline+'window/size/no_focus=true'+newline
    end=next((i for i in range(start+1,len(lines)) if lines[i].lstrip().startswith('[')),len(lines))
    for i in range(start+1,end):
        if re.match(r'window/size/no_focus\s*=',lines[i]):
            lines[i]='window/size/no_focus=true'+newline
            return ''.join(lines)
    lines.insert(start+1,'window/size/no_focus=true'+newline)
    return ''.join(lines)


def plan(request, allow_composition=True):
    r = json.loads(Path(request).read_text())
    if r.get('schema') != 1:
        raise ValueError('Export request schema must be 1')
    target_platform=r.get('target_platform','windows')
    if target_platform not in ('linux','windows'):raise ValueError('Supported export targets are Linux and Windows')
    editor, template = checked_artifact(r['editor']), checked_artifact(r['template'])
    if r['template'].get('platform',target_platform)!=target_platform:raise ValueError('Template platform differs from requested export')
    host = execution_host(r)
    if not r['editor'].get('source_identity'):
        raise ValueError('Editor authored source identity is required')
    # Labels alone do not establish a Mono editor/template relation, including
    # same-platform inputs. Every candidate carries its artifact-bound proof.
    _compatibility_verifier().verify(r)
    sdk_path=checked_artifact(r['sdk_receipt'])
    sdk=json.loads(sdk_path.read_text())
    dotnet_contract.sdk_receipt(sdk)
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
    expected_native = native_package_contract(r,mode,target_platform)
    projects=[x for x in sorted(seen) if x.endswith('.csproj') and '/' not in x]
    if 'project.godot' not in seen or len(projects)!=1:
        raise ValueError('Mono project settings and one root project input required')
    dotnet_contract.project_framework(source/projects[0])
    settings=(source/'project.godot').read_text()
    # The project is exported as authored. A test harness that will run the package on a shared
    # host asks for NoFocus in its request; the project itself never has to carry the setting.
    no_focus=r['project'].get('no_focus',False)
    if not isinstance(no_focus,bool):
        raise ValueError('project.no_focus must be true or false')
    assembly=re.search(r'project/assembly_name\s*=\s*"([^"]+)"',settings)
    if not assembly or not re.fullmatch(r'[A-Za-z0-9_.-]+',assembly.group(1)):
        raise ValueError('Explicit safe Mono assembly name required')
    dotnet=checked_artifact(r['dotnet'])
    offline_feed(r['nuget_feed'], r.get('nuget_files'), set())
    additional_feeds(r)
    composition = editor_import_composition(r, allow_composition)
    identity=hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()[:24]
    base=data/'tests'/'exported-packages'/identity
    result=dict(identity=identity,mode=mode,assembly=assembly.group(1),csproj=projects[0],editor=str(editor),template=str(template),console=str(console) if console else None,target_platform=target_platform,preset='Windows' if target_platform=='windows' else 'Linux',executable='consumer.exe' if target_platform=='windows' else 'consumer.x86_64',dotnet=str(dotnet),source=str(source),base=str(base),project=str(base/'project'),package=str(base/'package'),archive=str(base/'package.zip'),execute_host=host['platform'],host_eligibility=host,windows_editor_launch=host['platform']=='windows')
    result['no_focus'] = no_focus
    result['expected_package_native'] = expected_native
    if composition: result['editor_import_composition'] = composition
    return r,result


def execute(request):
    request_digest = sha(request)
    r,p=plan(request)
    if sha(request) != request_digest:
        raise ValueError('Export request changed during planning; preserve source inputs')
    if p['execute_host'] == 'linux':
        if platform.system() != 'Linux':
            raise ValueError('Editor-mode cross-export execution requires the approved Linux scratch runner')
    else:
        # Re-read native role/name at the execution boundary, not from request claims.
        execution_host(r)
    base=Path(p['base'])
    if base.exists():
        raise ValueError('Export candidate already exists; preserve prior result and use a new qualified request')
    base.mkdir(parents=True)
    project=Path(p['project']);package=Path(p['package']);project.mkdir();package.mkdir()
    for row in r['project']['files']:
        rel=relative(row['path']);dest=project/rel;dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(Path(p['source'])/rel,dest)
        if sha(dest)!=row['sha256']:raise ValueError('Project changed during capture: '+str(rel))
    if p['no_focus']:
        # Only the scratch copy changes; the authored project and its recorded hashes are untouched.
        scratch_settings=project/'project.godot'
        with scratch_settings.open(newline='') as stream:authored_settings=stream.read()
        with scratch_settings.open('w',newline='') as stream:stream.write(with_no_focus(authored_settings))
    materialize_editor_import(project, p.get('editor_import_composition'))
    feed=base/'feed';feed.mkdir()
    for row in r['nuget_files']:
        dest=feed/row['path'];shutil.copyfile(Path(r['nuget_feed'])/row['path'],dest)
        if sha(dest)!=row['sha256']:raise ValueError('Offline package changed during capture: '+row['path'])
    feeds=[('frozen',feed)]
    for index,(extra_source,extra_files) in enumerate(additional_feeds(r),1):
        extra=base/('feed-'+str(index));extra.mkdir()
        for row in extra_files:
            dest=extra/row['path'];shutil.copyfile(extra_source/row['path'],dest)
            if sha(dest)!=row['sha256']:raise ValueError('Offline package changed during capture: '+row['path'])
        feeds.append(('frozen-'+str(index),extra))
    from xml.sax.saxutils import escape
    (project/'NuGet.Config').write_text('<configuration><packageSources><clear/>'+''.join('<add key="'+key+'" value="'+escape(str(path),{'"':'&quot;'})+'"/>' for key,path in feeds)+'</packageSources></configuration>\n')
    def cfg(value):return json.dumps(str(value))
    presets='[preset.0]\nname='+cfg(p['preset'])+'\nplatform='+cfg('Windows Desktop' if p['target_platform']=='windows' else 'Linux')+'\nrunnable=true\nexport_filter="all_resources"\ninclude_filter=""\nexclude_filter=""\nexport_path=""\n[preset.0.options]\ncustom_template/debug='+cfg(p['template'])+'\ncustom_template/release='+cfg(p['template'])+'\nbinary_format/architecture="x86_64"\nbinary_format/embed_pck=false\ndotnet/embed_build_outputs=false\n'
    if p['target_platform']=='windows':presets+='application/modify_resources=false\n'
    if p.get('editor_import_composition'):
        presets = presets.replace('exclude_filter=""', 'exclude_filter=' + cfg(','.join(p['editor_import_composition']['exclude_from_package'])))
    (project/'export_presets.cfg').write_text(presets)
    env=dict(os.environ, DOTNET_EnableDiagnostics='0',DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER='1',MSBUILDDISABLENODEREUSE='1',DOTNET_CLI_USE_MSBUILD_SERVER='0',UseSharedCompilation='false',DOTNET_ROOT=str(Path(p['dotnet']).parent),DOTNET_ROLL_FORWARD='LatestPatch',DOTNET_MULTILEVEL_LOOKUP='0',DOTNET_GENERATE_ASPNET_CERTIFICATE='false',NUGET_PACKAGES=str(base/'nuget'),HOME=str(base/'home'),XDG_DATA_HOME=str(base/'userdata'),XDG_CONFIG_HOME=str(base/'config'))
    if p['execute_host'] == 'windows':
        env.update(APPDATA=str(base/'userdata/roaming'), LOCALAPPDATA=str(base/'userdata/local'),
                   USERPROFILE=str(base/'home'))
    env['PATH']=str(Path(p['dotnet']).parent)+os.pathsep+env.get('PATH','')
    # MSBuild reads these as properties in the consumer build and the editor's export build: no build-host paths in shipped assemblies.
    env.update(Deterministic='true',ContinuousIntegrationBuild='true',PathMap=pathmap(base,'/_/',[project,p['dotnet'],p.get('editor','')]))
    commands=[]
    def run(label,args):
        out=base/(label+'.stdout.log');err=base/(label+'.stderr.log')
        with out.open('wb') as stdout,err.open('wb') as stderr:
            proc=subprocess.run(args,cwd=project,env=env,stdout=stdout,stderr=stderr,timeout=600)
        row=dict(stage=label,command=args,exit=proc.returncode,stdout=str(out),stderr=str(err));commands.append(row)
        (base/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')
        text=out.read_text(errors='replace')+'\n'+err.read_text(errors='replace')
        if proc.returncode or re.search(r'^(?:SCRIPT )?ERROR:|error (?:NU|NETSDK|MSB|CS)\d+',text,re.M):
            # The editor's publish reports restore errors in its MSBuild issue log, not on stdout.
            for issues in sorted(base.rglob('msbuild_issues.csv')):text+='\n'+issues.read_text(errors='replace')
            missing=missing_packages(text)
            if missing:
                raise RuntimeError('Export phase failed: '+label+'; the offline feeds lack NuGet packages: '+', '.join(missing)
                                   +'. Add them to nuget_feed/nuget_files, or list a directory that holds them in additional_nuget_feeds; see '+str(base))
            raise RuntimeError('Export phase failed: '+label+'; see '+str(base))
    run('dotnet-version',[p['dotnet'],'--version'])
    dotnet_contract.sdk_version((base/'dotnet-version.stdout.log').read_text())
    run('dotnet-runtimes',[p['dotnet'],'--list-runtimes'])
    dotnet_contract.runtime_list((base/'dotnet-runtimes.stdout.log').read_text())
    run('consumer-build',[p['dotnet'],'build',str(project/p['csproj']),'-c','Debug','--nologo','--disable-build-servers','-p:UseSharedCompilation=false','-nodeReuse:false','-p:RestoreSources='+'%3B'.join(str(path) for _,path in feeds)])
    common=[p['editor'],'--headless','--rendering-method','dummy','--rendering-driver','dummy','--audio-driver','Dummy','--path',str(project)]
    run('import',common+['--editor','--import'])
    verify_editor_import(project, p.get('editor_import_composition'))
    run('export',common+['--export-'+p['mode'],p['preset'],str(package/p['executable'])])
    verify_editor_import(project, p.get('editor_import_composition'))
    required=[package/p['executable'],package/'consumer.pck']
    if any(not f.is_file() or not f.stat().st_size for f in required):
        raise ValueError('Export returned success without executable/PCK')
    if sha(required[0])!=r['template']['sha256']:
        raise ValueError('Exported executable differs from unmodified matching template')
    if p['console']:shutil.copyfile(p['console'],package/'consumer.console.exe')
    if p['target_platform']=='linux':required[0].chmod(0o755)
    if not any(package.rglob('GodotSharp.dll')) or not any(package.rglob(p['assembly']+'.dll')) or not any(package.rglob(p['assembly']+'.runtimeconfig.json')):
        raise ValueError('Actual Mono publish/runtime payload missing')
    runtime_configs = [dotnet_contract.runtime_config(f) for f in package.rglob(p['assembly']+'.runtimeconfig.json')]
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
    verify_native_package(files, p['expected_package_native'],p['target_platform'])
    verify_composed_package(files, p.get('editor_import_composition'), p['target_platform'])
    if sha(request) != request_digest:
        raise ValueError('Export request changed during execution; no package accepted')
    with zipfile.ZipFile(p['archive'],'x',zipfile.ZIP_DEFLATED) as z:
        for row in files:z.write(package/row['path'],row['path'])
    if sha(request) != request_digest:
        raise ValueError('Export request changed during archive creation; no package accepted')
    receipt=dict(schema=1,dotnet_framework='net11.0',runtime_baseline='11.0.1',runtime_configs=runtime_configs,state='EXPORTED_RUNTIME_PENDING',request_sha256=request_digest,plan=p,commands=commands,files=files,archive_sha256=sha(p['archive']),runtime_accepted=False)
    (base/'package-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('action',choices=('plan','execute'));a.add_argument('--request',type=Path,required=True);args=a.parse_args()
    print(json.dumps(plan(args.request)[1] if args.action=='plan' else execute(args.request),indent=2))

if __name__=='__main__':main()
