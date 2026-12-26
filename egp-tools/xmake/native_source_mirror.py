"""Private, opt-in tracked-object projection. No filesystem, Git process or writer.

The caller supplies immutable records and a trusted in-memory reader. This module
is not an adapter for untrusted inventories or a dependency-closure admission.
"""
from dataclasses import dataclass
import hashlib
import re
from typing import Protocol


@dataclass(frozen=True)
class Entry:
    path: str
    oid: str
    mode: str


@dataclass(frozen=True)
class Repository:
    mount: str
    commit: str


@dataclass(frozen=True)
class Input:
    path: str
    origin: str
    roles: tuple[str, ...]


@dataclass(frozen=True)
class Generated:
    path: str
    origin: str


@dataclass(frozen=True)
class Request:
    repositories: tuple[Repository, ...]
    expected: tuple[Repository, ...]
    inputs: tuple[Input, ...]
    generated: tuple[Generated, ...] = ()
    unresolved: tuple[str, ...] = ()
    configuration_id: str = ""


class Reader(Protocol):
    def tree(self, mount: str, commit: str) -> tuple[Entry, ...]: ...
    def blob(self, mount: str, oid: str) -> bytes: ...


@dataclass(frozen=True)
class Projected:
    path: str
    repository: str
    commit: str
    relative: str
    blob: str
    mode: str
    origin: str
    roles: tuple[str, ...]
    sha256: str
    data: bytes


@dataclass(frozen=True)
class Projection:
    status: str
    configuration_id: str = ""
    files: tuple[Projected, ...] = ()
    generated: tuple[Generated, ...] = ()
    header_closure_known: bool = False
    compile_eligible: bool = False
    product_enabled: bool = False
    materialized: bool = False


def _oid(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Expected pinned SHA1 Git identity")


def _path(value, *, mount=False):
    if mount and value == "":
        return value
    if not isinstance(value, str) or not value or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid relative identity")
    if any(c in value for c in '\\:*?"<>|') or value.startswith("/"):
        raise ValueError("Noncanonical relative identity")
    reserved = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
    for part in value.split("/"):
        if (part in ("", ".", "..") or part.endswith((".", " "))
                or not part.isascii() or part.casefold().split(".")[0] in reserved
                or part.casefold() in {".git", ".egp-data", ".xmake", ".scu", "source-snapshot.json", "source-mirror.json"}):
            raise ValueError("Unsafe or reserved relative identity")
    return value


def _owner(path, mounts):
    matches = [m for m in mounts if not m or path.startswith(m + "/")]
    if not matches:
        raise ValueError("No declared repository owner")
    return max(matches, key=len)


def describe(request: Request, reader: Reader, *, action="skip") -> Projection:
    """Read declared canonical Git blobs only after full structural preflight.

    There is intentionally no optional writer. Even a successful projection is
    partial source evidence, never materialization or include-closure proof.
    """
    if action == "skip":
        return Projection("skipped")
    if action != "project" or not isinstance(request, Request):
        raise ValueError("Explicit typed projection required")
    if not re.fullmatch(r"[0-9a-f]{64}", request.configuration_id):
        raise ValueError("Missing configuration identity")
    if request.unresolved:
        raise ValueError("Incomplete declared inventory")
    def repositories(records):
        result = {}
        for row in records:
            if not isinstance(row, Repository):
                raise ValueError("Typed repository required")
            _path(row.mount, mount=True); _oid(row.commit)
            if row.mount.casefold() in {m.casefold() for m in result}:
                raise ValueError("Repeated repository mount")
            result[row.mount] = row.commit
        return result
    mounts = repositories(request.repositories)
    if "" not in mounts or mounts != repositories(request.expected):
        raise ValueError("Incomplete or mismatched frozen tuple")
    trees = {}
    for mount, commit in mounts.items():
        entries = reader.tree(mount, commit)
        if not isinstance(entries, tuple):
            raise ValueError("Immutable tree record required")
        index = {}; folded = set()
        for entry in entries:
            if not isinstance(entry, Entry):
                raise ValueError("Typed tree entry required")
            _path(entry.path); _oid(entry.oid)
            if entry.path.casefold() in folded:
                raise ValueError("Tree alias collision")
            folded.add(entry.path.casefold()); index[entry.path] = entry
        trees[mount] = index
    # Every deeper mount must be connected by its nearest parent's exact gitlink.
    for mount, commit in mounts.items():
        if not mount:
            continue
        parent = _owner(mount, [m for m in mounts if m != mount])
        rel = mount[len(parent)+1:] if parent else mount
        edge = trees[parent].get(rel)
        if edge is None or edge.mode != "160000" or edge.oid != commit:
            raise ValueError("Missing or mismatched parent gitlink")
    names = set(); planned = []
    def claim(name):
        _path(name)
        key = name.casefold()
        if key in names or any(key.startswith(n + "/") or n.startswith(key + "/") for n in names):
            raise ValueError("Output alias or origin collision")
        names.add(key)
    for row in request.generated:
        if not isinstance(row, Generated) or row.origin not in {"core", "system", "platform", "vendor", "compression-stage"}:
            raise ValueError("Unknown generated origin")
        claim(row.path)
    for row in request.inputs:
        if not isinstance(row, Input) or row.origin not in {"authored", "header", "generator-input"}:
            raise ValueError("Unknown authored origin")
        claim(row.path)
        if not isinstance(row.roles, tuple) or not row.roles or any(not isinstance(r, str) or not r for r in row.roles):
            raise ValueError("Explicit consumer roles required")
        mount = _owner(row.path, mounts)
        rel = row.path[len(mount)+1:] if mount else row.path
        entry = trees[mount].get(rel)
        if entry is None or entry.mode not in {"100644", "100755"}:
            raise ValueError("Missing tracked regular blob in owning tree")
        planned.append((row, mount, rel, entry))
    if not planned:
        raise ValueError("Empty authored inventory")
    # Trusted reader failures never return a partial success or fall back to disk.
    files = []
    for row, mount, rel, entry in planned:
        data = reader.blob(mount, entry.oid)
        if type(data) is not bytes:
            raise ValueError("Expected canonical blob bytes")
        actual = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
        if actual != entry.oid:
            raise ValueError("Git blob identity mismatch")
        files.append(Projected(row.path, mount, mounts[mount], rel, entry.oid, entry.mode,
                               row.origin, row.roles, hashlib.sha256(data).hexdigest(), data))
    return Projection("declared_projection", request.configuration_id, tuple(files), request.generated)
