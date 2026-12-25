#!/usr/bin/env python3
"""Check addon zips against their manifests and the expected contents. Read-only; standard library only.

    check_addon_zip.py --expected addon-zip-contents.json ZIP [ZIP ...]

Each ZIP has its manifest beside it, ZIP.manifest.json, written by package_addons.py. There is one zip per
platform and it holds both build modes. The expected contents file is
egp-validation/tests/expected/addon-zip-contents.json: "files" is the expected path list with the
placeholders <plat> and <native:MODULE:MODE>, "native_name" gives the real library name per platform, and
"differs_by_platform" lists the path patterns whose bytes may differ between the two zips. "symbols" lists
the symbol files (literal paths) that ship only in the zips of the platforms in "only_in"; with
"must_match_codeview" each template_debug DLL of such a zip must name its listed PDB in its CodeView (RSDS)
debug record.

One line per result:
  a  per zip: the zip's files equal its manifest by path, size and sha256;
  b  per zip: the manifest's paths equal the expected list for its platform, plus the symbol files where the
     platform is in "symbols"."only_in"; a symbol file in any other zip is named as such;
  d  per zip: each descriptor has exactly two [libraries] lines, <platform>.debug.x86_64 and
     <platform>.release.x86_64, each naming its own native of that mode, both in the zip and not the same
     bytes; each addon with a native carries the godot-cpp licence text; no build receipt or provenance
     file; no symbol file (.pdb, .debug, .dbg) but the listed ones; where symbols ship, each template_debug
     DLL's CodeView record must name its listed PDB (one line per DLL); no C# source with a CR byte; each
     assembly in "built_per_mode" is built in the configuration it is listed under (one line per assembly,
     read from its DebuggableAttribute), so a Debug assembly cannot pass as the release one;
  c  the Linux manifest against the Windows one: every path not in "differs_by_platform" has one sha256.
     Symbol files exist in one zip only and are not compared.
A release has two zips, so seven results: two each of a, b and d, and one c. A pair whose zips were not both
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
SYMBOL_SUFFIXES = (".pdb", ".debug", ".dbg")
SHOWN = 20  # lines of detail printed per result; the rest is counted
DEBUGGING_MODES = {0x107: "Debug", 0x2: "Release"}  # DebuggableAttribute values that name a build configuration


def real_path(pattern, expected, platform):
    """An expected path with its placeholders filled in for one platform."""
    path = pattern.replace("<plat>", platform)
    start = path.find("<native:")
    if start >= 0:
        end = path.index(">", start)
        module, mode = path[start + len("<native:"):end].split(":")
        path = path[:start] + native_name(expected, platform, module, mode) + path[end + 1:]
    return path


def native_name(expected, platform, module, mode):
    return expected["native_name"][platform].replace("<mod>", module).replace("<mode>", mode)


def symbol_files(expected, platform):
    """The symbol files the zip of this platform must hold; empty for the other."""
    symbols = expected.get("symbols") or {}
    return list(symbols.get("files", [])) if platform in symbols.get("only_in", []) else []


def codeview_pdb(data):
    """The PDB path a PE image's CodeView (RSDS) debug record names, or a reason it names none."""
    import struct
    try:
        if data[:2] != b"MZ":
            return None, "not a PE image"
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            return None, "not a PE image"
        sections, optional_size = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
        optional = pe + 24
        magic = struct.unpack_from("<H", data, optional)[0]
        directories = optional + {0x20B: 112, 0x10B: 96}.get(magic, -1)
        if directories < optional:
            return None, f"unknown optional header magic {magic:#x}"
        rva, size = struct.unpack_from("<II", data, directories + 6 * 8)
        if not rva or not size:
            return None, "no debug directory"
        table = optional + optional_size
        offset = None
        for i in range(sections):
            virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from("<IIII", data, table + 40 * i + 8)
            if virtual_address <= rva < virtual_address + max(virtual_size, raw_size):
                offset = raw_pointer + rva - virtual_address
                break
        if offset is None:
            return None, "debug directory is in no section"
        for entry in range(size // 28):
            kind, _, _, pointer = struct.unpack_from("<IIII", data, offset + 28 * entry + 12)
            if kind == 2 and data[pointer:pointer + 4] == b"RSDS":
                end = data.index(b"\0", pointer + 24)
                return data[pointer + 24:end].decode("utf-8", "replace"), None
        return None, "no CodeView RSDS record"
    except (struct.error, ValueError) as error:
        return None, f"unreadable PE image ({error})"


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
    platform = listing["platform"]
    wanted = {real_path(pattern, expected, platform): pattern for pattern in expected["files"]}
    base_count = len(wanted)
    symbols = symbol_files(expected, platform)
    wanted.update({name: name for name in symbols})
    every_symbol = set((expected.get("symbols") or {}).get("files", []))
    recorded = {f["path"]: f["sha256"] for f in listing["files"]}
    details = [f"missing: {name}" for name in sorted(set(wanted) - set(recorded))]
    for name in sorted(set(recorded) - set(wanted)):
        if name.lower().endswith(SYMBOL_SUFFIXES):
            where = ", ".join((expected.get("symbols") or {}).get("only_in", [])) or "no"
            details.append(f"extra: {name} (symbol file; symbols ship only in the {where} zip)")
        else:
            details.append(f"extra: {name}")
    if base_count != expected["files_per_zip"] or len(symbols) != len(set(symbols)) or (set(symbols) - every_symbol):
        details.append(f"expected file is inconsistent: {base_count} paths listed, files_per_zip {expected['files_per_zip']}")
    for mode in MODES:
        found = sum(1 for pattern in expected["files"] if "<native:" in pattern and f":{mode}>" in pattern
                    and real_path(pattern, expected, platform) in recorded)
        if found != expected["natives_per_mode"]:
            details.append(f"{mode} natives: {found} of {expected['natives_per_mode']}")
    shown = f"{len(wanted)} expected ({platform}" + (f", {base_count} + {len(symbols)} symbol files)" if symbols else ")")
    ok = report(not details, "b", zip_path.name, f"{len(recorded)} paths, {shown}", details)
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


def check_descriptor(archive, name, names, platform, expected):
    """One line per mode, each naming that mode's own native, which is in the zip and differs from the other."""
    addon, keys, inside, details = name.split("/")[1], [], False, []
    for line in archive.read(name).decode("utf-8", "replace").splitlines():
        line = line.strip()
        if line.startswith("["):
            inside = line == "[libraries]"
        elif inside and line and not line.startswith((";", "#")):
            keys.append(line)
    if len(keys) != len(MODES):
        details.append(f"descriptor: {name} has {len(keys)} lines under [libraries], expected {len(MODES)}")
    lines = {key.strip(): target.strip().strip('"') for key, _, target in (line.partition("=") for line in keys)}
    module, digests = addon[len("gde_"):].replace("_", "-"), set()
    for mode in MODES:
        key = f"{platform}.{mode}.x86_64"
        own = f"res://addons/{addon}/bin/{platform}/{native_name(expected, platform, module, mode)}"
        if key not in lines:
            details.append(f"descriptor: {name} has no {key} line")
        elif lines[key] != own:
            details.append(f"descriptor: {name} {key} names {lines[key]}, expected {own}")
        elif own[len("res://"):] not in names:
            details.append(f"descriptor: {name} {key} names a file that is not in the zip")
        else:
            digests.add(hashlib.sha256(archive.read(own[len("res://"):])).hexdigest())
    if not details and len(digests) != len(MODES):
        details.append(f"descriptor: {name} names the same library bytes for debug and release")
    return details


def check_content(zip_path, listing, expected):
    """d: what names and hashes do not show: descriptors, licence copies, dropped files, line endings,
    and the build configuration of each assembly built per mode."""
    platform = listing["platform"]
    details = []
    with zipfile.ZipFile(zip_path) as archive:
        names = sorted(n for n in archive.namelist() if not n.endswith("/"))
        for mode, assemblies in (expected.get("built_per_mode") or {}).items():
            wanted = mode.capitalize()
            for name in assemblies:
                found = built_configuration(archive.read(name)) if name in names else "MISSING"
                ok = found == wanted
                print(f"     d {platform} {name[len('addons/'):]} {found} {'OK' if ok else 'FAIL, expected ' + wanted}")
                if not ok:
                    details.append(f"configuration: {name} is {found}, it must be the {wanted} build")
        descriptors = [n for n in names if n.endswith(".gdextension")]
        licences = set()
        for name in descriptors:
            addon = name.split("/")[1]
            details += check_descriptor(archive, name, names, platform, expected)
            licence = f"addons/{addon}/licenses/godot-cpp-LICENSE.md"
            if licence not in names or not archive.read(licence).strip():
                details.append(f"licence: no godot-cpp licence text at {licence}")
            else:
                licences.add(hashlib.sha256(archive.read(licence).replace(b"\r\n", b"\n")).hexdigest())
        if len(descriptors) != expected["natives_per_mode"]:
            details.append(f"descriptors: {len(descriptors)} of {expected['natives_per_mode']}")
        if len(licences) > 1:
            details.append(f"licence: the godot-cpp licence copies have {len(licences)} different texts")
        symbols = symbol_files(expected, platform)
        if symbols and (expected.get("symbols") or {}).get("must_match_codeview"):
            for name in sorted(n for n in names if n.endswith(".dll") and f"/bin/{platform}/" in n and ".template_debug." in n):
                folder = name.rsplit("/", 1)[0] + "/"
                listed = [s for s in symbols if s.startswith(folder) and "/" not in s[len(folder):]]
                pdb, problem = codeview_pdb(archive.read(name))
                named = pdb.replace("\\", "/").rsplit("/", 1)[-1] if pdb else None
                ok = len(listed) == 1 and named == listed[0].rsplit("/", 1)[-1]
                print(f"     d {platform} {name.rsplit('/', 1)[-1]} codeview {named or problem} "
                      + ("OK" if ok else "FAIL, listed " + (", ".join(s.rsplit('/', 1)[-1] for s in listed) or "no PDB in its folder")))
                if not ok:
                    details.append(f"codeview: {name} names {named or problem}; listed {', '.join(listed) or 'none'}")
        for name in names:
            base = name.rsplit("/", 1)[-1]
            if name in symbols:
                continue
            if base in DROPPED_NAMES or base.lower().endswith(DROPPED_SUFFIXES):
                details.append(f"dropped: {name} must not ship" + (" (symbol file)" if base.lower().endswith(SYMBOL_SUFFIXES) else ""))
            if name.endswith(".cs") and b"\r" in archive.read(name):
                details.append(f"line endings: {name} contains a CR byte")
    return report(not details, "d", zip_path.name, f"{len(descriptors)} descriptors, licence copies, dropped files, C# line endings", details)


def check_pair(label, first, second, hashes, allowed):
    """c: two manifests against each other, apart from the patterns allowed to differ."""
    subject = f"{first} against {second}"
    if first not in hashes or second not in hashes:
        missing = [p for p in (first, second) if p not in hashes]
        return report(False, "c", subject, f"NOT RUN, no zip given for {' and '.join(missing)}", [])
    one, two = hashes[first], hashes[second]
    compared = [p for p in sorted(set(one) & set(two)) if not may_differ(p, allowed)]
    details = [f"differs: {p} {first} {one[p]} {second} {two[p]}" for p in compared if one[p] != two[p]]
    return report(not details, "c", subject, f"{len(compared)} paths must be equal ({label}), {len(details)} differ", details)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--expected", type=Path, required=True, help="addon-zip-contents.json")
    parser.add_argument("zips", type=Path, nargs="+", metavar="ZIP", help="addon zip with ZIP.manifest.json beside it")
    args = parser.parse_args(argv)
    expected = json.loads(args.expected.read_text(encoding="utf-8"))
    if expected.get("schema") != 2:
        print(f"check_addon_zip: {args.expected.name} has schema {expected.get('schema')}, this script reads 2", file=sys.stderr)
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
        key = listing.get("platform")
        if listing.get("schema") != 2 or key not in PLATFORMS or key in hashes:
            results += [report(False, "a", zip_path.name, f"manifest not usable: schema {listing.get('schema')}, {key}"
                               + (", given twice" if key in hashes else ""), []),
                        report(False, "b", zip_path.name, "NOT RUN, manifest not usable", []),
                        report(False, "d", zip_path.name, "NOT RUN, manifest not usable", [])]
            continue
        results.append(check_zip(zip_path, listing))
        ok, hashes[key] = check_names(zip_path, listing, expected)
        results.append(ok)
        results.append(check_content(zip_path, listing, expected))
    results.append(check_pair("differs_by_platform", "linux", "windows", hashes, expected["differs_by_platform"]))
    print(f"ADDON ZIP CHECK: {sum(results)} of {len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
