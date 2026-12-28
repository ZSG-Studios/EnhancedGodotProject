#!/usr/bin/env python3
"""Assemble the EGP 0.1.0 release archives from container build outputs. Reads the outputs; writes only
to the directories named on the command line. Stdlib only.

Adapted from the Fedora stage_build.py for the receipts written by build-egp-full.{sh,cmd} and
build-templates.{sh,cmd} (text receipts: "source: root <c> engine <c> gde <c>", "<sha256>  <path>" lines,
"result: OK"). The two containers share no filesystem, so the work is split in three steps:

1. In each container, after R4 and after package_addons.py has written that platform's addon zip:

   stage_build.py platform --platform linux|windows [--map <receipt path prefix>=<local prefix> ...]
       --full-receipt release=<full-release-*.receipt.txt> --full-receipt debug=<full-debug-*.receipt.txt>
       --templates-receipt <templates-*.receipt.txt>
       --addon-zip <zip>
       --stage <dir for this platform's assets> --meta <dir for manifest and loose templates>
       --engine-source <egp-engine checkout> [--git <git>]

   Writes into --stage: the editor archive (with the engine's LICENSE.txt and COPYRIGHT.txt at its root,
   read at the receipt's engine commit), the SDK NuGet zip and the addon zip (bytes unchanged,
   release name). Writes into --meta: platform-<platform>.json and templates-<platform>/.

2. Copy both --stage directories into one directory and both --meta directories side by side, then:

   stage_build.py combine --meta <linux meta> --meta <windows meta> --stage <combined stage>
       --templates-version 4.9.dev.mono --out-meta <dir>

   Checks that both platforms were built from the same source commits, re-checks every asset hash,
   writes EGP-0.1.0-export-templates.tpz into --stage and provenance.json into --out-meta.

3. After build_notices.py has written EGP-0.1.0-THIRD-PARTY-NOTICES.txt into the stage:

   stage_build.py seal --stage <combined stage> --out-meta <dir>

   Re-checks the seven archives against provenance.json and writes expected.json (eight assets) for
   stage_assets.py.

Every input is checked against the sha256 its build receipt recorded before it is packed. Symbols and
bundle receipts are dropped. Members are sorted with fixed timestamps and modes, so the same inputs give
the same archives. Nothing is overwritten: an existing output file is an error.
"""
import argparse
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

RELEASE = "EGP-0.1.0"
EPOCH = 1796774400  # 2026-12-09T00:00:00Z
ZDATE = (2026, 12, 9, 0, 0, 0)
DROP_EXT = (".pdb", ".snupkg", ".debug", ".dbg")
DROP_NAME = ("bundle-receipt.json",)
SDK_PACKAGES = ("Godot.NET.Sdk.", "Godot.SourceGenerators.", "GodotSharp.", "GodotSharpEditor.")
HASH_LINE = re.compile(r"^([0-9a-f]{64})\s+(\S.*?)\s*$")
SOURCE_LINE = re.compile(r"^source: root ([0-9a-f]{40}) engine ([0-9a-f]{40}) gde ([0-9a-f]{40})\s*$")
MODES = ("debug", "release")
TEMPLATE_LINE = re.compile(r"^(template_debug|template_release): (\S+)\s+xmake exit (\d+)\s+version '([^']*)'")
NATIVE_SUFFIX = {"linux": ".so", "windows": ".dll"}
ENGINE_NOTICES = ("LICENSE.txt", "COPYRIGHT.txt")  # put at the root of each editor archive


def die(message):
    sys.exit(f"stage_build: {message}")


def sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def norm(path):
    return str(path).replace("\\", "/")


MAPS = []  # (receipt path prefix, local path prefix), set by --map


def local(path):
    """Translate a normalised receipt path to where the file is now (see --map)."""
    for old, new in MAPS:
        if path.lower().startswith(old.lower()):
            return new + path[len(old):]
    return path


def read_receipt(path):
    """Return dict(source=(root, engine, gde), hashes={normalised path: sha256}, lines=[...]). Requires result: OK."""
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    source, hashes = None, {}
    for line in lines:
        line = line.strip()
        match = SOURCE_LINE.match(line)
        if match:
            source = match.groups()
        match = HASH_LINE.match(line)
        if match:
            hashes[local(norm(match.group(2)))] = match.group(1)
    if "result: OK" not in [line.strip() for line in lines]:
        die(f"{path}: receipt does not say 'result: OK'")
    if source is None:
        die(f"{path}: no source line")
    for line in lines:
        if line.startswith("source dirty files:") and line.split(":", 1)[1].strip() != "0":
            die(f"{path}: built from a dirty checkout ({line.strip()})")
    # The Windows receipts list dirty files one per line between a heading and "end of dirty files".
    stripped = [line.strip() for line in lines]
    for index, line in enumerate(stripped):
        if line.startswith("source dirty files, one per line"):
            if "end of dirty files" not in stripped[index + 1:]:
                die(f"{path}: the dirty-file list has no 'end of dirty files' line")
            listed = stripped[index + 1:stripped.index("end of dirty files", index + 1)]
            if [name for name in listed if name]:
                die(f"{path}: built from a dirty checkout ({len(listed)} files listed, first: {listed[0]})")
    return dict(path=str(path), sha256=sha(path), source=source, hashes=hashes, lines=lines)


def need(path, want, what):
    got = sha(path)
    if got != want:
        die(f"{what}: {path} sha256 {got} != receipt {want}")
    return got


def one(hashes, predicate, what, receipt):
    found = [p for p in hashes if predicate(p)]
    if len(found) != 1:
        die(f"{receipt}: expected exactly one {what}, found {found}")
    return found[0]


def refuse_existing(path):
    if Path(path).exists():
        die(f"refusing to overwrite {path}")


def zadd(archive, name, data, exe=False):
    info = zipfile.ZipInfo(name, ZDATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = ((0o755 if exe else 0o644) | 0o100000) << 16
    archive.writestr(info, data, compresslevel=9)


def bundle_files(bin_dir):
    out = []
    for root, _dirs, files in os.walk(bin_dir):
        for name in files:
            path = Path(root) / name
            if name.lower().endswith(DROP_EXT) or name in DROP_NAME:
                continue
            out.append((path.relative_to(bin_dir).as_posix(), path))
    return sorted(out)


def pairs(values, what):
    out = {}
    for value in values or []:
        mode, sep, path = value.partition("=")
        if not sep or mode not in ("debug", "release") or mode in out:
            die(f"{what} wants release=<path> and debug=<path>, once each; got {value}")
        out[mode] = Path(path)
    if sorted(out) != ["debug", "release"]:
        die(f"{what} must be given for both release and debug")
    return out


def check_addon_libraries(source_zip, full, plat, expect_natives):
    """Every library in the addon zip is a file the full-build receipt of its mode hashed, at its addons/ path:
    a template_debug or template_release native by its name, a managed/debug/ assembly in the debug build's
    managed/, every other one in the release build's managed/. Both modes bring expect_natives natives, and an
    assembly the two builds made differently is in the zip both ways."""
    by_tail = {}
    for mode in MODES:
        by_tail[mode] = {"addons/" + path.split("/install/project/addons/", 1)[1]: digest
                         for path, digest in full[mode]["hashes"].items() if "/install/project/addons/" in path}
    checked, natives = 0, {mode: 0 for mode in MODES}
    with zipfile.ZipFile(source_zip) as archive:
        names = set(archive.namelist())
        for inner in sorted(names):
            if not inner.startswith("addons/") or not inner.lower().endswith((".dll", ".so")):
                continue
            base = inner.rsplit("/", 1)[-1]
            native = f"/bin/{plat}/" in inner and inner.endswith(NATIVE_SUFFIX[plat]) and base.startswith(("gde-", "libgde-"))
            tail = inner
            if native:
                built = [mode for mode in MODES if f".template_{mode}." in base]
                if len(built) != 1:
                    die(f"{source_zip}!{inner}: a native library names neither template_debug nor template_release")
                mode = built[0]
                natives[mode] += 1
            elif "/managed/debug/" in inner:
                mode, tail = "debug", inner.replace("/managed/debug/", "/managed/")
            else:
                mode = "release"
                one, two = by_tail["release"].get(inner), by_tail["debug"].get(inner)
                if "/managed/" in inner and one != two and inner.replace("/managed/", "/managed/debug/") not in names:
                    die(f"{source_zip}!{inner}: the debug build made this assembly differently and the zip has no managed/debug/ copy")
            got = hashlib.sha256(archive.read(inner)).hexdigest()
            if by_tail[mode].get(tail) != got:
                die(f"{source_zip}!{inner}: sha256 {got} is not what {full[mode]['path']} recorded ({by_tail[mode].get(tail)})")
            checked += 1
    for mode in MODES:
        if natives[mode] != expect_natives:
            die(f"{source_zip}: {natives[mode]} {mode} native addon libraries, expected {expect_natives}")
    return dict(libraries_checked=checked, natives=natives)


def platform_step(args):
    plat = args.platform
    for value in args.map or []:
        old, sep, new = value.partition("=")
        if not sep:
            die(f"--map wants <receipt prefix>=<local prefix>, got {value}")
        MAPS.append((norm(old).rstrip("/"), norm(new).rstrip("/")))
    full = {mode: read_receipt(path) for mode, path in pairs(args.full_receipt, "--full-receipt").items()}
    templates = read_receipt(args.templates_receipt)
    source_zip = args.addon_zip
    sources = {full["release"]["source"], full["debug"]["source"]}
    if len(sources) != 1:
        die(f"the release and debug receipts name different source commits: {sorted(sources)}")
    # The templates hold engine code only. Their receipt may name an older root and GDE than the full
    # receipts (addons were rebuilt after a GDE re-pin; Coordinator ruling 2026-12-10), never another engine.
    if templates["source"][1] != full["release"]["source"][1]:
        die(f"the templates receipt names engine {templates['source'][1]}, the full receipts {full['release']['source'][1]}")
    stage, meta = Path(args.stage), Path(args.meta)
    stage.mkdir(parents=True, exist_ok=True)
    meta.mkdir(parents=True, exist_ok=True)
    manifest_path = meta / f"platform-{plat}.json"
    refuse_existing(manifest_path)
    exe = "godot.exe" if plat == "windows" else "godot"
    prov, assets = {}, {}
    rel = full["release"]

    # Editor archive: the release editor bundle, bound to the receipt through the bundled editor binary.
    bundled = one(rel["hashes"], lambda p: "/editor/" in p and p.endswith("/bin/" + exe), "bundled editor", rel["path"])
    native = one(rel["hashes"], lambda p: p.endswith("/engine/bin/" + exe), "native editor", rel["path"])
    bin_dir = Path(bundled).parent
    need(bundled, rel["hashes"][bundled], "bundled editor")
    need(native, rel["hashes"][native], "native editor")
    files = bundle_files(bin_dir)
    # bundle.py lists every bundle file with its sha256 in bundle-receipt.json; nothing else may be packed.
    bundle_receipt = bin_dir.parent / "bundle-receipt.json"
    recorded = json.loads(bundle_receipt.read_text(encoding="utf-8"))
    if recorded.get("editor_sha256") != rel["hashes"][bundled]:
        die(f"{bundle_receipt}: editor_sha256 is not the bundled editor the full-build receipt recorded")
    listed = {row["path"]: row["sha256"] for row in recorded["artifacts"]
              if not row["path"].lower().endswith(DROP_EXT)}
    packed = {"bin/" + arc: path for arc, path in files}
    missing = sorted(set(listed) - set(packed))
    if missing:
        die(f"{bundle_receipt}: bundle files are missing: {missing}")
    # Files that appeared in the bundle after bundle.py wrote it (editor caches) are left out, and named.
    unlisted = sorted(set(packed) - set(listed))
    files = [(arc, path) for arc, path in files if "bin/" + arc in listed]
    for arc, path in files:
        need(path, listed["bin/" + arc], "bundle file")
    # The engine's licence and copyright notices at the archive root, readable without running the editor (the
    # binary also embeds them, shown in Help > About). Read from the engine commit the release receipt names,
    # so they are the texts of the source that was built.
    notices = {}
    for doc in ENGINE_NOTICES:
        if "bin/" + doc in listed:
            die(f"{bundle_receipt}: the bundle already has {doc}; the archive root copy would clash")
        try:
            notices[doc] = subprocess.run([args.git, "-C", str(args.engine_source), "show", f"{rel['source'][1]}:./{doc}"],
                                          capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
        except (OSError, subprocess.CalledProcessError) as error:
            die(f"cannot read {doc} at engine {rel['source'][1]} from {args.engine_source}: {error}")
        if not notices[doc].strip():
            die(f"{doc} at engine {rel['source'][1]} is empty")
    name = f"{RELEASE}-editor-{plat}-x86_64"
    if plat == "linux":
        out = stage / (name + ".tar.xz")
        refuse_existing(out)
        with lzma.open(out, "wb", preset=6) as stream, tarfile.open(fileobj=stream, mode="w|", format=tarfile.PAX_FORMAT) as tar:
            for arc, path in files:
                info = tarfile.TarInfo(f"{name}/{arc}")
                info.size = path.stat().st_size
                info.mtime = EPOCH
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                runnable = arc == "godot" or (os.access(path, os.X_OK) and not arc.endswith((".dll", ".json", ".xml", ".nupkg")))
                info.mode = 0o755 if runnable else 0o644
                with open(path, "rb") as handle:
                    tar.addfile(info, handle)
            for doc, data in sorted(notices.items()):
                info = tarfile.TarInfo(f"{name}/{doc}")
                info.size, info.mtime, info.mode = len(data), EPOCH, 0o644
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                tar.addfile(info, io.BytesIO(data))
    else:
        console = bin_dir / "godot.console.exe"
        if not console.is_file():
            die(f"{console}: the Windows editor bundle has no console launcher")
        out = stage / (name + ".zip")
        refuse_existing(out)
        with zipfile.ZipFile(out, "w") as archive:
            for arc, path in files:
                zadd(archive, f"{name}/{arc}", path.read_bytes(), exe=arc.endswith(".exe"))
            for doc, data in sorted(notices.items()):
                zadd(archive, f"{name}/{doc}", data)
    prov[out.name] = dict(bundle=norm(bin_dir.parent), editor_sha256=rel["hashes"][bundled],
                          native_editor_sha256=rel["hashes"][native], files=len(files),
                          engine_notices={doc: hashlib.sha256(data).hexdigest() for doc, data in sorted(notices.items())},
                          bundle_receipt_sha256=sha(bundle_receipt), left_out_unlisted=unlisted)

    # SDK NuGet zip: the four Godot packages from the release feed, equal to the copies bundled in the editor.
    feed = sorted(p for p in rel["hashes"] if "/managed/feed/" in p and p.endswith(".nupkg") and Path(p).name.startswith(SDK_PACKAGES))
    if len(feed) != 4:
        die(f"{rel['path']}: expected the four Godot SDK packages in the feed, found {[Path(p).name for p in feed]}")
    out = stage / f"{RELEASE}-sdk-nuget-{plat}-x86_64.zip"
    refuse_existing(out)
    members = {}
    with zipfile.ZipFile(out, "w") as archive:
        for path in sorted(feed, key=lambda p: Path(p).name):
            want = rel["hashes"][path]
            need(path, want, "SDK package")
            need(bin_dir / "GodotSharp/Tools/nupkgs" / Path(path).name, want, "editor-bundled SDK package")
            zadd(archive, Path(path).name, Path(path).read_bytes())
            members[Path(path).name] = want
    prov[out.name] = dict(members=members, equals_editor_bundled_nupkgs=True)

    # Addon zip: bytes unchanged, every library in it bound to the receipt of its mode.
    found = check_addon_libraries(source_zip, full, plat, args.expect_natives)
    out = stage / f"{RELEASE}-addons-{plat}-x86_64.zip"
    refuse_existing(out)
    shutil.copyfile(source_zip, out)
    prov[out.name] = dict(original=norm(source_zip), receipts={mode: full[mode]["path"] for mode in MODES}, **found)

    # Templates: loose files for the combine step, named as in the .tpz.
    tdir = meta / f"templates-{plat}"
    refuse_existing(tdir)
    tdir.mkdir()
    states = {m.group(1): m.groups() for m in (TEMPLATE_LINE.match(line.strip()) for line in templates["lines"]) if m}
    tmembers, versions = {}, {}
    for mode in ("debug", "release"):
        target = f"template_{mode}"
        if target not in states or states[target][1] != "ok" or states[target][2] != "0":
            die(f"{templates['path']}: {target} is not recorded as ok with xmake exit 0")
        versions[target] = states[target][3]
        built = one(templates["hashes"], lambda p: p.endswith(f"/engine-template-{mode}/bin/{exe}"), target, templates["path"])
        need(built, templates["hashes"][built], target)
        if plat == "linux":
            copies = [(f"linux_{mode}.x86_64", Path(built), True)]
        else:
            console = Path(built).with_name("godot.console.exe")
            if not console.is_file():
                die(f"{console}: missing console template")
            copies = [(f"windows_{mode}_x86_64.exe", Path(built), True), (f"windows_{mode}_x86_64_console.exe", console, False)]
        for arc, path, bound in copies:
            shutil.copyfile(path, tdir / arc)
            tmembers[arc] = dict(sha256=sha(tdir / arc), in_receipt=bound)

    for item in sorted(stage.iterdir()):
        if item.name in prov:
            assets[item.name] = sha(item)
            prov[item.name]["asset_sha256"] = assets[item.name]
            prov[item.name]["bytes"] = item.stat().st_size
    keys = ("root", "engine", "gde")
    for name in prov:   # per asset: the commits its receipts name (release and debug name the same)
        prov[name]["source"] = dict(zip(keys, rel["source"]))
    manifest = dict(schema=1, platform=plat, source=dict(zip(keys, rel["source"])),
                    templates_source=dict(zip(keys, templates["source"])),
                    receipts={"full-release": dict(path=full["release"]["path"], sha256=full["release"]["sha256"]),
                              "full-debug": dict(path=full["debug"]["path"], sha256=full["debug"]["sha256"]),
                              "templates": dict(path=templates["path"], sha256=templates["sha256"])},
                    assets=assets, provenance=prov, templates=tmembers, template_versions=versions)
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    for name, digest in sorted(assets.items()):
        print(digest, (stage / name).stat().st_size, name)
    print(f"wrote {manifest_path}")
    return 0


def load_manifests(metas):
    out = {}
    for meta in metas:
        found = sorted(Path(meta).glob("platform-*.json"))
        if len(found) != 1:
            die(f"{meta}: expected one platform-*.json, found {[p.name for p in found]}")
        manifest = json.loads(found[0].read_text(encoding="utf-8"))
        manifest["_meta"] = Path(meta)
        if manifest["platform"] in out:
            die(f"two manifests for {manifest['platform']}")
        out[manifest["platform"]] = manifest
    if sorted(out) != ["linux", "windows"]:
        die(f"need one linux and one windows manifest, got {sorted(out)}")
    return out


def combine_step(args):
    manifests = load_manifests(args.meta)
    if manifests["linux"]["source"] != manifests["windows"]["source"]:
        die(f"the platforms were built from different source commits: {manifests['linux']['source']} / {manifests['windows']['source']}")
    stage, out_meta = Path(args.stage), Path(args.out_meta)
    out_meta.mkdir(parents=True, exist_ok=True)
    refuse_existing(out_meta / "provenance.json")
    prov, assets = {}, {}
    for plat, manifest in sorted(manifests.items()):
        for name, digest in sorted(manifest["assets"].items()):
            need(stage / name, digest, f"{plat} asset")
            assets[name] = digest
            prov[name] = manifest["provenance"][name]
    members = {}
    for plat, manifest in sorted(manifests.items()):
        for target, version in manifest["template_versions"].items():
            if not version.startswith(args.templates_version):
                die(f"{plat} {target} reports version '{version}', which does not start with {args.templates_version}")
        for arc, row in manifest["templates"].items():
            path = manifest["_meta"] / f"templates-{plat}" / arc
            need(path, row["sha256"], "template")
            members[arc] = (path, row)
    if len(members) != 6:
        die(f"expected six template files, found {sorted(members)}")
    tpz = stage / f"{RELEASE}-export-templates.tpz"
    refuse_existing(tpz)
    with zipfile.ZipFile(tpz, "w") as archive:
        zadd(archive, "templates/version.txt", args.templates_version + "\n")
        for arc in sorted(members):
            zadd(archive, "templates/" + arc, members[arc][0].read_bytes(), exe=True)
    assets[tpz.name] = sha(tpz)
    engines = {m["templates_source"]["engine"] for m in manifests.values()}
    if len(engines) != 1:
        die(f"the two platforms' templates were built from different engine commits: {sorted(engines)}")
    prov[tpz.name] = dict(version=args.templates_version, members={arc: row for arc, (_p, row) in sorted(members.items())},
                          source={plat: m["templates_source"] for plat, m in sorted(manifests.items())},
                          asset_sha256=assets[tpz.name], bytes=tpz.stat().st_size)
    extra = sorted(p.name for p in stage.iterdir() if p.name not in assets)
    if extra:
        die(f"the stage holds files that are not assets: {extra}")
    record = dict(schema=1, source=manifests["linux"]["source"],
                  receipts={plat: m["receipts"] for plat, m in sorted(manifests.items())}, assets=prov)
    (out_meta / "provenance.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    for name, digest in sorted(assets.items()):
        print(digest, (stage / name).stat().st_size, name)
    print(f"source {record['source']}; wrote {out_meta / 'provenance.json'}; next: build_notices.py, then seal")
    return 0


def seal_step(args):
    stage, out_meta = Path(args.stage), Path(args.out_meta)
    record = json.loads((out_meta / "provenance.json").read_text(encoding="utf-8"))
    refuse_existing(out_meta / "expected.json")
    assets = {}
    for name, row in sorted(record["assets"].items()):
        assets[name] = need(stage / name, row["asset_sha256"], "asset")
    if len(assets) != 7:
        die(f"provenance.json lists {len(assets)} archives, expected 7")
    notices = stage / f"{RELEASE}-THIRD-PARTY-NOTICES.txt"
    if not notices.is_file():
        die(f"{notices} is missing: run build_notices.py first")
    assets[notices.name] = sha(notices)
    extra = sorted(p.name for p in stage.iterdir() if p.name not in assets and p.name != "SHA256SUMS")
    if extra:
        die(f"the stage holds files that are not assets: {extra}")
    (out_meta / "expected.json").write_text(json.dumps({"assets": assets}, indent=1) + "\n", encoding="utf-8")
    for name, digest in sorted(assets.items()):
        print(digest, name)
    print(f"wrote {out_meta / 'expected.json'} (8 assets); next: stage_assets.py {stage} {out_meta / 'expected.json'}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="step", required=True)
    p = sub.add_parser("platform")
    p.add_argument("--platform", choices=("linux", "windows"), required=True)
    p.add_argument("--full-receipt", action="append", metavar="MODE=PATH")
    p.add_argument("--templates-receipt", type=Path, required=True)
    p.add_argument("--addon-zip", type=Path, required=True, help="this platform's addon zip from package_addons.py")
    p.add_argument("--expect-natives", type=int, default=6)
    p.add_argument("--map", action="append", metavar="RECEIPT_PREFIX=LOCAL_PREFIX",
                   help="where files named in the receipts are now, e.g. C:/o/ar=/work/win/ar (repeatable)")
    p.add_argument("--stage", required=True)
    p.add_argument("--meta", required=True)
    p.add_argument("--engine-source", type=Path, required=True,
                   help="egp-engine checkout holding the receipt's engine commit; LICENSE.txt and COPYRIGHT.txt are read from it")
    p.add_argument("--git", default="git")
    p.set_defaults(run=platform_step)
    p = sub.add_parser("combine")
    p.add_argument("--meta", action="append", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--templates-version", required=True, help="text of templates/version.txt, e.g. 4.9.dev.mono")
    p.add_argument("--out-meta", required=True)
    p.set_defaults(run=combine_step)
    p = sub.add_parser("seal")
    p.add_argument("--stage", required=True)
    p.add_argument("--out-meta", required=True)
    p.set_defaults(run=seal_step)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
