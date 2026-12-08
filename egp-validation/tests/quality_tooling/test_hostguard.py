"""Focused admission controls; run only through the real dev-server harness."""
import unittest
from unittest.mock import patch

import quality_fixtures as fixtures


class HostGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Establish real host admission and frozen inputs before any doubles.
        cls.h = fixtures.harness()

    @classmethod
    def tearDownClass(cls):
        if not cls.h.sources_stable():
            raise AssertionError('Frozen controller/helper inputs changed during suite')

    def admission(self, os_name, distro=None, kernel='generic', computer=None):
        environment = {}
        if distro is not None:
            environment['WSL_DISTRO_NAME'] = distro
        if computer is not None:
            environment['COMPUTERNAME'] = computer
        # Only the admission call sees synthetic identities; no fixture IO here.
        with patch.object(fixtures.os, 'name', os_name), \
                patch.dict(fixtures.os.environ, environment, clear=True), \
                patch.object(fixtures.platform, 'release', return_value=kernel):
            return fixtures.require_server()

    def test01_provisioned_fedora_wsl_accepted(self):
        for kernel in ('6.6.87.2-microsoft-standard-WSL2', 'MICROSOFT-standard-WSL2'):
            with self.subTest(kernel=kernel):
                self.assertIsNone(self.admission('posix', 'DevBuild-Fedora-45', kernel))

    def test02_ubuntu_wsl_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Fedora WSL2'):
            self.admission('posix', 'Ubuntu', '6.6.87.2-microsoft-standard-WSL2')

    def test03_missing_distro_wsl_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Fedora WSL2'):
            self.admission('posix', kernel='6.6.87.2-microsoft-standard-WSL2')

    def test04_fedora_name_native_kernel_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Fedora WSL2'):
            self.admission('posix', 'DevBuild-Fedora-45', '6.17.1-300.fc45.x86_64')

    def test05_wrong_distro_native_kernel_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Fedora WSL2'):
            self.admission('posix', 'Ubuntu', '6.17.1-generic')

    def test06_native_windows_server_accepted(self):
        for computer in ('DEV-SERVER-WIN', 'dev-server-win'):
            with self.subTest(computer=computer):
                self.assertIsNone(self.admission('nt', computer=computer))

    def test07_other_or_missing_windows_host_rejected(self):
        for computer in ('DEV-LAPTOP-WIN', None):
            with self.subTest(computer=computer):
                with self.assertRaisesRegex(RuntimeError, 'dev-server Windows'):
                    self.admission('nt', 'DevBuild-Fedora-45', 'microsoft', computer)
