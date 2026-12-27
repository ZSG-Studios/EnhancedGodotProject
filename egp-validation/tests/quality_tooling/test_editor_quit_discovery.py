"""Discover the two ordinary editor exit source controls alongside their CLIs."""

from pathlib import Path
import unittest


ENGINE = Path(__file__).resolve().parents[3] / "egp-engine"


class EditorQuitDiscovery(unittest.TestCase):
    def test_editor_quit_policy(self):
        from test_editor_quit_policy import run

        self.assertEqual(run(ENGINE), 67, "incomplete editor quit policy controls")

    def test_editor_quit_timeout(self):
        from test_editor_quit_timeout import run

        self.assertEqual(run(ENGINE), 44, "incomplete editor quit timeout controls")
