"""Focused residual input controls; actual QC calls, dev-server only."""
import json
import re
import unittest
from quality_fixtures import harness, candidate_record, CANDIDATE_SHA256

_UNSET = object()

class QcInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = harness()

    @classmethod
    def tearDownClass(cls):
        if not cls.h.sources_stable():
            raise AssertionError('Frozen QC/controller/helper sources changed')

    def invoke(self, fixture, *, modes=('local',), expected=CANDIDATE_SHA256):
        directory = self.h.directory()
        driver = directory / 'input-control.ps1'
        driver.write_text("param([string]$InputPath)\n$ErrorActionPreference='Stop'\n$r=Get-Content -LiteralPath $InputPath -Raw|ConvertFrom-Json -AsHashtable\n$b=@{SummaryPath=[string[]]@($r.summary);Seed=[int[]]@(1729);Mode=[string[]]$r.modes;Repeat=1;ManifestPath=[string]$r.manifest}\nif($r.ContainsKey('expected')){$b.ExpectedCandidateSha256=$r.expected}\nif($r.allowSkip){$b.AllowOptionalSkip=[string[]]@('probe')}\n& $r.qc @b\nexit $LASTEXITCODE\n", encoding='utf8')
        request = dict(summary=str(fixture.write_summary()), modes=modes,
                       manifest=str(fixture.manifest), qc=str(self.h.qc_script),
                       allowSkip=fixture.result['status'] == 'skipped')
        if expected is not _UNSET:
            request['expected'] = expected
        parameters = directory / 'parameters.json'
        parameters.write_text(json.dumps(request), encoding='utf8')
        return self.h.call([driver, '-InputPath', parameters])

    def assert_qc(self, fixture, accepted, *, reason=None, **kwargs):
        output = self.invoke(fixture, **kwargs)
        self.assertEqual(output.returncode == 0, accepted, output.stdout + output.stderr)
        if reason:
            text = output.stdout + output.stderr
            # PowerShell wraps a long error message at the console width ("\n     | ").
            self.assertIn(reason, text + re.sub(r'\s*\n\s*\|\s*', ' ', text))
        return output

    def test_clean_selected_mode_and_authored_skip(self):
        for skip in (False, True):
            with self.subTest(skip=skip):
                self.assert_qc(self.h.matrix_fixture(skip=skip, candidate=candidate_record()), True)

    def test_empty_modes_and_zero_runs_rejected(self):
        fixture = self.h.matrix_fixture(candidate=candidate_record())
        fixture.summary['runs'] = []
        self.assert_qc(fixture, False, modes=[], reason='Mode must select at least one supported matrix mode.')

    def test_empty_modes_with_real_rows_rejected(self):
        self.assert_qc(self.h.matrix_fixture(candidate=candidate_record()), False, modes=[],
                       reason='Mode must select at least one supported matrix mode.')

    def test_each_summary_requires_nonempty_runs_array(self):
        for value in ([], None, {}, 'runs', 1):
            with self.subTest(value=value):
                fixture = self.h.matrix_fixture(candidate=candidate_record())
                fixture.summary['runs'] = value
                self.assert_qc(fixture, False, reason='must contain a nonempty runs array.')
        fixture = self.h.matrix_fixture(candidate=candidate_record())
        fixture.summary.pop('runs')
        self.assert_qc(fixture, False, reason='must contain a nonempty runs array.')

    def test_explicit_selected_mode_missing_coverage_rejected(self):
        self.assert_qc(self.h.matrix_fixture(candidate=candidate_record()), False,
                       modes=['local', 'listen'], reason='No accepted coverage for probe/listen/')

    def test_unicode_blank_candidate_ids_rejected(self):
        # .NET IsNullOrWhiteSpace domain, not Python str.isspace (U+001C differs).
        for identity in (' ', '\t', '\u0085', '\u00a0', '\u2003', '\u2028', '\u2029', '\u3000', ' \t\u00a0\u3000'):
            for expected in (CANDIDATE_SHA256, _UNSET):
                with self.subTest(identity=repr(identity), strict=expected is not _UNSET):
                    self.assert_qc(self.h.matrix_fixture(candidate=candidate_record(id=identity)), False,
                                   expected=expected, reason='has malformed candidate identity.')

    def test_nonblank_unicode_ids_are_preserved(self):
        for identity in ('original-id', '  scoped-id\t\u00a0', '\u200b', '\u001c'):
            with self.subTest(identity=repr(identity)):
                fixture = self.h.matrix_fixture(candidate=candidate_record(id=identity))
                self.assert_qc(fixture, True)
                self.assertEqual(fixture.summary['candidate']['id'], identity)

    def test_digest_and_newline_policy_stays_strict(self):
        for suffix in ('\n', '\r\n'):
            with self.subTest(suffix=repr(suffix)):
                fixture = self.h.matrix_fixture(candidate=candidate_record(sha256=CANDIDATE_SHA256 + suffix))
                self.assert_qc(fixture, False, expected=_UNSET, reason='has malformed candidate identity.')
                self.assert_qc(fixture, False, expected=CANDIDATE_SHA256 + suffix,
                               reason='ExpectedCandidateSha256 must be exactly 64 lowercase hexadecimal characters.')
                self.assert_qc(self.h.matrix_fixture(candidate=candidate_record(id='label'+suffix)), False,
                               reason='has malformed candidate identity.')
