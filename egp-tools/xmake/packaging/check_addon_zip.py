#!/usr/bin/env python3
"""Check addon zips against their manifests and the expected contents. Read-only; standard library only.

    check_addon_zip.py --expected addon-zip-contents.json ZIP [ZIP ...]

Each ZIP has its manifest beside it, ZIP.manifest.json, written by package_addons.py. The expected
contents file is egp-validation/tests/expected/addon-zip-contents.json: "files" is the expected path
list with the placeholders <plat> and <native:MODULE>, "native_name" gives the real library name per
platform, and "differs_by_mode" / "differs_by_platform" list the path patterns whose bytes may differ.

One line per result:
  a  per zip: the zip's files equal its manifest by path, size and sha256;
  b  per zip: the manifest's paths equal the expected list for its platform and mode;
  d  per zip: each descriptor has exactly one [libraries] line, for the zip's platform and mode,
     naming its own native; each addon with a native carries the godot-cpp licence text; no build
     receipt, provenance or symbol file; no C# source with a CR byte; each assembly in "built_per_mode"
     is built in the configuration named for the zip's mode (one line per assembly, read from its
     DebuggableAttribute), so a Debug assembly in a release zip cannot pass;
  c  per pair of manifests: debug against release of one platform, every path not in
     "differs_by_mode" has one sha256; Linux against Windows in one mode, every path not in
     "differs_by_platform" has one sha256.
A release has four zips, so sixteen results: four each of a, b, c and d. A pair whose zips were not both
given is printed as NOT RUN and is not a pass. Every difference is named on its own line, with both
hashes where two files differ. Last line: "ADDON ZIP CHECK: n of m". Exit 0 only when n equals m.
"""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import sys
import zipfile

PLATFORMS = ("linux", "windows")
MODES = ("debug", "release")
DROPPED_NAMES = ("xmake-install-receipt.json", "xmake-shared-receipt.json", "friflo-provenance.json")
DROPPED_SUFFIXES = ("composed-profile.json", ".pdb", ".debug", ".dbg", ".snupkg")
SHOWN = 20  # lines of detail printed per result; the rest is counted
DEBUGGING_MODES = {0x107: "Debug", 0x2: "Release"}  # DebuggableAttribute values that name a build configuration


def real_path(pattern, expected, platform, mode):
    """An expected path with its placeholders filled in for one platform and mode."""
    path = pattern.replace("<plat>", platform)
    start = path.find("<native:")
    if start >= 0:
        end = path.index(">", start)
        native = expected["native_name"][platform].replace("<mod>", path[start + len("<native:"):end]).replace("<mode>", mode)
        path = path[:start] + native + path[end + 1:]
    return path


def may_differ(pattern, patterns):
    return any(fnmatch.fnmatchcase(pattern, candidate) for candidate in patterns)


def report(ok, label, subject, summary, details):
    print(f"{'ok  ' if ok else 'FAIL'} {label} {subject}: {summary}")
    for line in details[:SHOWN]:
        print("       " + line)
    if len(details) > SHOWN:
        print(f"       ... and {len(details) - SHOWN} more")
    return ok


def check_zip(zip_path, listing):
    """a: the zip against its manifest."""
    recorded = {f["path"]: (f["size"], f["sha256"]) for f in listing["files"]}
    details = []
    if listing.get("zip") != zip_path.name:
        details.append(f"manifest names the zip {listing.get('zip')}")
    if len(recorded) != len(listing["files"]):
        details.append("manifest lists a path twice")
    with zipfile.ZipFile(zip_path) as archive:
        names = [n for n in archive.namelist() if not n.endswith("/")]
        if len(set(names)) != len(names):
            details.append("zip holds a path twice")
        for name in sorted(set(names)):
            data = archive.read(name)
            found = (len(data), hashlib.sha256(data).hexdigest())
            if name not in recorded:
                details.append(f"in the zip, not in the manifest: {name}")
            elif recorded[name] != found:
                details.append(f"differs: {name} zip {found[1]} ({found[0]} bytes) manifest {recorded[name][1]} ({recorded[name][0]} bytes)")
    details += [f"in the manifest, not in the zip: {name}" for name in sorted(set(recorded) - set(names))]
    return report(not details, "a", zip_path.name, f"{len(names)} files against the manifest", details)


def check_names(zip_path, listing, expected):
    """b: the manifest's paths against the expected list. Returns (ok, {expected pattern: sha256})."""
    platform, mode = listing["platform"], listing["mode"]
    wanted = {real_path(pattern, expected, platform, mode): pattern for pattern in expected["files"]}
    recorded = {f["path"]: f["sha256"] for f in listing["files"]}
    details = [f"missing: {name}" for name in sorted(set(wanted) - set(recorded))]
    details += [f"extra: {name}" for name in sorted(set(recorded) - set(wanted))]
    if len(wanted) != expected["files_per_zip"]:
        details.append(f"expected file is inconsistent: {len(wanted)} paths listed, files_per_zip {expected['files_per_zip']}")
    natives = sum(1 for pattern in expected["files"] if "<native:" in pattern and real_path(pattern, expected, platform, mode) in recorded)
    if natives != expected["natives_per_zip"]:
        details.append(f"natives: {natives} of {expected['natives_per_zip']}")
    ok = report(not details, "b", zip_path.name, f"{len(recorded)} paths, {len(wanted)} expected ({platform} {mode})", details)
    return ok, {pattern: recorded[name] for name, pattern in wanted.items() if name in recorded}


def built_configuration(data):
    """Debug or Release, read from the assembly's DebuggableAttribute; UNKNOWN unless exactly one of the two occurs.

    The attribute's blob is its length byte 0x08, the prolog 01 00, DebuggingModes as int32 little-endian, and
    00 00 named arguments. 0x107 (DisableOptimizations set) is Debug, 0x2 is Release. Other blobs of the same
    shape exist (Friflo.Engine.ECS has one reading 3), so only these two values count."""
    found, start = set(), 0
    while True:
        at = data.find(b"\x08\x01\x00", start)
        if at < 0 or at + 9 > len(data):
            break
        if data[at + 7:at + 9] == b"\x00\x00":
            value = int.from_bytes(data[at + 3:at + 7], "little")
            if value in DEBUGGING_MODES:
                found.add(DEBUGGING_MODES[value])
        start = at + 1
    return found.pop() if len(found) == 1 else "UNKNOWN"


def check_content(zip_path, listing, expected):
    """d: what names and hashes do not show: descriptors, licence copies, dropped files, line endings,
    and the build configuration of each assembly built per mode."""
    platform, mode = listing["platform"], listing["mode"]
    details = []
    with zipfile.ZipFile(zip_path) as archive:
        names = sorted(n for n in archive.namelist() if not n.endswith("/"))
        per_mode = expected.get("built_per_mode")
        if per_mode:
            wanted = per_mode["configuration"][mode]
            for name in per_mode["assemblies"]:
                found = built_configuration(archive.read(name)) if name in names else "MISSING"
                ok = found == wanted
                print(f"     d {platform} {mode} {name.rsplit('/', 1)[-1]} {found} {'OK' if ok else 'FAIL, expected ' + wanted}")
                if not ok:
                    details.append(f"configuration: {name} is {found}, the {mode} zip needs {wanted}")
        descriptors = [n for n in names if n.endswith(".gdextension")]
        licences = set()
        for name in descriptors:
            addon = name.split("/")[1]
            keys, inside = [], False
            for line in archive.read(name).decode("utf-8", "replace").splitlines():
                line = line.strip()
                if line.startswith("["):
                    inside = line == "[libraries]"
                elif inside and line and not line.startswith((";", "#")):
                    keys.append(line)
            native = expected["native_name"][platform].replace("<mod>", addon[len("gde_"):].replace("_", "-")).replace("<mode>", mode)
            own = f"res://addons/{addon}/bin/{platform}/{native}"
            if len(keys) != 1:
                details.append(f"descriptor: {name} has {len(keys)} lines under [libraries], expected 1")
            else:
                key, _, target = keys[0].partition("=")
                target = target.strip().strip('"')
                if f"{platform}.{mode}." not in key:
                    details.append(f"descriptor: {name} key is {key.strip()}, expected {platform}.{mode}")
                if target != own:
                    details.append(f"descriptor: {name} names {target}, expected {own}")
                elif target[len("res://"):] not in names:
                    details.append(f"descriptor: {name} names a file that is not in the zip")
            licence = f"addons/{addon}/licenses/godot-cpp-LICENSE.md"
            if licence not in names or not archive.read(licence).strip():
                details.append(f"licence: no godot-cpp licence text at {licence}")
            else:
                licences.add(hashlib.sha256(archive.read(licence).replace(b"\r\n", b"\n")).hexdigest())
        if len(descriptors) != expected["natives_per_zip"]:
            details.append(f"descriptors: {len(descriptors)} of {expected['natives_per_zip']}")
        if len(licences) > 1:
            details.append(f"licence: the godot-cpp licence copies have {len(licences)} different texts")
        for name in names:
            base = name.rsplit("/", 1)[-1]
            if base in DROPPED_NAMES or base.lower().endswith(DROPPED_SUFFIXES):
                details.append(f"dropped: {name} must not ship")
            if name.endswith(".cs") and b"\r" in archive.read(name):
                details.append(f"line endings: {name} contains a CR byte")
    return report(not details, "d", zip_path.name, f"{len(descriptors)} descriptors, licence copies, dropped files, C# line endings", details)


def check_pair(label, first, second, hashes, allowed):
    """c: two manifests against each other, apart from the patterns allowed to differ."""
    subject = f"{first[0]} {first[1]} against {second[0]} {second[1]}"
    if first not in hashes or second not in hashes:
        missing = [f"{p} {m}" for p, m in (first, second) if (p, m) not in hashes]
        return report(False, "c", subject, f"NOT RUN, no zip given for {' and '.join(missing)}", [])
    one, two = hashes[first], hashes[second]
    compared = [p for p in sorted(set(one) & set(two)) if not may_differ(p, allowed)]
    details = [f"differs: {p} {first[0]} {first[1]} {one[p]} {second[0]} {second[1]} {two[p]}" for p in compared if one[p] != two[p]]
    return report(not details, "c", subject, f"{len(compared)} paths must be equal ({label}), {len(details)} differ", details)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--expected", type=Path, required=True, help="addon-zip-contents.json")
    parser.add_argument("zips", type=Path, nargs="+", metavar="ZIP", help="addon zip with ZIP.manifest.json beside it")
    args = parser.parse_args(argv)
    expected = json.loads(args.expected.read_text(encoding="utf-8"))
    if expected.get("schema") != 1:
        print(f"check_addon_zip: {args.expected.name} has schema {expected.get('schema')}, this script reads 1", file=sys.stderr)
        return 2
    results, hashes = [], {}
    for zip_path in args.zips:
        listing_path = zip_path.with_name(zip_path.name + ".manifest.json")
        if not zip_path.is_file() or not listing_path.is_file():
            absent = zip_path.name if not zip_path.is_file() else listing_path.name
            results += [report(False, "a", zip_path.name, f"NOT RUN, no file {absent}", []),
                        report(False, "b", zip_path.name, f"NOT RUN, no file {absent}", []),
                        report(False, "d", zip_path.name, f"NOT RUN, no file {absent}", [])]
            continue
        listing = json.loads(listing_path.read_text(encoding="utf-8"))
        key = (listing.get("platform"), listing.get("mode"))
        if listing.get("schema") != 1 or key[0] not in PLATFORMS or key[1] not in MODES or key in hashes:
            results += [report(False, "a", zip_path.name, f"manifest not usable: schema {listing.get('schema')}, {key[0]} {key[1]}"
                               + (", given twice" if key in hashes else ""), []),
                        report(False, "b", zip_path.name, "NOT RUN, manifest not usable", []),
                        report(False, "d", zip_path.name, "NOT RUN, manifest not usable", [])]
            continue
        results.append(check_zip(zip_path, listing))
        ok, hashes[key] = check_names(zip_path, listing, expected)
        results.append(ok)
        results.append(check_content(zip_path, listing, expected))
    for platform in PLATFORMS:
        results.append(check_pair("differs_by_mode", (platform, "debug"), (platform, "release"), hashes, expected["differs_by_mode"]))
    for mode in MODES:
        results.append(check_pair("differs_by_platform", ("linux", mode), ("windows", mode), hashes, expected["differs_by_platform"]))
    print(f"ADDON ZIP CHECK: {sum(results)} of {len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
