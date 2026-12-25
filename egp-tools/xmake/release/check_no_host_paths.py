#!/usr/bin/env python3
"""EGP 0.1 release gate: shipped binaries must embed no build-host paths.

Usage: python3 check_no_host_paths.py <file-or-dir> [...]
Scans every regular file (recursively for directories), like `strings`: ASCII
runs and UTF-16LE runs of at least 6 characters, so it covers ELF, PE, DLL and
.NET assemblies on both platforms. Exit 0 only when there are zero hits; otherwise
exit 1 and print each hit (file, kind, offset, text). `/home/` and `/work/` only count at a
path start, so OpenXR names such as /input/home/click are not hits.
Read-only and stdlib-only.
Extra patterns: --extra REGEX (repeatable), and --extra-file FILE with one REGEX per line: names that
must not ship but must not be written into public source either (user names, private host names) are
kept in such a file under .egp-data. Archives (zip, nupkg, tpz, tar) are scanned member by member.
--allow third-party-allowlist.json: exact upstream files (by sha256) may carry their authors'
public /home/ paths; our own patterns still fail in them. Its "strings" list allows one exact
text in files of one exact name (upstream documentation examples); everything else in such a
file is still scanned with every pattern. Its "linked" list allows the exact public build paths that a
hash-pinned prebuilt library carries, because linking copies them into our binaries under any file
name (linked_library_texts.py makes the lists: "texts", and "directories", which only count where the
string ends right after them).
"""
import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

# Build locations. The first group is the Fedora-era build hosts, the second this PC's
# containers (windows: C:\src\EGP, C:\o\..., C:\work; linux: /work/...), the third the
# Windows host checkout. `/work/` and `/home/` only count at a path start, so names such
# as /home/runner/work/ in a third-party file are judged by the /home/ rule alone.
OWN = [r"/srv/devbuild", r"C:\\DevBuild", r"C:/DevBuild", r"\bdevbuild\b", r"\.egp-data", r"\b[A-Za-z]:[\\/]EGP",
       r"\b[A-Za-z]:[\\/]src[\\/]EGP", r"\b[A-Za-z]:[\\/]o[\\/]", r"\b[A-Za-z]:[\\/]work(?![\w.-])", r"(?<![\w./\\-])/work/",
       r"(?<!ZSG-Studios/)EnhancedGodotProject[\\/]", r"\bDESKTOP-[0-9A-Z]{7}\b", r"\bdev-server\b", r"\bdev-laptop\b"]
# Patterns that are private when they come from our build but that an exact upstream file may
# carry from its own authors' machines. These are skipped only in allowlisted third-party files.
PATTERNS = OWN + [r"(?<![\w.-])/home/", r"\b[A-Za-z]:[\\/]Users[\\/]"]
STRINGS = "strings"
LINKED = "linked"
FOLDERS = "linked directories"
ASCII_RUN = re.compile(rb"[\x20-\x7e]{6,}")
UTF16_RUN = re.compile(rb"(?:[\x20-\x7e]\x00){6,}")
ARCHIVES = (".zip", ".nupkg", ".snupkg", ".tpz")
TARS = (".tar.xz", ".tar.gz", ".tgz")


def scan_bytes(data, pattern):
    for kind, runs, decode in (("ascii", ASCII_RUN, lambda b: b.decode("ascii")),
                               ("utf16", UTF16_RUN, lambda b: b.decode("utf-16-le"))):
        for m in runs.finditer(data):
            text = decode(m.group())
            if pattern.search(text):
                yield kind, m.start(), text[:200]


def scan(path, pattern):
    yield from scan_bytes(path.read_bytes(), pattern)


def load_allow(path):
    """{"files": {"<sha256>": {"name": ..., "source": ...}}}: exact upstream third-party files.

    An allowlisted file may contain its authors' public paths (/home/...), never our own patterns.
    """
    if not path:
        return {}
    loaded = json.loads(Path(path).read_text())
    allow = dict(loaded["files"])
    # "strings": [{"file_name": ..., "text": ..., "reason": ...}]: one exact text in files of one exact
    # name, for upstream text whose file hash changes with every build. Kept under a key no sha256 can equal.
    allow[STRINGS] = [(row["file_name"], row["text"]) for row in loaded.get("strings", [])]
    # "linked": [{"texts": [...], ...}]: longest first, so no text cuts another one short.
    linked = loaded.get("linked", [])
    allow[LINKED] = sorted({t for row in linked for t in row["texts"]}, key=len, reverse=True)
    allow[FOLDERS] = sorted({t for row in linked for t in row.get("directories", [])}, key=len, reverse=True)
    return allow


def members(path):
    """Yield (name, bytes) for a file, recursing into zip/nupkg/tpz/tar archives."""
    name = str(path)
    lower = name.lower()
    if lower.endswith(ARCHIVES):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if not info.is_dir():
                    yield from _nested(f"{name}!{info.filename}", z.read(info))
    elif lower.endswith(TARS):
        with tarfile.open(path) as t:
            for m in t:
                if m.isfile():
                    yield from _nested(f"{name}!{m.name}", t.extractfile(m).read())
    else:
        yield name, path.read_bytes()


def _nested(name, data):
    if name.lower().endswith(ARCHIVES):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                if not info.is_dir():
                    yield from _nested(f"{name}!{info.filename}", z.read(info))
    else:
        yield name, data


def check(name, data, pattern, own, allow):
    """Return (hits, allowed_note). Allowlisted files are checked only for our own patterns."""
    digest = hashlib.sha256(data).hexdigest()
    if digest in allow:
        hits = list(scan_bytes(data, own))
        return hits, f"third-party {allow[digest]['name']}"
    # Exact allowed text: blank each occurrence (same length, so offsets stay true), then scan as usual.
    base = re.split(r"[!/\\]", name)[-1]
    blanked = 0
    for file_name, allowed in allow.get(STRINGS, []):
        if base != file_name:
            continue
        for needle in (allowed.encode("ascii"), allowed.encode("utf-16-le")):
            blanked += data.count(needle)
            data = data.replace(needle, b"#" * len(needle))
    for allowed in allow.get(LINKED, []):
        needle = allowed.encode("ascii")
        blanked += data.count(needle)
        data = data.replace(needle, b"#" * len(needle))
    # A directory only as a whole string: the NUL after it keeps every longer path under it a hit.
    for allowed in allow.get(FOLDERS, []):
        needle = allowed.encode("ascii") + b"\0"
        blanked += data.count(needle)
        data = data.replace(needle, b"#" * len(allowed) + b"\0")
    note = f"{blanked} occurrence(s) of allowed upstream text in {base}" if blanked else None
    return list(scan_bytes(data, pattern)), note


def extra_patterns(path):
    """Regexes from a private pattern file: one per line; blank lines and lines starting with # are skipped."""
    if path is None:
        return []
    rows = [line.strip() for line in Path(path).read_text(encoding="utf-8").splitlines()]
    found = [row for row in rows if row and not row.startswith("#")]
    for row in found:
        re.compile(row)
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", type=Path)
    ap.add_argument("--extra", action="append", default=[])
    ap.add_argument("--extra-file", type=Path, help="private patterns, one regex per line")
    ap.add_argument("--allow", type=Path, help="hash-pinned third-party allowlist JSON")
    args = ap.parse_args()
    extra = args.extra + extra_patterns(args.extra_file)
    pattern = re.compile("|".join(PATTERNS + extra), re.I)
    own = re.compile("|".join(OWN + extra), re.I)
    allow = load_allow(args.allow)
    files, hits, allowed = 0, 0, 0
    for root in args.paths:
        for p in ([root] if root.is_file() else sorted(x for x in root.rglob("*") if x.is_file() and not x.is_symlink())):
            for name, data in members(p):
                files += 1
                found, note = check(name, data, pattern, own, allow)
                if note:
                    allowed += 1
                    print(f"ALLOW {name}: {note}")
                for kind, offset, text in found:
                    hits += 1
                    if hits <= 200:
                        print(f"HIT {name} {kind}@{offset:#x}: {text}")
    print(f"{'PASS' if hits == 0 else 'FAIL'}: {files} files, {hits} host-path hits, {allowed} allowlisted third-party files")
    return 0 if hits == 0 and files else 1


if __name__ == "__main__":
    sys.exit(main())
