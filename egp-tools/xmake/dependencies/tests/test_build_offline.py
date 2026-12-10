"""The build driver never asks the vendor runner to download: pinned archives come from the cache."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


class BuildDriverOffline(unittest.TestCase):
    def test_core_driver_does_not_fetch(self):
        text = (ROOT / 'egp-tools/xmake/build/core.py').read_text(encoding='utf-8')
        self.assertIn('dependencies/runner.py', text)
        self.assertNotIn('--fetch-dependencies', text)


if __name__ == '__main__':
    unittest.main()
