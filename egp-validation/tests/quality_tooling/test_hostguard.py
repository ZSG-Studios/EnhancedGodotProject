"""Focused admission controls; run only through the real build-home harness."""
import json
import os
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import quality_fixtures as fixtures


class HostGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Establish real host admission and frozen inputs before any doubles.
        cls.h = fixtures.harness()
        cls.real = fixtures.host_identity.admit(fixtures.HOST)

    @classmethod
    def tearDownClass(cls):
        if not cls.h.sources_stable():
            raise AssertionError('Frozen controller/helper inputs changed during suite')

    def admission(self, **changes):
        # A synthetic build home under the owned evidence folder; only its host file differs.
        home = self.h.base / ('hostguard-' + uuid.uuid4().hex)
        home.mkdir(parents=True)
        host = dict(schema=1, name='Synthetic-Home', platform=self.real['platform'], root=str(home), owner=self.real['user'])
        host.update(changes)
        (home / 'host.json').write_text(json.dumps(host), encoding='utf8')
        with patch.object(fixtures, 'HOST', home / 'host.json'):
            return fixtures.require_server()

    def test01_declared_host_accepted(self):
        self.assertEqual(self.admission()['name'], 'Synthetic-Home')

    def test02_other_owner_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'declared build host: Run as '):
            self.admission(owner=self.real['user'] + '-someone-else')

    def test03_other_platform_rejected(self):
        other = 'windows' if self.real['platform'] == 'linux' else 'linux'
        with self.assertRaisesRegex(RuntimeError, 'declared for ' + other):
            self.admission(platform=other)

    def test04_host_file_outside_its_root_rejected(self):
        # The other root must exist: a missing root is refused earlier, for a different reason.
        elsewhere = self.h.base / ('elsewhere-' + uuid.uuid4().hex)
        elsewhere.mkdir(parents=True)
        with self.assertRaisesRegex(RuntimeError, 'under its own root'):
            self.admission(root=str(elsewhere))

    def test05_missing_host_file_rejected(self):
        with patch.object(fixtures, 'HOST', None):
            with self.assertRaisesRegex(RuntimeError, 'need the build home host file'):
                fixtures.require_server()

    def test06_remote_filesystem_rejected(self):
        with patch.object(fixtures.host_identity, 'filesystem', return_value=('remote-double', False)):
            with self.assertRaisesRegex(RuntimeError, 'local disk is required'):
                self.admission()

    def test07_environment_takes_no_part(self):
        # The names the six earlier copies of this rule read; none may change the answer now.
        noise = dict(COMPUTERNAME='wrong-host', WSL_DISTRO_NAME='wrong-host', EGP_VALIDATION_WINDOWS_HOST='wrong-host',
                     EGP_VALIDATION_WSL_DISTRO='wrong-host', EGP_VALIDATION_WINDOWS_ROOT='Z:/nowhere',
                     EGP_VALIDATION_LINUX_ROOT='/nowhere', USERNAME='nobody', USER='nobody')
        with patch.dict(os.environ, noise):
            self.assertEqual(self.admission()['user'], self.real['user'])
