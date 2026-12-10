#!/usr/bin/env python3
"""Checks of the shared host-identity rule. The same cases run on Linux and Windows.

Run:  python -I -B test_host_identity.py <new scratch folder on a local disk>
Prints one line per case group and one marker line.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_identity as hi

SCRATCH = None


class HostIdentity(unittest.TestCase):
    def setUp(self):
        self.root = SCRATCH / self._testMethodName
        self.root.mkdir(parents=True)
        (self.root / 'data').mkdir()
        self.user = hi.current_user()
        self.host = self.root / 'host.json'
        self.write()

    def write(self, **changes):
        host = dict(schema=1, name='Test-Home', platform=hi.platform_name(), root=str(self.root), owner=self.user)
        host.update(changes)
        for key in [k for k, v in host.items() if v is None]:
            del host[key]
        self.host.write_text(json.dumps(host), encoding='utf-8')

    def refused(self, text, paths=()):
        with self.assertRaises(hi.HostRefused) as caught:
            hi.admit(self.host, paths)
        self.assertIn(text, str(caught.exception))

    def test_admits_declared_host(self):
        facts = hi.admit(self.host, [self.root / 'data', self.root / 'data' / 'not-yet-made'])
        self.assertEqual(facts['name'], 'Test-Home')
        self.assertEqual(facts['user'], self.user)
        self.assertEqual(len(facts['paths']), 2)

    def test_refuses_other_platform(self):
        other = 'windows' if hi.platform_name() == 'linux' else 'linux'
        self.write(platform=other)
        self.refused('declared for ' + other)

    def test_refuses_other_owner(self):
        self.write(owner=self.user + '-someone-else')
        self.refused('Run as ')

    def test_refuses_path_outside_root(self):
        self.refused('Outside the host root', [SCRATCH])

    def test_refuses_relative_path(self):
        with self.assertRaises(hi.HostRefused):
            hi.admit(self.host, [Path('data')])

    def test_refuses_host_file_outside_its_root(self):
        self.write(root=str(self.root / 'data'))
        self.refused('under its own root')

    def test_refuses_malformed_host(self):
        self.write(extra='x')
        self.refused('needs exactly')
        self.write(owner=None)
        self.refused('needs exactly')
        self.write(schema=2)
        self.refused('Unknown host schema')
        self.host.write_text('not json', encoding='utf-8')
        self.refused('unreadable')

    def test_refuses_linked_path(self):
        # A symbolic link on Linux; on Windows a directory junction, the link any account may create
        # (a symbolic link there needs SeCreateSymbolicLinkPrivilege, which the build account lacks).
        link = self.root / 'link'
        (self.root / 'data').mkdir(exist_ok=True)
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(self.root / 'data'), str(link))
        else:
            link.symlink_to(self.root / 'data', target_is_directory=True)
        self.refused('Linked path refused', [link / 'x'])

    def test_refuses_remote_filesystem(self):
        with patch.object(hi, 'filesystem', return_value=('remote-double', False)):
            self.refused('local disk is required')

    def test_environment_takes_no_part(self):
        noise = dict(EGP_VALIDATION_LINUX_ROOT='/nowhere', EGP_VALIDATION_WINDOWS_ROOT='Z:/nowhere',
                     EGP_VALIDATION_WINDOWS_HOST='nobody', EGP_VALIDATION_WSL_DISTRO='nothing',
                     COMPUTERNAME='nobody', WSL_DISTRO_NAME='nothing', USERNAME='nobody', USER='nobody')
        with patch.dict(os.environ, noise):
            self.assertEqual(hi.admit(self.host, [self.root / 'data'])['user'], self.user)


def main():
    global SCRATCH
    if len(sys.argv) != 2:
        print('usage: test_host_identity.py <new scratch folder>')
        return 2
    SCRATCH = Path(sys.argv[1]).resolve()
    if SCRATCH.exists():
        print('HOST_IDENTITY_TEST FAIL (scratch folder exists: %s)' % SCRATCH)
        return 2
    SCRATCH.mkdir(parents=True)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(HostIdentity)
    with open(SCRATCH / 'unittest.log', 'w', encoding='utf-8') as log:
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    failed = [case.id().split('.')[-1] for case, _ in result.failures + result.errors]
    skipped = [case.id().split('.')[-1] for case, _ in result.skipped]
    kind, local = hi.filesystem(SCRATCH)
    print('host %s user=%s filesystem=%s local=%s' % (hi.platform_name(), hi.current_user(), kind, local))
    for name in failed:
        print('FAIL  ' + name)
    for name in skipped:
        print('SKIP  ' + name)
    passed = result.testsRun - len(failed) - len(skipped)
    marker = 'PASS' if not failed and passed else 'FAIL'
    print('HOST_IDENTITY_TEST %s (%d run, %d passed, %d skipped, %d failed)' % (marker, result.testsRun, passed, len(skipped), len(failed)))
    return 0 if marker == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
