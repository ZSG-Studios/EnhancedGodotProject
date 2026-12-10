#!/usr/bin/env python3
"""Check a staged EGP 0.1.0 release directory against the release plan. Read-only; stdlib only.

Usage: check_stage.py <stage dir> [--expect-natives 8]

The stage must hold exactly the ten assets of the plan plus SHA256SUMS. Checks:
- the file list is exactly the plan's ten names and SHA256SUMS;
- SHA256SUMS has one line per asset, in the `sha256sum` format, and every hash matches the file;
- no asset reaches the 2 GiB GitHub limit;
- each archive opens and holds what the plan says: the editors (editor binary, GodotSharp, the four SDK
  packages, LICENSE.txt and COPYRIGHT.txt at the root; the Windows one also godot.console.exe), the export
  templates (version.txt and six binaries), the SDK zips (the four packages, the same versions as in that
  platform's editor), the addon zips (eight native libraries of the right mode, the eight addons, the two
  bridges and the shared wrapper, THIRD-PARTY-NOTICES.md, LICENSES/LGPL-3.0.txt and GPL-3.0.txt);
- no symbol file (except the native addon PDBs of the Windows debug addon zip, addons/<addon>/bin/windows/*.pdb),
  build receipt or removed addon (GPUI, DuckDB) anywhere;
- the notices file names every component the plan requires.

It does not look for build-host paths (that is stage_assets.py with check_no_host_paths.py) and does
not run anything. Exit 0 and "OK" only when every check passes; otherwise one line per problem, exit 1.
"""
import argparse
import hashlib
import re
import sys
import tarfile
import zipfile
from pathlib import Path

R = "EGP-0.1.0"
EDITOR_WIN, EDITOR_LINUX = f"{R}-editor-windows-x86_64.zip", f"{R}-editor-linux-x86_64.tar.xz"
TEMPLATES, NOTICES = f"{R}-export-templates.tpz", f"{R}-THIRD-PARTY-NOTICES.txt"
SDK = {p: f"{R}-sdk-nuget-{p}-x86_64.zip" for p in ("windows", "linux")}
ADDONS = {(p, m): f"{R}-addons-{p}-x86_64-{m}.zip" for p in ("windows", "linux") for m in ("debug", "release")}
ASSETS = sorted([EDITOR_WIN, EDITOR_LINUX, TEMPLATES, NOTICES, *SDK.values(), *ADDONS.values()])
LIMIT = 2 * 1024**3
SYMBOLS = (".pdb", ".debug", ".dbg", ".snupkg")
# R6: only the Windows debug addon zip ships symbols, each native addon's PDB beside its DLL.
SYMBOL_ZIP = "EGP-0.1.0-addons-windows-x86_64-debug.zip"
SHIPPED_PDB = re.compile(r"^addons/[^/]+/bin/windows/[^/]+\.pdb$", re.I)
RECEIPTS = ("xmake-install-receipt.json", "xmake-shared-receipt.json", "friflo-provenance.json", "composed-profile.json",
            "bundle-receipt.json")
REMOVED = re.compile(r"gpui|duckdb", re.I)
SDK_IDS = ("Godot.NET.Sdk", "Godot.SourceGenerators", "GodotSharp", "GodotSharpEditor")
TEMPLATE_MEMBERS = sorted(["templates/version.txt"] + [f"templates/linux_{m}.x86_64" for m in ("debug", "release")]
                          + [f"templates/windows_{m}_x86_64{c}.exe" for m in ("debug", "release") for c in ("", "_console")])
ADDON_DIRS = ["gde_box2d", "gde_box3d", "gde_boxln-compat", "gde_fastnoise2", "gde_friflo_ecs", "gde_friflo_ln_compat",
              "gde_glaze", "gde_limboai", "gde_litenet", "gde_opus", "gde_shared", "limboai"]
NATIVE_ADDONS = ["box2d", "box3d", "fastnoise2", "friflo-ecs", "glaze", "limboai", "litenet", "opus"]
NATIVE_SUFFIX = {"linux": ".so", "windows": ".dll"}
CPP_LICENSE_DIRS = ["gde_box2d", "gde_box3d", "gde_fastnoise2", "gde_friflo_ecs", "gde_glaze", "gde_limboai", "gde_litenet", "gde_opus"]
NOTICE_NEEDLES = ["Godot Engine", "AccessKit", "Chromium", "Box2D", "Box3D", "FastNoise2", "FastSIMD", "Glaze", "LimboAI", "Opus",
                  "LiteNetLib", "LiteEntitySystem", "K4os.Compression.LZ4", "Friflo.Engine.ECS", "Friflo.Json.Burst",
                  "Friflo.Json.Fliox", "LGPL-3.0-only", "GNU LESSER GENERAL PUBLIC LICENSE", "GNU GENERAL PUBLIC LICENSE",
                  "approved for public distribution by the EGP project owner", "https://github.com/friflo/Friflo.Json.Fliox",
                  "godot-cpp", "Newtonsoft.Json", "JetBrains.Rider.PathLocator", "Microsoft.CodeAnalysis.CSharp",
                  "Microsoft.Build.Locator", "NuGet.Frameworks"]
errors = []


def bad(message):
    errors.append(message)


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def common(asset, names):
    for name in names:
        low = name.lower()
        if low.endswith(SYMBOLS) and not (asset == SYMBOL_ZIP and SHIPPED_PDB.match(name)):
            bad(f"{asset}: symbol file {name}")
        if name.endswith(RECEIPTS):
            bad(f"{asset}: build receipt {name}")
        if REMOVED.search(name):
            bad(f"{asset}: removed addon content {name}")


def sdk_versions(asset, names):
    """Return {package id: file name} for the four SDK packages among names; report anything missing or extra."""
    found = {}
    for name in names:
        base = name.rsplit("/", 1)[-1]
        for ident in SDK_IDS:
            if re.fullmatch(re.escape(ident) + r"\.\d[^/]*\.nupkg", base):
                found[ident] = base
    for ident in SDK_IDS:
        if ident not in found:
            bad(f"{asset}: SDK package {ident} is missing")
    return found


def check_editor(stage, asset, top, exe, extra):
    path = stage / asset
    if asset.endswith(".zip"):
        with zipfile.ZipFile(path) as archive:
            if archive.testzip():
                bad(f"{asset}: corrupt member")
            names = archive.namelist()
            modes = {}
    else:
        with tarfile.open(path, "r:xz") as archive:
            members = archive.getmembers()
            names = [m.name for m in members]
            modes = {m.name: m.mode for m in members}
    common(asset, names)
    outside = [n for n in names if not n.startswith(top + "/")]
    if outside:
        bad(f"{asset}: members outside {top}/: {outside[:3]}")
    for wanted in [exe, *extra, "LICENSE.txt", "COPYRIGHT.txt"]:
        if f"{top}/{wanted}" not in names:
            bad(f"{asset}: {wanted} is missing")
    if modes and not modes.get(f"{top}/{exe}", 0) & 0o100:
        bad(f"{asset}: {exe} is not executable")
    for wanted in ("GodotSharp/Api/", "GodotSharp/Tools/GodotTools.dll"):
        if not any(n.startswith(f"{top}/{wanted}") for n in names):
            bad(f"{asset}: {wanted} is missing")
    bundled = [n for n in names if n.startswith(f"{top}/GodotSharp/Tools/nupkgs/")]
    return sdk_versions(asset + " (bundled)", bundled)


def check_sdk(stage, asset, bundled):
    with zipfile.ZipFile(stage / asset) as archive:
        names = archive.namelist()
    common(asset, names)
    found = sdk_versions(asset, names)
    if len(names) != 4:
        bad(f"{asset}: expected exactly four packages, found {names}")
    if bundled and found and sorted(found.values()) != sorted(bundled.values()):
        bad(f"{asset}: packages {sorted(found.values())} differ from the editor's {sorted(bundled.values())}")


def check_templates(stage):
    with zipfile.ZipFile(stage / TEMPLATES) as archive:
        names = sorted(archive.namelist())
        version = archive.read("templates/version.txt").decode().strip() if "templates/version.txt" in names else ""
        empty = [n for n in names if archive.getinfo(n).file_size == 0]
    common(TEMPLATES, names)
    if names != TEMPLATE_MEMBERS:
        bad(f"{TEMPLATES}: members {names} differ from the plan's {TEMPLATE_MEMBERS}")
    if not re.fullmatch(r"4\.8(\.\d+)?\.[a-z0-9]+\.mono", version):
        bad(f"{TEMPLATES}: version.txt is '{version}', expected the form 4.8.<status>.mono")
    if empty:
        bad(f"{TEMPLATES}: empty members {empty}")
    return version


def check_addons(stage, platform, mode, expect):
    asset = ADDONS[(platform, mode)]
    with zipfile.ZipFile(stage / asset) as archive:
        if archive.testzip():
            bad(f"{asset}: corrupt member")
        names = archive.namelist()
    common(asset, names)
    for wanted in ("THIRD-PARTY-NOTICES.md", "LICENSES/LGPL-3.0.txt", "LICENSES/GPL-3.0.txt",
                   "addons/gde_shared/csharp/GdeGenerated.cs", "addons/gde_litenet/licenses/K4os.Compression.LZ4-LICENSE.txt",
                   *[f"addons/{d}/licenses/godot-cpp-LICENSE.md" for d in CPP_LICENSE_DIRS]):
        if wanted not in names:
            bad(f"{asset}: {wanted} is missing")
    stray = sorted(n for n in names if not n.startswith(("addons/", "LICENSES/")) and n != "THIRD-PARTY-NOTICES.md")
    if stray:
        bad(f"{asset}: unexpected top-level members {stray[:5]}")
    dirs = sorted({n.split("/")[1] for n in names if n.startswith("addons/") and n.count("/") >= 2})
    if dirs != ADDON_DIRS:
        bad(f"{asset}: addon directories {dirs} differ from the plan's {ADDON_DIRS}")
    natives = sorted(n.rsplit("/", 1)[-1] for n in names if f"/bin/{platform}/" in n and n.endswith(NATIVE_SUFFIX[platform])
                     and n.rsplit("/", 1)[-1].startswith(("gde-", "libgde-")))
    if len(natives) != expect:
        bad(f"{asset}: {len(natives)} native addon libraries, expected {expect}: {natives}")
    for native in natives:
        if f".template_{mode}." not in native:
            bad(f"{asset}: {native} is not a {mode} build")
    for addon in NATIVE_ADDONS:
        if not any(n.split(".")[0] in (f"gde-{addon}", f"libgde-{addon}") for n in natives):
            bad(f"{asset}: no native library for {addon}")
    other = "linux" if platform == "windows" else "windows"
    if any(f"/bin/{other}/" in n for n in names):
        bad(f"{asset}: holds {other} binaries")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--expect-natives", type=int, default=8)
    args = parser.parse_args()
    stage = args.stage
    present = sorted(p.name for p in stage.iterdir())
    if present != sorted(ASSETS + ["SHA256SUMS"]):
        missing, extra = sorted(set(ASSETS + ["SHA256SUMS"]) - set(present)), sorted(set(present) - set(ASSETS + ["SHA256SUMS"]))
        bad(f"file list differs from the plan: missing {missing}, unexpected {extra}")
    have = [a for a in ASSETS if (stage / a).is_file()]

    sums = {}
    if (stage / "SHA256SUMS").is_file():
        raw = (stage / "SHA256SUMS").read_bytes()
        if b"\r" in raw:
            bad("SHA256SUMS contains CR: it must have LF line endings, or `sha256sum -c` fails on Linux")
        if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
            bad("SHA256SUMS must end with exactly one LF")
        body = raw.decode("utf-8", errors="replace")
        for number, line in enumerate(body[:-1].split("\n") if body.endswith("\n") else body.split("\n"), 1):
            match = re.fullmatch(r"([0-9a-f]{64})  ([^\s/\\]+)", line)
            if not match or match.group(2) in sums:
                bad(f"SHA256SUMS line {number}: not '<sha256>  <name>' or a repeated name")
            else:
                sums[match.group(2)] = match.group(1)
        if sorted(sums) != ASSETS:
            bad(f"SHA256SUMS lists {sorted(sums)}, expected the ten assets")
    for asset in have:
        digest = sha(stage / asset)
        if asset in sums and sums[asset] != digest:
            bad(f"{asset}: sha256 {digest} != SHA256SUMS {sums[asset]}")
        if (stage / asset).stat().st_size >= LIMIT:
            bad(f"{asset}: reaches the 2 GiB asset limit")

    bundled = {}
    try:
        if EDITOR_WIN in have:
            bundled["windows"] = check_editor(stage, EDITOR_WIN, EDITOR_WIN[:-4], "godot.exe", ["godot.console.exe"])
        if EDITOR_LINUX in have:
            bundled["linux"] = check_editor(stage, EDITOR_LINUX, EDITOR_LINUX[:-7], "godot", [])
        for platform, asset in SDK.items():
            if asset in have:
                check_sdk(stage, asset, bundled.get(platform))
        if TEMPLATES in have:
            check_templates(stage)
        for (platform, mode), asset in ADDONS.items():
            if asset in have:
                check_addons(stage, platform, mode, args.expect_natives)
    except (zipfile.BadZipFile, tarfile.TarError, KeyError, OSError) as error:
        bad(f"archive could not be read: {error}")
    if NOTICES in have:
        text = (stage / NOTICES).read_text(encoding="utf-8", errors="replace")
        lowered = text.lower()
        for needle in NOTICE_NEEDLES:
            if needle.lower() not in lowered:
                bad(f"{NOTICES}: does not mention {needle}")
        if "\r" in text:
            bad(f"{NOTICES}: has CR line endings")

    if errors:
        print("\n".join(errors))
        print(f"FAIL: {len(errors)} problems")
        return 1
    print(f"OK: ten assets match the plan and SHA256SUMS ({stage})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
