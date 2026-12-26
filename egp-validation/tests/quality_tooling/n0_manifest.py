#!/usr/bin/env python3
"""Compare the N0 registry and dependency declarations with explicit local Git commits.

Run from the integration workspace or pass --workspace. The JSON on stdout is
source evidence only. Exit 1 means a mismatch or unavailable required evidence.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import platform
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET


DEPENDENCIES = "egp-tools/xmake/dependencies/"
REGISTRY = "egp-validation/tests/quality_registry.json"
BASELINE_ROOT = "83e2c76c19d00b7154dda4cd055423f051367cf4"
SCRIPT = "egp-validation/tests/quality_tooling/n0_manifest.py"
ADDITIVE_ID = "n0-registry-inputs"
GDE_INVENTORY = {
    "opus": "egp-gde/gde-opus/opus",
    "glaze": "egp-gde/gde-glaze/glaze",
    "fastnoise2": "egp-gde/gde-fastnoise2/FastNoise2",
    "limboai": "egp-gde/gde-limboai/limboai",
    "egp-cpp-external-headers": "egp-gde/godot-cpp/include/godot_cpp/thirdparty",
}
GDE_GITLINKS = {
    "godot-cpp", "gde-fastnoise2/FastNoise2", "gde-friflo-ecs/Friflo.Engine.ECS",
    "gde-glaze/glaze", "gde-limboai/limboai", "gde-litenet/LiteEntitySystem",
    "gde-litenet/LiteNetLib", "gde-opus/opus",
}
OPTIONAL_INPUTS = (
    "thirdparty/thorvg/src/modules/jpg/external/tvgJpgLoader.cpp",
    "thirdparty/thorvg/src/modules/webp/external/tvgWebpLoader.cpp",
)
OPTIONAL_LIBRARIES = ("thirdparty/vulkan", "thirdparty/libwebp", "thirdparty/libjpeg-turbo")


def digest(data):
    return sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


class GitReadError(ValueError):
    pass


def git(repo, *args, request=None):
    process = subprocess.run(
        ["git", "--no-optional-locks", "--no-lazy-fetch", "--no-replace-objects", "-C", str(repo), *args],
        input=request, capture_output=True,
    )
    if process.returncode:
        raise GitReadError(f"git {args[0]} failed reading required local metadata")
    return process.stdout


def tree_at(repo, revision):
    if Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() != repo.resolve():
        raise ValueError("required local repository is unavailable")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("revisions must be full lowercase Git commit IDs")
    if git(repo, "rev-parse", "--verify", revision + "^{commit}").decode().strip() != revision:
        raise ValueError("requested object is not the exact commit")
    entries = {}
    for record in git(repo, "ls-tree", "-r", "-z", revision).split(b"\0"):
        if record:
            metadata, name = record.split(b"\t", 1)
            entries[name.decode()] = tuple(metadata.decode().split())
    return entries


def blobs(repo, ids):
    """Read requested blobs in bounded batches; Git does no checkout filtering."""
    for offset in range(0, len(ids), 64):
        batch = ids[offset:offset + 64]
        output = git(repo, "cat-file", "--batch", request=("\n".join(batch) + "\n").encode())
        position = 0
        for oid in batch:
            end = output.index(b"\n", position)
            header = output[position:end].split()
            if len(header) != 3 or header[:2] != [oid.encode(), b"blob"]:
                raise ValueError("required Git blob is unavailable")
            position = end + 1
            size = int(header[2])
            yield oid, output[position:position + size]
            position += size + 1


def input_hashes(repo, tree, paths):
    selected = {path: tree[path] for path in paths if path in tree and tree[path][1] == "blob"}
    hashes = {oid: digest(data) for oid, data in blobs(repo, sorted({row[2] for row in selected.values()}))}
    return {path: {"mode": mode, "blob": oid, "sha256": hashes[oid]}
            for path, (mode, _, oid) in sorted(selected.items())}


def json_blob(repo, tree, path):
    _, kind, oid = tree[path]
    if kind != "blob":
        raise ValueError(f"expected a tracked manifest: {path}")
    _, raw = next(blobs(repo, [oid]))
    return json.loads(raw), {"blob": oid, "sha256": digest(raw)}


def links(tree):
    return {name: oid for name, (mode, kind, oid) in sorted(tree.items())
            if mode == "160000" and kind == "commit"}


def modules_check(repo, tree, data):
    vendor = {name for name, entry in tree.items() if name.startswith("thirdparty/") and entry[1] == "blob"}
    chosen = set(OPTIONAL_INPUTS)
    includes = set(OPTIONAL_LIBRARIES)
    for group in data["groups"]:
        chosen.update(group.get("files", []))
        chosen.update(group.get("headers", []))
        if group.get("transcoder"):
            chosen.add(group["transcoder"])
        includes.update(group.get("includedirs", []))
        includes.update(group.get("exports", {}).get("includedirs", []))
    observed = input_hashes(repo, tree, vendor | chosen)
    missing_selected = chosen - observed.keys()
    libraries = {"/".join(path.split("/")[:2]) for path in includes if path.startswith("thirdparty/")}
    missing_libraries = {path for path in libraries if not any(s.startswith(path + "/") for s in vendor)}
    expected = data["input_sha256"]
    shared = expected.keys() & observed.keys()
    mismatches = {name: {"expected": expected[name], "actual": observed[name]["sha256"]}
                  for name in sorted(shared) if expected[name] != observed[name]["sha256"]}
    result = {
        "recorded": len(expected), "observed": len(observed), "matching": len(shared) - len(mismatches),
        "different_bytes": mismatches, "missing_recorded": sorted(expected.keys() - observed.keys()),
        "extra_inputs": sorted(observed.keys() - expected.keys()), "missing_selected": sorted(missing_selected),
        "missing_vendor_libraries": sorted(missing_libraries),
        "observed_inputs_sha256": digest(canonical(observed)),
    }
    result["status"] = "match" if not any(result[key] for key in (
        "different_bytes", "missing_recorded", "extra_inputs", "missing_selected", "missing_vendor_libraries"
    )) else "mismatch"
    return result, observed


def folder_receipt(files, prefix, excluded):
    """Match inventory.py's sorted files-first directory walk and file-kind format."""
    selected = [(path.removeprefix(prefix + "/"), row) for path, row in files.items()
                if path.startswith(prefix + "/") and path not in excluded]
    ordered = sorted(selected, key=lambda pair: (pair[0].split("/")[:-1], pair[0].rsplit("/", 1)[-1]))
    content = sha256()
    for path, row in ordered:
        kind = "symlink" if row["mode"] == "120000" else "file"
        content.update(f"{kind}\0{path}\0{row['sha256']}\n".encode())
    return len(ordered), content.hexdigest()


def patch_ledger(row, files, prefix):
    # inventory.py declares every .patch blob under the library source.
    observed = {row["source"] + "/" + path.removeprefix(prefix + "/"): meta["sha256"]
                for path, meta in files.items() if path.startswith(prefix + "/") and path.endswith(".patch")}
    declarations = row.get("patches")
    if not isinstance(declarations, list):
        return {"status": "unverified", "reason": "missing patch declarations"}
    declared = {patch["path"]: patch["sha256"] for patch in declarations}
    duplicates = sorted(path for path, count in Counter(patch["path"] for patch in declarations).items() if count > 1)
    missing = sorted(observed.keys() - declared.keys())
    extra = sorted(declared.keys() - observed.keys())
    changed = {path: {"declared": declared[path], "blob": observed[path]}
               for path in sorted(declared.keys() & observed.keys()) if declared[path] != observed[path]}
    return {"status": "mismatch" if duplicates or missing or extra or changed else "match",
            "observed": len(observed), "declared": len(declarations), "duplicates": duplicates,
            "missing_declarations": missing, "unexpected_declarations": extra, "different_digests": changed}


def inventory_check(inventory, engine_files, nested):
    result = {}
    for row in inventory["libraries"]:
        if row["id"] in result:
            raise ValueError("inventory contains duplicate library IDs")
        source = row["source"]
        if source.startswith("egp-engine/"):
            source = source.removeprefix("egp-engine/")
            files = engine_files
            revision = None
            excluded = {item["path"].removeprefix("egp-engine/") for item in row.get("excluded_generated_files", [])}
        else:
            relative = source.removeprefix("egp-gde/")
            owner = next((path for path in nested if relative == path or relative.startswith(path + "/")), None)
            if owner is None or nested[owner]["status"] != "available":
                result[row["id"]] = {"status": "unverified"}
                continue
            repo, tree = nested[owner]["objects"]
            revision = nested[owner]["recorded"]
            source = relative.removeprefix(owner).lstrip("/")
            selected = [name for name in tree if not source or name.startswith(source + "/")]
            if not source:
                files = {"source/" + name: value for name, value in input_hashes(repo, tree, selected).items()}
                source = "source"
            else:
                files = input_hashes(repo, tree, selected)
            excluded = set()
        count, hashed = folder_receipt(files, source, excluded)
        qualification = row.get("source_qualification")
        expected = (row["file_count"], row["source_sha256"])
        if qualification:
            blob_rows = [item for item in qualification["representations"] if item["name"] == "complete-git-blobs"]
            if len(blob_rows) != 1 or qualification["revision"] != revision:
                result[row["id"]] = {"status": "unverified", "reason": "missing or mismatched Git-blob qualification"}
                continue
            expected = (blob_rows[0]["file_count"], blob_rows[0]["sha256"])
        patches = patch_ledger(row, files, source)
        matches = (count, hashed) == expected and (not row.get("revision") or row["revision"] == revision)
        result[row["id"]] = {"status": patches["status"] if matches else "mismatch", "file_count": count,
                             "sha256": hashed, "expected_file_count": expected[0],
                             "expected_sha256": expected[1], "revision": revision, "patches": patches}
    return result


def transport_check(root, root_tree, gde_links, nested):
    name = "gde-litenet/LiteNetLib"
    driver = "egp-tools/xmake/managed/metadata.py"
    evidence = input_hashes(root, root_tree, [driver])
    if not evidence or nested.get(name, {}).get("status") != "available":
        return {"status": "unverified"}
    _, source = next(blobs(root, [evidence[driver]["blob"]]))
    pin = re.search(rb'^LITENET_REV = "([0-9a-f]{40})"$', source.replace(b"\r\n", b"\n"), re.M)
    if not pin:
        return {"status": "unverified", "driver": evidence[driver]}
    repo, tree = nested[name]["objects"]
    selected = [name for name in tree if name.startswith("LiteNetLib/") or name in ("LICENSE.txt", "README.md", "LNL.png")]
    inputs = input_hashes(repo, tree, selected)
    if not {"LiteNetLib/LiteNetLib.csproj", "LICENSE.txt", "README.md", "LNL.png"} <= inputs.keys():
        return {"status": "unverified", "reason": "missing transport build input"}
    _, project = next(blobs(repo, [inputs["LiteNetLib/LiteNetLib.csproj"]["blob"]]))
    props = ET.fromstring(project)
    versions = {key: props.findtext(".//" + key) for key in ("PackageVersion", "AssemblyVersion")}
    expected = pin[1].decode()
    actual = gde_links[name]
    matches = actual == expected and all(version == "2.1.6" for version in versions.values())
    return {"status": "match" if matches else "mismatch", "recorded": actual, "required": expected,
            "versions": versions, "driver": evidence[driver], "files": len(inputs),
            "inputs_sha256": digest(canonical(inputs))}


def registry_check(registry, baseline, repositories):
    entries = registry["entries"]
    ids = [entry["id"] for entry in entries]
    if len(ids) != len(set(ids)):
        raise ValueError("registry contains duplicate entry IDs")
    expected = {row["id"]: (row["kind"], sorted(row["platforms"])) for row in baseline["entries"]}
    expected[ADDITIVE_ID] = ("source-check", ["linux", "windows"])
    actual = {row["id"]: (row["kind"], sorted(row["platforms"])) for row in entries}
    missing_ids = sorted(expected.keys() - actual.keys())
    extra_ids = sorted(actual.keys() - expected.keys())
    changed = {entry_id: {"expected": expected[entry_id], "actual": actual[entry_id]}
               for entry_id in sorted(expected.keys() & actual.keys()) if expected[entry_id] != actual[entry_id]}
    expected_platforms = Counter(platform for _, platforms in expected.values() for platform in platforms)
    actual_platforms = Counter(platform for _, platforms in actual.values() for platform in platforms)
    membership_matches = not (missing_ids or extra_ids or changed) and expected_platforms == actual_platforms
    references = [path for entry in entries for path in entry["inputs"]]
    inputs = {}
    for prefix, (repo, tree) in repositories.items():
        paths = {path.removeprefix(prefix) for path in references
                 if path.startswith(prefix) and (prefix or not path.startswith(("egp-engine/", "egp-gde/")))}
        inputs.update({prefix + path: row for path, row in input_hashes(repo, tree, paths).items()})
    result = {}
    for entry in entries:
        missing = sorted(set(entry["inputs"]) - inputs.keys())
        result[entry["id"]] = {
            "missing": missing,
            "input_identity_sha256": None if missing else digest(canonical(
                {"entry": entry, "inputs": [inputs[path] for path in entry["inputs"]]})),
        }
    return {
        "membership_status": "match" if membership_matches else "mismatch",
        "missing_ids": missing_ids, "extra_ids": extra_ids, "changed_kind_or_platform": changed,
        "platform_counts": dict(actual_platforms), "expected_platform_counts": dict(expected_platforms),
        "kind_counts": dict(Counter(entry["kind"] for entry in entries)),
        "entries": len(entries), "declared_references": len(references), "distinct_inputs": len(set(references)),
        "resolved_references": sum(path in inputs for path in references),
        "missing_inputs": sorted(set(references) - inputs.keys()), "by_entry": result, "inputs": inputs,
    }


def compare(root, root_rev, engine_rev, gde_rev):
    engine, gde = root / "egp-engine", root / "egp-gde"
    root_tree = tree_at(root, root_rev)
    engine_tree = tree_at(engine, engine_rev)
    gde_tree = tree_at(gde, gde_rev)
    root_links, gde_links = links(root_tree), links(gde_tree)
    selected = {"egp-engine": engine_rev, "egp-gde": gde_rev}
    pins = {name: {"selected": revision, "recorded": root_links.get(name),
                   "status": "match" if root_links.get(name) == revision else "mismatch"}
            for name, revision in selected.items()}
    nested = {}
    for path, revision in gde_links.items():
        repo = gde / path
        try:
            tree = tree_at(repo, revision)
        except (OSError, ValueError):
            nested[path] = {"status": "unverified", "recorded": revision}
        else:
            nested[path] = {"status": "available", "recorded": revision,
                            "child_gitlinks": links(tree), "objects": (repo, tree)}

    modules, module_blob = json_blob(root, root_tree, DEPENDENCIES + "engine-modules.json")
    inventory, inventory_blob = json_blob(root, root_tree, DEPENDENCIES + "inventory.json")
    registry, registry_blob = json_blob(root, root_tree, REGISTRY)
    baseline_tree = root_tree if root_rev == BASELINE_ROOT else tree_at(root, BASELINE_ROOT)
    baseline, baseline_blob = json_blob(root, baseline_tree, REGISTRY)
    observed_gde = {row["id"]: row["source"] for row in inventory["libraries"]
                    if not row["source"].startswith("egp-engine/")}
    gde_membership = {
        "missing_inventory_ids": sorted(GDE_INVENTORY.keys() - observed_gde.keys()),
        "extra_inventory_ids": sorted(observed_gde.keys() - GDE_INVENTORY.keys()),
        "changed_inventory_sources": {name: {"expected": GDE_INVENTORY[name], "actual": observed_gde[name]}
                                      for name in sorted(GDE_INVENTORY.keys() & observed_gde.keys())
                                      if GDE_INVENTORY[name] != observed_gde[name]},
        "missing_gitlinks": sorted(GDE_GITLINKS - gde_links.keys()),
        "extra_gitlinks": sorted(gde_links.keys() - GDE_GITLINKS),
    }
    module_result, engine_files = modules_check(engine, engine_tree, modules)
    libraries = inventory_check(inventory, engine_files, nested)
    folders = {"egp-engine/" + "/".join(path.split("/", 2)[:2]) for path in engine_files
               if path.startswith("thirdparty/") and path.count("/") >= 2}
    missing_inventory = sorted(folders - {row["source"] for row in inventory["libraries"]})
    transport = transport_check(root, root_tree, gde_links, nested)
    registry_result = registry_check(registry, baseline, {"": (root, root_tree), "egp-engine/": (engine, engine_tree),
                                                 "egp-gde/": (gde, gde_tree)})
    bridge = ("gde-joltln-compat/csharp/JoltLNSession.cs", "gde-litenet/src/GodotLiteNet.csproj", "xmake/install.py")
    gde_inputs = input_hashes(gde, gde_tree, bridge)
    missing_bridge = sorted(set(bridge) - gde_inputs.keys())
    comparable = (all(pin["status"] == "match" for pin in pins.values())
                  and module_result["status"] == "match"
                  and bool(libraries) and all(row["status"] == "match" for row in libraries.values())
                  and not missing_inventory and not any(gde_membership.values()) and transport["status"] == "match"
                  and bool(nested) and all(row["status"] == "available" for row in nested.values())
                  and registry_result["membership_status"] == "match"
                  and not registry_result["missing_inputs"] and not missing_bridge)
    return {
        "schema": 1, "scope": "committed source metadata only", "status": "match" if comparable else "incomplete",
        "revisions": {"root": root_rev, "engine": engine_rev, "gde": gde_rev},
        "root_gitlinks": root_links, "selected_children": pins, "engine_gitlinks": links(engine_tree),
        "gde_membership": gde_membership,
        "gde_children": {name: {k: v for k, v in row.items() if k != "objects"} for name, row in nested.items()},
        "manifests": {"engine_modules": module_blob, "inventory": inventory_blob, "quality_registry": registry_blob,
                      "registry_baseline": {"revision": BASELINE_ROOT, **baseline_blob}},
        "engine_modules": module_result, "library_inventory": libraries,
        "missing_engine_inventory_sources": missing_inventory, "litenet_transport": transport,
        "external_inputs": {"status": "declared_only", "inputs": inventory.get("external_pinned_inputs", [])},
        "gde_bridge_inputs": gde_inputs, "missing_gde_bridge_inputs": missing_bridge, "registry": registry_result,
    }


def executor(args):
    identity = {
        "script": SCRIPT,
        "script_sha256": digest(Path(__file__).read_bytes()),
        "python": platform.python_version(),
        "python_implementation": sys.implementation.name,
        "arguments": ["--root", args.root, "--engine", args.engine, "--gde", args.gde],
        "working_directory": "integration workspace root",
    }
    try:
        identity["git"] = git(args.workspace, "--version").decode().strip()
    except (OSError, GitReadError):
        identity["git"] = None
    return identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path.cwd())
    for name in ("root", "engine", "gde"):
        parser.add_argument("--" + name, required=True, help=f"full {name} commit ID")
    args = parser.parse_args()
    identity = executor(args)
    try:
        result = compare(args.workspace.resolve(), args.root, args.engine, args.gde)
    except GitReadError as error:
        result = {"schema": 1, "status": "unverified", "error": str(error)}
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError):
        result = {"schema": 1, "status": "unverified", "error": "required local source metadata could not be read or parsed"}
    if identity["git"] is None:
        result["status"] = "unverified"
        result["error"] = "Git version could not be recorded"
    result["executor"] = identity
    print(canonical(result).decode("ascii"))
    return 0 if result["status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main())
