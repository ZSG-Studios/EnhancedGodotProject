"""Build-time EGP-CPP/API/docs generators; never import SCons or modify source."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import sys
sys.dont_write_bytecode = True
from paths import data_root, build_env, engine_tool_args

sys.dont_write_bytecode = True


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_changed(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = data.encode() if isinstance(data, str) else data
    if not path.is_file() or path.read_bytes() != data:
        path.write_bytes(data)


def safe_output(data, output):
    output = Path(output).resolve()
    if not output.is_relative_to(data):
        raise ValueError(f"Generated output must be under {data}: {output}")
    output.mkdir(parents=True, exist_ok=True)
    return output


def require_editor_runtime(editor):
    # TOOLS_ENABLED uses adjacent GodotSharp/Api/Debug (godotsharp_dirs.cpp).
    # gd_mono.cpp loads GodotPlugins plus its runtimeconfig; the managed plugin
    # initializes GodotSharp and the editor API. Hostfxr resolution/overrides
    # remain the engine's responsibility, not a bundled-runtime requirement.
    assemblies = editor.parent / "GodotSharp/Api/Debug"
    required = ("GodotPlugins.dll", "GodotPlugins.runtimeconfig.json",
                "GodotSharp.dll", "GodotSharpEditor.dll")
    missing = [name for name in required if not (assemblies / name).is_file()]
    problem = "missing " + ", ".join(missing) if missing else None
    if not problem:
        try:
            config = json.loads((assemblies / "GodotPlugins.runtimeconfig.json").read_text(encoding="utf-8-sig"))
            if not isinstance(config, dict) or not isinstance(config.get("runtimeOptions"), dict):
                problem = "GodotPlugins.runtimeconfig.json lacks runtimeOptions"
        except (OSError, UnicodeError, ValueError) as error:
            problem = f"invalid GodotPlugins.runtimeconfig.json ({error})"
    if problem:
        raise ValueError(
            f"Cannot launch API collection with editor {editor}: {assemblies}: {problem}. "
            "Build/stage the matching egp-sdk beside this editor, select an SDK-backed "
            "--egp_editor, or supply --egp_api=<matching engine-only extension_api.json>. "
            "DOTNET_ROOT overrides select the .NET host; they do not relocate GodotSharp assemblies."
        )


def engine_api(root, editor, api, data=None):
    data = data_root(root) if data is None else data
    if api:
        api = Path(api).resolve()
        if not api.is_file():
            raise ValueError(f"Engine API missing: {api}")
        header = json.loads(api.read_text())["header"]
        if (header.get("version_major"), header.get("version_minor")) != (4, 9):
            raise ValueError(f"Expected matching EGP 4.9 engine-only API, got {header}")
        return api
    if not editor or not Path(editor).is_file():
        raise ValueError("Supply --egp_editor=<matching EGP editor> or --egp_api=<engine-only dump>; otherwise build egp-engine first")
    editor = Path(editor).resolve()
    key = digest(editor)
    cache = safe_output(data, data / "cache/godot-api" / key)
    api = cache / "extension_api.json"
    receipt = cache / "xmake-api-receipt.json"
    if api.is_file() and receipt.is_file():
        saved = json.loads(receipt.read_text())
        if (saved.get("editor_sha256") == key and saved.get("api_sha256") == digest(api)
                and saved.get("tooling_args") == engine_tool_args()):
            return api
    require_editor_runtime(editor)
    # Engine-only scratch project prevents extension/native project contamination.
    project = cache / "xmake-dump"
    project.mkdir(exist_ok=True)
    write_changed(project / "project.godot", 'config_version=5\n[physics]\n2d/physics_engine="Dummy"\n3d/physics_engine="Dummy"\n')
    command = [str(editor), *engine_tool_args(), "--path", str(project), "--log-file", str(cache / "engine.log"), "--dump-extension-api", "--quit"]
    with (cache / "dump.log").open("w") as log:
        result = subprocess.run(command, cwd=project, env=build_env(data), stdout=log, stderr=subprocess.STDOUT)
    if result.returncode or not (project / "extension_api.json").is_file():
        raise RuntimeError(f"API generation exit {result.returncode}; see {cache / 'dump.log'}")
    shutil.copyfile(project / "extension_api.json", api)
    write_changed(receipt, json.dumps({"command": command, "tooling_args": engine_tool_args(), "cwd": str(project), "exit": result.returncode,
                                     "editor_sha256": key, "api_sha256": digest(api)}, indent=2))
    return api


def bindings(args):
    root = Path(args.root).resolve()
    data = data_root(root, args.data_root)
    output = safe_output(data, args.output)
    cpp = root / "egp-gde/godot-cpp"
    api = engine_api(root, args.editor, args.api, data)
    inputs = [Path(__file__), Path(__file__).with_name("paths.py"), api, cpp / "binding_generator.py", cpp / "build_profile.py", cpp / "make_interface_header.py", cpp / "gdextension/gdextension_interface.json"]
    profiles = [Path(p).resolve() for p in args.profile] if args.profile else sorted((root / "egp-gde").glob("gde-*/build_profile.json"))
    inputs += profiles
    receipt = {"inputs": {str(p): digest(p) for p in inputs}, "precision": args.precision, "bits": "64", "shards": 128, "optional_classes": sorted(args.optional_class)}
    stamp = output / "bindings-receipt.json"
    metadata = [output / "profile.json", output / "extension_api.json"]
    if args.profile:
        metadata.append(output / "profile-availability.json")
    required = {str(p) for p in metadata}
    required.update(str(output / "shards" / f"bindings_{index:03}.cpp") for index in range(128))
    if stamp.is_file():
        saved = json.loads(stamp.read_text())
        tracked = saved.get("outputs")
        # Old/incomplete receipts must regenerate: all downstream metadata and
        # fixed shards are required, and an empty inventory is never a hit.
        if (saved.get("request") == receipt and isinstance(tracked, dict) and tracked
                and required.issubset(tracked)
                and any(Path(p).is_relative_to(output / "gen") for p in tracked)
                and all(Path(p).is_file() and digest(p) == h for p, h in tracked.items())):
            return
    sys.path.insert(0, str(cpp))
    from build_profile import generate_trimmed_api
    from binding_generator import generate_bindings
    enabled = sorted({name for p in profiles for name in json.loads(p.read_text()).get("enabled_classes", [])})
    if args.profile:
        available = {c["name"] for c in json.loads(api.read_text())["classes"]}
        missing = sorted(set(enabled) - available)
        unsupported = sorted(set(missing) - set(args.optional_class))
        if unsupported:
            raise ValueError("Selected CPP profile requires absent engine API classes: " + ", ".join(unsupported))
        enabled = sorted(set(enabled) - set(missing))
        write_changed(output / "profile-availability.json", json.dumps({"available": enabled, "excluded_absent_optional_classes": missing}, indent=2))
    write_changed(output / "profile.json", json.dumps({"enabled_classes": enabled}, indent=2))
    trimmed = generate_trimmed_api(str(api), str(output / "profile.json"))
    write_changed(output / "extension_api.json", json.dumps(trimmed))
    # The upstream generator clears only its disposable gen directory. Generate
    # to a temporary tree, then update changed bytes to retain incremental mtimes.
    with tempfile.TemporaryDirectory(dir=output, prefix="generate-") as temporary:
        generate_bindings(str(output / "extension_api.json"), str(cpp / "gdextension/gdextension_interface.json"), True,
                          bits="64", precision=args.precision, output_dir=temporary)
        gen = Path(temporary) / "gen"
        wanted = {p.relative_to(gen) for p in gen.rglob("*") if p.is_file()}
        for rel in wanted:
            write_changed(output / "gen" / rel, (gen / rel).read_bytes())
        for p in (output / "gen").rglob("*"):
            if p.is_file() and p.relative_to(output / "gen") not in wanted:
                p.unlink()  # generated-only stale outputs, never authored files
    groups = [[] for _ in range(128)]
    for p in sorted((output / "gen/src").rglob("*.cpp")):
        key = str(p.relative_to(output / "gen/src"))
        slot = int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(groups)
        groups[slot].append(p)
    for index, files in enumerate(groups):
        content = "// Generated EGP-CPP compilation shard.\n" + "".join(f'#include "{p.as_posix()}"\n' for p in files)
        write_changed(output / "shards" / f"bindings_{index:03}.cpp", content)
    outputs = metadata + [p for d in [output / "gen", output / "shards"] for p in d.rglob("*") if p.is_file()]
    write_changed(stamp, json.dumps({"request": receipt, "api": str(api), "outputs": {str(p): digest(p) for p in outputs}}, indent=2))


def docs(args):
    root = Path(args.root).resolve()
    data = data_root(root, args.data_root)
    output = safe_output(data, Path(args.output).parent) / Path(args.output).name
    cpp = root / "egp-gde/godot-cpp"
    sys.path.insert(0, str(cpp))
    from doc_source_generator import generate_doc_source
    files = sorted(Path(args.source).rglob("*.xml"))
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        temp = Path(temporary) / "docs.cpp"
        generate_doc_source(str(temp), files)
        # Upstream uses randomized Python hash(bytes). Make this content stable.
        import re
        data = temp.read_text()
        data = re.sub(r'static const char \*_doc_data_hash = "[^"]*";',
                      'static const char *_doc_data_hash = "' + hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest() + '";', data)
        write_changed(output, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["bindings", "docs"])
    parser.add_argument("--root", required=True)
    parser.add_argument("--data-root")
    parser.add_argument("--output", required=True)
    parser.add_argument("--editor")
    parser.add_argument("--api")
    parser.add_argument("--precision", choices=["single", "double"], default="single")
    parser.add_argument("--source")
    parser.add_argument("--profile", action="append", default=[])
    parser.add_argument("--optional-class", action="append", default=[])
    args = parser.parse_args()
    (bindings if args.action == "bindings" else docs)(args)


if __name__ == "__main__":
    main()
