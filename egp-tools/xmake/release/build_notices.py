#!/usr/bin/env python3
"""Build EGP-0.1.0-THIRD-PARTY-NOTICES.txt from the staged public assets and source checkouts.

Usage: build_notices.py <assets_dir> <engine_checkout> <root_checkout> <out.txt> <editor-tooling-licenses.json> <upstream-licenses.json>
upstream-licenses.json pins, by sha256, the license file fetched from each tooling package's upstream
repository for packages whose nupkg ships no license text (files beside it in upstream-licenses/).
Addon content comes from the staged public addon zips (their own notices and license files),
so the release notices cannot drift from what ships.
License texts are compared between the addon zips with CRLF folded to LF and nothing else changed;
the output is written with LF line endings.
"""
import base64, hashlib, json, re, sys, zipfile
from pathlib import Path

assets, engine, root, out, tooling, upstream = map(Path, sys.argv[1:7])
RULE = "=" * 78
LGPL = "e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118"
GPL = "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"
OWNER = "Distributed as separate, replaceable assemblies; approved for public distribution by the EGP project owner on 2026-12-09."
ZIPS = ["EGP-0.1.0-addons-windows-x86_64-release.zip", "EGP-0.1.0-addons-windows-x86_64-debug.zip",
        "EGP-0.1.0-addons-linux-x86_64-release.zip", "EGP-0.1.0-addons-linux-x86_64-debug.zip"]
K4OS = "ef5a021fc2ae3658f4ad8d2526c87fb2cf394285f47abfb784cf73a27ffd9522"
# Testing only (dry_run.py): a seventh argument names a JSON file {"LGPL": sha256, "GPL": sha256, "K4OS": sha256}
# that replaces the three pins, so made-up license files can be used. The output then says so in its first line.
TEST_PINS = len(sys.argv) > 7
if TEST_PINS:
    _pins = json.loads(Path(sys.argv[7]).read_text())
    LGPL, GPL, K4OS = _pins["LGPL"], _pins["GPL"], _pins["K4OS"]
    print("TEST PINS IN USE: the output is not a release file")
LICENSE_FILE = re.compile(r"(^LICENSES/|/licenses/|/managed/[^/]*(LICENSE|NOTICE)[^/]*$)", re.I)


def section(title, body):
    return f"{RULE}\n{title}\n{RULE}\n\n{body.strip()}\n\n"


def text(blob):
    return blob.decode("utf-8", "replace").replace("\r\n", "\n")


parts = [("NOT A RELEASE FILE: built with test pins by a dry run.\n\n" if TEST_PINS else "") +
         "EGP 0.1.0 third-party notices\n\n"
         "This file covers the EGP 0.1.0 release assets: the editors, the export templates, the SDK\n"
         "NuGet packages and the addon packages.\n\n"]
parts.append(section("Enhanced Godot Project (integration repository) - MIT", text((root / "LICENSE").read_bytes())))
parts.append(section("Godot Engine - MIT (editor, export templates, GodotSharp)", text((engine / "LICENSE.txt").read_bytes())))
parts.append(section("Godot Engine third-party components (COPYRIGHT.txt)", text((engine / "COPYRIGHT.txt").read_bytes())))

# Editor C# tooling: third-party NuGet packages whose assemblies ship in GodotSharp/Tools.
# The json holds what each exact nupkg in the build's package cache declares and packages
# (identical on the Windows and Linux builds); nothing here is written from memory.
tools = json.loads(tooling.read_text())
pins = json.loads(upstream.read_text())
rows, texts, seen, fetched, fetched_from = [], [], {}, {}, {}
for key in sorted(tools):
    e = tools[key]
    if not e.get("license") or e.get("license_type") != "expression":
        sys.exit(f"{key}: no SPDX license expression in the nuspec")
    packaged = sorted(e["files"]) or ["(none)"]
    rows.append(f"- {e['id']} {e['version']}\n    nupkg sha256: {e['nupkg_sha256']}\n    License (nuspec SPDX expression): {e['license']}\n"
                f"    Authors: {e['authors']}\n    Copyright: {e['copyright'] or '(not declared in the nuspec)'}\n"
                f"    Project: {e['projectUrl'] or '(not declared in the nuspec)'}\n    License/notice files in the package: {', '.join(packaged)}")
    has_license_text = any(re.search(r"licen[cs]e", name, re.I) for name in e["files"])
    if not has_license_text:
        pin = pins.get(key) or sys.exit(f"{key}: no license text in the package and no pinned upstream license")
        blob = (upstream.parent / pin["file"]).read_bytes()
        if hashlib.sha256(blob).hexdigest() != pin["sha256"]:
            sys.exit(f"{key}: upstream license file differs from its pin")
        rows[-1] += (f"\n    License text: {pin['repository']} at commit {pin['commit']}, file {pin['path']} (sha256 {pin['sha256']})"
                     + (f"\n    Note: {pin['note']}" if pin.get("note") else ""))
        fetched[pin["sha256"]] = (pin, blob); fetched_from.setdefault(pin["sha256"], []).append(f"{e['id']} {e['version']}")
    for name, b64 in sorted(e["files"].items()):
        blob = base64.b64decode(b64); digest = hashlib.sha256(blob).hexdigest()
        if digest in seen:
            seen[digest].append(f"{e['id']} {e['version']}"); continue
        seen[digest] = [f"{e['id']} {e['version']}"]; texts.append((name, digest, blob))
intro = ("The editor packages include these third-party NuGet packages' assemblies under GodotSharp/Tools.\n"
         "Each entry states what the exact package declares. Where a package ships no license text file,\n"
         "the license file from its upstream repository is reproduced below, identified by commit and sha256.\n\n")
parts.append(section("Editor C# tooling (GodotSharp/Tools) - third-party .NET packages", intro + "\n\n".join(rows)))
for name, digest, blob in texts:
    parts.append(section(f"Packaged file: {name} (from {', '.join(seen[digest])}; sha256 {digest})", text(blob)))
for digest, (pin, blob) in sorted(fetched.items(), key=lambda item: fetched_from[item[0]]):
    parts.append(section(f"Upstream license file: {pin['repository']} {pin['path']} at {pin['commit']} "
                         f"(for {', '.join(fetched_from[digest])}; sha256 {digest})", text(blob)))

# Addon notices: both platforms carry the same set; the Windows release zip is read first.
# License texts are compared with CRLF folded to LF and nothing else changed (no trimming, no case
# folding): the Windows build installs some of them with CRLF, the Linux build with LF
# (Coordinator ruling 2026-12-10). `members` holds the folded bytes by their sha256, `raw` the
# sha256 of the bytes as shipped.
members, notices, raw = {}, {}, {}
for name in ZIPS:
    with zipfile.ZipFile(assets / name) as z:
        notices[name] = text(z.read("THIRD-PARTY-NOTICES.md"))
        if OWNER not in notices[name] or "LGPL-3.0-only" not in notices[name]:
            sys.exit(f"{name}: per-zip notices lack the Friflo.Json entry or the owner approval sentence")
        for inner in z.namelist():
            if LICENSE_FILE.search(inner) and not inner.endswith("/"):
                blob = z.read(inner)
                folded = blob.replace(b"\r\n", b"\n")
                members.setdefault(inner, {})[hashlib.sha256(folded).hexdigest()] = folded
                raw.setdefault(inner, set()).add(hashlib.sha256(blob).hexdigest())
for inner, variants in members.items():
    if len(variants) != 1:
        sys.exit(f"{inner}: differs between addon zips by more than line endings")
endings = sorted(inner for inner in members if len(raw[inner]) > 1)
for inner in endings:
    print(f"line endings only: {inner} differs between addon zips by CRLF/LF; compared and written with LF")


def pinned(inner, want):
    """True when the file is the pinned text, either as shipped in some zip or with CRLF folded to LF."""
    return want in raw[inner] or want in members[inner]


for inner, want in (("LICENSES/LGPL-3.0.txt", LGPL), ("LICENSES/GPL-3.0.txt", GPL)):
    if not pinned(inner, want):
        sys.exit(f"{inner}: sha256 is not the pinned gnu.org text")
# Completeness (added on the Windows PC, 2026-12-09): each of the eight addons must bring the license
# files listed here, the K4os text must be the pinned upstream file, and the LGPL entries must name
# where the source is. A missing file stops the build of the notices instead of leaving a gap.
REQUIRED = {
    "gde_box2d": ["licenses/box2d-LICENSE"],
    "gde_box3d": ["licenses/box3d-LICENSE"],
    "gde_fastnoise2": ["licenses/FastNoise2-LICENSE.txt", "licenses/FastSIMD-LICENSE.txt"],
    "gde_friflo_ecs": ["managed/Friflo.Engine.ECS.LICENSE.txt", "managed/NOTICE.txt"],
    "gde_glaze": ["licenses/glaze-LICENSE.txt"],
    "gde_limboai": ["licenses/limboai-LICENSE.md"],
    "gde_litenet": ["licenses/LiteNetLib.txt", "licenses/LiteEntitySystem.txt", "licenses/LiteEntitySystem.NOTICE.txt",
                    "licenses/K4os.Compression.LZ4-LICENSE.txt"],
    "gde_opus": ["licenses/opus-COPYING", "licenses/opus-LICENSE_PLEASE_READ.txt"],
}
# Every native addon links godot-cpp (EGP-CPP) statically; the GDE build installs its license beside each one.
for addon in REQUIRED:
    REQUIRED[addon] = REQUIRED[addon] + ["licenses/godot-cpp-LICENSE.md"]
absent = []
for zip_name in ZIPS:
    with zipfile.ZipFile(assets / zip_name) as z:
        present = set(z.namelist())
    absent += [f"{zip_name}: addons/{addon}/{name}" for addon, names in sorted(REQUIRED.items()) for name in names
               if f"addons/{addon}/{name}" not in present]
if absent:
    sys.exit(f"addon zips lack license files: {absent}")
if not pinned("addons/gde_litenet/licenses/K4os.Compression.LZ4-LICENSE.txt", K4OS):
    sys.exit("K4os.Compression.LZ4-LICENSE.txt is not the pinned upstream text")
body = notices[ZIPS[0]]
for needle in ("https://github.com/friflo/Friflo.Json.Fliox", "https://www.nuget.org/packages/Friflo.Json.Fliox/",
               "LICENSES/LGPL-3.0.txt", "LICENSES/GPL-3.0.txt"):
    if needle not in body:
        sys.exit(f"addon notices do not name the LGPL source or license text: {needle}")
body = re.sub(r"^# Third-party notices\n+EGP 0\.1\.0 addons \([^)]*\)\.", "The addon packages (Windows and Linux, debug and release).", body)
for needle in ("Friflo.Engine.ECS", "Friflo.Json.Burst", "Friflo.Json.Fliox.Annotation", "K4os.Compression.LZ4", "LiteNetLib", "LiteEntitySystem", OWNER):
    if needle not in body:
        sys.exit(f"addon notices lack {needle}")
parts.append(section("EGP addon packages - third-party components", body))
for inner in sorted(members, key=lambda s: (not s.startswith("addons/"), s.lower())):
    (blob,) = members[inner].values()
    parts.append(section(f"License text: {inner}", text(blob)))

out.write_bytes("".join(parts).replace("\r\n", "\n").encode("utf-8"))
print(f"{out.name}: {out.stat().st_size} bytes, {len(members)} license files ({len(endings)} differed only by line endings), "
      f"sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")
