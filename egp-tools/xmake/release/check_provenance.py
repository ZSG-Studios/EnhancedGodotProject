#!/usr/bin/env python3
"""Compare the commits recorded in a staged provenance.json with the expected commits. Read-only; stdlib only.

Usage: check_provenance.py <provenance.json> --engine-root <commit> --engine <commit> --addon-gde <commit>
                           [--addon-root <commit>] [--cold-receipt <receipt.txt> ...]
                           [--bundle-receipt <bundle-receipt.json> ...]
                           [--release-root <commit>] [--docs <commit>]
       check_provenance.py --self-test

provenance.json is what `stage_build.py combine` writes: per asset, the commits named by the build
receipt the asset was bound to. stage_build.py checks the receipts against each other; this script
checks them against commits given from outside (the commits of record), so that nobody has to compare
them by eye. An expected commit is a full hash or a short one (7 or more hex digits); a short one
matches when the recorded hash starts with it.

Rules, one line of output per asset:
- the two editors, the two SDK packages and the export templates (per platform) must name
  --engine as their engine commit and --engine-root as their root commit;
- the four addon zips must name --addon-gde as their GDE commit and --engine as their engine commit
  (and --addon-root as their root commit, when given);
- an asset with no commits recorded is a failure; an expected asset that is absent is a failure; so is
  an asset this script does not know.

When the addons were rebuilt after the engine build, stage_build.py is given the rebuild's receipts,
which name a later root commit for everything. An engine-side asset whose recorded root is not
--engine-root is then accepted only on proof: every binary hash provenance.json records for it (the
editor binaries, the SDK packages, the receipt-bound templates) must be a hash listed in a
--cold-receipt whose own source line names --engine-root and --engine and which says "result: OK".
Such a line ends "ok (same bytes as <receipt>)". Without that proof the line is a MISMATCH.

The cold receipts list the feed copies of the SDK packages. Where the release ships the copy from
the editor bundle instead (same entries, other container bytes), give that cold build's
bundle-receipt.json as --bundle-receipt: a package is then also accepted when a bundle receipt lists
it under GodotSharp/Tools/nupkgs with the recorded hash, and that bundle receipt's editor_sha256 is
a hash the same cold receipt lists. A bundle receipt whose editor no cold receipt lists proves nothing.
The sha256 of each bundle-receipt.json file is printed. This script cannot know whether that file was
changed after the cold build: whoever runs the release compares the printed hash with the one recorded
for the file at the end of the cold build.

--sdk-packages-by-payload: an SDK asset whose package hashes are proved by neither of the above is
still reported ok when its engine commit matches, with a note that its bytes are not proved here.
Use it only together with check_nupkg_payload.py, which compares each shipped package member by
member with the cold feed package the cold receipt lists.

--release-root and --docs are not recorded in provenance.json (no asset is built from them). They are
checked for form and printed, so that the output names the full set of expected commits.

Exit 0 only if every line is ok. Writes nothing.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

RELEASE = "EGP-0.1.0"
PLATFORMS = ("linux", "windows")
EDITORS = {f"{RELEASE}-editor-linux-x86_64.tar.xz": "linux", f"{RELEASE}-editor-windows-x86_64.zip": "windows"}
SDKS = {f"{RELEASE}-sdk-nuget-{plat}-x86_64.zip": plat for plat in PLATFORMS}
ADDONS = {f"{RELEASE}-addons-{plat}-x86_64-{mode}.zip": plat for plat in PLATFORMS for mode in ("release", "debug")}
TEMPLATES = f"{RELEASE}-export-templates.tpz"
HEX = re.compile(r"^[0-9a-f]{7,40}$")
FULL = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_LINE = re.compile(r"^source: root ([0-9a-f]{40}) engine ([0-9a-f]{40}) gde ([0-9a-f]{40})\s*$")
HASH_LINE = re.compile(r"^([0-9a-f]{64})\s+\S")


def same(expected, found):
    return isinstance(found, str) and bool(FULL.match(found)) and found.startswith(expected)


def short(value):
    return value[:12] if isinstance(value, str) and value else "none"


def parse_receipt(label, text):
    """Return dict(label, root, engine, hashes) for a build receipt's text, or raise ValueError."""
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
    if source is None:
        raise ValueError(f"{label}: no source line")
    if not ok:
        raise ValueError(f"{label}: does not say 'result: OK'")
    return dict(label=label, root=source[0], engine=source[1], hashes=hashes)


def bound_hashes(name, row, plat=None):
    """The binary hashes provenance.json records for an engine-side asset (for one platform of the templates)."""
    if name in EDITORS:
        found = [row.get("editor_sha256"), row.get("native_editor_sha256")]
    elif name in SDKS:
        found = list((row.get("members") or {}).values())
    else:
        prefix = "linux_" if plat == "linux" else "windows_"
        found = [member.get("sha256") for arc, member in sorted((row.get("members") or {}).items())
                 if arc.startswith(prefix) and isinstance(member, dict) and member.get("in_receipt")]
    return found


def parse_bundle_receipt(label, text):
    """Return dict(label, editor, packages={file name: sha256}) for a bundle-receipt.json text, or raise ValueError."""
    record = json.loads(text)
    editor = record.get("editor_sha256") if isinstance(record, dict) else None
    if not isinstance(editor, str) or not SHA256.match(editor):
        raise ValueError(f"{label}: no editor_sha256")
    packages = {}
    for row in record.get("artifacts") or []:
        path, digest = str(row.get("path", "")), row.get("sha256")
        if "/nupkgs/" in path and path.endswith(".nupkg") and isinstance(digest, str) and SHA256.match(digest):
            packages[path.rsplit("/", 1)[1]] = digest
    return dict(label=label, editor=editor, packages=packages)


def proof(name, row, plat, expected, cold, bundles=()):
    """Return (description, None) when one cold receipt for the expected commits accounts for every bound hash, else (None, why).

    An SDK package may also be accounted for by a bundle receipt of the same cold build: one whose
    editor_sha256 that cold receipt lists, and which lists the package under GodotSharp/Tools/nupkgs
    with the recorded hash.
    """
    hashes = bound_hashes(name, row, plat)
    if not hashes or not all(isinstance(h, str) and SHA256.match(h) for h in hashes):
        return None, "no binary hashes recorded to prove it with"
    usable = [r for r in cold if same(expected["engine_root"], r["root"]) and same(expected["engine"], r["engine"])]
    if not usable:
        return None, "no --cold-receipt names the expected root and engine"
    members = (row.get("members") or {}) if name in SDKS else {}
    for receipt in usable:
        via_bundle, missing = [], 0
        for member, digest in (sorted(members.items()) if members else [(None, h) for h in hashes]):
            if digest in receipt["hashes"]:
                continue
            found = [b for b in bundles if member and b["editor"] in receipt["hashes"] and b["packages"].get(member) == digest]
            if found:
                via_bundle.append(found[0]["label"])
            else:
                missing += 1
        if not missing:
            if via_bundle:
                return f"{receipt['label']}; {len(via_bundle)} of {len(members)} packages by that build's {via_bundle[0]}", None
            return receipt["label"], None
    return None, f"{len(hashes)} recorded binary hashes are not all accounted for by one cold receipt for the expected commits"


def check(record, expected, cold=(), bundles=()):
    """Return (lines, failures). `lines` is the report, one line per asset; `failures` counts lines that are not ok."""
    lines, failures = [], 0

    def report(good, name, found, note):
        nonlocal failures
        failures += not good
        lines.append(f"{'ok      ' if good else 'MISMATCH'} {name}: {found}{'; ' + note if note else ''}")

    assets = record.get("assets") if isinstance(record, dict) else None
    if not isinstance(assets, dict):
        return ["MISMATCH provenance.json has no 'assets' table"], 1

    def engine_side(label, name, row, source, plat):
        if not isinstance(source, dict) or not source.get("root") or not source.get("engine"):
            report(False, label, "no commits recorded", "")
            return
        found = f"root {short(source.get('root'))} engine {short(source.get('engine'))}"
        if not same(expected["engine"], source["engine"]):
            report(False, label, found, f"expected engine {expected['engine']}")
        elif same(expected["engine_root"], source["root"]):
            report(True, label, found, "")
        else:
            receipt, why = proof(name, row, plat, expected, cold, bundles)
            if receipt:
                report(True, label, found, f"root is not {expected['engine_root']}: ok (same bytes as {receipt})")
            elif name in SDKS and expected.get("sdk_by_payload"):
                report(True, label, found, f"root is not {expected['engine_root']}; package bytes are NOT proved here ({why}): "
                                           "ok only together with check_nupkg_payload.py on this asset")
            else:
                report(False, label, found, f"expected root {expected['engine_root']}; {why}")

    for name in sorted({**EDITORS, **SDKS}):
        row = assets.get(name)
        if not isinstance(row, dict):
            report(False, name, "not in provenance.json", "")
            continue
        plat = EDITORS.get(name) or SDKS.get(name)
        engine_side(name, name, row, row.get("source"), plat)

    row = assets.get(TEMPLATES)
    if not isinstance(row, dict):
        report(False, TEMPLATES, "not in provenance.json", "")
    else:
        sources = row.get("source") if isinstance(row.get("source"), dict) else {}
        for plat in PLATFORMS:
            engine_side(f"{TEMPLATES} ({plat} templates)", TEMPLATES, row, sources.get(plat), plat)
        for plat in sorted(set(sources) - set(PLATFORMS)):
            report(False, f"{TEMPLATES} ({plat})", "unknown platform", "")

    for name in sorted(ADDONS):
        row = assets.get(name)
        if not isinstance(row, dict):
            report(False, name, "not in provenance.json", "")
            continue
        source = row.get("source")
        if not isinstance(source, dict) or not source.get("gde") or not source.get("engine"):
            report(False, name, "no commits recorded", "")
            continue
        found = f"root {short(source.get('root'))} engine {short(source.get('engine'))} gde {short(source.get('gde'))}"
        wrong = []
        if not same(expected["addon_gde"], source["gde"]):
            wrong.append(f"expected gde {expected['addon_gde']}")
        if not same(expected["engine"], source["engine"]):
            wrong.append(f"expected engine {expected['engine']}")
        if expected.get("addon_root") and not same(expected["addon_root"], source.get("root")):
            wrong.append(f"expected root {expected['addon_root']}")
        report(not wrong, name, found, ", ".join(wrong))

    for name in sorted(set(assets) - set(EDITORS) - set(SDKS) - set(ADDONS) - {TEMPLATES}):
        report(False, name, "an asset this check does not know", "")
    return lines, failures


def self_test():
    """Run check() on made-up provenance tables held in memory. Writes nothing."""
    root, engine, gde, later = "a" * 40, "b" * 40, "c" * 40, "d" * 40
    expected = dict(engine_root=root[:9], engine=engine, addon_gde=gde[:7], addon_root=None)

    def table(engine_root=root, addon_root=later):
        side = dict(root=engine_root, engine=engine, gde="e" * 40)
        assets = {}
        for index, name in enumerate(sorted(EDITORS)):
            assets[name] = dict(editor_sha256=f"{index}1" * 32, native_editor_sha256=f"{index}2" * 32, source=dict(side))
        for index, name in enumerate(sorted(SDKS)):
            assets[name] = dict(members={"GodotSharp.4.8.0.nupkg": f"{index}3" * 32}, source=dict(side))
        assets[TEMPLATES] = dict(members={"linux_release.x86_64": dict(sha256="04" * 32, in_receipt=True),
                                          "windows_release_x86_64.exe": dict(sha256="14" * 32, in_receipt=True),
                                          "windows_release_x86_64_console.exe": dict(sha256="24" * 32, in_receipt=False)},
                                 source={plat: dict(side) for plat in PLATFORMS})
        for name in ADDONS:
            assets[name] = dict(source=dict(root=addon_root, engine=engine, gde=gde))
        return dict(schema=1, assets=assets)

    def receipt(label, source_root, hashes, result="result: OK"):
        text = "\n".join([f"source: root {source_root} engine {engine} gde {'e' * 40}"]
                         + [f"{h}  /work/out/x" for h in hashes] + [result]) + "\n"
        return parse_receipt(label, text)

    everything = ["01" * 32, "02" * 32, "11" * 32, "12" * 32, "03" * 32, "13" * 32, "04" * 32, "14" * 32]
    cases = []
    cases.append(("a correct table", table(), expected, [], 0))
    bad = table()
    bad["assets"][f"{RELEASE}-addons-linux-x86_64-debug.zip"]["source"]["gde"] = "f" * 40
    cases.append(("one addon zip built from another GDE commit", bad, expected, [], 1))
    bad = table()
    bad["assets"][TEMPLATES]["source"]["windows"]["engine"] = "f" * 40
    cases.append(("the Windows templates built from another engine commit", bad, expected, [], 1))
    bad = table()
    del bad["assets"][f"{RELEASE}-sdk-nuget-linux-x86_64.zip"]["source"]
    cases.append(("an SDK package with no commits recorded", bad, expected, [], 1))
    bad = table()
    del bad["assets"][f"{RELEASE}-editor-windows-x86_64.zip"]
    cases.append(("an editor missing from the table", bad, expected, [], 1))
    bad = table()
    bad["assets"]["EGP-0.1.0-extra.zip"] = dict(source=dict(root=root, engine=engine, gde=gde))
    cases.append(("an asset that is not part of the release", bad, expected, [], 1))
    cases.append(("engine-side assets under a later root, no cold receipt", table(engine_root=later), expected, [], 6))
    cases.append(("engine-side assets under a later root, proved by a cold receipt", table(engine_root=later), expected,
                  [receipt("cold", root, everything)], 0))
    cases.append(("the same, but the cold receipt lacks one editor hash", table(engine_root=later), expected,
                  [receipt("cold", root, everything[1:])], 1))
    cases.append(("the same, but the cold receipt is for another root", table(engine_root=later), expected,
                  [receipt("other", "9" * 40, everything)], 6))
    cases.append(("an addon root that is not the expected one", table(), dict(expected, addon_root="9" * 40), [], 4))
    # The addon rebuild put the bundle's copy of an SDK package into the feed: the cold receipt lists other bytes.
    no_linux_sdk = [h for h in everything if h != "03" * 32]
    linux_bundle = parse_bundle_receipt("linux bundle-receipt.json", json.dumps(dict(
        editor_sha256="01" * 32, artifacts=[dict(path="bin/GodotSharp/Tools/nupkgs/GodotSharp.4.8.0.nupkg", sha256="03" * 32),
                                            dict(path="bin/godot", sha256="01" * 32)])))
    other_bundle = dict(linux_bundle, editor="77" * 32)
    wrong_bytes = dict(linux_bundle, packages={"GodotSharp.4.8.0.nupkg": "66" * 32})
    cases.append(("an SDK package that is in the cold bundle receipt, not in the cold receipt", table(engine_root=later), expected,
                  [receipt("cold", root, no_linux_sdk)], 0, [linux_bundle]))
    cases.append(("the same, without the bundle receipt", table(engine_root=later), expected,
                  [receipt("cold", root, no_linux_sdk)], 1, []))
    cases.append(("the same, with a bundle receipt of an editor the cold receipt does not list", table(engine_root=later), expected,
                  [receipt("cold", root, no_linux_sdk)], 1, [other_bundle]))
    cases.append(("the same, with a bundle receipt that lists other bytes for the package", table(engine_root=later), expected,
                  [receipt("cold", root, no_linux_sdk)], 1, [wrong_bytes]))
    cases.append(("the same, without a bundle receipt but with --sdk-packages-by-payload", table(engine_root=later),
                  dict(expected, sdk_by_payload=True), [receipt("cold", root, no_linux_sdk)], 0, []))
    no_linux_editor = [h for h in everything if h != "01" * 32]
    cases.append(("--sdk-packages-by-payload does not excuse an editor", table(engine_root=later),
                  dict(expected, sdk_by_payload=True), [receipt("cold", root, no_linux_editor)], 1, []))
    wrong = 0
    for label, record, want, cold, failures_wanted, *rest in cases:
        _lines, failures = check(record, want, cold, rest[0] if rest else ())
        good = failures == failures_wanted
        wrong += not good
        print(f"{'ok  ' if good else 'BAD '} self-test, {label}: {failures} lines not ok, expected {failures_wanted}")
    try:
        receipt("failed", root, everything, result="result: FAILED")
        wrong += 1
        print("BAD  self-test, a cold receipt without 'result: OK' was accepted")
    except ValueError:
        print("ok   self-test, a cold receipt without 'result: OK' is refused")
    print("SELF-TEST OK" if not wrong else f"SELF-TEST FAILED: {wrong} cases")
    return 1 if wrong else 0


def main():
    if "--self-test" in sys.argv[1:]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("provenance", type=Path)
    parser.add_argument("--engine-root", required=True)
    parser.add_argument("--engine", required=True)
    parser.add_argument("--addon-gde", required=True)
    parser.add_argument("--addon-root")
    parser.add_argument("--cold-receipt", action="append", type=Path, default=[])
    parser.add_argument("--bundle-receipt", action="append", type=Path, default=[])
    parser.add_argument("--sdk-packages-by-payload", action="store_true")
    parser.add_argument("--release-root")
    parser.add_argument("--docs")
    args = parser.parse_args()
    expected = dict(engine_root=args.engine_root, engine=args.engine, addon_gde=args.addon_gde, addon_root=args.addon_root)
    expected["sdk_by_payload"] = args.sdk_packages_by_payload
    for key, value in [(k, v) for k, v in expected.items() if k != "sdk_by_payload"] + [("release_root", args.release_root), ("docs", args.docs)]:
        if value is not None and not HEX.match(value):
            print(f"STOP: --{key.replace('_', '-')} {value!r} is not a commit (7 to 40 lower-case hex digits)")
            return 2
    try:
        record = json.loads(args.provenance.read_text(encoding="utf-8"))
        cold = [parse_receipt(path.name, path.read_text(encoding="utf-8", errors="replace")) for path in args.cold_receipt]
        bundles = []
        for path in args.bundle_receipt:
            blob = path.read_bytes()
            bundle = parse_bundle_receipt(f"{path.parent.name}/{path.name}", blob.decode("utf-8"))
            bundle["file_sha256"] = hashlib.sha256(blob).hexdigest()
            bundles.append(bundle)
    except (OSError, ValueError) as error:
        print(f"STOP: {error}")
        return 2
    print(f"expected: engine binaries root {args.engine_root} engine {args.engine}; addons gde {args.addon_gde}"
          + (f" root {args.addon_root}" if args.addon_root else ""))
    print(f"not recorded in provenance.json, not checked here: release root {args.release_root or 'not given'}, docs {args.docs or 'not given'}")
    for receipt in cold:
        print(f"cold receipt {receipt['label']}: root {short(receipt['root'])} engine {short(receipt['engine'])}, {len(receipt['hashes'])} hashes")
    for bundle in bundles:
        bound = [r["label"] for r in cold if bundle["editor"] in r["hashes"]]
        print(f"bundle receipt {bundle['label']}: file sha256 {bundle['file_sha256']}, editor {short(bundle['editor'])}, {len(bundle['packages'])} packages, "
              + (f"its editor is listed in {bound[0]}" if bound else "its editor is in NO cold receipt (it proves nothing)"))
    lines, failures = check(record, expected, cold, bundles)
    print("\n".join(lines))
    print(f"PROVENANCE OK: {len(lines)} lines" if not failures else f"PROVENANCE MISMATCH: {failures} of {len(lines)} lines")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
