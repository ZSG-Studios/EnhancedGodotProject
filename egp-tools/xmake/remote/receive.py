"""Verify and extract an immutable remote source profile without rewriting inputs."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import os
import shutil
import zipfile


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def relative(value):
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or ".." in p.parts or ".git" in p.parts or ":" in value or "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("Unsafe manifest path: " + value)
    return p


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--snapshot-parent", type=Path, required=True)
    p.add_argument("--pointer", type=Path, required=True)
    p.add_argument("--engine-root", type=Path)
    p.add_argument("--engine-baseline", type=Path)
    a = p.parse_args()
    receipt = json.loads(a.manifest.read_text())
    if sha(a.archive) != receipt["archive_sha256"]:
        raise ValueError("Transport archive SHA256 mismatch")
    rows = receipt["files"]
    names = [row["path"] for row in rows]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate source manifest path")
    for name in names:
        relative(name)
    baseline_count = 0
    if a.engine_baseline:
        if not a.engine_root:
            raise ValueError("Explicit engine root required for baseline verification")
        for row in json.loads(a.engine_baseline.read_text()):
            source = a.engine_root / str(relative(row["path"]))
            if not source.is_file() or sha(source) != row["sha256"]:
                raise ValueError("Handed-off engine source changed/missing: " + row["path"])
            baseline_count += 1
    a.snapshot_parent.mkdir(parents=True, exist_ok=True)
    destination = a.snapshot_parent / receipt["archive_sha256"]
    temporary = a.snapshot_parent / (receipt["archive_sha256"] + ".pending-" + str(os.getpid()))
    with zipfile.ZipFile(a.archive) as archive:
        if set(archive.namelist()) != set(names) or len(archive.namelist()) != len(names):
            raise ValueError("Archive entry set differs from captured source manifest")
        for row in rows:
            data = archive.read(row["path"])
            if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
                raise ValueError("Captured source mismatch: " + row["path"])
        if not destination.exists():
            temporary.mkdir()
            try:
                for row in rows:
                    target = temporary / str(relative(row["path"]))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(row["path"]))
                shutil.copyfile(a.manifest, temporary / "source-receipt.json")
                temporary.rename(destination)
            except BaseException:
                # Preserve the first failure's partial extraction for diagnosis.
                raise
    for row in rows:
        target = destination / str(relative(row["path"]))
        if not target.is_file() or sha(target) != row["sha256"]:
            raise ValueError("Existing immutable snapshot was changed: " + row["path"])
    actual = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
    if actual != set(names) | {"source-receipt.json"} or sha(destination / "source-receipt.json") != sha(a.manifest):
        raise ValueError("Unmanifested or changed immutable snapshot input")
    result = dict(schema=2, snapshot_root=str(destination), manifest=str(destination / "source-receipt.json"),
                  profile=receipt["profile"], archive_sha256=receipt["archive_sha256"],
                  source_files=len(rows), engine_root=str(a.engine_root) if a.engine_root else None,
                  verified_engine_files=baseline_count, engine_baseline_sha256=sha(a.engine_baseline) if a.engine_baseline else None,
                  manifest_sha256=sha(a.manifest), clearance=receipt.get("clearance"),
                  provenance=receipt["provenance"])
    a.pointer.parent.mkdir(parents=True, exist_ok=True)
    temp = a.pointer.with_suffix(".pending-" + str(os.getpid()))
    temp.write_text(json.dumps(result, indent=2) + "\n")
    os.replace(temp, a.pointer)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
