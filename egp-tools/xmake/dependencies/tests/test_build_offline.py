"""The build driver never runs the vendor runner: xmake's vendor targets build offline from the cache."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


class BuildDriverOffline(unittest.TestCase):
    def test_core_driver_does_not_call_the_vendor_runner(self):
        # A bare runner.py call builds for --plat linux by default and, with --fetch-dependencies,
        # downloads; the driver needs neither, since egp-vendor-fastnoise2 materializes from the cache.
        text = (ROOT / 'egp-tools/xmake/build/core.py').read_text(encoding='utf-8')
        self.assertNotIn('dependencies/runner.py', text)
        self.assertNotIn('--fetch-dependencies', text)


if __name__ == '__main__':
    unittest.main()
