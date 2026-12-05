#!/usr/bin/env python3
"""Independent, conservative xmake migration evidence gate (stdlib only).

Inventory and Lua inspection are static leads, never a native-build pass.
Exit 0 means the requested operation ran; gate exits 1 for open acceptance.
"""
import argparse
import collections
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

VENDORS = (
    'egp-engine/thirdparty', 'egp-gde/gde-box2d/box2d',
    'egp-gde/gde-box3d/box3d', 'egp-gde/gde-fastnoise2/FastNoise2',
    'egp-gde/gde-friflo-ecs/Friflo.Engine.ECS', 'egp-gde/gde-glaze/glaze',
    'egp-gde/gde-gpui/gpui-kit-cpp', 'egp-gde/gde-gpui/gpui-kit-cpp-dist',
    'egp-gde/gde-limboai/limboai', 'egp-gde/gde-litenet/LiteNetLib',
    'egp-gde/gde-litenet/LiteEntitySystem', 'egp-gde/gde-opus/opus',
    'egp-tools/python', 'egp-tools/references',
)
SKIP = {'.git', '.egp-data', '.godot', '__pycache__', 'node_modules', 'bin',
        'obj', '_site', '.bundle', '_build', '_installers', '_test-projects',
        'build-logs'}
ROOTS = ('egp-engine', 'egp-gde', 'egp-tools', 'egp-project',
         'egp-validation', 'egp-docs', 'egp-website', '.github')
LANES = ('egp-tools/xmake/platforms/options.lua',
         'egp-tools/xmake/dependencies/xmake.lua', 'egp-engine/xmake.lua',
         'egp-gde/xmake.lua', 'egp-tools/xmake/managed/xmake.lua',
         'egp-tools/xmake/validation/xmake.lua', 'egp-tools/xmake/remote/xmake.lua')
TARGETS = ('egp-engine', 'egp-sdk', 'egp-base', 'egp-validation',
           'egp-project', 'egp-native-tests')
BUILD_NAMES = {'SConstruct', 'SCsub', 'SConscript', 'CMakeLists.txt',
               'CMakePresets.json', 'Makefile', 'make.bat', 'meson.build',
               'meson_options.txt', 'build.gradle', 'package.json',
               'Gemfile', 'Rakefile', 'conf.py', 'Dockerfile'}
BUILD_SUFFIX = {'.cmake', '.sh', '.bat', '.ps1', '.cmd', '.py', '.lua',
                '.yml', '.yaml', '.csproj', '.sln', '.slnx', '.props', '.targets'}
SOURCE_SUFFIX = {'.c', '.cpp', '.cc', '.cxx', '.m', '.mm', '.h', '.hpp', '.cs'}
PRODUCT_SUFFIX = {'.csproj', '.props', '.targets', '.sln', '.slnx'}
LEGACY = re.compile(r'(?i)(?:\bscons\b|\bSCons\b|\bcmake\b|\bmake\b|\bmsbuild\b|\bdotnet\s+(?:build|publish|pack|restore)\b|\bjekyll\b|\bsphinx-build\b)')
NATIVE_LEGACY = re.compile(r'(?i)\b(?:scons|cmake|make)\b')
EXEC = re.compile(r'(?i)(?:os\.(?:v?runv?|execv?)|subprocess\.|Popen\(|check_call\(|check_output\(|exec_program\(|execute_process\(|^\s*(?:python\S*\s+-m\s+)?(?:scons|cmake|make|dotnet|msbuild|bundle|jekyll|sphinx-build)\b)')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def under(path, prefix):
    return path == prefix or path.startswith(prefix + '/')


def category(rel):
    if any(under(rel, v) for v in VENDORS):
        return 'vendor-boundary-unverified-pin'
    if Path(rel).suffix in PRODUCT_SUFFIX:
        return 'managed-product-metadata-review-custom-targets'
    if Path(rel).name in {'SConstruct', 'SCsub', 'SConscript', 'CMakeLists.txt',
                          'CMakePresets.json', 'Makefile', 'make.bat', 'meson.build'}:
        return 'first-party-legacy-graph'
    if rel.endswith('.lua') and ('/xmake/' in rel or rel.endswith('xmake.lua')):
        return 'xmake-graph-or-helper'
    return 'first-party-entrypoint-generator-or-config'


def owner(rel):
    for lane, worker in [('audit', 8), ('dependencies', 5), ('managed', 4),
                         ('validation', 3), ('platforms', 7), ('remote', 7), ('docs', 6)]:
        if under(rel, f'egp-tools/xmake/{lane}'):
            return f'EGP-WORKER-{worker}'
    if rel.startswith('egp-engine/.github/'):
        return 'EGP-WORKER-6'
    if rel.startswith('egp-engine/'):
        return 'EGP-WORKER-4' if '/mono/' in rel and Path(rel).suffix in PRODUCT_SUFFIX else 'EGP-WORKER-1'
    if rel.startswith('egp-gde/'):
        return 'EGP-WORKER-2'
    if rel.startswith(('egp-docs/', 'egp-website/')):
        return 'EGP-Coordinator (scope assignment required)'
    return 'EGP-WORKER-6 / owning lane checkpoint'


def walk(root):
    for base in ROOTS:
        p = root / base
        if not p.exists():
            continue
        for d, dirs, files in os.walk(p, followlinks=False):
            dirs[:] = sorted(x for x in dirs if x not in SKIP and not (Path(d)/x).is_symlink())
            for name in sorted(files):
                q = Path(d) / name
                if not q.is_symlink():
                    yield q
    for p in sorted(root.iterdir()):
        if p.is_file() and not p.is_symlink():
            yield p


def inventory(root):
    rows, sources, references = [], [], []
    for p in walk(root):
        rel = p.relative_to(root).as_posix()
        if p.name not in BUILD_NAMES and p.suffix not in BUILD_SUFFIX | SOURCE_SUFFIX:
            continue
        row = {'path': rel, 'sha256': sha(p), 'size': p.stat().st_size,
               'mode': oct(p.stat().st_mode & 0o777), 'owner': owner(rel)}
        if p.suffix in SOURCE_SUFFIX:
            if not any(under(rel, v) for v in VENDORS):
                sources.append(row)
            continue
        row['classification'] = category(rel)
        rows.append(row)
        # Vendor invocations are retained as inventory, not first-party findings.
        if row['classification'].startswith('vendor') or '/xmake/audit/' in rel:
            continue
        for n, line in enumerate(p.read_text(errors='replace').splitlines(), 1):
            if LEGACY.search(line):
                kind = 'possible-execution' if EXEC.search(line) else 'reference-or-multiline-call-review'
                if '/xmake/' in rel and EXEC.search(line) and not NATIVE_LEGACY.search(line):
                    kind = 'compiler-tool-in-xmake-review-product-metadata'
                if re.search(r'\b(?:from|import)\s+SCons\b', line):
                    kind = 'legacy-generator-runtime-import'
                references.append({'path': rel, 'line': n, 'text': line.strip(),
                                   'owner': owner(rel),
                                   'kind': kind})
    return {'schema': 1, 'timestamp_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'workspace': str(root), 'build_files': rows, 'first_party_sources': sources,
            'legacy_references': references, 'vendor_boundaries': list(VENDORS),
            'limitations': ['Static lexical inventory is not a Lua/Shell/PowerShell interpreter.',
                            'Vendor boundary does not prove pin provenance; EGP-CPP is first-party.',
                            'Snapshot during concurrent work; compare a later snapshot before closeout.',
                            'Custom managed metadata Exec/Target orchestration still requires review.']}


def static_graph(root, inv):
    findings, targets, deps, files = [], {}, [], []
    for lane in ('xmake.lua', *LANES):
        if not (root / lane).is_file():
            findings.append({'kind': 'missing-lane', 'path': lane})
    for row in inv['build_files']:
        rel = row['path']
        if row['classification'] != 'xmake-graph-or-helper' or not rel.endswith('.lua'):
            continue
        source = (root / rel).read_text(errors='replace')
        source = re.sub(r'--\[\[.*?\]\]', '', source, flags=re.S)
        source = re.sub(r'--[^\n]*', '', source)
        for name in re.findall(r'\btarget\s*\(\s*["\']([^"\']+)["\']', source):
            targets.setdefault(name, []).append(rel)
        for call, dest in (('add_deps', deps), ('add_files', files)):
            for match in re.finditer(r'\b' + call + r'\s*\((.*?)\)', source, re.S):
                dest.append({'path': rel, 'expression': match.group(1).strip()})
        for n, line in enumerate(source.splitlines(), 1):
            if NATIVE_LEGACY.search(line) and EXEC.search(line):
                findings.append({'kind': 'legacy-execution-review', 'path': rel,
                                 'line': n, 'text': line.strip(),
                                 'note': 'Only explicit vendor source boundary can justify native legacy invocation.'})
    for name in TARGETS:
        if name not in targets:
            findings.append({'kind': 'target-not-statically-declared', 'target': name,
                             'note': 'Dynamic Lua names require evaluated graph evidence.'})
    for entry in deps:
        for name in re.findall(r'["\']([^"\']+)["\']', entry['expression']):
            if name.startswith('egp-') and name not in targets:
                findings.append({'kind': 'dependency-not-statically-declared', 'path': entry['path'],
                                 'dependency': name, 'note': 'Dynamic declarations require evaluated graph evidence.'})
    return {'findings': findings, 'literal_targets': targets,
            'dependency_expressions': deps, 'source_expressions': files,
            'status': 'STATIC_ONLY_NOT_BUILD_ACCEPTANCE'}


def output_path(root, text):
    p = Path(text).resolve()
    if not p.is_relative_to((root / '.egp-data').resolve()):
        raise ValueError('Generated output must resolve under workspace .egp-data')
    return p


def generated_locality(root):
    """Fail acceptance on workspace-root generated paths; never move/delete them."""
    findings = []
    for name in ('build', '.build_cache', '.xmake'):
        p = root / name
        if p.exists() or p.is_symlink():
            findings.append({'kind': 'out-of-contract-generated-path', 'path': str(p),
                             'action': 'Coordinator identifies producers/active use, fixes builddir/configdir, then archives at owner-approved safe boundary. No automatic deletion.'})
    return findings


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + '\n')


def compare(old, new):
    a = {x['path']: x['sha256'] for x in old['build_files'] + old['first_party_sources']}
    b = {x['path']: x['sha256'] for x in new['build_files'] + new['first_party_sources']}
    return {'added': sorted(b.keys()-a.keys()), 'removed': sorted(a.keys()-b.keys()),
            'changed': sorted(k for k in a.keys() & b.keys() if a[k] != b[k])}


def compile_database(root, path, inv, expected=None):
    covered, external, errors, commands = set(), [], [], []
    for row in json.loads(path.read_text()):
        source = Path(row['file'])
        if not source.is_absolute():
            source = Path(row['directory']) / source
        source = source.resolve()
        if source.is_relative_to(root):
            covered.add(source.relative_to(root).as_posix())
        else:
            external.append(str(source))
        args = row.get('arguments') or shlex.split(row.get('command', ''))
        if not args:
            errors.append({'source': str(source), 'error': 'missing compiler invocation'})
        commands.append({'source': str(source), 'arguments': args,
                         'defines': sorted(a[2:] for a in args if a.startswith(('-D', '/D')))})
    # Platform/optional sources cannot all be expected in one configuration.
    candidates = {x['path'] for x in inv['first_party_sources'] if Path(x['path']).suffix in {'.c', '.cpp', '.cc', '.mm'}}
    mismatches = []
    if expected is not None:
        actual = collections.defaultdict(list)
        for command in commands:
            actual[command['source']].append(command)
        wanted = set()
        for item in expected:
            p = Path(item['source'])
            p = p if p.is_absolute() else root / p
            key = str(p.resolve())
            wanted.add(key)
            if key not in actual:
                mismatches.append({'source': key, 'kind': 'expected-source-missing'})
                continue
            required = set(item.get('required_defines', []))
            excluded = set(item.get('forbidden_defines', []))
            matches = [c for c in actual[key] if required <= set(c['defines']) and not excluded & set(c['defines'])]
            if not matches:
                mismatches.append({'source': key, 'kind': 'configuration-defines-mismatch',
                                   'required': sorted(required), 'forbidden': sorted(excluded),
                                   'observed_variants': [c['defines'] for c in actual[key]]})
        mismatches.extend({'source': s, 'kind': 'unexpected-source'} for s in sorted(actual.keys()-wanted))
    return {'covered': sorted(covered), 'uncovered_candidates_requiring_configuration_review': sorted(candidates-covered),
            'external_or_isolated_sources_require_mapping': external, 'errors': errors,
            'commands': commands, 'expected_source_config_mismatches': mismatches,
            'note': 'Compile database proves scheduled commands, not successful compilation or ABI parity.'}


def validate_receipts(root, receipts):
    """Recheck evidence hashes and exact process outcomes; never trust pass labels."""
    errors, seen = [], set()
    for record in receipts:
        label = record.get('check', '<missing>')
        if label in seen:
            errors.append(f'duplicate check {label}')
        seen.add(label)
        if record.get('exit') != record.get('expected_exit') or not isinstance(record.get('exit'), int):
            errors.append(f'{label}: wrong/missing exit')
        if label in REQUIRED_CHECKS - {'failure-propagation'} and (record.get('exit') != 0 or record.get('expected_exit') != 0):
            errors.append(f'{label}: successful check requires exit 0; failures/skips remain open')
        if not isinstance(record.get('command'), list) or not record['command']:
            errors.append(f'{label}: command argv missing')
        if not record.get('configuration'):
            errors.append(f'{label}: configuration missing')
        config = record.get('configuration')
        if isinstance(config, dict) and label in REQUIRED_CHECKS:
            for field in ('platform', 'arch', 'mode', 'compiler', 'graphics', 'mono'):
                if field not in config:
                    errors.append(f'{label}: configuration {field} missing')
            expected_driver = {'linux': 'vulkan', 'windows': 'd3d12', 'macosx': 'metal'}.get(config.get('platform'))
            if expected_driver and config.get('graphics') != expected_driver:
                errors.append(f'{label}: unsupported graphics/platform combination')
            if config.get('arch') != 'x86_64' and config.get('platform') in ('linux', 'windows'):
                errors.append(f'{label}: unsupported desktop architecture')
            if config.get('mode') not in ('debug', 'release'):
                errors.append(f'{label}: unsupported mode')
        elif label in REQUIRED_CHECKS:
            errors.append(f'{label}: configuration must be an explicit object')
        for key in ('log', 'inputs', 'artifacts'):
            entries = [record.get(key)] if key == 'log' else record.get(key)
            if not isinstance(entries, list) or not entries:
                errors.append(f'{label}: {key} evidence missing')
                continue
            for entry in entries:
                if not isinstance(entry, dict) or not entry.get('path') or not entry.get('sha256'):
                    errors.append(f'{label}: invalid {key} receipt')
                    continue
                p = Path(entry['path'])
                if not p.is_absolute():
                    p = root / p
                alias_names = {'current', 'latest', 'current.json', 'engineering.json'}
                if alias_names.intersection(p.parts) or any(q.is_symlink() for q in [p, *p.parents]):
                    errors.append(f'{label}: mutable alias is not authoritative evidence: {p}; supply captured immutable receipt/artifact paths')
                if not p.is_file() or sha(p) != entry['sha256']:
                    errors.append(f'{label}: {key} missing/hash mismatch {p}')
        if label == 'failure-propagation' and record.get('exit') == 0:
            errors.append('failure-propagation: failure must exit nonzero')
    return errors, seen


REQUIRED_CHECKS = {'linux-clean-native', 'linux-incremental-native', 'linux-glue-sdk',
                   'linux-addons', 'native-fixtures', 'windows-native-sdk',
                   'failure-propagation', 'generator-input-invalidation',
                   'platform-mode-mono-graphics-abi', 'isolated-source-build',
                   'prior-artifact-managed-interface'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--out', required=True)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--compile-commands', type=Path)
    parser.add_argument('--expected-sources', type=Path,
                        help='Independent expected JSON array of source/required_defines/forbidden_defines')
    parser.add_argument('--receipts', type=Path, help='JSON array; see README for evidence schema')
    parser.add_argument('--gate', action='store_true', help='Exit 1 while acceptance evidence is incomplete')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    out = output_path(root, args.out)
    inv = inventory(root)
    inv['graph'] = static_graph(root, inv)
    inv['generated_locality'] = generated_locality(root)
    if args.baseline:
        inv['baseline_diff'] = compare(json.loads(args.baseline.read_text()), inv)
    if args.compile_commands:
        expected = json.loads(args.expected_sources.read_text()) if args.expected_sources else None
        inv['compile_database'] = compile_database(root, args.compile_commands, inv, expected)
    receipts = json.loads(args.receipts.read_text()) if args.receipts else []
    errors, seen = validate_receipts(root, receipts)
    if args.compile_commands:
        errors.extend(inv['compile_database']['errors'])
        errors.extend(inv['compile_database']['expected_source_config_mismatches'])
    missing = sorted(REQUIRED_CHECKS - seen)
    leftovers = [x for x in inv['build_files'] if x['classification'] == 'first-party-legacy-graph']
    possible_calls = [x for x in inv['legacy_references'] if x['kind'] in ('possible-execution', 'legacy-generator-runtime-import')]
    ready = not (missing or errors or leftovers or inv['graph']['findings'] or possible_calls or inv['generated_locality'])
    # READY_FOR_REVIEW is an evidence handoff, not a claim of semantic graph parity.
    status = 'READY_FOR_REVIEW' if ready else 'OPEN'
    inv['acceptance'] = {'status': status, 'missing_checks': missing,
                         'invalid_evidence': errors,
                         'legacy_execution_review': possible_calls,
                         'legacy_graphs_remaining': [x['path'] for x in leftovers],
                         'note': 'No automatic COMPLETE: evaluated configuration/source parity, vendor invocation boundaries, retained metadata and helper reachability require independent review. Static script existence never certifies migration.'}
    inv['summary'] = {'build_files': len(inv['build_files']),
                      'source_files': len(inv['first_party_sources']),
                      'classifications': dict(collections.Counter(x['classification'] for x in inv['build_files'])),
                      'legacy_references': len(inv['legacy_references'])}
    save(out, inv)
    print(json.dumps({'output': str(out), 'summary': inv['summary'], 'acceptance': status}))
    return 1 if args.gate and not ready else 0


if __name__ == '__main__':
    sys.exit(main())
