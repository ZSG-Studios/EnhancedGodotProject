"""Offline verification of an explicitly pinned, locally qualified Git export.

Trust anchors are coordinator-supplied receipt and archive SHA256 values, never
Git metadata synthesized on the consuming machine.
"""
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import tarfile

REVISION = "3929d8ea29c1f80baa48fc21866969a198f321c9"
ORIGIN = "https://github.com/friflo/Friflo.Engine.ECS.git"
SCOPES = ["LICENSE", "README.md", "src/ECS", "src/Directory.Build.props", "src/package-icon.png"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or "\\" in name or ":" in name or any(
            x in {"", ".", ".."} or x.rstrip(". ") != x for x in name.rstrip("/").split("/")):
        raise RuntimeError("Unsafe qualified Friflo archive path: " + name)
    return p.as_posix()


def manifest(receipt, receipt_hash):
    return {"schema": 1, "kind": "friflo-qualified-committed-export", "origin": ORIGIN,
            "revision": REVISION, "tree": receipt["tree"], "receipt_sha256": receipt_hash,
            "archive_sha256": receipt["archive_sha256"],
            "files": sorted(receipt["files"], key=lambda row: row["path"])}


def verify(bundle, receipt_hash, archive_hash):
    bundle = Path(bundle)
    if bundle.is_symlink():
        raise RuntimeError("Qualified export bundle must be physical")
    for value in (receipt_hash, archive_hash):
        if not value or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise RuntimeError("Qualified export requires explicit coordinator receipt/archive SHA256")
    for name in ("source-receipt.json", "source.tar", "manifest.json"):
        if (bundle / name).is_symlink() or not (bundle / name).is_file():
            raise RuntimeError("Qualified export requires physical bundle inputs: " + name)
    raw = (bundle / "source-receipt.json").read_bytes()
    if digest(raw) != receipt_hash:
        raise RuntimeError("Qualified export receipt digest mismatch")
    receipt = json.loads(raw)
    if receipt.get("revision") != REVISION or receipt.get("origin") != ORIGIN:
        raise RuntimeError("Qualified export revision/direct origin mismatch")
    if (receipt.get("input_selection") != "committed-export" or receipt.get("qualified_committed_export") is not True
            or receipt.get("checkout_before") != receipt.get("checkout_after")
            or receipt.get("export_scopes") != SCOPES or not re.fullmatch(r"[0-9a-f]{40}", receipt.get("tree", ""))):
        raise RuntimeError("Qualified export lacks original local Git verification")
    archive = (bundle / "source.tar").read_bytes()
    if digest(archive) != archive_hash or receipt.get("archive_sha256") != archive_hash:
        raise RuntimeError("Qualified export archive digest mismatch")
    expected_manifest = manifest(receipt, receipt_hash)
    if json.loads((bundle / "manifest.json").read_text()) != expected_manifest:
        raise RuntimeError("Qualified export manifest differs from trusted receipt")
    expected = {}
    folded = set()
    for row in receipt["files"]:
        name = safe_name(row["path"])
        if name.casefold() in folded or not any(name == scope or name.startswith(scope + "/") for scope in SCOPES):
            raise RuntimeError("Duplicate or out-of-scope qualified source: " + name)
        folded.add(name.casefold())
        expected[name] = row
    if not expected or "src/ECS/Friflo.Engine.ECS.csproj" not in expected:
        raise RuntimeError("Incomplete qualified ECS component")
    entries = []
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        if tar.pax_headers.get("comment") != REVISION:
            raise RuntimeError("Git archive commit identity mismatch")
        for member in tar:
            name = safe_name(member.name)
            if member.isdir():
                if not any(p.startswith(name + "/") for p in expected):
                    raise RuntimeError("Unexpected archive directory: " + name)
                continue
            if not member.isfile() or member.issym() or member.islnk() or name in seen or name not in expected:
                raise RuntimeError("Unsafe/duplicate/unexpected archive entry: " + name)
            seen.add(name)
            data = tar.extractfile(member).read()
            row = expected[name]
            blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            git_mode = row.get("git_mode")
            mode = member.mode & 0o777
            if (digest(data) != row["sha256"] or blob != row["git_blob"] or mode != row.get("mode")
                    or git_mode not in {"100644", "100755"} or bool(mode & 0o111) != (git_mode == "100755")):
                raise RuntimeError("Qualified source hash/mode/Git blob mismatch: " + name)
            entries.append((name, data, mode))
    if seen != set(expected):
        raise RuntimeError("Qualified archive file set mismatch")
    return receipt, expected_manifest, entries


def materialize(destination, entries):
    destination = Path(destination)
    if destination.is_symlink() or any(p.is_symlink() for p in destination.parents):
        raise RuntimeError("Qualified export destination must be physical")
    if destination.exists():
        found = set()
        for p in destination.rglob("*"):
            if p.is_symlink():
                raise RuntimeError("Symlink in qualified source tree")
            if p.is_file():
                found.add(p.relative_to(destination).as_posix())
        if found != {name for name, _, _ in entries}:
            raise RuntimeError("Qualified source tree file set changed")
    else:
        destination.mkdir(parents=True)
        for name, data, mode in entries:
            p = destination / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            p.chmod(mode)
    for name, data, mode in entries:
        p = destination / name
        if p.is_symlink() or not p.is_file() or p.read_bytes() != data:
            raise RuntimeError("Qualified source tree changed: " + name)
        # Windows has no POSIX executable/permission bits; the trusted tar mode
        # and Git mode are still checked above and retained in the manifest.
        if os.name != "nt" and p.stat().st_mode & 0o777 != mode:
            raise RuntimeError("Qualified source filesystem mode changed: " + name)
