#!/usr/bin/env python3
"""The public build paths a pinned prebuilt library carries, for third-party-allowlist.json "linked".

    linked_library_texts.py LIBRARY [LIBRARY ...]

Each LIBRARY must be a static library pinned in egp-tools/pins/tools.json. It prints the sorted union
of the source paths under the public GitHub Actions runner accounts that the libraries embed, as two
lists: "texts", whole file paths (the panic locations of a release build), and "directories", folder
names from the debug information. Linking copies these strings into the editor and templates, so
check_no_host_paths.py allows exactly these, a directory only where the string ends right after it.
Run it again when a pin changes.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

PINS = Path(__file__).resolve().parents[2] / "pins" / "tools.json"
# One Rust source path: from the runner's home to the first ".rs". Strings lie back to back in the binary.
PATH = re.compile(rb"(?:/home/runner/|C:\\Users\\runneradmin\\)[\x21-\x7e]*?\.rs")


def pinned():
    rows = json.loads(PINS.read_text(encoding="utf-8"))["common"]["accesskit_c"]["libraries"]
    return {row["sha256"] for key, row in rows.items() if key != "note"}


# A NUL-terminated string that is one folder under the same two homes and names no .rs file.
DIRECTORY = re.compile(rb"(?:/home/runner/|C:\\Users\\runneradmin\\)[\x21-\x7e]*(?=\x00)")


def directories(data):
    return {m.group().decode("ascii") for m in DIRECTORY.finditer(data) if b".rs" not in m.group()}


def texts(data):
    return {m.group().decode("ascii") for m in PATH.finditer(data)}


def main(argv):
    found, folders = set(), set()
    for name in argv:
        data = Path(name).read_bytes()
        if hashlib.sha256(data).hexdigest() not in pinned():
            print(f"not a pinned library: {name}", file=sys.stderr)
            return 1
        found |= texts(data)
        folders |= directories(data)
    print(json.dumps({"texts": sorted(found), "directories": sorted(folders)}, indent=1))
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
