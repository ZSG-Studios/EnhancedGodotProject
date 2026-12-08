"""Focused frozen dispatcher boundary regressions for dev-server."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from pathlib import Path
import argparse, contextlib, hashlib, importlib.util, io, json, os, subprocess, sys, tempfile, threading, unittest
REMOTE = Path(os.environ.get('EGP_PIPELINE_AUDIT_REMOTE', Path(__file__).resolve().parents[1]))

def load(name):
    spec = importlib.util.spec_from_file_location('audit_' + name, REMOTE / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
p, u = (load('server_pipeline'), load('update_helper'))
REAL_RUN = subprocess.run

def timeout(*args, **kwargs):
    REAL_RUN([sys.executable, '-I', '-B', '-c', 'import time;time.sleep(5)'], capture_output=True, timeout=0.05)

class Checks(unittest.TestCase):

    def test_advisory_timeout_and_clean_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cache = root / '.egp-data/cache/server-pipeline'
            cache.mkdir(parents=True)
            args = argparse.Namespace(ssh_config='unused')
            with patch.object(p, 'workspace_root', return_value=root), patch.object(p, 'load_defaults', return_value={'updates': {'pin': 'frozen'}}), contextlib.redirect_stderr(io.StringIO()):
                with patch.object(p, 'update_command', side_effect=timeout):
                    p.automatic_updates(args)
                row = json.loads((cache / 'last-update.json').read_bytes())
                self.assertFalse(row['complete'])
                self.assertFalse(row['applied'])
                self.assertEqual(len(row['actions']), 2)
                for action in row['actions']:
                    self.assertEqual(action['error_type'], 'TimeoutExpired')
                    self.assertEqual(action['remote_state'], 'UNKNOWN_UPDATE_CONTROL')
                    self.assertFalse(action['remote_work_cancelled'])
                with patch.object(p, 'update_command', return_value={'applied': False}) as call:
                    p.automatic_updates(args)
                    p.automatic_updates(args)
                    self.assertEqual(call.call_count, 2)

    def test_control_namespace_retained_on_real_process_timeout(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / 'config'
            config.write_text('# unused')
            with patch.object(u, 'load_manifest', return_value={'packages': []}), patch.object(u, 'ps', side_effect=timeout):
                with self.assertRaises(subprocess.TimeoutExpired) as caught:
                    u.run_update('update-check', 'unused', 'unused', ssh_config=config)
            self.assertTrue(caught.exception.remote_namespace.startswith(u.ROOT + '/controls/'))
            self.assertEqual(caught.exception.remote_state, 'UNKNOWN_UPDATE_CONTROL')

    def test_update_command_persists_timeout_custody(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / 'config'
            config.write_text('# unused')
            manifest = REMOTE / 'update-packages.json'
            settings = {'updates': {'helper_sha256': hashlib.sha256((REMOTE / 'update_helper.py').read_bytes()).hexdigest(), 'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}}
            args = argparse.Namespace(command='update-check', manifest=None, manifest_sha256=None, receipts=str(root), ssh_config=str(config), existing_archive=None)
            with patch.object(p, 'load_defaults', return_value=settings), patch.object(p.subprocess, 'run', side_effect=timeout):
                with self.assertRaises(subprocess.TimeoutExpired) as caught:
                    p.update_command(args, automatic=True)
            row = json.loads(Path(caught.exception.failure_receipt).read_bytes())
            self.assertEqual(row['state'], 'FAILED_ADVISORY')
            self.assertFalse(row['applied'])
            self.assertFalse(row['remote_work_cancelled'])
            self.assertTrue(row['remote_namespace'].startswith(u.ROOT + '/controls/'))

    def test_concurrent_cache_publish(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'last-update.json'
            barrier = threading.Barrier(2, timeout=10)
            replace = os.replace
            names = []
            threads = set()
            mutex = threading.Lock()

            def together(source, destination):
                with mutex:
                    names.append(Path(source).name)
                    first = threading.get_ident() not in threads
                    threads.add(threading.get_ident())
                if first:
                    barrier.wait()
                return replace(source, destination)
            with patch.object(p.os, 'replace', side_effect=together), ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(p.write_json, target, {'platform': name, 'data': name * 10000}) for name in ('linux', 'windows')]
                for future in futures:
                    future.result(timeout=15)
            self.assertEqual(len(set(names)), 2)
            row = json.loads(target.read_bytes())
            self.assertEqual(row['data'], row['platform'] * 10000)

    def test_failed_publish_preserves_other_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'cache.json'
            target.write_text('{}')
            foreign = root / '.foreign.tmp'
            foreign.write_text('owned')
            with patch.object(p.os, 'replace', side_effect=OSError('refused')):
                with self.assertRaises(OSError):
                    p.write_json(target, {'new': True})
            self.assertEqual(target.read_text(), '{}')
            self.assertEqual(foreign.read_text(), 'owned')
            self.assertEqual(sorted((x.name for x in root.iterdir())), ['.foreign.tmp', 'cache.json'])

    @unittest.skipIf(os.name == 'nt', 'POSIX capture flock checked on Fedora')
    def test_capture_serializes_platform_clients(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            entered = threading.Event()
            release = threading.Event()
            observed = []
            mutex = threading.Lock()
            active = 0

            def capture(*args):
                nonlocal active
                with mutex:
                    active += 1
                    observed.append(active)
                entered.set()
                self.assertTrue(release.wait(timeout=10))
                with mutex:
                    active -= 1
                return 'frozen'
            with patch.object(p, 'workspace_root', return_value=root), patch.object(p, '_capture_default_graph_locked', side_effect=capture), ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(p.capture_default_graph, root, None)
                self.assertTrue(entered.wait(timeout=5))
                second = pool.submit(p.capture_default_graph, root, None)
                threading.Event().wait(0.1)
                release.set()
                self.assertEqual(first.result(timeout=10), 'frozen')
                self.assertEqual(second.result(timeout=10), 'frozen')
            self.assertEqual(observed, [1, 1])

    @unittest.skipUnless(os.name == 'nt', 'NTFS sharing error controls')
    def test_sharing_retry_is_bounded_and_preserves_previous_json(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'cache.json'
            target.write_text('{}')
            error = PermissionError('sharing')
            error.winerror = 32
            with patch.object(p.os, 'replace', side_effect=error) as replace, patch.object(p.time, 'sleep'):
                with self.assertRaises(PermissionError):
                    p.write_json(target, {'new': True})
            self.assertEqual(replace.call_count, 20)
            self.assertEqual(target.read_text(), '{}')
            self.assertEqual([x.name for x in Path(folder).iterdir()], ['cache.json'])
if __name__ == '__main__':
    unittest.main(verbosity=2)
