#!/usr/bin/env python3
"""Package the two addon install prefixes of one platform as the release addon zip. Read-only on the prefixes and the feed.

    package_addons.py --prefix-release PROJECT --prefix-debug PROJECT --feed FEED --platform {linux,windows}
                      --expect-natives N --out ZIP

Each PROJECT is an install prefix project directory (it contains addons/), one per build mode. FEED is the
managed NuGet feed directory the addons were built from; its nuspecs supply the package metadata for the
notices.

One zip per platform holds both modes: the debug and the release native library of every addon, one
.gdextension per addon with a line for each, the release builds of the C# libraries in managed/, the debug
builds of those that differ in managed/debug/ (the .References.props files choose by configuration) and the
debug build of GdeGenerated.cs, which holds every wrapper of the release one. Every other file must be byte
equal in the two prefixes.

The zip holds addons/** without build receipts, internal manifests and symbol files (the Windows zip keeps
the .pdb files beside its template_debug DLLs, under addons/*/bin/windows/), the GNU license texts under
LICENSES/ and a generated THIRD-PARTY-NOTICES.md. Packaging fails if a prefix's native library count differs
from --expect-natives or if any bundled third-party managed assembly has no license text in the zip. Members
are sorted and carry fixed timestamps and permissions, so the same inputs give the same zip. Beside the zip a
manifest, ZIP.manifest.json, lists path, size and sha256 of every file in it. A JSON summary is printed on
success.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
DROP_NAMES = ("xmake-install-receipt.json", "xmake-shared-receipt.json", "friflo-provenance.json", "litenetlib-provenance.json")
DROP_SUFFIXES = ("composed-profile.json", ".pdb", ".debug", ".dbg", ".snupkg")
ARCH = {"linux": "x86_64", "windows": "x64"}
NATIVE_SUFFIX = {"linux": ".so", "windows": ".dll"}
FIRST_PARTY = {"GodotLiteNet.dll", "GodotFrifloEcs.dll", "FrifloLiteNet.dll"}
# The C# libraries built per mode. The zip holds the release build at this path and the debug build in debug/ beside it.
PER_MODE_DLLS = ("addons/gde_friflo_ecs/managed/Friflo.Engine.ECS.dll", "addons/gde_friflo_ecs/managed/GodotFrifloEcs.dll",
                 "addons/gde_friflo_ln_compat/managed/FrifloLiteNet.dll", "addons/gde_litenet/managed/GodotLiteNet.dll")
GENERATED = "addons/gde_shared/csharp/GdeGenerated.cs"
WRAPPER = re.compile(r'\[typeof\(([\w.]+)\)\]\s*=\s*"([^"]+)"')
TIMESTAMP = (2026, 1, 1, 0, 0, 0)
NOTICES = "THIRD-PARTY-NOTICES.md"
GNU = {"LICENSES/LGPL-3.0.txt": ("LGPL-3.0.txt", "e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118"),
       "LICENSES/GPL-3.0.txt": ("GPL-3.0.txt", "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986")}
# The K4os package carries only a license URL, so the build installs the upstream text at this tag.
K4OS = {"file": "K4os.Compression.LZ4-LICENSE.txt", "version": "1.3.8", "commit": "f5a25b7d72e2e41550fe20662597169ff11c3b60",
        "repository": "https://github.com/MiloszKrajewski/K4os.Compression.LZ4",
        "sha256": "ef5a021fc2ae3658f4ad8d2526c87fb2cf394285f47abfb784cf73a27ffd9522"}
LITENET_REV = "9a9308eb9c5ad7bbc23bb4f7d55948236b0393e6"
LITENET_PROVENANCE = "addons/gde_litenet/managed/litenetlib-provenance.json"
LITENET_LICENSE = "addons/gde_litenet/licenses/LiteNetLib.txt"
LITENET_LICENSE_SHA = "b42a741bb8d524839a3d30c5e917352fe8b18930f3297466545affdf4c46bc76"
FRIFLO_PROVENANCE = "addons/gde_friflo_ecs/managed/friflo-provenance.json"
FRIFLO_ECS_LICENSE = "Friflo.Engine.ECS.LICENSE.txt"
FRIFLO_JSON_NOTICE = "gde_friflo_ecs/managed/NOTICE.txt"
FRIFLO_JSON_PROJECT = "https://github.com/friflo/Friflo.Json.Fliox"
FRIFLO_APPROVAL = "Distributed as separate, replaceable assemblies; approved for public distribution by the EGP project owner on 2026-12-09."


class PackagingError(Exception):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def base(name):
    return name.rsplit("/", 1)[-1]


def keeps_symbols(name, platform, mode):
    """Only the Windows zip ships symbols: the .pdb files beside its template_debug DLLs."""
    return (platform == "windows" and mode == "debug" and name.lower().endswith(".pdb")
            and name.startswith("addons/") and "/bin/windows/" in name and ".template_debug." in base(name))


def collect(project, platform=None, mode=None):
    """Return ({zip name: bytes}, [dropped names]) for addons/** under the prefix."""
    addons = project / "addons"
    if not addons.is_dir():
        raise PackagingError("the prefix has no addons directory")
    members, dropped = {}, []
    for p in addons.rglob("*"):
        if not p.is_file() or p.is_symlink():
            continue
        name = p.relative_to(project).as_posix()
        if p.name in DROP_NAMES or (p.name.lower().endswith(DROP_SUFFIXES) and not keeps_symbols(name, platform, mode)):
            dropped.append(name)
        else:
            members[name] = p.read_bytes()
    return members, sorted(dropped)


def natives(names, platform):
    return sorted(n for n in names if f"/bin/{platform}/" in n and n.endswith(NATIVE_SUFFIX[platform])
                  and base(n).startswith(("gde-", "libgde-")))


def third_party(names):
    return sorted((base(n), n) for n in names
                  if ("/managed/" in n or "/analyzers/" in n) and n.endswith(".dll") and base(n) not in FIRST_PARTY)


def debug_path(name):
    folder, _, file = name.rpartition("/")
    return f"{folder}/debug/{file}"


def descriptor_parts(name, data):
    """(the lines that are not [libraries] entries, the [libraries] entries) of one .gdextension."""
    other, entries, inside = [], [], False
    for line in data.decode("utf-8").splitlines():
        text = line.strip()
        if text.startswith("["):
            inside = text == "[libraries]"
            other.append(line)
        elif inside and text and not text.startswith((";", "#")):
            entries.append(line)
        else:
            other.append(line)
    if "[libraries]" not in [line.strip() for line in other]:
        raise PackagingError(f"{name} has no [libraries] section")
    return other, entries


def merge_descriptor(name, platform, release, debug):
    """One descriptor with the debug and the release line. Everything else in the two must be equal."""
    parts = {"release": descriptor_parts(name, release), "debug": descriptor_parts(name, debug)}
    if parts["release"][0] != parts["debug"][0]:
        raise PackagingError(f"{name} differs between the prefixes outside its [libraries] lines")
    for mode, (_, entries) in parts.items():
        if len(entries) != 1 or entries[0].partition("=")[0].strip() != f"{platform}.{mode}.x86_64":
            raise PackagingError(f"{name} of the {mode} prefix needs exactly the line {platform}.{mode}.x86_64")
    lines = list(parts["debug"][0])
    at = [line.strip() for line in lines].index("[libraries]") + 1
    while at < len(lines) and not lines[at].strip():
        at += 1
    lines[at:at] = parts["debug"][1] + parts["release"][1]
    return ("\n".join(lines) + "\n").encode("utf-8")


def merge(release, debug, platform):
    """One member set from the release and the debug prefix; any difference that is not expected is an error."""
    members = {}
    for name in sorted(set(release) | set(debug)):
        one, two = release.get(name), debug.get(name)
        descriptor = name.endswith(".gdextension")
        if descriptor or name == GENERATED or name in PER_MODE_DLLS:
            if one is None or two is None:
                raise PackagingError(f"{name} is in the {'debug' if one is None else 'release'} prefix only")
            if descriptor:
                members[name] = merge_descriptor(name, platform, one, two)
            elif name == GENERATED:
                listed = [set(WRAPPER.findall(data.decode("utf-8"))) for data in (one, two)]
                if not all(listed):
                    raise PackagingError(f"no wrapper entry found in the {'release' if not listed[0] else 'debug'} {name}; "
                                         "the pattern that reads it no longer matches")
                missing = listed[0] - listed[1]
                if missing:
                    raise PackagingError(f"the debug {name} lacks wrappers of the release one: {sorted(c for c, _ in missing)}")
                members[name] = two
            else:
                if one == two:
                    raise PackagingError(f"{name} is the same in both prefixes; one of them was not built in its mode")
                members[name], members[debug_path(name)] = one, two
        elif one is None or two is None:
            mode = "debug" if one is None else "release"
            if f"/bin/{platform}/" not in name or f".template_{mode}." not in base(name):
                raise PackagingError(f"{name} is in the {mode} prefix only")
            members[name] = two if one is None else one
        elif one != two:
            raise PackagingError(f"{name} differs between the release and the debug prefix")
        else:
            members[name] = one
    return members


def read_feed(feed, wanted):
    """Map each wanted assembly file name to the nuspec metadata of the feed packages that contain it."""
    if not feed.is_dir():
        raise PackagingError("the managed feed directory does not exist")
    found = {}
    for p in sorted(feed.glob("*.nupkg")):
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            dlls = [n for n in names if base(n) in wanted]
            specs = [n for n in names if n.endswith(".nuspec")]
            if not dlls or not specs:
                continue
            fields = {}
            try:
                nuspec = ET.fromstring(z.read(specs[0]))
            except ET.ParseError as error:
                raise PackagingError(f"unreadable nuspec in {p.name}: {error}") from None
            for node in nuspec.iter():
                tag = node.tag.rsplit("}", 1)[-1]
                if tag in ("id", "version", "license", "licenseUrl", "copyright", "projectUrl") and tag not in fields:
                    fields[tag] = (node.text or "").strip() or None
            meta = {"nupkg": p.name, "hashes": {}, **{k: fields.get(k) for k in ("id", "version", "license", "licenseUrl", "copyright", "projectUrl")}}
            if not meta["id"]:
                continue
            for n in dlls:
                meta["hashes"].setdefault(base(n), set()).add(sha(z.read(n)))
                if meta not in found.setdefault(base(n), []):
                    found[base(n)].append(meta)
    return found


def license_files(names, assembly, package):
    keys = {package.lower(), assembly[:-4].lower()}
    return sorted(n for n in names if ("/licenses/" in n.lower() or "license" in base(n).lower())
                  and any(k in base(n).lower() for k in keys))


def assembly_rows(members, names, feed, provenance):
    rows = []
    for assembly, path in third_party(members):
        if "/managed/debug/" in path:
            continue  # the debug build of an assembly that has its row already
        if assembly == "LiteNetLib.dll":
            row = {"assembly": assembly, "package": "LiteNetLib", "version": "2.1.6", "license": "MIT",
                   "copyright": "Copyright (c) 2025 Ruslan Pyrch", "revision": LITENET_REV,
                   "license_files": [LITENET_LICENSE]}
        elif assembly.startswith("Friflo."):
            if provenance is None:
                raise PackagingError(f"{assembly} ships but the prefix has no {FRIFLO_PROVENANCE}")
            recorded = {a["file"]: a["sha256"] for a in provenance["assemblies"]}
            if recorded.get(assembly) != sha(members[path]):
                raise PackagingError(f"{assembly} does not match the Friflo provenance file")
            if assembly == "Friflo.Engine.ECS.dll":
                row = {"assembly": assembly, "package": "Friflo.Engine.ECS", "version": provenance["revision"][:12], "license": "MIT",
                       "copyright": "Copyright (c) 2024 Ullrich Praetz",
                       "license_files": sorted(n for n in names if n.endswith(FRIFLO_ECS_LICENSE))}
            else:
                package = assembly[:-4]
                runtime = {x["idAndVersion"].split("/")[0]: x["idAndVersion"].split("/")[1] for x in provenance["runtimePackages"]}
                if package not in runtime:
                    raise PackagingError(f"{assembly} has no runtime package in the Friflo provenance file")
                meta = (feed.get(assembly) or [{}])[0]
                notice = sorted(n for n in names if n.endswith(FRIFLO_JSON_NOTICE))
                row = {"assembly": assembly, "package": package, "version": runtime[package], "license": "LGPL-3.0-only",
                       "copyright": "Copyright Ullrich Praetz", "license_files": (list(GNU) + notice) if notice else [],
                       "project": meta.get("projectUrl") or FRIFLO_JSON_PROJECT}
        else:
            candidates = feed.get(assembly)
            if not candidates:
                raise PackagingError(f"no package in the managed feed contains {assembly}")
            exact = [m for m in candidates if sha(members[path]) in m["hashes"][assembly]]
            meta = (exact or candidates)[0]
            files = license_files(names, assembly, meta["id"])
            if not files and (assembly == "RefMagic.dll" or assembly.endswith("Analyzer.dll")):
                files = license_files(names, "LiteEntitySystem.dll", meta["id"])
            license_name = meta["license"] or meta["licenseUrl"]
            if meta["id"] == "K4os.Compression.LZ4":
                if meta["version"] != K4OS["version"]:
                    raise PackagingError(f"K4os.Compression.LZ4 {meta['version']} ships but the pinned license text is for {K4OS['version']}")
                files = [n for n in files if base(n) == K4OS["file"]]
                if files and sha(members[files[0]]) != K4OS["sha256"]:
                    raise PackagingError(f"{files[0]} is not the pinned upstream license text")
                license_name = meta["license"] or f"MIT (licenseUrl only; text from upstream tag {K4OS['version']})"
            row = {"assembly": assembly, "package": meta["id"], "version": meta["version"], "license": license_name,
                   "copyright": meta["copyright"], "license_files": files, "source_nupkg": meta["nupkg"],
                   "byte_identical_to_nupkg": bool(exact)}
        if not row["license_files"]:
            raise PackagingError(f"no license file in the prefix for {assembly} ({row['package']})")
        rows.append(row)
    return rows


def cell(value):
    return " ".join(str(value or "").split()).replace("|", "\\|")


def notices(version, label, rows, names, provenance):
    listed = {n for r in rows for n in r["license_files"]}
    md = ["# Third-party notices", "",
          f"EGP {version} addons ({label}). Bundled third-party managed assemblies and the license text shipped for each. Native addon "
          "third-party components carry their license texts under each addon's licenses/ directory (listed below).", "",
          "The C# libraries that differ between the build modes ship twice, the release build in managed/ and the debug build in "
          "managed/debug/, under the same licenses.", "",
          "## Managed assemblies", "",
          "| Assembly | Component | Version | License | Copyright | License file(s) |", "|---|---|---|---|---|---|"]
    md += ["| %s | %s | %s | %s | %s | %s |" % (r["assembly"], cell(r["package"]), cell(r["version"]), cell(r["license"]),
                                                cell(r["copyright"]), "<br>".join(r["license_files"])) for r in rows]
    md.append("")
    packages = {r["package"] for r in rows}
    if "K4os.Compression.LZ4" in packages:
        md.append(f"K4os.Compression.LZ4 license text: upstream LICENSE at tag {K4OS['version']} (commit {K4OS['commit']}), "
                  f"{K4OS['repository']}, sha256 {K4OS['sha256']}.")
    if "LiteNetLib" in packages:
        md.append(f"LiteNetLib.dll is built from https://github.com/RevenantX/LiteNetLib at {LITENET_REV}.")
    if "LiteEntitySystem" in packages:
        md.append("RefMagic.dll and LiteEntitySystemAnalyzer.dll ship in the LiteEntitySystem package and are covered by its Apache-2.0 license.")
        md.append("LiteEntitySystem.dll is built from the package's version of the source with changes by EGP; see "
                  "addons/gde_litenet/licenses/LiteEntitySystem.EGP-changes.txt.")
    md.append("")
    if any(r["assembly"].startswith("Friflo.") for r in rows):
        upstream = provenance["upstream"]
        upstream = upstream[:-4] if upstream.endswith(".git") else upstream
        md += [f"Friflo.Engine.ECS.dll (MIT) is source-built from {upstream} at {provenance['revision']}.", ""]
        md += ["%s %s (LGPL-3.0-only): NuGet package https://www.nuget.org/packages/%s/%s , upstream source %s . License texts: %s."
               % (r["package"], r["version"], r["package"], r["version"], r["project"], " and ".join(GNU))
               for r in rows if r["package"].startswith("Friflo.Json")]
        md += [FRIFLO_APPROVAL, ""]
    md += ["## Native component license files", ""]
    md += ["- " + n for n in sorted(names) if "/licenses/" in n and n not in listed]
    md.append("")
    return "\n".join(md).encode()


def license_check(members):
    """Every third-party managed assembly needs a license or notice in the zip; LGPL assemblies need the GNU texts."""
    names = list(members)
    legal = [n for n in names if "/licenses/" in n.lower() or "license" in n.lower() or "notice" in n.lower()]
    texts = "".join(members[n].decode("utf-8", "replace").lower() for n in legal)
    legal_names = [base(n).lower() for n in legal]
    assemblies = sorted({a for a, _ in third_party(names)})
    rows = []
    for assembly in assemblies:
        family = assembly[:-4].lower()
        family = family[:-8] if family.endswith("analyzer") else family
        keys = {family, family.split(".")[0], ".".join(family.split(".")[:2])}
        rows.append({"assembly": assembly, "license_or_notice_mentions": sorted(k for k in keys if k in texts),
                     "license_filename_matches": sorted(k for k in keys if any(k in f for f in legal_names))})
    missing = [r["assembly"] for r in rows if not (r["license_or_notice_mentions"] or r["license_filename_matches"])]
    notice = members.get(NOTICES, b"").decode("utf-8", "replace")
    lgpl = [a for a in assemblies if a.startswith("Friflo.Json")]
    if lgpl and not (all(n in members and sha(members[n]) == GNU[n][1] for n in GNU)
                     and all(a in notice for a in lgpl) and FRIFLO_APPROVAL in notice):
        missing.append("LGPL-requirements:" + ",".join(lgpl))
    if NOTICES not in members:
        missing.append(NOTICES)
    return {"third_party_assemblies": rows, "missing": missing, "state": "FAIL" if missing else "PASS"}


def write_zip(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=TIMESTAMP)
            info.create_system = 3
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, members[name], compresslevel=9)
    return buffer.getvalue()


def asset_name(version, platform):
    """File name the zip ships under as a release asset. The notices name the package by the same string.

    Release asset names say x86_64 for both platforms, so ARCH (x64 on Windows) is not used here.
    """
    return f"EGP-{version}-addons-{platform}-x86_64.zip"


def manifest_path(out):
    """The manifest sits beside the zip, never inside it, so the zip's file count stays what it is."""
    return out.with_name(out.name + ".manifest.json")


def manifest(zip_name, platform, members):
    """Path, size and sha256 of every file in the zip, sorted by path; bytes with LF on every platform.

    check_addon_zip.py compares the zip with it, and the two manifests of a release with each other.
    """
    files = [{"path": name, "size": len(members[name]), "sha256": sha(members[name])} for name in sorted(members)]
    listing = {"schema": 2, "zip": zip_name, "platform": platform, "files": files}
    return (json.dumps(listing, indent=1) + "\n").encode("utf-8")


def check_transport(prefix, files):
    dll = "addons/gde_litenet/managed/LiteNetLib.dll"
    if any(base(name).lower() == "litenetlib.dll" and name != dll for name in files):
        raise PackagingError("unexpected LiteNetLib.dll location")
    if dll not in files:
        if "addons/gde_litenet/managed/GodotLiteNet.dll" in files:
            raise PackagingError("GodotLiteNet requires LiteNetLib.dll")
        return
    if LITENET_LICENSE not in files:
        raise PackagingError("no license file in the prefix for LiteNetLib.dll")
    if sha(files[LITENET_LICENSE]) != LITENET_LICENSE_SHA:
        raise PackagingError("LiteNetLib license differs from the pinned source")
    receipt = prefix / LITENET_PROVENANCE
    expected = {"revision": LITENET_REV, "sha256": sha(files[dll]), "license_sha256": LITENET_LICENSE_SHA}
    if not receipt.is_file() or receipt.is_symlink() or json.loads(receipt.read_text(encoding="utf-8")) != expected:
        raise PackagingError("missing or mismatched LiteNetLib source provenance")


def read_provenance(prefix):
    path = prefix / FRIFLO_PROVENANCE
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def check_debug_friflo(members, release, debug):
    """The debug Friflo.Engine.ECS.dll answers to the debug prefix's provenance, which names the same source."""
    paths = [n for n in members if "/managed/debug/Friflo." in n]
    if not paths:
        return
    if release is None or debug is None:
        raise PackagingError(f"both prefixes need {FRIFLO_PROVENANCE}")
    for key in ("revision", "upstream", "runtimePackages"):
        if release[key] != debug[key]:
            raise PackagingError(f"the debug and release Friflo provenance files name a different {key}")
    recorded = {a["file"]: a["sha256"] for a in debug["assemblies"]}
    for path in paths:
        if recorded.get(base(path)) != sha(members[path]):
            raise PackagingError(f"{path} does not match the debug Friflo provenance file")


def package(prefix_release, prefix_debug, feed, platform, expect_natives, out, version="0.1.0"):
    prefixes = {"release": Path(prefix_release), "debug": Path(prefix_debug)}
    feed, out = Path(feed), Path(out)
    listing = manifest_path(out)
    for existing in (out, listing):
        if existing.exists():
            raise PackagingError(f"refusing to overwrite {existing.name}")
    collected, dropped = {}, []
    for mode, prefix in prefixes.items():
        collected[mode], gone = collect(prefix, platform, mode)
        check_transport(prefix, collected[mode])
        dropped += [f"{mode}:{name}" for name in gone]
        native = natives(collected[mode], platform)
        if len(native) != expect_natives:
            raise PackagingError(f"{mode} native count {len(native)} != expected {expect_natives}: {[base(n) for n in native]}")
        wrong = [n for n in native if f".template_{mode}." not in base(n)]
        if wrong:
            raise PackagingError(f"natives of the {mode} prefix are not {mode} builds: {[base(n) for n in wrong]}")
    members = merge(collected["release"], collected["debug"], platform)
    native = natives(members, platform)
    for name, (source, digest) in GNU.items():
        data = (HERE / "licenses" / source).read_bytes()
        if sha(data) != digest:
            raise PackagingError(f"licenses/{source} is not the pinned text; check for line-ending conversion")
        members[name] = data
    provenance = read_provenance(prefixes["release"])
    check_debug_friflo(members, provenance, read_provenance(prefixes["debug"]))
    names = sorted(members)
    rows = assembly_rows(members, names, read_feed(feed, {a for a, _ in third_party(names)}), provenance)
    label = asset_name(version, platform)[:-len(".zip")]
    members[NOTICES] = notices(version, label, rows, names, provenance)
    check = license_check(members)
    if check["state"] != "PASS":
        raise PackagingError(f"license check failed, missing: {check['missing']}")
    data = write_zip(members)
    with open(out, "xb") as f:
        f.write(data)
    with open(listing, "xb") as f:
        f.write(manifest(out.name, platform, members))
    return {"zip": out.name, "sha256": sha(data), "bytes": len(data), "entries": len(members), "platform": platform,
            "manifest": listing.name,
            "natives": [base(n) for n in native], "dropped": sorted(dropped),
            "symbols": sorted(base(n) for n in members if keeps_symbols(n, platform, "debug")),
            "assemblies": [{k: r[k] for k in ("assembly", "package", "version", "license", "license_files")} for r in rows],
            "notices_sha256": sha(members[NOTICES]), "license_check": check["state"], "zlib": zlib.ZLIB_RUNTIME_VERSION}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prefix-release", type=Path, required=True, help="release install prefix project directory containing addons/")
    parser.add_argument("--prefix-debug", type=Path, required=True, help="debug install prefix project directory containing addons/")
    parser.add_argument("--feed", type=Path, required=True, help="managed NuGet feed directory the addons were built from")
    parser.add_argument("--platform", choices=sorted(ARCH), required=True)
    parser.add_argument("--expect-natives", type=int, required=True, help="number of native addon libraries each prefix must contain")
    parser.add_argument("--out", type=Path, required=True, help="zip to create; an existing file is never overwritten")
    parser.add_argument("--version", default="0.1.0", help="release version named in the notices (default: %(default)s)")
    args = parser.parse_args(argv)
    try:
        summary = package(args.prefix_release, args.prefix_debug, args.feed, args.platform, args.expect_natives, args.out, args.version)
    except PackagingError as error:
        print(f"package_addons: {error}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
