#!/usr/bin/env python3
"""Prove that a shipped .nupkg holds the payload of a package the cold build's receipt lists. Read-only; stdlib only.

Usage: check_nupkg_payload.py --cold-receipt <full-release receipt.txt> --cold-feed <folder of cold feed packages>
                              [--shipped <package.nupkg | archive!member.nupkg> ...] [--all-in <archive> ...]
       check_nupkg_payload.py --self-test

Why: the build packs GodotSharp and GodotSharpEditor twice, once for the feed and once for the editor
bundle. The two copies hold the same files, but a .nupkg is a zip with a few metadata members that
are written anew on every pack, so the copies differ in bytes. The cold receipt lists the feed copy
only. This script ties a shipped copy to the receipt without trusting anything written after the build.

For each shipped package:
1. The cold package of the same file name is taken from --cold-feed. Its sha256 must be a hash the
   cold receipt lists, and the receipt must say "result: OK". Otherwise the package fails.
2. If the shipped package has the same bytes as the cold one, it passes ("identical bytes").
3. Otherwise every member is compared by name and sha256, except the package-metadata members:
   *.psmdcp, [Content_Types].xml and _rels/.rels. Those are printed with their hashes on both sides
   and not compared. Any other member that is missing, extra or different fails the package.

--shipped names one package: a .nupkg file, or archive!member for a package inside a .zip, .tpz,
.tar.xz or .tar.gz (for example EGP-0.1.0-sdk-nuget-linux-x86_64.zip!GodotSharp.4.8.0.nupkg).
--all-in takes every member of an archive whose name ends in .nupkg. A shipped package with no cold
package of the same name in --cold-feed fails.

One cold receipt and one cold feed are one platform. Run it once per platform: the packages of the
two platforms differ in bytes and are not compared with each other here.

Exit 0 only if every package passes. Writes nothing.
"""
import argparse
import hashlib
import io
import re
import sys
import tarfile
import zipfile
from pathlib import Path

HASH_LINE = re.compile(r"^([0-9a-f]{64})\s+\S")
SOURCE_LINE = re.compile(r"^source: root ([0-9a-f]{40}) engine ([0-9a-f]{40}) gde ([0-9a-f]{40})\s*$")
TAR_SUFFIXES = (".tar.xz", ".tar.gz", ".tgz", ".tar")


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def is_metadata(name):
    return name.endswith(".psmdcp") or name in ("[Content_Types].xml", "_rels/.rels")


def parse_receipt(label, text):
    """Return dict(label, source, hashes) for a build receipt's text, or raise ValueError."""
    source, hashes, ok = None, set(), False
    for line in text.splitlines():
        line = line.strip()
        match = SOURCE_LINE.match(line)
        if match:
            source = match.groups()
        match = HASH_LINE.match(line)
        if match:
            hashes.add(match.group(1))
        ok = ok or line == "result: OK"
    if not ok:
        raise ValueError(f"{label}: does not say 'result: OK'")
    if source is None:
        raise ValueError(f"{label}: no source line")
    return dict(label=label, source=source, hashes=hashes)


def members_of(blob, label):
    """Return {member name: sha256} for a .nupkg given as bytes, or raise ValueError."""
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            names = [info.filename for info in archive.infolist() if not info.is_dir()]
            if len(names) != len(set(names)):
                raise ValueError(f"{label}: a member name occurs twice")
            return {name: digest(archive.read(name)) for name in names}
    except zipfile.BadZipFile as error:
        raise ValueError(f"{label}: not a zip ({error})")


def compare(shown, shipped, cold_name, cold, receipt):
    """Return (passed, lines) for one shipped package (bytes) against the cold package (bytes or None)."""
    lines = []
    if cold is None:
        return False, [f"FAIL {shown}: no cold package named {cold_name} in the cold feed"]
    cold_hash, shipped_hash = digest(cold), digest(shipped)
    if cold_hash not in receipt["hashes"]:
        return False, [f"FAIL {shown}: the cold package {cold_name} has sha256 {cold_hash}, which {receipt['label']} does not list"]
    if shipped_hash == cold_hash:
        return True, [f"ok   {shown}: identical bytes to the cold package ({cold_hash}, listed in {receipt['label']})"]
    try:
        ours, theirs = members_of(shipped, shown), members_of(cold, cold_name)
    except ValueError as error:
        return False, [f"FAIL {error}"]
    for name in sorted(n for n in set(ours) | set(theirs) if is_metadata(n)):
        lines.append(f"     not compared (package metadata): {name}: shipped {ours.get(name, 'absent')}, cold {theirs.get(name, 'absent')}")
    payload_ours = {n: h for n, h in ours.items() if not is_metadata(n)}
    payload_theirs = {n: h for n, h in theirs.items() if not is_metadata(n)}
    faults = [f"     missing from the shipped package: {n}" for n in sorted(set(payload_theirs) - set(payload_ours))]
    faults += [f"     extra in the shipped package: {n}" for n in sorted(set(payload_ours) - set(payload_theirs))]
    faults += [f"     differs: {n}: shipped {payload_ours[n]}, cold {payload_theirs[n]}"
               for n in sorted(set(payload_ours) & set(payload_theirs)) if payload_ours[n] != payload_theirs[n]]
    if not payload_theirs:
        faults.append("     the cold package has no payload members")
    if faults:
        head = f"FAIL {shown}: sha256 {shipped_hash}; payload is not that of the cold package {cold_hash}"
        return False, [head] + lines + faults
    head = (f"ok   {shown}: sha256 {shipped_hash}; {len(payload_ours)} payload members equal by name and sha256 to the cold package "
            f"({cold_hash}, listed in {receipt['label']})")
    return True, [head] + lines


def read_archive(path):
    """Return {member name: bytes} for the .nupkg members of a zip or tar archive."""
    found = {}
    if path.name.lower().endswith(TAR_SUFFIXES):
        with tarfile.open(path) as archive:
            for info in archive:
                if info.isfile() and info.name.endswith(".nupkg"):
                    found[info.name] = archive.extractfile(info).read()
    else:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if not info.is_dir() and info.filename.endswith(".nupkg"):
                    found[info.filename] = archive.read(info.filename)
    return found


def collect(shipped_specs, archives):
    """Return [(shown name, bytes)] for every shipped package named on the command line. Raises ValueError/OSError."""
    out, cache = [], {}

    def packages(path):
        if path not in cache:
            cache[path] = read_archive(path)
        return cache[path]

    for spec in shipped_specs:
        outer, sep, inner = spec.partition("!")
        if not sep:
            out.append((Path(spec).name, Path(spec).read_bytes()))
            continue
        inside = packages(Path(outer))
        if inner not in inside:
            raise ValueError(f"{outer}: no member {inner}")
        out.append((f"{Path(outer).name}!{inner}", inside[inner]))
    for outer in archives:
        inside = packages(Path(outer))
        if not inside:
            raise ValueError(f"{outer}: holds no .nupkg")
        out += [(f"{Path(outer).name}!{inner}", blob) for inner, blob in sorted(inside.items())]
    return out


def self_test():
    """Run compare() on packages built in memory. Writes nothing."""
    def package(files, stamp):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, text in sorted(files.items()):
                archive.writestr(zipfile.ZipInfo(name, (2026, 12, 9, 0, 0, 0)), text)
            archive.writestr(zipfile.ZipInfo(f"package/services/metadata/core-properties/{stamp}.psmdcp", (2026, 12, 9, 0, 0, 0)), stamp)
            archive.writestr(zipfile.ZipInfo("[Content_Types].xml", (2026, 12, 9, 0, 0, 0)), "<Types/>")
            archive.writestr(zipfile.ZipInfo("_rels/.rels", (2026, 12, 9, 0, 0, 0)), f"<Relationships id='{stamp}'/>")
        return buffer.getvalue()

    payload = {"GodotSharp.nuspec": "<package/>", "lib/net11.0/GodotSharp.dll": "assembly", "lib/net11.0/GodotSharp.xml": "<doc/>"}
    cold = package(payload, "feed-pack")
    listed = parse_receipt("cold receipt", f"source: root {'a' * 40} engine {'b' * 40} gde {'c' * 40}\n{digest(cold)}  /work/feed/x.nupkg\nresult: OK\n")
    unlisted = dict(listed, hashes=set())
    changed = dict(payload, **{"lib/net11.0/GodotSharp.dll": "another assembly"})
    added = dict(payload, **{"lib/net11.0/Extra.dll": "extra"})
    removed = {k: v for k, v in payload.items() if not k.endswith(".xml")}
    cases = [
        ("the cold package itself", cold, cold, listed, True),
        ("a repack with the same payload and new metadata members", package(payload, "bundle-pack"), cold, listed, True),
        ("a repack with a changed DLL", package(changed, "bundle-pack"), cold, listed, False),
        ("a repack with an added file", package(added, "bundle-pack"), cold, listed, False),
        ("a repack with a file missing", package(removed, "bundle-pack"), cold, listed, False),
        ("a cold package whose hash is not in the receipt", package(payload, "bundle-pack"), cold, unlisted, False),
        ("the cold package itself, its hash not in the receipt", cold, cold, unlisted, False),
        ("no cold package of that name", package(payload, "bundle-pack"), None, listed, False),
        ("a shipped file that is not a zip", b"not a zip", cold, listed, False),
    ]
    wrong = 0
    for label, shipped, cold_blob, receipt, want in cases:
        passed, _lines = compare("shipped.nupkg", shipped, "cold.nupkg", cold_blob, receipt)
        good = passed == want
        wrong += not good
        print(f"{'ok  ' if good else 'BAD '} self-test, {label}: {'passes' if passed else 'fails'}, expected to {'pass' if want else 'fail'}")
    passed, lines = compare("shipped.nupkg", package(payload, "bundle-pack"), "cold.nupkg", cold, listed)
    named = sum("not compared (package metadata)" in line for line in lines)
    good = passed and named == 4   # two .psmdcp names (one per side), [Content_Types].xml, _rels/.rels
    wrong += not good
    print(f"{'ok  ' if good else 'BAD '} self-test, the metadata members are printed: {named} lines, expected 4")
    try:
        parse_receipt("failed", f"source: root {'a' * 40} engine {'b' * 40} gde {'c' * 40}\nresult: FAILED\n")
        wrong += 1
        print("BAD  self-test, a receipt without 'result: OK' was accepted")
    except ValueError:
        print("ok   self-test, a receipt without 'result: OK' is refused")
    print("SELF-TEST OK" if not wrong else f"SELF-TEST FAILED: {wrong} cases")
    return 1 if wrong else 0


def main():
    if "--self-test" in sys.argv[1:]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cold-receipt", type=Path, required=True)
    parser.add_argument("--cold-feed", type=Path, required=True)
    parser.add_argument("--shipped", action="append", default=[], metavar="PACKAGE | ARCHIVE!MEMBER")
    parser.add_argument("--all-in", action="append", default=[], metavar="ARCHIVE")
    args = parser.parse_args()
    try:
        receipt = parse_receipt(args.cold_receipt.name, args.cold_receipt.read_text(encoding="utf-8", errors="replace"))
        if not args.cold_feed.is_dir():
            raise ValueError(f"{args.cold_feed}: not a folder")
        shipped = collect(args.shipped, args.all_in)
        if not shipped:
            raise ValueError("no shipped package named: give --shipped or --all-in")
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(f"STOP: {error}")
        return 2
    print(f"cold receipt {receipt['label']}: root {receipt['source'][0][:12]} engine {receipt['source'][1][:12]}, {len(receipt['hashes'])} hashes")
    print(f"cold feed {args.cold_feed}")
    failed = 0
    for shown, blob in shipped:
        cold_name = shown.rsplit("!", 1)[-1].rsplit("/", 1)[-1]
        cold_path = args.cold_feed / cold_name
        cold = cold_path.read_bytes() if cold_path.is_file() else None
        passed, lines = compare(shown, blob, cold_name, cold, receipt)
        failed += not passed
        print("\n".join(lines))
    print(f"NUPKG PAYLOAD OK: {len(shipped)} packages" if not failed else f"NUPKG PAYLOAD FAILED: {failed} of {len(shipped)} packages")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
