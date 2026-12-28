"""Read-only validation of explicitly released binding-consumer inputs."""
import argparse
import json
from pathlib import Path
import re
import sys
sys.dont_write_bytecode = True
import bindings_projection


def engine_only_api(actual, expected):
    """Remove only metadata proved to belong to collected extension classes."""
    result = dict(actual)
    extension_types = {c["name"] for c in actual["classes"] if c.get("api_type") == "extension"}
    result["classes"] = [c for c in actual["classes"] if c.get("api_type") != "extension"]
    core_types = {c["name"] for c in expected["classes"]}
    core_singletons = {s["name"] for s in expected.get("singletons", [])}
    if "singletons" in actual:
        singletons = actual["singletons"]
        names = [s.get("name") for s in singletons]
        # Ambiguous/duplicate entries are retained for exact comparison failure.
        if all(isinstance(name, str) for name in names) and len(names) == len(set(names)):
            result["singletons"] = [s for s in singletons if not (
                set(s) == {"name", "type"} and s["name"] not in core_singletons
                and s["type"] in extension_types and s["type"] not in core_types)]
            if not result["singletons"] and "singletons" not in expected:
                del result["singletons"]
    return result


def _json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate manifest/receipt key: {key}")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)


def _file(row):
    if not isinstance(row, dict) or set(row) != {"path", "sha256"}:
        raise ValueError("Prebuilt file record requires exactly path/sha256")
    if not isinstance(row["path"], str) or not Path(row["path"]).is_absolute():
        raise ValueError("Prebuilt paths must be absolute")
    if not isinstance(row["sha256"], str) or not re.fullmatch("[0-9a-f]{64}", row["sha256"]):
        raise ValueError("Prebuilt file requires full lowercase SHA256")
    path = Path(row["path"]).resolve(strict=True)
    if not path.is_file() or bindings_projection.digest(path) != row["sha256"]:
        raise ValueError(f"Prebuilt file hash mismatch: {path}")
    return {"path": str(path), "sha256": row["sha256"]}


def validate(manifest, expected_sha256, *, mode, platform, arch, precision, prefix, editor=None, api=None):
    manifest = _file({"path": str(manifest), "sha256": expected_sha256})
    document = _json(manifest["path"])
    required = {"schema", "mode", "platform", "arch", "precision", "prefix", "editor", "editor_runtime",
                "core_api", "editor_api_receipt", "csgen", "native_receipts"}
    if not isinstance(document, dict) or set(document) != required or document["schema"] != "egp-bindings-prebuilt-inputs-1":
        raise ValueError("Wrong typed prebuilt bindings manifest")
    arch = {"x64": "x86_64"}.get(arch, arch)
    if mode not in ("debug", "release") or platform not in ("linux", "windows") or precision not in ("single", "double"):
        raise ValueError("Unsupported prebuilt bindings configuration")
    for name, expected in [("mode", mode), ("platform", platform), ("arch", arch), ("precision", precision)]:
        if document[name] != expected:
            raise ValueError(f"Prebuilt {name} conflicts with configured selection")
    prefix = Path(prefix).resolve(strict=True)
    if not isinstance(document["prefix"], str) or not Path(document["prefix"]).is_absolute() or Path(document["prefix"]).resolve(strict=True) != prefix:
        raise ValueError("Prebuilt prefix conflicts with configured install project")
    selected_editor, core_api = _file(document["editor"]), _file(document["core_api"])
    if editor and Path(editor).resolve(strict=True) != Path(selected_editor["path"]):
        raise ValueError("Explicit editor conflicts with prebuilt editor")
    if api and Path(api).resolve(strict=True) != Path(core_api["path"]):
        raise ValueError("Explicit API conflicts with prebuilt core API")
    api_document = _json(core_api["path"])
    header = api_document.get("header", {})
    if (header.get("version_major"), header.get("version_minor")) != (4, 9) or not isinstance(api_document.get("classes"), list) or any(c.get("api_type") == "extension" for c in api_document["classes"]):
        raise ValueError("Expected matching engine-only EGP4.9 API")
    api_receipt = _file(document["editor_api_receipt"])
    proof = _json(api_receipt["path"])
    if type(proof.get("exit")) is not int or proof["exit"] != 0 or proof.get("editor_sha256") != selected_editor["sha256"] or proof.get("api_sha256") != core_api["sha256"]:
        raise ValueError("Prebuilt editor/core API receipt does not bind this pair")
    if not isinstance(document["editor_runtime"], list) or not document["editor_runtime"]:
        raise ValueError("Editor managed runtime closure required")
    runtime = [_file(row) for row in document["editor_runtime"]]
    runtime_paths = {row["path"] for row in runtime}
    assemblies = Path(selected_editor["path"]).parent / "GodotSharp/Api/Debug"
    if not {str((assemblies / name).resolve()) for name in ("GodotPlugins.dll", "GodotPlugins.runtimeconfig.json", "GodotSharp.dll", "GodotSharpEditor.dll")}.issubset(runtime_paths):
        raise ValueError("Prebuilt editor lacks hash-bound matching managed runtime files")
    csgen = document["csgen"]
    if not isinstance(csgen, dict) or set(csgen) != {"entry", "files"} or not isinstance(csgen["files"], list):
        raise ValueError("Typed csgen entry/files closure required")
    files = [_file(row) for row in csgen["files"]]
    paths = {row["path"] for row in files}
    if len(paths) != len(files) or not isinstance(csgen["entry"], str) or not Path(csgen["entry"]).is_absolute():
        raise ValueError("Duplicate/invalid csgen closure paths")
    entry = Path(csgen["entry"]).resolve(strict=True)
    if entry.name != "gde-csgen.dll" or str(entry) not in paths or any(Path(p).parent != entry.parent for p in paths):
        raise ValueError("csgen must be an app-local hash-bound gde-csgen.dll closure")
    names = {Path(p).name for p in paths}
    apphost = "gde-csgen.exe" if platform == "windows" else "gde-csgen"
    if not {entry.name, "gde-csgen.deps.json", "gde-csgen.runtimeconfig.json", "gde-csgen.pdb", apphost}.issubset(names):
        raise ValueError("Incomplete csgen producer closure")
    dependencies = _json(entry.with_suffix(".deps.json"))
    for target in dependencies.get("targets", {}).values():
        for library in target.values():
            for section in ("runtime", "native", "runtimeTargets"):
                for asset in library.get(section, {}):
                    if Path(asset).name not in names:
                        raise ValueError(f"Missing declared csgen runtime asset: {asset}")
    if not dependencies.get("targets"):
        raise ValueError("csgen dependency declaration lacks targets")
    runtime_options = _json(entry.with_suffix(".runtimeconfig.json")).get("runtimeOptions", {})
    framework = runtime_options.get("framework", {})
    if framework.get("name") != "Microsoft.NETCore.App" or framework.get("version") != "11.0.1":
        raise ValueError("csgen requires a declared .NET11 framework")
    if runtime_options.get("rollForward") != "LatestPatch" or runtime_options.get("tfm") != "net11.0":
        raise ValueError("csgen requires net11.0 and exact .NET11 LatestPatch runtime policy")
    if not isinstance(document["native_receipts"], list) or not document["native_receipts"]:
        raise ValueError("Native install receipts required")
    receipts = [_file(row) for row in document["native_receipts"]]
    projection = bindings_projection.plan(prefix, sorted((prefix / "addons").rglob("*.gdextension")), mode, platform, arch, precision)
    if not projection["manifests"]:
        raise ValueError("No installed native addon set")
    required_receipts = {(str(prefix / row["producer_receipt"]), row["producer_receipt_sha256"]) for row in projection["manifests"]}
    if len(receipts) != len(required_receipts) or {(row["path"], row["sha256"]) for row in receipts} != required_receipts:
        raise ValueError("Native receipt inventory differs from actual installed manifest set")
    return {"manifest": manifest, "mode": mode, "platform": platform, "arch": arch, "precision": precision,
            "prefix": str(prefix), "editor": selected_editor, "core_api": core_api,
            "editor_api_receipt": api_receipt, "editor_runtime": runtime,
            "generator": str(entry), "csgen_files": files, "native_receipts": receipts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "sha256", "mode", "platform", "arch", "precision", "prefix"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--editor")
    parser.add_argument("--api")
    args = parser.parse_args()
    result = validate(args.manifest, args.sha256, mode=args.mode, platform=args.platform, arch=args.arch,
                      precision=args.precision, prefix=args.prefix, editor=args.editor, api=args.api)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
