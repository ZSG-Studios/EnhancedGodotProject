#!/usr/bin/env python3
"""Stage a matching editor and SDK without installing into a live project."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "managed"))
import dotnet_contract
import shutil
import tempfile


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def contained(path, base):
    path, base = Path(path).resolve(), Path(base).resolve()
    if not path.is_relative_to(base):
        raise ValueError(f"Path escapes owned directory: {path}")
    return path


def sdk_inputs(managed, editor, allow_baseline=False):
    managed = Path(managed).resolve()
    receipt = json.loads((managed / "sdk-receipt.json").read_text())
    if not allow_baseline and receipt.get("native_xmake_provenance") is not True:
        raise ValueError("SDK used a baseline editor; native xmake bundle acceptance remains open")
    editor_hash = sha(editor)
    if receipt.get("editor_sha256") != editor_hash:
        raise ValueError("Editor hash does not match the editor that generated this SDK")
    files, seen = [], set()
    for row in receipt.get("artifacts", []):
        relative = PurePosixPath(row["path"])
        if relative.is_absolute() or ".." in relative.parts or "\\" in str(relative):
            raise ValueError(f"Invalid SDK artifact path: {relative}")
        if str(relative) in seen:
            raise ValueError(f"Duplicate SDK artifact: {relative}")
        seen.add(str(relative))
        source = contained(managed / Path(*relative.parts), managed)
        if not source.is_file() or sha(source) != row["sha256"]:
            raise ValueError(f"Stale or corrupted SDK artifact: {relative}")
        if relative.parts[:2] == ("sdk", "GodotSharp"):
            files.append((source, Path(*relative.parts[1:]), row["sha256"]))
    required = {f"sdk/GodotSharp/Api/{mode}/{name}.dll"
                for mode in ("Debug", "Release") for name in ("GodotSharp", "GodotSharpEditor", "GodotPlugins")}
    version = receipt["version"]
    required.update(f"sdk/GodotSharp/Tools/nupkgs/{name}.{version}.nupkg"
                    for name in ("GodotSharp", "GodotSharpEditor", "Godot.NET.Sdk", "Godot.SourceGenerators"))
    missing = required - seen
    if missing:
        raise ValueError("Incomplete SDK bundle: " + ", ".join(sorted(missing)))
    dotnet_contract.sdk_receipt(receipt)
    for mode in ("Debug", "Release"):
        dotnet_contract.runtime_config(managed / "sdk/GodotSharp/Api" / mode / "GodotPlugins.runtimeconfig.json")
    return receipt, files, editor_hash


def generated_root(root, explicit=None):
    if explicit is None:
        return Path(root).resolve() / ".egp-data"
    path = Path(explicit)
    if not path.is_absolute():
        raise ValueError("Explicit generated root must be absolute")
    path = path.resolve()
    if path.name != ".egp-data" or path.parent == path.parent.parent:
        raise ValueError("Explicit generated root requires isolated project/.egp-data")
    return path


def console_launcher(console, platform, editor_hash):
    """The Windows editor ships with its console launcher; no other platform has one."""
    if platform != "windows":
        if console is not None:
            raise ValueError("Only the Windows editor bundle has a console launcher")
        return None, None
    if console is None:
        raise ValueError("Windows editor bundle requires the console launcher (godot.console.exe)")
    console = Path(console).resolve()
    if not console.is_file() or not console.stat().st_size:
        raise ValueError(f"Console launcher is missing: {console}")
    console_hash = sha(console)
    if console_hash == editor_hash:
        raise ValueError("Console launcher must be the separate launcher program, not a copy of the editor")
    return console, console_hash


def stage(root, editor, managed, platform, arch, mode, allow_baseline=False, data_root=None, console=None):
    if platform not in ("linux", "windows"):
        raise ValueError("Supported editor bundle platforms are Linux and Windows")
    root, editor, managed = Path(root).resolve(), Path(editor).resolve(), Path(managed).resolve()
    receipt, sdk, editor_hash = sdk_inputs(managed, editor, allow_baseline)
    console, console_hash = console_launcher(console, platform, editor_hash)
    key = {"schema": 1, "editor": editor_hash, "sdk": receipt, "platform": platform, "arch": arch, "mode": mode}
    # Linux identities stay as they were; a Windows bundle is also bound to its launcher.
    if console_hash: key["console"] = console_hash
    identity = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:24]
    data = generated_root(root, data_root)
    base = contained(data / "build/xmake" / platform / arch / mode / "editor", data)
    base.mkdir(parents=True, exist_ok=True)
    final = contained(base / identity, base)
    executable = "godot.exe" if platform == "windows" else "godot"
    expected = [{"path": "bin/" + executable, "sha256": editor_hash}]
    # The launcher starts the executable whose name is its own without ".console".
    if console_hash: expected.append({"path": "bin/godot.console.exe", "sha256": console_hash})
    expected += [{"path": (Path("bin") / rel).as_posix(), "sha256": digest} for _, rel, digest in sdk]
    def verify(directory):
        for row in expected:
            artifact = contained(directory / row["path"], directory)
            if not artifact.is_file() or sha(artifact) != row["sha256"]:
                raise ValueError(f"Bundle verification failed: {row['path']}")
    if not final.exists():
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=base) as temporary:
            temporary = Path(temporary)
            (temporary / "bin").mkdir()
            shutil.copy2(editor, temporary / "bin" / executable)
            if console: shutil.copy2(console, temporary / "bin/godot.console.exe")
            for source, rel, digest in sdk:
                target = temporary / "bin" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
            verify(temporary)
            metadata = {"schema": 1, "platform": platform, "architecture": arch, "mode": mode,
                "editor": "bin/" + executable, "editor_sha256": editor_hash,
                "sdk_version": receipt["version"], "native_xmake_provenance": receipt.get("native_xmake_provenance") is True,
                "console": "bin/godot.console.exe" if console else None, "console_sha256": console_hash,
                "artifacts": expected, "runtime_accepted": False, "published_provenance_accepted": False,
                "runtime_requirements": "Matching .NET 11 runtime; compatible OS C/C++ runtime and supported graphics driver. No runtime libraries installed by packaging."}
            (temporary / "bundle-receipt.json").write_text(json.dumps(metadata, indent=2) + "\n")
            temporary.rename(final)
    else:
        verify(final)
        saved = json.loads((final / "bundle-receipt.json").read_text())
        if saved.get("editor_sha256") != editor_hash or saved.get("artifacts") != expected:
            raise ValueError("Existing immutable bundle receipt does not match expected artifacts")
    verify(final)
    pointer = base / ("current.json" if receipt.get("native_xmake_provenance") is True else "engineering.json")
    data = {"bundle": str(final), "editor": str(final / "bin" / executable),
            "receipt": str(final / "bundle-receipt.json"), "native_xmake_provenance": receipt.get("native_xmake_provenance") is True}
    with tempfile.NamedTemporaryFile(mode="w", dir=base, prefix=".pointer-", delete=False) as stream:
        json.dump(data, stream, indent=2); stream.write("\n"); replacement = Path(stream.name)
    replacement.replace(pointer)
    print(json.dumps(data))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--editor", type=Path, required=True)
    parser.add_argument("--console", type=Path, help="Windows console launcher built beside the editor (godot.console.exe)")
    parser.add_argument("--managed-out", type=Path, required=True)
    parser.add_argument("--platform", choices=("linux", "windows"), required=True)
    parser.add_argument("--arch", choices=("x86_64", "x64", "arm64"), required=True)
    parser.add_argument("--mode", choices=("debug", "release"), required=True)
    parser.add_argument("--data-root", type=Path, help="Authorized isolated project/.egp-data output root")
    parser.add_argument("--allow-baseline", action="store_true", help="Explicit engineering-only validation; normal target never uses this")
    a = parser.parse_args()
    try:
        stage(a.root, a.editor, a.managed_out, a.platform, a.arch, a.mode, a.allow_baseline, a.data_root, a.console)
    except (OSError, ValueError, KeyError) as error:
        print(f"Editor bundle error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
