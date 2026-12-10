"""The hash-locked NuGet package cache that cold builds restore from, with no other package source.

    package_cache.py fill  --cache DIR --from DIR [--from DIR ...]   copy locked packages already on this host
                                                                     (each --from folder is searched recursively)
    package_cache.py check --cache DIR [--scope build|all]           one line: is the cache complete for the scope
    package_cache.py source-pins --cache DIR --root WORKSPACE        shipped packages built from the pinned submodule

The cache is one flat folder of <id>.<version>.nupkg files (lower case), each byte-equal to its row in
third-party-packages.lock.json (sha256). `fill` reads packages that earlier restores left on this host (flat
folders or NuGet global-packages layouts), checks each against the lock and copies it in. It never downloads:
a package found nowhere is reported by name, and one with another digest is refused.
Rows whose "scope" is "tests" are needed only by test projects, and rows with "platforms" only there; `check`
covers the build rows of this platform unless asked for all.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path

LOCK = Path(__file__).resolve().parent / "third-party-packages.lock.json"


def rows(scope):
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    if lock.get("schema") != 1:
        raise SystemExit("FAIL package lock schema is not 1: " + str(LOCK))
    here = "windows" if os.name == "nt" else "linux"
    return [r for r in lock["packages"] if (scope == "all" or r.get("scope", "build") == scope)
            and (scope == "all" or here in r.get("platforms", [here]))]


def file_name(row):
    return f"{row['id'].lower()}.{row['version'].lower()}.nupkg"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def index(sources):
    """Every .nupkg under the --from folders, by lower-case file name (a global-packages folder keeps that name)."""
    found = {}
    for source in sources:
        if not source.is_dir():
            raise SystemExit("FAIL --from is not a folder: " + str(source))
        for folder, _, files in os.walk(source):
            for name in files:
                if name.lower().endswith(".nupkg"):
                    found.setdefault(name.lower(), []).append(Path(folder) / name)
    return found


def fill(cache, sources):
    cache.mkdir(parents=True, exist_ok=True)
    copied, kept, missing, refused = 0, 0, [], []
    known = index(sources)
    for row in rows("all"):
        target = cache / file_name(row)
        if target.is_file():
            if sha256(target) != row["sha256"]:
                refused.append(f"{target} (in the cache, differs from the lock)")
            else:
                kept += 1
            continue
        found = None
        for candidate in known.get(file_name(row), []):
            if sha256(candidate) == row["sha256"]:
                found = candidate
                break
            refused.append(f"{candidate} (differs from the lock)")
        if not found:
            missing.append(file_name(row))
            continue
        staged = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        staged.write_bytes(found.read_bytes())
        if sha256(staged) != row["sha256"]:
            staged.unlink()
            refused.append(f"{found} (changed while copying)")
            continue
        os.replace(staged, target)
        copied += 1
    for line in refused:
        print("REFUSED " + line)
    for name in missing:
        print("MISSING " + name)
    # The summary comes last, so a caller that keeps only the final line still gets the counts.
    print(f"fill: {kept} already cached, {copied} copied, {len(missing)} not found on this host, {len(refused)} refused")
    return 1 if refused else 0


def check(cache, scope):
    wanted = rows(scope)
    missing, wrong = [], []
    for row in wanted:
        target = cache / file_name(row)
        if not target.is_file():
            missing.append(file_name(row))
        elif sha256(target) != row["sha256"]:
            wrong.append(file_name(row))
    ok = not missing and not wrong
    detail = f"{len(wanted) - len(missing) - len(wrong)}/{len(wanted)} {scope} packages equal the lock in {cache}"
    if missing:
        detail += f"; missing {len(missing)}: " + ", ".join(missing[:6]) + (" ..." if len(missing) > 6 else "")
    if wrong:
        detail += f"; differ {len(wrong)}: " + ", ".join(wrong[:6])
    print(("PASS " if ok else "FAIL ") + detail)
    return 0 if ok else 1


def nuspec_commit(package):
    """The commit in the package's nuspec <repository commit="..."/>, or None."""
    with zipfile.ZipFile(package) as archive:
        names = [n for n in archive.namelist() if n.endswith(".nuspec") and "/" not in n]
        if len(names) != 1:
            return None
        text = archive.read(names[0]).decode("utf-8", "replace")
    tags = re.findall(r"<repository\b[^>]*>", text)
    found = re.findall(r'\bcommit="([0-9a-fA-F]{40})"', tags[0]) if len(tags) == 1 else []
    return found[0].lower() if len(found) == 1 else None


def gitlink(root, repository, path):
    """The commit a parent repository records for its submodule at path (HEAD's gitlink)."""
    proc = subprocess.run(["git", "-C", str(root / repository), "ls-tree", "HEAD", "--", path],
                          capture_output=True, text=True)
    parts = proc.stdout.split()
    return parts[2] if proc.returncode == 0 and len(parts) >= 3 and parts[0] == "160000" else None


def source_pins(cache, root):
    """Each lock row with "source" ships a published package; its nuspec commit must equal the submodule pin
    the tests build from, so the tested source is the shipped source. A missing commit fails."""
    failures, checked = [], 0
    for row in rows("all"):
        source = row.get("source")
        if not source:
            continue
        checked += 1
        package = cache / file_name(row)
        if not package.is_file() or sha256(package) != row["sha256"]:
            failures.append(f"{file_name(row)}: not in the cache or differs from the lock")
            continue
        shipped = nuspec_commit(package)
        pinned = gitlink(root, source["repository"], source["path"])
        if not shipped or not pinned or shipped != pinned:
            failures.append(f"{file_name(row)}: nuspec commit {shipped or 'missing'}, "
                            f"{source['repository']}/{source['path']} pin {pinned or 'missing'}")
    ok = checked and not failures
    print(("PASS " if ok else "FAIL ") + f"{checked - len(failures)}/{checked} shipped packages built from their pinned submodule"
          + ("" if checked else " (no rows with source)") + ("; " + "; ".join(failures) if failures else ""))
    return 0 if ok else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("fill")
    f.add_argument("--cache", type=Path, required=True)
    f.add_argument("--from", dest="sources", type=Path, action="append", required=True)
    c = sub.add_parser("check")
    c.add_argument("--cache", type=Path, required=True)
    c.add_argument("--scope", choices=["build", "tests", "all"], default="build")
    s = sub.add_parser("source-pins")
    s.add_argument("--cache", type=Path, required=True)
    s.add_argument("--root", type=Path, required=True)
    a = parser.parse_args(argv)
    if a.command == "fill":
        return fill(a.cache, a.sources)
    if a.command == "source-pins":
        return source_pins(a.cache, a.root)
    return check(a.cache, a.scope)


if __name__ == "__main__":
    sys.exit(main())
