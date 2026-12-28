"""Trusted typed handoff only; no decoding, reader, writer or admission."""
from dataclasses import dataclass
import re
import native_source_mirror as mirror


@dataclass(frozen=True)
class Identity:
    path: str
    repository: str
    commit: str
    relative: str
    blob: str
    mode: str
    roles: tuple[str, ...]


@dataclass(frozen=True)
class Output:
    relative: str
    origin: str
    roles: tuple[str, ...]
    sha256: str = ""
    staged_relative: str = ""


@dataclass(frozen=True)
class Header:
    relative: str
    roles: tuple[str, ...]
    authored: Identity | None = None
    generated_origin: str = ""
    sha256: str = ""


@dataclass(frozen=True)
class Inventory:
    configuration_id: str
    engine_commit: str
    tracked: tuple[Identity, ...]
    outputs: tuple[Output, ...]
    headers: tuple[Header, ...]
    unresolved: tuple[str, ...] = ()
    missing_generated: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    groups_without_headers: tuple[str, ...] = ()
    compression_inventory_missing: bool = False


@dataclass(frozen=True)
class Handoff:
    request: mirror.Request
    outputs: tuple[Output, ...]
    prerequisites: tuple[str, ...]
    admitted: bool = False
    header_closure_known: bool = False
    compile_eligible: bool = False


def adapt(inventory: Inventory, repositories: tuple[mirror.Repository, ...],
          expected: tuple[mirror.Repository, ...], host_files: tuple[Identity, ...]) -> Handoff:
    """Host supplies independently matched identity rows, never file contents.

    This is a typed boundary after Lua describe, not a JSON/Lua decoder. Roles
    preserve producer names; generated hashes remain claims pending receipts.
    """
    if not isinstance(inventory, Inventory):
        raise ValueError("Typed inventory required")
    if not re.fullmatch(r"[0-9a-f]{64}", inventory.configuration_id):
        raise ValueError("Missing configuration identity")
    def mounts(rows):
        result = {}
        for row in rows:
            if not isinstance(row, mirror.Repository): raise ValueError("Typed repository required")
            mirror._path(row.mount, mount=True); mirror._oid(row.commit)
            if row.mount in result: raise ValueError("Repeated repository")
            result[row.mount] = row.commit
        return result
    pins = mounts(repositories)
    if pins != mounts(expected) or "" not in pins or pins[""] != inventory.engine_commit or "egp-engine" in pins:
        raise ValueError("Unmatched tuple")
    def identity(row):
        if not isinstance(row, Identity): raise ValueError("Typed file identity required")
        mirror._path(row.path); mirror._path(row.relative); mirror._oid(row.blob)
        if row.repository not in pins or pins[row.repository] != row.commit:
            raise ValueError("File commit differs")
        owner = mirror._owner(row.path, pins)
        joined = row.repository + "/" + row.relative if row.repository else row.relative
        if owner != row.repository or joined != row.path or row.mode not in {"100644", "100755"}:
            raise ValueError("File origin differs")
        if not row.roles or not isinstance(row.roles, tuple): raise ValueError("Missing roles")
        return (row.repository, row.commit, row.relative, row.blob, row.mode)
    host = {}
    for row in host_files:
        key = identity(row)
        if row.path in host: raise ValueError("Duplicate host identity")
        host[row.path] = key
    authored = {}; roles = {}; header_paths = set()
    for row in inventory.tracked:
        key = identity(row)
        if row.path in authored or host.get(row.path) != key:
            raise ValueError("Missing or conflicting host file identity")
        authored[row.path] = row; roles[row.path] = list(row.roles)
    outputs = {}; generated = []
    for row in inventory.outputs:
        if not isinstance(row, Output) or row.origin not in {"core", "system", "platform", "vendor"}:
            raise ValueError("Unknown output provenance")
        mirror._path(row.relative)
        if row.relative in outputs: raise ValueError("Repeated generated output")
        if row.sha256 and not re.fullmatch(r"[0-9a-f]{64}", row.sha256): raise ValueError("Invalid declared digest")
        outputs[row.relative] = row
        generated.append(mirror.Generated("egp-engine/" + row.relative, row.origin))
        if row.staged_relative:
            mirror._path(row.staged_relative)
            if row.staged_relative != "compression/" + row.relative or not row.sha256:
                raise ValueError("Unmatched compression stage")
            generated.append(mirror.Generated(row.staged_relative, "compression-stage"))
    for header in inventory.headers:
        if not isinstance(header, Header): raise ValueError("Typed header required")
        mirror._path(header.relative)
        path = "egp-engine/" + header.relative
        if header.authored is not None:
            row = header.authored
            if header.generated_origin or header.sha256 or row.path != path:
                raise ValueError("Mixed header origins")
            key = identity(row)
            if path not in authored or identity(authored[path]) != key or host.get(path) != key:
                raise ValueError("Header missing matching tracked identity")
            header_paths.add(path)
            roles[path] += [r for r in header.roles if r not in roles[path]]
        else:
            output = outputs.get(header.relative)
            if (output is None or header.generated_origin != output.origin
                    or header.sha256 != output.sha256):
                raise ValueError("Generated header provenance differs")
    inputs = tuple(mirror.Input(p, "header" if p in header_paths else
                    ("generator-input" if any(r.startswith("generator:") or r == "platform_generator" for r in roles[p]) else "authored"),
                    tuple(roles[p])) for p in authored)
    unresolved = inventory.unresolved + inventory.issues
    request = mirror.Request(repositories, expected, inputs, tuple(generated), unresolved, inventory.configuration_id)
    # Even supplied digests/declarations do not qualify generated bytes or closure.
    gaps = ["transitive-header-observations", "vendor-dependency-closure", "generated-physical-receipts", "trusted-object-reader"]
    gaps += ["vendor-headers:" + g for g in inventory.groups_without_headers]
    gaps += ["missing-generated:" + p for p in inventory.missing_generated]
    if inventory.compression_inventory_missing: gaps.append("compression-inventory")
    if unresolved: gaps.append("unresolved-declarations")
    if not inputs: gaps.append("empty-authored-inventory")
    return Handoff(request, inventory.outputs, tuple(gaps))
