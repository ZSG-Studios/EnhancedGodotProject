#!/usr/bin/env python3
"""Tests for the linked-library allowance of check_no_host_paths.py. Temporary data only."""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_no_host_paths as gate
import linked_library_texts

LIST = HERE / "third-party-allowlist.json"
ALLOW = gate.load_allow(LIST)
EVERY = re.compile("|".join(gate.PATTERNS), re.I)
OWN = re.compile("|".join(gate.OWN), re.I)


def hits(data):
    return gate.check("bin/godot", data, EVERY, OWN, ALLOW)[0]


class Linked(unittest.TestCase):
    def test_the_list_belongs_to_the_pinned_libraries(self):
        row = json.loads(LIST.read_text(encoding="utf-8"))["linked"][0]
        self.assertEqual(set(row["libraries"].values()), linked_library_texts.pinned())

    def test_listed_paths_pass_back_to_back(self):
        texts = json.loads(LIST.read_text(encoding="utf-8"))["linked"][0]["texts"]
        self.assertEqual(hits("\0".join(texts).encode() + "".join(texts).encode()), [])

    def test_a_directory_passes_only_where_the_string_ends(self):
        folder = ALLOW[gate.FOLDERS][0]
        self.assertEqual(hits(b"\0" + folder.encode() + b"\0"), [])
        for longer in ("/src/private.rs", "-other", "/someone"):
            self.assertTrue(hits(b"\0" + (folder + longer).encode() + b"\0"), longer)

    def test_every_other_path_still_fails(self):
        listed = next(t for t in ALLOW[gate.LINKED] if t.startswith("/home/runner/"))
        for text in ("/home/runner/work/other/src/lib.rs", "/home/someone/src/lib.rs",
                     "C:\\Users\\runneradmin\\other.rs", "C:\\Users\\someone\\a.rs",
                     listed.replace("index.crates.io", "other.example"),
                     listed + " /home/someone/x", "/srv/devbuild/a.c", "/work/src/EGP/a.cpp"):
            self.assertTrue(hits(b"\0" + text.encode() + b"\0"), text)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=0).result
    print("LINKED_ALLOW_TEST %s (%d run, %d failed)" % ("PASS" if result.wasSuccessful() else "FAIL", result.testsRun, len(result.failures) + len(result.errors)))
    sys.exit(0 if result.wasSuccessful() else 1)
