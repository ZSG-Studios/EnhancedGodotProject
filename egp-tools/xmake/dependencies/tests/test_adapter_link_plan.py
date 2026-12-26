"""Real adapter.link_plan through the pinned xmake: only libraries linked by name get a link directory.

Server: python -B THIS --xmake PINNED_XMAKE [--adapter ADAPTER] -v
Glaze is header-only and FastNoise2 links its receipt's full paths, so neither may add a vendor lib directory
(xmake warns "linkdir not found" for one that does not exist). Opus links by name from <prefix>/lib.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
OPTIONS = None


class AdapterLinkPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        xmake = (OPTIONS.xmake if OPTIONS else None) or os.environ.get('EGP_TEST_XMAKE')
        if not xmake:
            raise AssertionError('Pinned xmake required: pass --xmake or set EGP_TEST_XMAKE')
        adapter = (OPTIONS.adapter if OPTIONS else HERE.parent / 'adapter.lua').resolve()
        with tempfile.TemporaryDirectory(prefix='egp-adapter-link-plan-') as temp:
            output = Path(temp) / 'rows.json'
            process = subprocess.run([xmake, 'lua', str(HERE / 'test_adapter_link_plan.lua'), str(adapter), str(output)],
                                     capture_output=True, text=True, timeout=60)
            if process.returncode:
                raise AssertionError('Lua link_plan collection failed: ' + process.stdout + process.stderr)
            rows = json.loads(output.read_text(encoding='utf-8-sig'))
        cls.rows = {(row['name'], row['mode']): row for row in rows}
        if len(cls.rows) != 6:
            raise AssertionError('Expected three libraries in two modes')

    def test_header_only_and_full_path_libraries_get_no_link_directory(self):
        for name in ('glaze', 'fastnoise2'):
            for mode in ('debug', 'release'):
                row = self.rows[(name, mode)]
                self.assertEqual((row['nlinkdirs'], row['nlinks']), (0, 0), row)

    def test_opus_links_from_the_prefix_lib_directory(self):
        for mode in ('debug', 'release'):
            row = self.rows[('opus', mode)]
            self.assertEqual(row['links'], ['opus'], row)
            self.assertEqual(len(row['linkdirs']), 1, row)
            self.assertEqual(Path(row['linkdirs'][0]), Path(row['prefix']) / 'lib', row)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--xmake')
    parser.add_argument('--adapter', type=Path, default=HERE.parent / 'adapter.lua')
    OPTIONS, remaining = parser.parse_known_args()
    unittest.main(argv=[sys.argv[0], *remaining])
