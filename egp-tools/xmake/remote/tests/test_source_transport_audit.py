"""Server-only regression for the Linux source-transport byte-path boundary.

Run this file with --transport, --predecessor, --receiver and a new --scratch
below /srv/devbuild/egp/audit-pipeline-repairs/source-sync-. No deployed route is used.
"""
import argparse
import base64
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import unittest
import zipfile


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(root, *argv):
    result = subprocess.run(['git', '-C', str(root), *argv], capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode('utf-8', 'replace'))
    return result.stdout


class SourceTransportControls(unittest.TestCase):
    def stage_assembly(self, label, capture):
        if not ASSEMBLY:
            self.skipTest('Actual assembly requires an isolated private mount CAS')
        header = SCRATCH / 'headers' / label
        header.mkdir(parents=True)
        source = Path(capture['packet']['path']).parent
        graph = capture['graph']
        for name in ('graph.json', graph['manifest']['path']):
            shutil.copyfile(source / name, header / name)
        for component in graph['components']:
            row = component['packet']
            target = CAS / (row['sha256'] + '.zip')
            if target.exists():
                self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), row['sha256'])
            else:
                shutil.copyfile(source / row['path'], target)
        output = SCRATCH / 'outputs' / (label + '.zip')
        output.parent.mkdir(parents=True, exist_ok=True)
        return header, output

    def assemble(self, header, output, candidate, succeeds=True):
        command = [sys.executable, '-I', '-B', TRANSPORT.__file__,
            '--header-dir', str(header), '--cas-dir', str(CAS), '--output', str(output),
            '--candidate', candidate, '--platform', 'linux', '--project', 'egp',
            '--owner', 'EGP-AUDIT-PIPELINE/source-sync']
        run = subprocess.run(command, capture_output=True, text=True, timeout=30)
        CLI_RUNS.append({'command': command, 'exit': run.returncode,
                         'stdout': run.stdout, 'stderr': run.stderr})
        if succeeds:
            self.assertEqual(run.returncode, 0, run.stderr)
            receipt = json.loads(run.stdout)
            self.assertEqual(receipt['output']['sha256'], hashlib.sha256(output.read_bytes()).hexdigest())
            return receipt
        self.assertNotEqual(run.returncode, 0)

    def capture(self, label, rawname):
        case = SCRATCH / label
        case.mkdir()
        repo = case / 'repo'
        repo.mkdir()
        git(repo, 'init', '-q')
        git(repo, 'config', 'user.name', 'Source transport fixture')
        git(repo, 'config', 'user.email', 'fixture@example.invalid')
        (repo / 'committed.txt').write_bytes(b'exact committed bytes\n')
        git(repo, 'add', '.')
        git(repo, 'commit', '-qm', 'isolated source transport fixture')
        name = os.fsdecode(rawname)
        path = repo / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b'authored\x00payload\n\xff')
        path.chmod(0o751)
        capture = RECEIVER.capture_graph(repo, case / 'capture')
        component = capture['graph']['components'][0]
        packet = Path(capture['packet']['path']).parent / component['packet']['path']
        return case, name, capture, component, packet

    def roundtrip(self, label, rawname, predecessor_rejects):
        case, name, capture, component, packet = self.capture(label, rawname)
        if predecessor_rejects:
            with packet.open('rb') as stream, self.assertRaisesRegex(ValueError, 'Unsafe relative path'):
                PREDECESSOR.verify_component(stream, component, 'linux')
        else:
            with packet.open('rb') as stream:
                PREDECESSOR.verify_component(stream, component, 'linux')
        with packet.open('rb') as stream:
            TRANSPORT.verify_component(stream, component, 'linux')
        graph_packet = Path(capture['packet']['path'])
        assembled = None
        if ASSEMBLY:
            header, graph_packet = self.stage_assembly(label, capture)
            assembled = self.assemble(header, graph_packet, capture['candidate_id'])
            with zipfile.ZipFile(graph_packet) as archive:
                self.assertEqual(archive.read(component['packet']['path']), packet.read_bytes())
        # Receive the actual assembled output when the isolated CAS is enabled.
        output = case / 'received'
        receipt = RECEIVER.materialize_graph(graph_packet, output,
            capture['candidate_id'], 'linux', 'egp', 'EGP-AUDIT-PIPELINE/source-sync')
        result = Path(receipt['source']) / name
        self.assertEqual(result.read_bytes(), b'authored\x00payload\n\xff')
        self.assertEqual(stat.S_IMODE(result.stat().st_mode), 0o751)
        self.assertEqual(os.fsencode(result.name), rawname.split(b'/')[-1])
        self.assertEqual(RECEIVER.verify_graph(output, capture['candidate_id'], 'linux',
            'egp', 'EGP-AUDIT-PIPELINE/source-sync'), receipt)
        RESULTS[label] = {'candidate': capture['candidate_id'], 'path_b64': base64.b64encode(rawname).decode(),
                          'predecessor_rejected': predecessor_rejects, 'byte_mode_roundtrip': True,
                          'assembly': assembled}

    def test_01_clean_control(self):
        self.roundtrip('clean', b'dir/ordinary.txt', False)

    def test_02_utf8_newline_predecessor_and_fixed_roundtrip(self):
        self.roundtrip('utf8-newline', 'dir/café\n.txt'.encode(), True)

    def test_03_nonutf8_newline_predecessor_and_fixed_roundtrip(self):
        self.roundtrip('nonutf8-newline', b'dir/nonutf8-\xff\n.txt', True)

    def test_04_posix_traversal_nul_git_rejected(self):
        for value in ('../escape', '/absolute', 'a//b', 'a/./b', 'a/../b', 'a\0b', '.git/config', '.GIT/config'):
            with self.subTest(path=repr(value)), self.assertRaises(ValueError):
                TRANSPORT.relative(value, 'linux')

    def test_05_windows_controls_aliases_and_bytes_rejected(self):
        for value in ('dir/new\nline', 'dir/new\tline', 'dir/a:b', 'dir/a\\b', 'CON.txt',
                      'dir/trailing.', 'dir/trailing ', 'dir/file~1', os.fsdecode(b'bad-\xff')):
            with self.subTest(path=repr(value)), self.assertRaises((ValueError, UnicodeError)):
                TRANSPORT.relative(value, 'windows')
        registry = {}
        TRANSPORT.relative('Dir/File', 'windows', registry)
        with self.assertRaisesRegex(ValueError, 'alias collision'):
            TRANSPORT.relative('dir/other', 'windows', registry)
        TRANSPORT.relative('Dir/File', 'windows', {})

    def test_06_zip_links_and_duplicate_paths_rejected(self):
        for malicious in ('symlink', 'duplicate'):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as archive:
                if malicious == 'symlink':
                    entry = zipfile.ZipInfo('link')
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(entry, '../outside')
                else:
                    archive.writestr('same', 'one')
                    archive.writestr('same', 'two')
            buffer.seek(0)
            with zipfile.ZipFile(buffer) as archive, self.assertRaises(ValueError):
                TRANSPORT.zip_entries(archive, 'linux')

    def test_07_actual_assembly_existing_output_preserved(self):
        _, _, capture, _, _ = self.capture('existing-output', b'dir/existing.txt')
        header, output = self.stage_assembly('existing-output', capture)
        self.assemble(header, output, capture['candidate_id'])
        before = output.read_bytes()
        self.assemble(header, output, capture['candidate_id'], succeeds=False)
        self.assertEqual(output.read_bytes(), before)

    def test_08_actual_assembly_missing_tampered_link_cas_rejected(self):
        for kind in ('missing', 'tampered', 'link'):
            with self.subTest(case=kind):
                _, _, capture, component, packet = self.capture('cas-' + kind, ('dir/' + kind).encode())
                header, output = self.stage_assembly('cas-' + kind, capture)
                target = CAS / (component['packet']['sha256'] + '.zip')
                target.unlink()
                if kind == 'tampered':
                    target.write_bytes(b'tampered isolated CAS')
                elif kind == 'link':
                    target.symlink_to(packet)
                self.assemble(header, output, capture['candidate_id'], succeeds=False)
                self.assertFalse(os.path.lexists(output))
                if kind == 'tampered':
                    self.assertEqual(target.read_bytes(), b'tampered isolated CAS')
                elif kind == 'link':
                    self.assertTrue(target.is_symlink())

    def test_09_actual_assembly_malformed_component_rejected(self):
        for kind in ('traversal', 'symlink', 'duplicate'):
            with self.subTest(case=kind):
                _, _, capture, _, _ = self.capture('malformed-' + kind, ('dir/' + kind).encode())
                header, output = self.stage_assembly('malformed-' + kind, capture)
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, 'w') as archive:
                    if kind == 'symlink':
                        entry = zipfile.ZipInfo('link')
                        entry.create_system = 3
                        entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                        archive.writestr(entry, '../outside')
                    elif kind == 'duplicate':
                        archive.writestr('same', 'one')
                        archive.writestr('same', 'two')
                    else:
                        archive.writestr('../outside', 'forbidden')
                data = buffer.getvalue()
                digest = hashlib.sha256(data).hexdigest()
                (CAS / (digest + '.zip')).write_bytes(data)
                graph = json.loads((header / 'graph.json').read_bytes())
                graph['components'][0]['packet'].update(sha256=digest, bytes=len(data))
                canonical = TRANSPORT.canonical(graph)
                candidate = hashlib.sha256(canonical).hexdigest()
                manifest = 'graph-manifest-' + candidate + '.json'
                graph.update(candidate_id=candidate, manifest={'path': manifest,
                    'sha256': candidate, 'bytes': len(canonical)})
                (header / 'graph.json').write_text(json.dumps(graph))
                (header / manifest).write_bytes(canonical)
                self.assemble(header, output, candidate, succeeds=False)
                self.assertFalse(os.path.lexists(output))
                self.assertFalse((SCRATCH / 'outside').exists())

    def test_10_actual_assembly_header_mismatch_rejected(self):
        _, _, capture, _, _ = self.capture('bad-header', b'dir/header')
        header, output = self.stage_assembly('bad-header', capture)
        (header / capture['graph']['manifest']['path']).write_bytes(b'changed manifest')
        self.assemble(header, output, capture['candidate_id'], succeeds=False)
        self.assertFalse(os.path.lexists(output))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('transport', 'predecessor', 'receiver', 'scratch'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--assembly', action='store_true',
        help='Exercise actual CLI CAS assembly; requires private-mount isolated CAS marker')
    args = parser.parse_args()
    SCRATCH = args.scratch.absolute()
    if (os.name == 'nt' or os.getuid() != 1000
            or not str(SCRATCH).startswith('/srv/devbuild/egp/audit-pipeline-repairs/source-sync-')
            or '..' in args.scratch.parts):
        raise RuntimeError('Unique assigned Fedora dev-server namespace required')
    SCRATCH.mkdir(exist_ok=False)
    ASSEMBLY = args.assembly
    CAS = Path('/srv/devbuild/egp/cache/source-packets/sha256')
    if ASSEMBLY:
        marker = json.loads((CAS / '.egp-isolated-cas-audit').read_bytes())
        if marker['scratch'] != str(SCRATCH) or marker['outer_mount_namespace'] == os.readlink('/proc/self/ns/mnt'):
            raise RuntimeError('CAS must be isolated in a different private mount namespace')
    TRANSPORT = load('source_transport_fixed', args.transport)
    PREDECESSOR = load('source_transport_predecessor', args.predecessor)
    RECEIVER = load('source_transport_receiver', args.receiver)
    RESULTS = {}
    CLI_RUNS = []
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(SourceTransportControls))
    report = {'state': 'PASS' if result.wasSuccessful() else 'FAIL', 'tests': result.testsRun,
              'failures': len(result.failures), 'errors': len(result.errors), 'pid': os.getpid(),
              'scratch': str(SCRATCH), 'results': RESULTS, 'assembly': ASSEMBLY, 'cli_runs': CLI_RUNS,
              'inputs': {name: {'path': str(getattr(args, name)),
                  'sha256': hashlib.sha256(getattr(args, name).read_bytes()).hexdigest()}
                  for name in ('transport', 'predecessor', 'receiver')},
              'scope': 'source transport verification and actual Git receiver; no product build or deployment'}
    (SCRATCH / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    raise SystemExit(0 if result.wasSuccessful() else 1)
