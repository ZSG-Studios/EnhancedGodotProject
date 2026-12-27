"""Inactive one-job authoring-storage cleanup adapter; no launch or discovery.

An admitted owner supplies exact command-derived outputs and current release
observations. This module does not implement platform admission or process custody.
"""
from contextlib import contextmanager
import copy
import hashlib
import json
import uuid
from pathlib import Path
import job_storage as storage

TARGET = 'egp-world-authoring-storage'
SOURCES = tuple('egp-engine/core/egp_world/' + n + '.cpp' for n in (
    'type_registry', 'sparse_tags', 'documents', 'document_history',
    'field_migration', 'document_migration')) + (
    'egp-validation/tests/native_world/authoring_storage.cpp',
    'egp-validation/tests/native_world/storage_workloads.cpp')
MARKERS = ('native_world_authoring_storage: storage_workload: PASS',
           'native_world_authoring_storage: document_migration: PASS')
CATEGORIES = ('descendants', 'open_handles', 'mappings', 'queued', 'shared',
              'user', 'replay', 'rollback')
need = storage.require


def sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def hash_value(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


class Producer:
    """One admitted completed generation. No default authority or filesystem sweep.

    declaration is independently frozen by the host. All paths are relative to
    its exact generated job root. authority.acquire(declaration, phase, invocation) must hold exclusive custody
    until release(); observe() supplies fresh complete current observations.
    """
    def __init__(self, declaration, authority):
        self.d = copy.deepcopy(declaration)
        d = self.d
        need(d.get('schema') == 'authoring-storage-retirement-1', 'unknown producer')
        need(d.get('target') == TARGET and d.get('nonincremental') is True, 'target/incremental refusal')
        need(isinstance(d.get('job_id'), str) and d['job_id'], 'missing job')
        need(isinstance(d.get('owner'), str) and d['owner'], 'missing owner')
        need(isinstance(d.get('generation'), str) and len(d['generation']) == 32
             and all(c in '0123456789abcdef' for c in d['generation']), 'generation')
        for k in ('source_sha256', 'tool_sha256', 'host_sha256', 'launcher_sha256'):
            need(hash_value(d.get(k)), 'missing admitted ' + k)
        self.root = storage.job_root(d['root'])
        need(type(d.get('uid')) is int and self.root.stat().st_uid == d['uid'], 'owner uid')
        rows = d.get('compiled')
        need(isinstance(rows, list) and len(rows) == 8, 'eight actual direct outputs required')
        need([r.get('source') for r in rows] == list(SOURCES), 'exact ordered source closure')
        objects = []
        for row in rows:
            name = storage.relative_name(row['object'])
            need(name.startswith('intermediates/') and Path(name).suffix in ('.o', '.obj'), 'private object class')
            need(row.get('target') == TARGET and row.get('shared') is False, 'shared/foreign output')
            for k in ('source_sha256', 'argv_sha256', 'sha256'):
                need(hash_value(row.get(k)), 'missing actual output identity')
            need(row.get('tool_sha256') == d['tool_sha256'], 'compiler identity')
            need(type(row.get('exit')) is int and row['exit'] == 0
                 and row.get('stderr_sha256') == hashlib.sha256(b'').hexdigest(), 'unsuccessful compile')
            objects.append(name)
        need(len(set(objects)) == 8 and d.get('direct_link_objects') == objects, 'link output mismatch')
        need(hash_value(d.get('link_argv_sha256')) and type(d.get('link_exit')) is int
             and d['link_exit'] == 0 and d.get('link_stderr_sha256') == hashlib.sha256(b'').hexdigest(),
             'missing successful link identity')
        # egp-world is shared: its archive and original members are NEVER eligible.
        shared = d.get('shared_retained')
        need(isinstance(shared, list) and len(shared) >= 3 and len(shared) <= 64
             and len(set(shared)) == len(shared), 'shared archive/member retention missing')
        roles = d.get('shared_artifacts')
        need(isinstance(roles, dict) and set(roles) == {'archive', 'world', 'scheduler'}
             and list(roles.values()) == shared, 'named shared archive/member mapping')
        retained = d.get('retained')
        need(isinstance(retained, dict) and 0 < len(retained) <= 4096, 'retention map missing')
        required = [d[k] for k in ('native_receipt', 'custody_receipt', 'binary', 'producer_receipt')]
        need(all(n in retained for n in required + shared), 'required retained artifact absent')
        need(not set(objects) & set(retained), 'retained disposable overlap')
        for name, h in retained.items():
            storage.relative_name(name)
            need(hash_value(h), 'retained identity')
        need(callable(getattr(authority, 'acquire', None)), 'independent authority required')
        self.authority = authority
        self.used = False
        self.binding = sha(d)
        self.hash_work = 0

    def validate(self):
        d, root = self.d, self.root
        need(sha(d) == self.binding, 'frozen declaration changed')
        total = 0
        for name, h in d['retained'].items():
            p, info = storage.plain(root, name)
            total += info.st_size
            self.hash_work += info.st_size
            need(self.hash_work <= 1024 * 1024 * 1024, 'adapter cumulative hash budget')
            need(total <= storage.MAX_BATCH_BYTES and info.st_size <= storage.MAX_FILE_BYTES
                 and storage.digest(p) == h, 'retained drift/bounds')
        native = storage.bounded_json(root, d['native_receipt'])
        checks = native.get('checks')
        need(native.get('passed') == 1 and native.get('total') == 1
             and isinstance(checks, list) and len(checks) == 1, 'native single-target receipt')
        row = checks[0]
        binary = str(root / d['binary'])
        need(row.get('target') == TARGET and row.get('command') == [binary]
             and type(row.get('exit')) is int and row['exit'] == 0
             and row.get('passed') is True and not row.get('error')
             and row.get('stderr') == '' and row.get('sha256') == d['retained'][d['binary']], 'native outcome')
        need(row.get('stdout', '').splitlines() == list(MARKERS), 'actual ordinary marker pair')
        custody = storage.bounded_json(root, d['custody_receipt'])
        need(custody.get('state') == 'DONE' and type(custody.get('exit')) is int
             and custody['exit'] == 0 and type(custody.get('root_exit')) is int
             and custody['root_exit'] == 0 and custody.get('reason') is None
             and custody.get('remaining_pids') == [] and custody.get('source_stable') is True
             and custody.get('launcher_sha256') == d['launcher_sha256']
             and custody.get('command') == d.get('custody_command')
             and isinstance(d.get('custody_command'), list) and bool(d['custody_command']), 'closed owned runtime required')
        producer = storage.bounded_json(root, d['producer_receipt'])
        # New actual recorder needed; never reconstruct these observations from counts.
        expected = {k: d[k] for k in ('job_id', 'generation', 'target', 'source_sha256',
                    'tool_sha256', 'compiled', 'direct_link_objects', 'link_argv_sha256', 'link_exit',
                    'link_stderr_sha256', 'shared_retained', 'shared_artifacts')}
        need(producer == expected, 'actual command-derived producer mismatch')

    @contextmanager
    def workflow(self, proof_root, phase):
        """No body launch: caller supplies already closed records; one use only.

        preflight retries a sealed completed job; post-run seals a new completed
        job while the public framework owns its active lease before registration.
        """
        need(not self.used and phase in ('preflight', 'post-run'), 'single fresh invocation/phase')
        self.used = True
        proof_root = storage.job_root(proof_root)
        need(not proof_root.is_relative_to(self.root) and not self.root.is_relative_to(proof_root), 'separate proof root')
        need(proof_root.stat().st_uid == self.d['uid'], 'proof owner')
        area = proof_root / ('producer-' + self.d['generation'])
        area.mkdir()  # exclusive namespace; stale final cannot be reused
        final = area / 'final.json'
        proof_info = area.stat()
        invocation = dict(id=uuid.uuid4().hex, proof_root=str(area),
                          device=proof_info.st_dev, inode=proof_info.st_ino)
        reserved = dict(state='RESERVED', binding=self.binding, invocation=invocation)
        storage.durable(final, reserved)
        storage.durable(area/'acquisition.json', reserved)
        storage.durable(area/'release.json', reserved)
        lease = None
        acquisition_id = None
        report = None
        active_error = None
        ordinal = 0
        def identity():
            storage.safe(area)
            current = area.stat()
            need(area.resolve(strict=True) == area and
                 (current.st_dev, current.st_ino) == (invocation['device'], invocation['inode']),
                 'exclusive proof identity changed')
            need(getattr(lease, 'acquisition_id', None) == acquisition_id, 'acquisition identity changed')
            return dict(binding=self.binding, generation=self.d['generation'], phase=phase,
                        invocation=copy.deepcopy(invocation), acquisition_id=acquisition_id)
        try:
            lease = self.authority.acquire(copy.deepcopy(self.d), phase, copy.deepcopy(invocation))
            acquisition_id = getattr(lease, 'acquisition_id', None)
            need(isinstance(acquisition_id, str) and len(acquisition_id) == 32
                 and all(c in '0123456789abcdef' for c in acquisition_id), 'fresh acquisition identity required')
            need(callable(getattr(lease, 'observe', None)) and callable(getattr(lease, 'release', None)), 'exclusive owner lease missing')
            storage.durable(area/'acquisition.json', dict(state='ACQUIRED', **identity()))
            def release(current_phase):
                nonlocal ordinal
                ordinal += 1
                need(current_phase == phase, 'wrong invocation phase')
                request = dict(identity(), ordinal=ordinal)
                facts = copy.deepcopy(lease.observe(copy.deepcopy(request)))
                identity()  # acquisition/proof may not change during observation
                storage.durable(area / ('observation-' + str(ordinal) + '.json'), facts)
                need(isinstance(facts, dict) and all(facts.get(k) == v for k, v in request.items()), 'stale observation')
                need(all(facts.get(k) is True for k in ('exclusive', 'closed', 'retention_complete', 'capacity_admitted')), 'unverified release')
                need(all(facts.get(k) == {'coverage': 'complete-owned-scope', 'matches': []} for k in CATEGORIES), 'unknown/live consumer')
                self.validate()
                # Preserve identity fields from independently supplied facts.
                need(facts.get('root') == str(self.root) and facts.get('job_id') == self.d['job_id']
                     and facts.get('owner') == self.d['owner'] and facts.get('terminal') is True
                     and facts.get('custody') == dict(passed=True, remaining_pids=[])
                     and facts.get('consumers') == [], 'owner binding')
                return facts
            with storage.workflow(self.root) as owner:
                self.validate()
                # Observe current release BEFORE registration of any disposal list.
                release(phase)
                if not (self.root / storage.MANIFEST).exists():
                    need(phase == 'post-run', 'missing prior completed manifest')
                    for row in self.d['compiled']:
                        p, _ = storage.plain(self.root, row['object'])
                        need(storage.digest(p) == row['sha256'], 'output drift')
                    result_name = 'producer-cleanup-result.json'
                    need(result_name not in self.d['retained'] and not (self.root/result_name).exists(), 'occupied result')
                    storage.durable(self.root/result_name, dict(job_id=self.d['job_id'], state='PASS',
                        custody=dict(passed=True, remaining_pids=[]), consumers=[], intermediates_unused=True,
                        derivative=True, producer_binding=self.binding))
                    storage.register_closed_intermediates(self.root, self.d['job_id'],
                        [r['object'] for r in self.d['compiled']], result_name, list(self.d['retained']))
                manifest = storage.bounded_json(self.root, storage.MANIFEST)
                need(manifest.get('result') == 'producer-cleanup-result.json', 'unexpected derivative')
                derivative = storage.bounded_json(self.root, manifest['result'])
                need(derivative.get('producer_binding') == self.binding and derivative.get('derivative') is True,
                     'sealed producer identity mismatch')
                need([r['path'] for r in manifest['files']] == [r['object'] for r in self.d['compiled']]
                     and [r['sha256'] for r in manifest['files']] == [r['sha256'] for r in self.d['compiled']], 'sealed object mapping')
                need({r['path']: r['sha256'] for r in manifest['retained']} == self.d['retained'], 'sealed retention mapping')
                auth = storage.Authorization(self.root, self.d['job_id'], self.d['owner'], self.d['uid'],
                    storage.digest(self.root/storage.MANIFEST), manifest['result_sha256'], release)
                report = storage.automatic(self.root, phase, auth, owner.lease, owner_success=phase == 'post-run')
                storage.durable(final, dict(state=report['state'], **identity(), report=report))
                yield report
        except BaseException as error:
            active_error = error
            storage.durable(final, dict(state='HOLD', binding=self.binding, invocation=invocation,
                acquisition_id=acquisition_id, reason=str(error), report=report))
            raise
        finally:
            if lease is not None and callable(getattr(lease, 'release', None)):
                # Release the actual acquired owner even on rejected/missing facts.
                request = dict(binding=self.binding, generation=self.d['generation'], phase=phase,
                    invocation=copy.deepcopy(invocation), acquisition_id=acquisition_id,
                    ordinal=ordinal, action='release')
                try:
                    ack = copy.deepcopy(lease.release(copy.deepcopy(request)))
                    storage.durable(area/'release.json', dict(request=request, observed=ack))
                    identity()
                    need(isinstance(ack, dict) and ack.get('released') is True
                         and all(ack.get(k) == v for k,v in request.items()), 'unverified acquisition release')
                except BaseException as error:
                    storage.durable(final, dict(state='HOLD', binding=self.binding, invocation=invocation,
                        acquisition_id=acquisition_id, reason='owner release: '+str(error),
                        primary_error=str(active_error) if active_error is not None else None, report=report))
                    if active_error is not None:
                        active_error.add_note('owner release: '+str(error))
                    else:
                        raise
