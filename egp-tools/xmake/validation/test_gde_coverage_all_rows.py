"""The GDE coverage gate checks every catalog row: no profile, tier or switch leaves an addon out.

Run: python -B -m unittest test_gde_coverage_all_rows   (from this folder; no PowerShell or build needed)
Reads egp-tools/check-gde-coverage.ps1, export-gde-coverage-triage.ps1 and gde-coverage-catalog.json as text.
"""
import json
from pathlib import Path
import re
import unittest

TOOLS = Path(__file__).resolve().parents[2]


class CoverageGateHasNoProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = (TOOLS / 'check-gde-coverage.ps1').read_text(encoding='utf-8-sig')
        cls.triage = (TOOLS / 'export-gde-coverage-triage.ps1').read_text(encoding='utf-8-sig')
        cls.catalog = json.loads((TOOLS / 'gde-coverage-catalog.json').read_text(encoding='utf-8-sig'))

    def parameters(self):
        match = re.search(r'^param\s*\((.*?)^\)', self.script, re.S | re.M)
        self.assertIsNotNone(match, 'check-gde-coverage.ps1 has no param block')
        return re.findall(r'\$(\w+)', match.group(1))

    def test_no_profile_parameter(self):
        self.assertNotIn('Profile', self.parameters())
        self.assertNotRegex(self.script, r'\$Profile\b')

    def test_every_module_is_in_scope(self):
        assignments = re.findall(r'^\s*\$inScope\s*=\s*(.+)$', self.script, re.M)
        self.assertEqual(len(assignments), 1, assignments)
        self.assertTrue(assignments[0].strip().startswith('$true'), assignments[0])

    def test_no_out_of_profile_state(self):
        for name, text in (('check-gde-coverage.ps1', self.script), ('export-gde-coverage-triage.ps1', self.triage)):
            self.assertNotIn('out-of-profile', text, name)
            self.assertNotIn('outside_profile', text, name)

    def test_every_catalog_row_is_base(self):
        rows = self.catalog['modules']
        self.assertTrue(rows)
        self.assertEqual([r.get('id') for r in rows if r.get('tier') != 'base'], [])
        addons = {r.get('addon') for r in rows}
        self.assertTrue({'gde_glaze', 'gde_fastnoise2'} <= addons, 'Glaze and FastNoise2 rows must stay in the catalog')

    def test_catalog_rejects_another_tier(self):
        # The validation line refuses any tier but base, so an "optional" row cannot come back unnoticed.
        self.assertIn("$row.tier -cne 'base'", self.script)


if __name__ == '__main__':
    unittest.main()
