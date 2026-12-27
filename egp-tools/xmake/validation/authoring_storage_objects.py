"""Pure capture of supplied xmake source batches for ONE isolated storage job.

No filesystem, xmake invocation, guessed object naming or cleanup authority.
The trusted native owner must serialize the actual same-target sourcebatches()
after configuration; CLI show text alone is insufficient input.
"""
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath
import re
from authoring_storage_producer import SOURCES, TARGET

SHARED = 'egp-world'
SHARED_SOURCES = ('egp-engine/core/egp_world/world.cpp',
                  'egp-engine/core/egp_world/scheduler.cpp')


def need(value, reason):
    if not value:
        raise ValueError(reason)


def path_key(value, platform, absolute):
    need(isinstance(value, str) and value and len(value) <= 4096
         and not any(ord(c) < 32 for c in value), 'missing/malformed path')
    if platform == 'windows':
        value = value.replace('\\', '/')
        need(not value.startswith('//') and not value.endswith(('/', '.', ' ')), 'UNC/ambiguous Windows path')
        drive = re.match(r'^[A-Za-z]:/', value)
        tail = value[3:] if drive else value
        need(':' not in tail and (bool(drive) if absolute else not drive), 'drive/absolute mismatch')
        need(all(not p.endswith(('.', ' ')) for p in tail.split('/')), 'ambiguous Windows component')
        p = PureWindowsPath(value)
        need(p.is_absolute() == absolute, 'path kind mismatch')
        normalized = p.as_posix()
        identity = normalized.lower()
    else:
        need(platform == 'linux' and '\\' not in value and ':' not in value, 'unsupported path/platform')
        p = PurePosixPath(value)
        need(p.is_absolute() == absolute, 'path kind mismatch')
        tail = value[1:] if absolute else value
        normalized = p.as_posix()
        identity = normalized
    need(all(x not in ('', '.', '..') for x in tail.split('/')), 'noncanonical path')
    return normalized, identity


def relative_to(value, root, platform):
    text, key = path_key(value, platform, True)
    root_text, root_key = path_key(root, platform, True)
    need(key.startswith(root_key + '/'), 'outside exact declared root')
    return text[len(root_text) + 1:], key


@dataclass(frozen=True)
class SourceObject:
    target: str
    source: str
    object: str
    shared: bool


@dataclass(frozen=True)
class Capture:
    configuration_id: str
    direct: tuple
    shared: tuple
    archive: str
    # These are observations of membership only, never successful builds.
    cleanup_authorized: bool = False
    compile_verified: bool = False


def capture(targets, *, platform, arch, mode, configuration_id, source_root, output_root):
    """Join dense aligned xmake sourcefiles/objectfiles, preserving owner identity.

    targets: two trusted snapshots, each name/kind/configuration_id/targetfile
    and sourcebatches (the actual keyed sourcebatches() table). Serialization is
    an explicit future owner hook, not an alleged existing xmake JSON command.
    Both source and object paths must be absolute as supplied by that hook.
    """
    need((platform, arch) in (('linux', 'x86_64'), ('windows', 'x64'))
         and mode in ('debug', 'release'), 'unsupported native profile')
    need(isinstance(configuration_id, str) and re.fullmatch('[a-f0-9]{64}', configuration_id), 'missing configuration identity')
    _, source_key = path_key(source_root, platform, True)
    _, output_key = path_key(output_root, platform, True)
    need('.egp-data' in output_key.split('/') and source_key != output_key
         and not source_key.startswith(output_key + '/') and not output_key.startswith(source_key + '/'), 'source/output overlap or nongenerated output')
    need(type(targets) is list and len(targets) == 2, 'exact target/dependency snapshots required')
    owners = {}
    objects, sources, products = set(), set(), set()
    result = {}
    for target in targets:
        need(type(target) is dict and target.get('name') in (TARGET, SHARED)
             and target['name'] not in owners, 'unknown/duplicate target')
        name = target['name']; owners[name] = target
        need(target.get('kind') == ('binary' if name == TARGET else 'static')
             and target.get('configuration_id') == configuration_id
             and (target.get('platform'), target.get('arch'), target.get('mode')) == (platform, arch, mode), 'target configuration/kind mismatch')
        product, product_key = relative_to(target['targetfile'], output_root, platform)
        need(product_key not in products, 'duplicate product'); products.add(product_key)
        need(not product.startswith('intermediates/'), 'product mixed into disposable outputs')
        batches = target.get('sourcebatches')
        need(type(batches) is dict and 0 < len(batches) <= 16, 'missing actual source batches')
        matched = {}
        for rule, batch in batches.items():
            need(isinstance(rule, str) and bool(rule) and type(batch) is dict
                 and batch.get('sourcekind') == 'cxx', 'unknown source batch')
            src, obj = batch.get('sourcefiles'), batch.get('objectfiles')
            need(type(src) is list and type(obj) is list and 0 < len(src) <= 8
                 and len(src) == len(obj), 'unaligned/dense source batch')
            for source, objectfile in zip(src, obj):
                source, skey = relative_to(source, source_root, platform)
                objectfile, okey = relative_to(objectfile, output_root, platform)
                source, local_key = path_key(source, platform, False)
                need(skey not in sources and okey not in objects and okey not in products, 'duplicate/shared object or source')
                sources.add(skey); objects.add(okey)
                need(objectfile.startswith(('intermediates/', '.objs/')) and PurePosixPath(objectfile).suffix == ('.obj' if platform == 'windows' else '.o'), 'unsupported object layout')
                matched[local_key] = SourceObject(name, source, objectfile, name == SHARED)
        expected = SOURCES if name == TARGET else SHARED_SOURCES
        keys = [path_key(s, platform, False)[1] for s in expected]
        need(set(matched) == set(keys), 'missing/foreign source membership')
        result[name] = tuple(matched[k] for k in keys)
    need(set(owners) == {TARGET, SHARED} and not (products & objects), 'incomplete or mixed target closure')
    archive, _ = relative_to(owners[SHARED]['targetfile'], output_root, platform)
    need(PurePosixPath(archive).suffix == ('.lib' if platform == 'windows' else '.a'), 'shared archive identity')
    return Capture(configuration_id, result[TARGET], result[SHARED], archive)
