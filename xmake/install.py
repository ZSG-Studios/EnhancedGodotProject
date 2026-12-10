"""Stage compiled addons and authored runtime metadata in an isolated project."""
import argparse
import sys
sys.dont_write_bytecode = True
from paths import data_root
import hashlib
import json
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["root", "module", "prefix", "platform", "arch", "mode", "precision"]:
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--library")
    parser.add_argument("--vendor-prefix")
    parser.add_argument("--data-root")
    args = parser.parse_args()
    args.arch = {"x64": "x86_64"}.get(args.arch, args.arch)
    if args.platform not in ("linux", "windows"):
        raise ValueError(f"Unsupported addon install platform: {args.platform}; supported platforms are linux and windows")
    root = Path(args.root).resolve()
    data = data_root(root, args.data_root)
    prefix = Path(args.prefix).resolve()
    if not prefix.is_relative_to(data):
        raise ValueError("Migration install prefix must be isolated under this workspace's .egp-data")
    shared_source = root / "egp-gde/csharp/GdeObject.cs"
    shared_path = prefix / "addons/gde_shared/csharp/GdeObject.cs"
    shared_hash = hashlib.sha256(shared_source.read_bytes()).hexdigest()
    if args.module == "shared":
        shared_path.parent.mkdir(parents=True, exist_ok=True)
        if not shared_path.is_file() or shared_path.read_bytes() != shared_source.read_bytes():
            shared_path.write_bytes(shared_source.read_bytes())
        receipt = {"producer": "egp-gde-shared",
                   "files": {shared_path.relative_to(prefix).as_posix(): shared_hash}}
        receipt_path = prefix / "addons/gde_shared/xmake-shared-receipt.json"
        content = json.dumps(receipt, indent=2) + "\n"
        if not receipt_path.is_file() or receipt_path.read_text() != content:
            receipt_path.write_text(content)
        return
    if not shared_path.is_file() or hashlib.sha256(shared_path.read_bytes()).hexdigest() != shared_hash:
        raise ValueError("Shared GdeObject.cs missing/stale; build prerequisite egp-gde-shared first")
    folder = root / "egp-gde" / ("gde-" + args.module)
    name = args.module.replace("-", "_") if args.module != "boxln-compat" else args.module
    addon = prefix / "addons" / ("gde_" + name)
    addon.mkdir(parents=True, exist_ok=True)
    if args.library:
        lib = Path(args.library).resolve()
        if not lib.is_file():
            raise ValueError(f"Missing compiled library: {lib}")
        platform = args.platform
        dest = addon / "bin" / platform
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lib, dest / lib.name)
        if platform == "windows" and args.mode != "release":
            # The engine copies a debug DLL's PDB with it for hot reload and looks for it
            # beside the DLL; xmake writes it next to the DLL under the same name.
            pdb = lib.with_suffix(".pdb")
            if not pdb.is_file():
                raise ValueError(f"Missing debug symbols for {lib.name}: {pdb}")
            shutil.copy2(pdb, dest / pdb.name)
        entry = "limboai_init" if args.module == "limboai" else "gde_" + name + "_init"
        feature = "release" if args.mode == "release" else "debug"
        precision = ".double" if args.precision == "double" else ""
        manifest_path = addon / "bin" / ("gde_" + name + ".gdextension")
        libraries = {}
        if manifest_path.is_file():
            import configparser
            previous = configparser.ConfigParser(interpolation=None)
            previous.read(manifest_path)
            if previous.has_section("libraries"):
                libraries.update(previous.items("libraries"))
        libraries[f"{platform}.{feature}{precision}.{args.arch}"] = f'"res://addons/gde_{name}/bin/{platform}/{lib.name}"'
        manifest = f'[configuration]\nentry_symbol = "{entry}"\ncompatibility_minimum = "4.8"\nreloadable = true\n\n[libraries]\n'
        manifest += "".join(f"{key} = {value}\n" for key, value in sorted(libraries.items()))
        manifest_path.write_text(manifest)
    for source, dest in [(folder / "csharp", addon / "csharp")]:
        if source.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            for p in source.glob("*.cs"):
                shutil.copy2(p, dest / p.name)
    for source in [folder / "licenses", folder / "NOTICE.md", folder / "NOTICE.txt", folder / "LICENSE", folder / "LICENSE.md"]:
        if source.is_dir():
            shutil.copytree(source, addon / "licenses", dirs_exist_ok=True)
        elif source.is_file():
            dest = addon / "licenses" / source.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
    if args.vendor_prefix:
        vendor = Path(args.vendor_prefix).resolve()
        if not vendor.is_relative_to(data):
            raise ValueError("Vendor payload must remain isolated under .egp-data")
        if (vendor / "licenses").is_dir():
            shutil.copytree(vendor / "licenses", addon / "licenses", dirs_exist_ok=True)
    vendors = {"box2d": ("box2d", "LICENSE"), "box3d": ("box3d", "LICENSE"), "opus": ("opus", "COPYING"), "limboai": ("limboai", "LICENSE.md"), "glaze": ("glaze", "LICENSE"), "fastnoise2": ("FastNoise2", "LICENSE")}
    if args.module in vendors:
        vendor, license_name = vendors[args.module]
        source = folder / vendor / license_name
        if source.is_file():
            dest = addon / "licenses" / (vendor + "-" + license_name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
    if args.library:
        # Every native addon links EGP-CPP (godot-cpp) statically, so its license travels with the library.
        source = root / "egp-gde/godot-cpp/LICENSE.md"
        if source.is_file():
            dest = addon / "licenses/godot-cpp-LICENSE.md"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
    if args.module == "limboai":
        shutil.copytree(folder / "limboai/icons", prefix / "addons/limboai/icons", dirs_exist_ok=True)
    receipt = {"module": args.module, "shared_producer": "egp-gde-shared", "shared_source_sha256": shared_hash, "platform": args.platform, "arch": args.arch, "mode": args.mode, "precision": args.precision,
               "files": {p.relative_to(prefix).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in addon.rglob("*") if p.is_file() and p.name != "xmake-install-receipt.json"}}
    (addon / "xmake-install-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
