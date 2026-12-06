"""Verify a captured Mono template relation; never infer it from version labels.

This is a receipt verifier, not a probe runner. The caller must supply the hash
of the qualified receipt and its physical evidence. Runtime/package acceptance
remains separate from native method-binding resolution.
"""
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re


def require(value, message):
    if not value:
        raise ValueError('Template compatibility: ' + message)


VERIFIER_API = 2


def logical_absolute(value):
    # These are recorded identifiers, not paths to open on the current host.
    return isinstance(value, str) and (Path(value).is_absolute() or PureWindowsPath(value).is_absolute())


class ArtifactResolver:
    """One verification's physical transport; logical receipt strings never change.

    bind() declares the request and its mapped JSON descriptor closure before use.
    Only absolute path/sha256 objects and explicit snapshot alternatives declare
    artifacts. JSON declarations need not be consumed by a verification guard.
    """

    def __init__(self, transport=None):
        self._mapping = None
        self._declared = set()
        self._root = None
        self._transport_descriptor = None if transport is None else (str(transport['path']), transport['sha256'])
        if transport is None:
            return
        mapping = json.loads(self._local(transport).read_text())
        require(mapping.get('schema') == 1 and mapping.get('kind') == 'egp-proof-artifact-map',
                'unsupported artifact map schema/kind')
        root = Path(mapping['root'])
        require(root.is_absolute() and root.is_dir(), 'invalid artifact map root')
        self._root = root.resolve(strict=True)
        require(isinstance(mapping['files'], list), 'invalid artifact map files')
        self._mapping = {}
        for row in mapping['files']:
            logical = row['logical_path']
            member = row['path']
            require(logical_absolute(logical)
                    and logical not in self._mapping, 'invalid/duplicate logical artifact path')
            require(isinstance(member, str) and member and '\\' not in member
                    and not member.startswith('/') and ':' not in member
                    and all(part not in ('', '.', '..') for part in member.split('/')),
                    'unsafe artifact map member')
            require(isinstance(row['sha256'], str)
                    and re.fullmatch(r'[0-9a-f]{64}', row['sha256']), 'invalid artifact map digest')
            self._mapping[logical] = dict(path=str(self._root / member), sha256=row['sha256'])
            self._contained(self._mapping[logical])

    @staticmethod
    def _local(row):
        p = Path(row['path'])
        expected = row['sha256']
        if (not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected)
                or not p.is_absolute() or p.is_symlink() or not p.is_file()
                or hashlib.sha256(p.read_bytes()).hexdigest() != expected):
            raise ValueError('Missing/changed compatibility evidence: ' + str(p))
        return p

    def _contained(self, row):
        p = Path(row['path'])
        require(p.resolve(strict=True).is_relative_to(self._root), 'artifact map escapes root')
        require(not p.is_symlink() and p.is_file(), 'physical artifact map file required')
        return p

    def _physical(self, row):
        # Content is opened only after bind() has found its declared descriptor.
        self._contained(row)
        return self._local(row)

    def bind(self, request):
        """Validate declarative closure without opening any historical absolute path."""
        if self._mapping is None:
            return
        self._declared = set()
        declared = set()
        visited = set()

        def walk(value):
            if isinstance(value, list):
                for child in value:
                    walk(child)
            elif isinstance(value, dict):
                path, digest = value.get('path'), value.get('sha256')
                if (logical_absolute(path)
                        and isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest)):
                    for name in (path, value.get('snapshot')):
                        if logical_absolute(name):
                            declared.add((name, digest))
                for key, child in value.items():
                    if key != 'compatibility_transport':
                        walk(child)

        walk(request)
        while True:
            pending = declared - visited
            if not pending:
                break
            for logical, digest in pending:
                visited.add((logical, digest))
                mapped = self._mapping.get(logical)
                if mapped is None:
                    # Outer physical descriptors can identify a mapped member.
                    mapped = next((r for r in self._mapping.values()
                                   if r['path'] == logical and r['sha256'] == digest), None)
                if mapped is None:
                    continue
                require(mapped['sha256'] == digest, 'artifact map expected digest differs')
                # Rewritten outer physical descriptors also declare their logical alias.
                declared.update((name, digest) for name, row in self._mapping.items()
                                if row == mapped)
                physical = self._physical(mapped)
                data = physical.read_bytes()
                if data.lstrip().startswith((b'{', b'[')):
                    try:
                        nested = json.loads(data)
                    except (ValueError, UnicodeDecodeError):
                        continue
                    walk(nested)
        require(all((name, row['sha256']) in declared for name, row in self._mapping.items()),
                'unmanifested artifact map row')
        self._declared = declared

    def artifact(self, row):
        if self._mapping is None:
            return self._local(row)
        logical, digest = row['path'], row['sha256']
        require((logical, digest) in self._declared, 'undeclared compatibility evidence')
        mapped = self._mapping.get(logical)
        if mapped is None:
            mapped = next((r for r in self._mapping.values()
                           if r['path'] == logical and r['sha256'] == digest), None)
        require(mapped is not None, 'missing mapped compatibility evidence: ' + str(logical))
        require(mapped['sha256'] == digest, 'artifact map expected digest differs')
        return self._physical(mapped)

    def document(self, row):
        return json.loads(self.artifact(row).read_text())

    def bound(self, expected, observed, fields):
        self.artifact(expected)
        self.artifact(observed)
        require(all(expected.get(k) == observed.get(k) for k in fields),
                'unrelated artifact/SDK/profile/source identity')


    def lines(self, row):
        values = self.artifact(row).read_text().splitlines()
        require(values and all(x.strip() == x and x for x in values), 'invalid binding dataset')
        require(len(set(values)) == len(values), 'duplicate binding dataset entries')
        return set(values)


    def windows_observation(self, run, relation, receipt, case):
        """Bind normalized results to the captured guard/process/input observation."""
        observed = self.document(run['observation'])
        accepted = self.document(relation['windows_inputs'])
        template = receipt['template']
        mode = template['variant'].removeprefix('template_')
        selected = next(x for x in accepted['templates'] if x['variant'] == mode)
        require(selected['sha256'] == template['sha256']
                and selected['console_sha256'] == receipt['console']['sha256']
                and selected['handoff_receipt_sha256'] == receipt['template_producer']['sha256']
                and selected['source_identity'] == template['source_identity'], 'Windows measured producer differs')
        producer = self.document(receipt['template_producer'])
        require(selected['profile_sha256'] == relation['exclusion_evidence']['profiles']['sha256']
                and selected['graph_manifest_sha256'] == producer['graph_manifest_sha256'],
                'Windows executed graph/profile differs')
        require(observed['variant'] == mode and observed['case'] == case and observed['passed'] is True
                and observed['guard_exit'] == 0 and observed['socket_guard_passed'] is True
                and observed['command'][1] == selected['binary'], 'Windows native process observation differs')
        require(observed['stdout'] == run['stdout'] and observed['stderr'] == run['stderr'],
                'Windows native diagnostics differ from observation')
        if case == 'positive':
            names = {'class_methods': 'class_methods.txt', 'builtin_methods': 'builtin_methods.txt',
                     'utility_functions': 'utility_functions.txt', 'type_classes': 'type_classes.txt'}
            require(all(observed['inputs'][filename] == relation['datasets'][key]['sha256']
                        for key, filename in names.items()), 'Windows executed different binding dataset')
        require(observed['inputs']['probe.dll'] == run['probe_library']['sha256'], 'Windows probe library differs')
        self.artifact(run['probe_library'])
        self.artifact(run['guard_binary'])
        settings = self.artifact(run['probe_project']).read_text()
        require(observed['inputs']['project.godot'] == run['probe_project']['sha256']
                and re.search(r'window/size/no_focus\s*=\s*true', settings)
                and '--headless' in observed['command']
                and observed['command'][observed['command'].index('--rendering-driver') + 1] == 'dummy',
                'Windows native probe eligibility differs')
        guard = self.artifact(run['guard_log']).read_text()
        require('DIAG_GUARD_PROTOCOL cleanup-v4 ' in guard
                and 'GUARD_RESULT root_exit=0 forbidden=0 failed=0 installed=9' in guard
                and 'DIAG_TERMINAL root_exit_observed=1 exception_code=0 crash_seen=0 capture_failed=0 cleanup_ok=1' in guard
                and re.search(r'DIAG_JOB_ACCOUNT query_ok=1 active=0 total=\d+ error=0', guard)
                and re.search(r'DIAG_PROCESS_TERMINAL pid=\d+ wait=0 error=0', guard),
                'Windows socket/process cleanup evidence incomplete')
        require(accepted['native_source_hash_map'] == self.document(receipt['source_relation']['template_manifest'])['files'],
                'Windows measured source cohort differs')


    def linux_observation(self, run, relation, receipt, case):
        captured = self.document(relation['linux_binding_receipt'])
        mode = receipt['template']['variant'].removeprefix('template_')
        positive = next(x for x in captured['qualified']['all'] if x['variant'] == mode)
        # Older Linux build receipts store profile/features at producer level;
        # their artifact entry contains only the measured physical file identity.
        self.bound(receipt['template'], positive['artifact'], ('sha256',))
        require(positive['result']['command'][0] == positive['artifact']['path'],
                'Linux native process does not bind its measured template')
        if case == 'positive':
            observed = positive['result']
            names = {'class_methods': 'class_methods.txt', 'builtin_methods': 'builtin_methods.txt',
                     'utility_functions': 'utility_functions.txt', 'type_classes': 'type_classes.txt'}
            require(all(positive['actual_data_sha256'][name] == relation['datasets'][key]['sha256']
                        for key, name in names.items()), 'Linux executed different binding dataset')
        else:
            observed = next(x for x in captured['negative_controls'] if x['variant'] == mode)['result']
        require(observed['command'][0] == positive['result']['command'][0]
                and observed['exit'] == run['exit'] == 0 and observed['socket_free'] is True
                and observed['stdout'] == run['stdout'] and observed['stderr'] == run['stderr']
                and not observed.get('timed_out'), 'Linux native observation differs')



def verify_source_maps(resolver, sources, left, right, editor, template):
    """Exact source remains default; alternate proof never bypasses other gates."""
    if 'applicability' in sources:
        # Load this exact sibling, independent of external sys.path/module caches.
        import importlib.util
        helper = Path(__file__).resolve(strict=True).with_name('template_applicability.py')
        require(hashlib.sha256(helper.read_bytes()).hexdigest() == 'ff53fb9cfc68623a42eec2dcb0f0791c2b19e61ffe5df7143318888e9b89dfde',
                'missing/changed applicability verifier')
        spec = importlib.util.spec_from_file_location('_egp_template_applicability_ff53fb9cfc68623a', helper)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.verify_applicability(resolver, sources['applicability'], left, right, editor, template)
    require(isinstance(right, dict) and right and all(left.get(k) == v for k, v in right.items()),
            'changed/unrelated common authored source')
    allowed = {'.scons_node_count', 'platform/windows/msvc_capture.log', 'modules/mono/SdkPackageVersions.props'}
    require(all('Generated' in Path(k).parts or k in allowed for k in left.keys() - right.keys()),
            'unqualified authored source difference')


def verify(request, resolver=None):
    transport = request.get('compatibility_transport')
    if resolver is None:
        resolver = ArtifactResolver(transport)
    else:
        expected = None if transport is None else (str(transport['path']), transport['sha256'])
        require(getattr(resolver, '_transport_descriptor', object()) == expected,
                'resolver belongs to a different request transport')
    resolver.bind(request)
    require(request.get('compatibility_receipt'),
            'Mono templates require a qualified artifact-bound compatibility receipt')
    p = resolver.document(request['compatibility_receipt'])
    require(p.get('schema') == 1 and p.get('kind') == 'egp-mono-template-compatibility',
            'unsupported receipt schema/kind')
    for key, fields in (
        ('editor', ('sha256', 'platform', 'source_identity')),
        ('template', ('sha256', 'platform', 'source_identity', 'variant', 'tools')),
        ('sdk_receipt', ('sha256',)),
    ):
        resolver.bound(request[key], p[key], fields)
    require(p['editor']['platform'] in ('linux', 'windows'), 'ineligible editor platform')
    template = p['template']
    require(template['platform'] == request.get('target_platform', 'windows'), 'target platform differs')
    require(template.get('tools') is False and template['variant'] in ('template_debug', 'template_release'),
            'tools-disabled Debug/Release template required')
    require(request['project']['mode'] == template['variant'].removeprefix('template_'), 'mode differs')
    if template['platform'] == 'windows':
        resolver.bound(request['console'], p['console'], ('sha256', 'source_identity'))

    sdk = resolver.document(p['sdk_receipt'])
    require(sdk.get('editor_sha256') == p['editor']['sha256'] and sdk.get('native_xmake_provenance') is True,
            'SDK/editor producer identity differs')
    sdk_packages = {Path(row['path']).name: row['sha256'] for row in sdk['artifacts']
                    if row['path'].replace('\\', '/').startswith('feed/') and row['path'].endswith('.nupkg')}
    supplied_packages = {row['path']: row['sha256'] for row in request['nuget_files']}
    require(sdk_packages and all(supplied_packages.get(name) == digest for name, digest in sdk_packages.items()),
            'offline SDK package bytes differ from the matching producer')
    producer = resolver.document(p['template_producer'])
    if template['platform'] == 'windows':
        require(all(producer.get(k) == template.get(k) for k in ('source_identity', 'platform', 'variant', 'tools')),
                'template producer profile/source differs')
        produced = {r['path']: r['sha256'] for r in producer['files']}
        require(produced.get('godot.exe') == template['sha256'], 'template absent from producer receipt')
        require(produced.get('godot.console.exe') == p['console']['sha256'], 'console producer differs')
    else:
        features = producer['features']
        require(producer['source_identity'] == template['source_identity']
                and features['linux'] is True and features['template'] is True
                and features[template['variant']] is True and features['editor'] is False
                and features['mono_class_registered'] is True
                and features['debug'] == (template['variant'] == 'template_debug'),
                'Linux template producer feature/source profile differs')
        produced = producer.get('artifact', producer)
        require(produced['sha256'] == template['sha256'], 'Linux native template producer differs')

    sources = p['source_relation']
    editor_inputs = resolver.document(sources['editor_inputs'])
    require(editor_inputs.get('accepted_editor_sha256') == p['editor']['sha256']
            and sources['editor_inputs']['path'] == p['editor']['source_identity']
            and editor_inputs.get('source_receipt_sha256') == sources['editor_manifest']['sha256'],
            'editor authored source receipt differs')
    left = resolver.document(sources['editor_manifest'])['sha256']
    right_doc = resolver.document(sources['template_manifest'])
    right = right_doc.get('files', right_doc.get('sha256'))
    verify_source_maps(resolver, sources, left, right, p['editor'], template)

    relation = p['native_binding']
    api = resolver.document(relation['api'])
    api_producer = resolver.document(relation['api_producer'])
    require(api_producer.get('editor_sha256') == p['editor']['sha256']
            and api_producer.get('api_sha256') == relation['api']['sha256'], 'unbound native API')
    glue = resolver.document(relation['sdk_glue'])
    generated = resolver.document(relation['sdk_bindings'])
    require(glue.get('editor_sha256') == generated.get('editor_sha256') == p['editor']['sha256']
            and generated.get('glue_receipt_sha256') == relation['sdk_glue']['sha256'],
            'stale/unrelated generated Mono glue')
    glue_files = {r['path']: r['sha256'] for r in glue['files']}
    require(generated['verified_generated_class_files'] == len(generated['inputs']) > 0,
            'incomplete generated SDK source closure')
    expected_class_files = {name for name in glue_files
                            if name.startswith('GodotSharp/Generated/GodotObjects/') and name.endswith('.cs')}
    require({'GodotSharp/Generated/GodotObjects/' + Path(row['path']).name for row in generated['inputs']}
            == expected_class_files, 'SDK generated class source set is incomplete')
    for row in generated['inputs']:
        resolver.artifact(row)
        # Glue manifests are rooted one directory above GodotSharp/Generated.
        key = 'GodotSharp/Generated/GodotObjects/' + Path(row['path']).name
        require(glue_files.get(key) == row['sha256'], 'generated SDK input absent from glue manifest')

    core = [c for c in api['classes'] if c['api_type'] == 'core']
    types = {c['name'] for c in core}
    excluded = relation.get('excluded_types', [])
    require(excluded == ['LightmapperRD'], 'unqualified native type exclusion')
    exclusion = relation['exclusion_evidence']
    config = resolver.artifact(exclusion['module_config']).read_text()
    profile = resolver.document(exclusion['profiles'])[template['variant']]
    require('env.editor_build' in config and 'lightmapper_rd' in profile['excluded_modules']
            and right.get('modules/lightmapper_rd/config.py') == exclusion['module_config']['sha256']
            and not next(c for c in core if c['name'] == 'LightmapperRD').get('methods'),
            'editor-only type exclusion is not authored by the producer profile')
    types -= set(excluded)
    expected = {f"{c['name']} {m['name']} {m['hash']}" for c in core for m in c.get('methods', [])
                if not m.get('is_virtual')}
    bindings = generated['bindings']
    require(bindings and all(b['class'] in types for b in bindings), 'SDK binding class missing from runtime scope')
    expected |= {f"{b['class']} {b['method']} {b['hash']}" for b in bindings}
    variants = next(e['values'] for e in api['global_enums'] if e['name'] == 'Variant.Type')
    indices = {v['name'].removeprefix('TYPE_').lower().replace('_', ''): v['value'] for v in variants}
    builtins = {f"{indices[c['name'].lower()]} {m['name']} {m['hash']}"
                for c in api['builtin_classes'] for m in c.get('methods', [])}
    utilities = {f"{m['name']} {m['hash']}" for m in api['utility_functions']}
    datasets = relation['datasets']
    for key, values in (('class_methods', expected), ('builtin_methods', builtins),
                        ('utility_functions', utilities), ('type_classes', types)):
        require(resolver.lines(datasets[key]) == values, 'incomplete/changed ' + key + ' dataset')

    mono = resolver.document(p['mono_relation'])
    require(mono['callbacks_order_equal'] is True and mono['callback_count'] == len(mono['callback_names']) > 0
            and mono['sdk_version'] == sdk['version'], 'Mono callback/package version relation differs')
    for row in mono['files'].values():
        resolver.artifact(dict(path=row.get('snapshot', row['path']), sha256=row['sha256']))
    require(mono['files']['sdk-receipt.json']['sha256'] == p['sdk_receipt']['sha256']
            and mono['files']['glue-receipt.json']['sha256'] == relation['sdk_glue']['sha256'],
            'Mono/SDK/glue closure differs')
    for filename, source_path in (
        ('runtime_interop.cpp', 'modules/mono/glue/runtime_interop.cpp'),
        ('NativeFuncs.cs', 'modules/mono/glue/GodotSharp/GodotSharp/Core/NativeInterop/NativeFuncs.cs'),
        ('class_db.cpp', 'core/object/class_db.cpp'),
        ('bindings_generator.cpp', 'modules/mono/editor/bindings_generator.cpp'),
        ('gd_mono.cpp', 'modules/mono/mono_gd/gd_mono.cpp'),
    ):
        require(right.get(source_path) == mono['files'][filename]['sha256'], 'Mono/native authored source differs')
    require(glue_files.get('GodotSharp/Generated/NativeCalls.cs') == mono['files']['NativeCalls.cs']['sha256'],
            'generated native calls differ from SDK glue')
    require(mono['package_versions']['PackageVersion_GodotSharp'] == sdk['version']
            and mono['package_versions']['PackageVersion_Godot_SourceGenerators'] == sdk['version'],
            'Mono package versions differ')

    run = resolver.document(relation['positive'])
    require(run['template_sha256'] == template['sha256'] and run['variant'] == template['variant']
            and run['platform'] == template['platform'], 'native probe artifact/profile differs')
    require(run['exit'] == 0 and not run.get('timed_out') and run['socket_free'] is True,
            'native probe failed/ineligible')
    require(run['data_sha256'] == {k: v['sha256'] for k, v in datasets.items()}, 'native probe used different dataset')
    require('Outcome = SUCCESS' in run['stdout'] and 'COMPATIBILITY TEST FINISHED.' in run['stdout']
            and f'TYPE_CLOSURE checked={len(types)} missing=0' in run['stdout']
            and not run['stderr'].strip() and 'Outcome = FAILURE' not in run['stdout'], 'incomplete native probe outcome')
    require('ERROR:' not in run['stdout']
            and not re.search(r'\berror (?:NU|NETSDK|MSB|CS)\d+', run['stdout']),
            'native probe emitted error diagnostics despite success markers')
    negative = resolver.document(relation['negative'])
    require(negative['template_sha256'] == template['sha256'] and negative['variant'] == template['variant']
            and negative['platform'] == template['platform'] and negative['socket_free'] is True
            and not negative.get('timed_out') and 'Outcome = FAILURE' in negative['stderr']
            and 'Outcome = SUCCESS' not in negative['stdout'] + negative['stderr'], 'invalid negative probe control')
    require(all(negative['detected'].get(k) is True for k in
                ('missing_type', 'unrelated_method', 'wrong_method_hash', 'wrong_builtin_hash', 'wrong_utility_hash')),
            'native rejection controls incomplete')
    if template['platform'] == 'windows':
        resolver.windows_observation(run, relation, p, 'positive')
        resolver.windows_observation(negative, relation, p, 'negative')
    else:
        resolver.linux_observation(run, relation, p, 'positive')
        resolver.linux_observation(negative, relation, p, 'negative')
    return {'native_hash_lookups': len(expected) + len(builtins) + len(utilities),
            'runtime_types': len(types), 'sdk_binding_references': len(bindings)}
