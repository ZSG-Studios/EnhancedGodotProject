"""Synchronize authored engine inputs into a disposable, generator-clean build tree.

The mirror prevents quoted includes from finding stale generated headers in a live
source checkout. Native compilation remains owned by xmake, not this helper.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path


def snapshot(source: Path, output: Path):
    source, output = source.resolve(), output.resolve()
    if source == output or source in output.parents:
        raise ValueError("Snapshot must be outside the source engine directory")
    if not source.is_dir():
        raise ValueError(f"Engine source directory is missing: {source}")
    manifest = output.parent / "source-snapshot.json"
    previous = json.loads(manifest.read_text()) if manifest.is_file() else {}
    if previous and (previous.get("source") != str(source) or previous.get("output") != str(output)):
        raise ValueError("Snapshot manifest belongs to a different source/output pair")
    owned = set(previous.get("authored_files", []))

    def owned_path(name):
        relative = Path(name)
        candidate = output / relative
        if relative.is_absolute() or ".." in relative.parts or not relative.parts:
            raise ValueError(f"Unsafe snapshot manifest path: {name}")
        if not candidate.resolve().is_relative_to(output):
            raise ValueError(f"Snapshot path escapes output through a symlink: {name}")
        return candidate

    # Validate the entire prior ownership set before any mutation.
    for name in owned:
        owned_path(name)
    output.mkdir(parents=True, exist_ok=True)
    copied = 0
    skipped = 0
    files = []
    hashes = {}
    for path in source.rglob("*"):
        rel = path.relative_to(source)
        if any(part in (".git", "bin", "__pycache__", ".scu", ".xmake") for part in rel.parts):
            continue
        if not path.is_file() or path.is_symlink():
            continue
        if ".gen." in path.name or path.name in ("SCsub", "SConstruct", ".scons_env.json", ".egp-generator-state.json", "source-snapshot.json") or path.name.startswith(".sconsign") or path.suffix in (".o", ".os", ".a", ".pyc"):
            skipped += 1
            continue
        dest = owned_path(str(rel))
        files.append(str(rel))
        # Content is authoritative: size/mtime can both be preserved by an edit.
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        hashes[str(rel)] = digest
        if dest.is_symlink():
            raise ValueError(f"Snapshot destination became a symlink: {dest}")
        if dest.is_file() and dest.stat().st_size == path.stat().st_size:
            with dest.open("rb") as handle:
                if hashlib.file_digest(handle, "sha256").hexdigest() == digest:
                    continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        copied += 1
    removed = []
    for name in sorted(owned - set(files)):
        dest = owned_path(name)
        if not dest.exists():
            continue
        if not dest.is_file() or dest.is_symlink():
            raise ValueError(f"Snapshot-owned file was replaced by a non-file: {dest}")
        # Never glob-delete: generator outputs and unowned recovery files stay.
        dest.unlink()
        removed.append(name)
    receipt = {"source": str(source), "output": str(output), "authored_files": sorted(files),
               "sha256": hashes, "copied": copied, "removed": removed,
               "legacy_or_generated_inputs_excluded": skipped}
    manifest.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"Engine authored snapshot: {len(files)} inputs, {copied} updated, {len(removed)} removed, {skipped} excluded")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    snapshot(a.source.resolve(), a.output.resolve())
