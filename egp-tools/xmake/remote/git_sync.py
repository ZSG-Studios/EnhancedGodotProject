#!/usr/bin/env python3
"""Create immutable Git-bundle plus authored dirty-overlay sync inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import base64
import stat
import subprocess
import sys
import tempfile
import re
import shutil
import zipfile
import posixpath

DENY_PARTS = {".godot", ".egp-data", ".xmake", "build", "bin", "obj", "__pycache__", ".git", ".dw-data", ".ssh", "node_modules", "cache", "dist", "paid", "private"}
SECRET_WORDS = ("secret", "credential", "token", "private-key", "id_rsa", ".env")


def run(root: Path, args: list[str], *, binary: bool = False):
    p = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed ({p.returncode})")
    return p.stdout if binary else p.stdout.decode("utf-8", "surrogateescape").strip()


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_path(name: str) -> bool:
    low = name.lower()
    parts = name.replace("\\", "/").split("/")
    return (bool(name) and not name.startswith(("/", "\\")) and "\\" not in name
            and ":" not in name and not any(p in ("", ".", "..") for p in parts)
            and not ({p.lower() for p in parts} & DENY_PARTS)
            and not any(word in low for word in SECRET_WORDS)
            and not low.endswith((".pem", ".key", ".pfx", ".p12", ".obj", ".o", ".dll", ".exe", ".pyc")))


def parse_porcelain(data: bytes) -> list[dict]:
    """Parse `status --porcelain=v1 -z`; rename/copy records consume two paths."""
    fields = data.split(b"\0")
    if fields and fields[-1] == b"":
        fields.pop()
    result, i = [], 0
    while i < len(fields):
        row = fields[i]
        if len(row) < 4 or row[2:3] != b" ":
            raise RuntimeError("malformed NUL porcelain status record")
        code, raw = row[:2].decode("ascii", "strict"), row[3:]
        i += 1
        if "R" in code or "C" in code:
            if i >= len(fields):
                raise RuntimeError("truncated rename/copy porcelain path pair")
            old = fields[i]
            i += 1
            result.append({"code": code, "path": raw, "old_path": old})
        else:
            result.append({"code": code, "path": raw, "old_path": None})
    return result


def _status(root: Path) -> bytes:
    return run(root, ["status", "--porcelain=v1", "-z", "--untracked-files=all"], binary=True)


def _read(root: Path, name: str, target: Path | None = None) -> dict | None:
    """Read through anchored, no-follow descriptors, never a symlink ancestor."""
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise RuntimeError("secure no-follow dirfd capture is unavailable on this host")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parts = name.split("/")
        for part in parts[:-1]:
            try:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                return None
            os.close(fd)
            fd = child
        try:
            leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        except FileNotFoundError:
            return None
        with os.fdopen(leaf, "rb") as inp:
            st = os.fstat(inp.fileno())
            if not stat.S_ISREG(st.st_mode):
                raise RuntimeError(f"unsupported dirty filesystem entry: {name!r}")
            h, size = hashlib.sha256(), 0
            out = target.open("xb") if target else None
            try:
                for block in iter(lambda: inp.read(1024 * 1024), b""):
                    h.update(block)
                    size += len(block)
                    if out:
                        out.write(block)
            finally:
                if out:
                    out.close()
            end = os.fstat(inp.fileno())
            identity_fields = ("st_size", "st_mode", "st_mtime_ns", "st_ctime_ns", "st_ino", "st_dev")
            if any(getattr(st, key) != getattr(end, key) for key in identity_fields) or size != st.st_size:
                raise RuntimeError("source changed during capture read")
            return {"sha256": h.hexdigest(), "bytes": size, "mode": stat.S_IMODE(st.st_mode),
                    "mtime_ns": st.st_mtime_ns, "ctime_ns": st.st_ctime_ns,
                    "inode": st.st_ino, "device": st.st_dev}
    finally:
        os.close(fd)


def capture(root: Path, output: Path, base: str) -> dict:
    return _capture(root, output, base)


def _capture(root: Path, output: Path, base: str, graph_links: set[bytes] | None = None) -> dict:
    root, output = root.resolve(), output.resolve()
    if not (root / ".git").exists():
        raise RuntimeError("source root must have genuine Git metadata; no git init/clone fallback")
    if output == root or root in output.parents:
        raise RuntimeError("capture output must be outside source root")
    if Path(run(root, ["rev-parse", "--show-toplevel"])).resolve() != root:
        raise RuntimeError("source must be the genuine Git worktree root")
    resolved = run(root, ["rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"])
    head = run(root, ["rev-parse", "--verify", "HEAD^{commit}"])
    status = _status(root)
    entries = parse_porcelain(status)
    if graph_links is not None:
        # Explicit dev-checkout routing marker is local custody, not authored
        # source. Single-repository capture retains its original contract.
        entries = [e for e in entries if e["path"] != b".egp-workspace-root"]
    if run(root, ["ls-files", "--unmerged", "-z"], binary=True):
        raise RuntimeError("unmerged index is not an authored capture candidate")
    # Compare the final worktree to HEAD. Rename source paths are deletions unless
    # independently recreated; index D plus an existing worktree file is a copy.
    changed = run(root, ["diff", "HEAD", "--no-renames", "--name-only", "-z", "--"], binary=True)
    raw_paths = set(filter(None, changed.split(b"\0")))
    raw_paths.update(e["path"] for e in entries if e["code"] == "??")
    if graph_links:
        # Child dirt/pin identities belong to graph components, never filesystem
        # copies of the gitlink directory. All other authored policy is retained.
        raw_paths.difference_update(graph_links)
    if graph_links is not None:
        raw_paths.discard(b".egp-workspace-root")
    for e in entries:
        for raw in (e["path"], e["old_path"]):
            if raw is not None and not safe_path(os.fsdecode(raw)):
                if graph_links is None or not _committed_equivalent(root, os.fsdecode(raw)):
                    raise RuntimeError(f"dirty overlay contains excluded/private/generated path: {raw!r}")
    names = [os.fsdecode(raw) for raw in sorted(raw_paths)]
    for name in names:
        if not safe_path(name):
            if graph_links is None or not _committed_equivalent(root, name):
                raise RuntimeError(f"dirty overlay contains excluded/private/generated path: {name!r}")
    indexed = set(run(root, ["ls-files", "--cached", "-z"], binary=True).split(b"\0"))
    untracked = {e["path"] for e in entries if e["code"] == "??"}
    before = {name: _read(root, name) for name in names}
    # Existing ignored files at removed index paths are not authored inputs.
    deleted = {name for name in names if os.fsencode(name) not in indexed | untracked}
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / "source.bundle"
    # Object IDs, not moving branch arguments. A full bundle carries both tips
    # and their ancestry without prerequisites, including divergent base/HEAD.
    # Git bundle needs named refs; raw OIDs can produce an empty bundle. Use
    # a temporary genuine shared clone, never create refs in developer metadata.
    with tempfile.TemporaryDirectory(prefix="egp-git-export-") as temporary:
        export = Path(temporary) / "export.git"
        run(root, ["clone", "--bare", "--shared", "--quiet", str(root), str(export)])
        run(export, ["update-ref", "refs/heads/capture-head", head])
        run(export, ["update-ref", "refs/heads/capture-base", resolved])
        options = ["-c", "pack.threads=1"] if graph_links is not None else []
        run(export, [*options, "bundle", "create", str(bundle), "refs/heads/capture-head", "refs/heads/capture-base"])
    run(root, ["bundle", "verify", str(bundle)])
    tips = {line.split()[0] for line in run(root, ["bundle", "list-heads", str(bundle)]).splitlines()}
    with bundle.open("rb") as stream:
        prerequisites = False
        for line in stream:
            if line == b"\n":
                break
            prerequisites |= line.startswith(b"-")
    if not {head, resolved} <= tips or prerequisites:
        raise RuntimeError("bundle does not contain complete pinned base and HEAD")
    overlay = output / "overlay"
    overlay.mkdir()
    records = []
    for name in names:
        expected = before[name]
        record = {"path": name, "path_b64": base64.b64encode(os.fsencode(name)).decode("ascii")}
        if expected is None or name in deleted:
            record.update(action="delete", mode=None, sha256=None, bytes=0)
        else:
            target = overlay / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copied = _read(root, name, target)
            if copied != expected:
                raise RuntimeError("copied content does not match source fingerprint")
            target.chmod(expected["mode"] & ~0o222)
            record.update(action="add" if any(e["path"] == os.fsencode(name) and e["code"] == "??"
                                               for e in entries) else "replace",
                          **{key: expected[key] for key in ("mode", "sha256", "bytes")})
        records.append(record)
    final_status = _status(root)
    after = {name: _read(root, name) for name in names}
    if (run(root, ["rev-parse", "HEAD"]) != head or final_status != status or before != after
            or run(root, ["rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}"]) != resolved):
        raise RuntimeError("source changed during capture; discard this incomplete candidate")
    receipt = {"schema": "egp-git-overlay-1", "base": resolved, "head": head,
               "path_encoding": "fsencode+base64; path_b64 is authoritative",
               "bundle": {"path": bundle.name, "sha256": digest(bundle), "bytes": bundle.stat().st_size},
               "overlay": records, "overlay_count": len(records), "status_records": len(entries)}
    canonical = json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    identity = hashlib.sha256(canonical).hexdigest()
    manifest = output / f"manifest-{identity}.json"
    manifest.write_bytes(canonical)
    receipt["manifest"] = {"path": manifest.name, "sha256": identity, "bytes": len(canonical)}
    receipt["candidate_id"] = identity
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
    for path in (bundle, manifest, output / "receipt.json"):
        path.chmod(0o444)
    for path in sorted((p for p in output.rglob("*") if p.is_dir()), reverse=True):
        path.chmod(0o555)
    output.chmod(0o555)
    return receipt


def _windows_path(name: str) -> str:
    """Validate a relative UTF-8 path without Windows normalization/aliasing."""
    try:
        name.encode("utf-8", "strict")
    except UnicodeError as exc:
        raise ValueError("Windows cannot represent packet path bytes") from exc
    parts = name.split("/")
    reserved = {"con", "prn", "aux", "nul", "conin$", "conout$", "clock$"}
    for part in parts:
        stem = part.split(".", 1)[0].casefold()
        if (not part or part in (".", "..") or part[-1:] in (".", " ")
                or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                or part.casefold() == ".git" or re.search(r"~[0-9]", part)
                or stem in reserved or re.fullmatch(r"(?:com|lpt)[1-9¹²³]", stem)):
            raise ValueError(f"unsafe Windows packet path: {name!r}")
    return name


def _register_path(name: str, registry: dict) -> None:
    """Catch case collisions in leaves and ancestor spellings."""
    _windows_path(name)
    parts = name.split("/")
    for i in range(1, len(parts) + 1):
        prefix = "/".join(parts[:i])
        key = prefix.casefold()
        if key in registry and registry[key] != prefix:
            raise ValueError(f"Windows path collision: {prefix!r}")
        registry[key] = prefix


def _no_links(path: Path) -> None:
    # Junctions/mount-point reparse entries must fail as well as symlinks.
    for part in [*reversed(path.parents), path]:
        try:
            st = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"symlink/reparse ancestor is not accepted: {part}")


def _canonical(receipt: dict) -> bytes:
    return json.dumps({k: v for k, v in receipt.items() if k not in ("manifest", "candidate_id")},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _unique_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate receipt field: {key}")
        result[key] = value
    return result


def _posix_path(name: str, registry: dict | None = None) -> str:
    raw = os.fsencode(name)
    if (not raw or b"\0" in raw or any(p in (b"", b".", b"..") or p.lower() == b".git"
                                       for p in raw.split(b"/"))):
        raise ValueError("unsafe POSIX packet path")
    return name


def _project_owner(project: str, owner: str) -> Path:
    prefixes = {"egp": "EGP-", "dwp": "DWP-"}
    if (project not in prefixes or not isinstance(owner, str)
            or not re.fullmatch(re.escape(prefixes[project]) + r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)*", owner)):
        raise ValueError("receiver project/owner prefix mismatch")
    return Path("/srv/devbuild") / project


def _linux_output(output: Path, project: str = "egp", owner: str = "EGP-Sync") -> None:
    boundary = _project_owner(project, owner)
    if (sys.platform != "linux" or not output.is_absolute() or ".." in output.parts
            or output == boundary or boundary not in output.parents):
        raise ValueError(f"Linux receiver requires isolated {boundary} output")
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise ValueError("POSIX no-follow dirfd support required")
    _no_links(output)
    fs = subprocess.check_output(["findmnt", "-n", "-o", "FSTYPE", "-T", str(output.parent)], text=True).strip()
    if fs != "ext4":
        raise ValueError("Linux receiver output must be on native ext4")


def _parent_fd(root: Path, name: str, *, create=False):
    """Return an anchored no-follow parent descriptor for a validated POSIX path."""
    _posix_path(name)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in name.split("/")[:-1]:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def _posix_replay(source: Path, row: dict, payload: Path | None) -> None:
    name = row["path"]
    try:
        fd = _parent_fd(source, name, create=payload is not None)
    except FileNotFoundError:
        if payload is None:
            return
        raise
    leaf = name.split("/")[-1]
    try:
        try:
            st = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            st = None
        if st is not None:
            if stat.S_ISDIR(st.st_mode):
                os.rmdir(leaf, dir_fd=fd)  # Only an empty directory may be removed.
            elif stat.S_ISREG(st.st_mode):
                os.unlink(leaf, dir_fd=fd)
            else:
                raise ValueError("POSIX replay rejects symlink/nonregular destination")
        if payload is not None:
            target = os.open(leaf, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=fd)
            with os.fdopen(target, "wb") as out, payload.open("rb") as inp:
                h, size = hashlib.sha256(), 0
                for block in iter(lambda: inp.read(1024 * 1024), b""):
                    out.write(block)
                    h.update(block)
                    size += len(block)
                if h.hexdigest() != row["sha256"] or size != row["bytes"]:
                    raise RuntimeError("materialized payload mismatch")
                # Flush writes before fchmod, preserving setid/permission metadata.
                out.flush()
                os.fchmod(out.fileno(), row["mode"])
    finally:
        os.close(fd)
    if payload is None:
        parts = name.split("/")[:-1]
        while parts:
            relative = "/".join(parts)
            fd = _parent_fd(source, relative)
            try:
                os.rmdir(parts[-1], dir_fd=fd)
            except OSError:
                break
            finally:
                os.close(fd)
            parts.pop()


def materialize(packet: Path, output: Path, candidate: str, platform: str = "windows",
                project: str = "egp", owner: str = "EGP-Sync") -> dict:
    return _materialize(packet, output, candidate, platform, project, owner)


def _tracked_link_plan(repo: Path, tree: dict, blobs: dict, head: str,
                       platform: str) -> dict:
    """Qualify only committed relative leaf links within this exact repo tree."""
    links = {}
    for name, mode in tree.items():
        if mode != b"120000":
            continue
        raw = run(repo, ["cat-file", "blob", blobs[name]], binary=True)
        if (not raw or len(raw) > 4096 or raw.startswith((b"/", b"\\"))
                or any(x in raw for x in (b"\0", b"\n", b"\r", b"\\", b":"))):
            raise ValueError(f"unsafe tracked link target: path={name!r}")
        target = os.fsdecode(raw)
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
        _posix_path(resolved)
        if resolved == name or name.startswith(resolved + "/"):
            raise ValueError(f"tracked link cycle/ancestor target: path={name!r}")
        # Every target ancestor must be an ordinary directory, never another
        # tracked link or a child repo placeholder. No chain/cross-repo policy.
        for prefix, entrymode in tree.items():
            if entrymode in (b"120000", b"160000") and (resolved == prefix or resolved.startswith(prefix + "/")):
                raise ValueError(f"tracked link target crosses link/gitlink: path={name!r}")
        if tree.get(resolved) in (b"100644", b"100755"):
            kind = "file"
            target_oid = blobs[resolved]
        elif any(path.startswith(resolved + "/") for path in tree):
            if any(path.startswith(resolved + "/") and m in (b"120000", b"160000") for path, m in tree.items()):
                raise ValueError(f"tracked link directory contains link/gitlink: path={name!r}")
            kind = "directory"
            target_oid = run(repo, ["rev-parse", "--verify", head + ":" + resolved])
            if run(repo, ["cat-file", "-t", target_oid]) != "tree":
                raise ValueError(f"tracked link target is not a tree: path={name!r}")
        else:
            raise ValueError(f"tracked link target is absent from exact committed tree: path={name!r} target={target!r}")
        links[name] = {"git_mode": "120000", "blob_oid": blobs[name],
                       "target_b64": base64.b64encode(raw).decode("ascii"),
                       "resolved": resolved, "target_kind": kind, "target_oid": target_oid,
                       "representation": "native_symlink" if platform == "linux" else "raw_target_blob"}
    return links


def _check_tracked_link(source: Path, name: str, link: dict, platform: str) -> None:
    path = source / name
    _no_links(path.parent)  # Global ancestor/reparse rejection stays unchanged.
    if platform == "linux":
        parent = _parent_fd(source, name)
        try:
            st = os.stat(name.split("/")[-1], dir_fd=parent, follow_symlinks=False)
            if not stat.S_ISLNK(st.st_mode):
                raise ValueError(f"tracked link is not a native symlink: path={name!r}")
            raw = os.fsencode(os.readlink(name.split("/")[-1], dir_fd=parent))
        finally:
            os.close(parent)
    else:
        _no_links(path)
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError(f"Windows tracked link must be a regular raw-target file: path={name!r}")
        raw = path.read_bytes()
        if run(source, ["config", "--local", "--get", "core.symlinks"]) != "false":
            raise ValueError("Windows tracked link representation requires explicit core.symlinks=false")
    h = hashlib.new("sha1" if len(link["blob_oid"]) == 40 else "sha256")
    h.update(f"blob {len(raw)}\0".encode("ascii")); h.update(raw)
    if raw != base64.b64decode(link["target_b64"]) or h.hexdigest() != link["blob_oid"]:
        raise ValueError(f"tracked link payload mismatch: path={name!r} expected_oid={link['blob_oid']} actual_oid={h.hexdigest()}")
    # Never resolve/follow the actual link. Check only its independently
    # qualified lexical target via ordinary no-link paths in this repo.
    target = source / link["resolved"]
    _no_links(target)
    st = target.lstat()
    valid = stat.S_ISDIR(st.st_mode) if link["target_kind"] == "directory" else stat.S_ISREG(st.st_mode)
    if not valid:
        raise ValueError(f"tracked link target physical type mismatch: path={name!r}")


def _finish_tracked_links(source: Path, links: dict, platform: str) -> None:
    # Called only after all raw regular-file creation and overlay writes/deletes.
    # Therefore no worktree write ever traverses a native symlink ancestor.
    for name, link in links.items():
        target = source / link["resolved"]
        _no_links(target)
        target.lstat()
        if platform == "linux":
            parent = _parent_fd(source, name, create=True)
            try:
                os.symlink(os.fsdecode(base64.b64decode(link["target_b64"])), name.split("/")[-1], dir_fd=parent)
            finally:
                os.close(parent)
        _check_tracked_link(source, name, link, platform)


def _materialize_raw_blobs(source: Path, tree: dict, modes: dict, blobs: dict,
                           platform: str) -> None:
    """Populate only a fresh owned worktree from raw objects, without filters.

    HEAD/index are prepared independently. cat-file batch does not apply EOL,
    clean/smudge, or working-tree-encoding attributes; no checkout is invoked.
    """
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(["git", "-C", str(source), "cat-file", "--batch"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"})
        try:
            for name, mode in tree.items():
                dest = source / name
                _no_links(dest)
                if mode == b"160000":
                    dest.mkdir(parents=True, exist_ok=False)
                    continue
                if mode == b"120000" and platform == "linux":
                    continue  # Defer native leaf creation until all writes finish.
                oid = blobs[name]
                proc.stdin.write(oid.encode("ascii") + b"\n")
                proc.stdin.flush()
                header = proc.stdout.readline().split()
                if len(header) != 3 or header[0] != oid.encode("ascii") or header[1] != b"blob":
                    raise RuntimeError(f"raw Git blob header mismatch: path={name!r} expected_oid={oid} header={header!r}")
                size = int(header[2])
                if size < 0:
                    raise RuntimeError(f"negative raw Git blob size: path={name!r}")
                h = hashlib.new("sha1" if len(oid) == 40 else "sha256")
                h.update(f"blob {size}\0".encode("ascii"))
                if platform == "linux":
                    parent = _parent_fd(source, name, create=True)
                    try:
                        fd = os.open(name.split("/")[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                     0o600, dir_fd=parent)
                    finally:
                        os.close(parent)
                    out = os.fdopen(fd, "wb")
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    _no_links(dest.parent)
                    out = dest.open("xb")
                with out:
                    remaining = size
                    while remaining:
                        chunk = proc.stdout.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise RuntimeError(f"truncated raw Git blob: path={name!r} expected_oid={oid}")
                        out.write(chunk)
                        h.update(chunk)
                        remaining -= len(chunk)
                    if proc.stdout.read(1) != b"\n":
                        raise RuntimeError(f"raw Git blob framing mismatch: path={name!r} expected_oid={oid}")
                    actual = h.hexdigest()
                    if actual != oid:
                        raise RuntimeError(f"raw Git blob content mismatch: path={name!r} expected_oid={oid} actual_oid={actual}")
                    out.flush()
                    if platform == "linux":
                        os.fchmod(out.fileno(), modes[name])
                if platform != "linux":
                    dest.chmod(modes[name])  # Windows stores writability; explicit modes remain in receipt.
        finally:
            # Close requests and drain only this owned reader naturally even on
            # output/protocol failure; never leave a blocked cat-file child.
            try:
                proc.stdin.close()
            except OSError:
                pass
            while proc.stdout.read(1024 * 1024):
                pass
            proc.stdout.close()
            rc = proc.wait()
        if rc:
            errors.seek(0)
            detail = errors.read(16384).decode("utf-8", "replace")
            raise RuntimeError(f"raw Git object reader failed ({rc}): {detail}")


def _history_boundaries(history: dict | None, head: str) -> tuple[bytes | None, list[str]]:
    if history is None:
        return None, []
    if (not isinstance(history, dict) or history.get("schema") != "egp-git-source-history-1"
            or history.get("head") != head or type(history.get("shallow")) is not bool):
        raise ValueError("Source history schema/qualified HEAD mismatch")
    if not history["shallow"]:
        if history.get("boundaries") != [] or history.get("source") is not None:
            raise ValueError("Complete source must not declare a shallow boundary")
        return None, []
    source = history.get("source")
    if not isinstance(source, dict) or type(source.get("raw_bytes")) is not int or not 0 < source["raw_bytes"] <= 1024 * 1024:
        raise ValueError("Exact source shallow raw descriptor required")
    raw = base64.b64decode(source["raw_b64"], validate=True)
    if len(raw) != source["raw_bytes"] or hashlib.sha256(raw).hexdigest() != source.get("raw_sha256"):
        raise ValueError("Source shallow raw SHA/size mismatch")
    try:
        lines = raw.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise ValueError("Source shallow file must contain exact Git OIDs") from exc
    if not raw.endswith(b"\n") or not lines or any(not re.fullmatch("[0-9a-f]{" + str(len(head)) + "}", x) for x in lines):
        raise ValueError("Invalid declared source shallow boundaries")
    boundaries = sorted(set(lines))  # Preserve raw duplicates; Git treats boundaries as a set.
    if history.get("boundaries") != boundaries:
        raise ValueError("Logical shallow boundary set differs from raw source")
    return raw, boundaries


def capture_source_history(root: Path, components: list[dict]) -> dict:
    """Read-only exact HEAD/history qualification; never capture component bytes."""
    root = root.resolve()
    history = {}
    for c in components:
        name = c["path"]
        if name != ".":
            _posix_path(name)
        repo = root if name == "." else root / name
        _no_links(repo)
        if not (repo / ".git").exists() or Path(run(repo, ["rev-parse", "--show-toplevel"])).resolve() != repo:
            raise ValueError("Source history requires genuine exact checked-out repository")
        head = run(repo, ["rev-parse", "--verify", "HEAD^{commit}"])
        if head != c["head"] or name in history:
            raise ValueError("Source history HEAD/path diverged from component")
        gitdir = Path(run(repo, ["rev-parse", "--absolute-git-dir"]))
        _no_links(gitdir)
        if (run(repo, ["for-each-ref", "--format=%(refname)", "refs/replace/"])
                or (gitdir / "info/grafts").exists() or (gitdir / "objects/info/alternates").exists()):
            raise ValueError("Replace/graft/alternate source history is not qualified")
        cfg = run(repo, ["config", "--local", "--list"])
        if any("promisor=" in line.lower() or "partialclone=" in line.lower() for line in cfg.splitlines()):
            raise ValueError("Promisor source history is not qualified")
        if list((gitdir / "objects/pack").glob("*.promisor")):
            raise ValueError("Promisor object store is not qualified")
        path = Path(run(repo, ["rev-parse", "--git-path", "shallow"]))
        if not path.is_absolute():
            path = repo / path
        _no_links(path)
        shallow = run(repo, ["rev-parse", "--is-shallow-repository"]) == "true"
        record = {"schema": "egp-git-source-history-1", "head": head, "shallow": shallow,
                  "boundaries": [], "source": None}
        if shallow:
            st = path.lstat()
            if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= 1024 * 1024:
                raise ValueError("Unsupported source shallow file")
            raw = path.read_bytes()
            after = path.lstat()
            fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns", "st_mode")
            if any(getattr(st, key) != getattr(after, key) for key in fields):
                raise RuntimeError("Source shallow metadata changed during qualification")
            record["source"] = {"raw_sha256": hashlib.sha256(raw).hexdigest(), "raw_bytes": len(raw),
                                "raw_b64": base64.b64encode(raw).decode("ascii")}
            record["boundaries"] = sorted(set(raw.decode("ascii").splitlines()))
            _, boundaries = _history_boundaries(record, head)
            for boundary in boundaries:
                if run(repo, ["cat-file", "-t", boundary]) != "commit":
                    raise ValueError("Source boundary is not a present commit")
        if head != run(repo, ["rev-parse", "HEAD"]):
            raise RuntimeError("Source HEAD changed during history qualification")
        history[name] = record
    return history


def _check_materialized_history(source: Path, history: dict | None, head: str) -> None:
    _, boundaries = _history_boundaries(history, head)
    shallow = run(source, ["rev-parse", "--is-shallow-repository"]) == "true"
    if shallow != bool(boundaries):
        raise ValueError("Materialized shallow state differs from declared source history")
    if boundaries:
        path = Path(run(source, ["rev-parse", "--git-path", "shallow"]))
        if not path.is_absolute():
            path = source / path
        _no_links(path)
        actual = sorted(set(path.read_text(encoding="ascii").splitlines()))
        if actual != boundaries:
            raise ValueError("Materialized logical shallow boundary set mismatch")


def _import_declared_shallow(stage: Path, bare: Path, bundle: Path, template: Path,
                             history: dict, head: str) -> None:
    raw, boundaries = _history_boundaries(history, head)
    if raw is None:
        raise ValueError("Declared shallow import needs exact source boundary")
    fmt = "sha1" if len(head) == 40 else "sha256"
    run(stage, ["init", "--bare", "--template=" + str(template), "--object-format=" + fmt, str(bare)])
    # This is a new private quarantine, never a repair of any source/live store.
    # Git must know the qualified boundary while indexing connectivity.
    (bare / "shallow").write_bytes(raw)
    run(bare, ["bundle", "unbundle", str(bundle)])
    tips = dict(line.split()[::-1] for line in run(bare, ["bundle", "list-heads", str(bundle)]).splitlines())
    if set(tips) != {"refs/heads/capture-head", "refs/heads/capture-base"} or tips["refs/heads/capture-head"] != head:
        raise ValueError("Declared shallow bundle refs mismatch")
    for ref, oid in tips.items():
        run(bare, ["-c", "core.hooksPath=" + str(template), "update-ref", ref, oid])
    for boundary in boundaries:
        if run(bare, ["cat-file", "-t", boundary]) != "commit":
            raise ValueError("Declared boundary absent from imported bundle")
    # Standard full fsck honors only the source-declared .git/shallow file.
    # No stderr exception, missing-parent inference or connectivity waiver.
    run(bare, ["fsck", "--full", "--no-reflogs"])


def _materialize(packet: Path, output: Path, candidate: str, platform: str = "windows",
                 project: str = "egp", owner: str = "EGP-Sync", graph_policy: bool = False,
                 history: dict | None = None) -> dict:
    """Receive a ZIP capture into a new owned root; never update an existing root."""
    if not re.fullmatch(r"[0-9a-f]{64}", candidate):
        raise ValueError("exact SHA256 candidate is required")
    _project_owner(project, owner)
    if platform not in ("windows", "linux"):
        raise ValueError("unsupported receiver platform")
    if platform == "linux" and ".." in output.parts:
        raise ValueError("Linux output traversal is not accepted")
    packet, output = Path(os.path.abspath(packet)), Path(os.path.abspath(output))
    if platform == "linux":
        _linux_output(output, project, owner)
    register = _register_path if platform == "windows" else _posix_path
    _no_links(packet)
    _no_links(output)
    if os.path.lexists(output):
        raise FileExistsError(f"receiver output already exists: {output}")
    if not output.parent.is_dir():
        raise ValueError("receiver output parent must already exist")
    with tempfile.TemporaryDirectory(prefix="egp-git-receive-",
                                     dir=output.parent if platform == "linux" else None) as temporary:
        stage = Path(temporary)
        capture_dir = stage / "capture"
        capture_dir.mkdir()
        registry, members = {}, set()
        # Never extractall: reject links, junction-like entries, duplicate paths
        # and Windows aliases before writing any ZIP member.
        with zipfile.ZipFile(packet) as archive:
            infos = archive.infolist()
            for info in infos:
                if info.orig_filename != info.filename:
                    raise ValueError("NUL-truncated ZIP filename")
                name = info.filename[:-1] if info.is_dir() else info.filename
                register(name, registry)
                if name in members:
                    raise ValueError("duplicate ZIP member")
                members.add(name)
                kind = stat.S_IFMT(info.external_attr >> 16)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or (kind == stat.S_IFDIR) != info.is_dir() and kind:
                    raise ValueError("nonregular ZIP member")
            for info in infos:
                dest = capture_dir / info.filename
                if info.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as inp, dest.open("xb") as out:
                        shutil.copyfileobj(inp, out)
        r = json.loads((capture_dir / "receipt.json").read_bytes(), object_pairs_hook=_unique_json)
        if not isinstance(r, dict):
            raise ValueError("receipt must be a JSON object")
        canonical = _canonical(r)
        identity = hashlib.sha256(canonical).hexdigest()
        if r.get("schema") != "egp-git-overlay-1" or r.get("candidate_id") != candidate or identity != candidate:
            raise ValueError("receipt candidate/schema mismatch")
        manifest_name = f"manifest-{candidate}.json"
        if r.get("manifest") != {"path": manifest_name, "sha256": candidate, "bytes": len(canonical)}:
            raise ValueError("manifest descriptor mismatch")
        if (capture_dir / manifest_name).read_bytes() != canonical:
            raise ValueError("canonical manifest mismatch")
        bundle = capture_dir / "source.bundle"
        b = r["bundle"]
        if b != {"path": "source.bundle", "sha256": digest(bundle), "bytes": bundle.stat().st_size}:
            raise ValueError("bundle hash/size mismatch")
        if not all(isinstance(r.get(key), str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", r[key])
                   for key in ("head", "base")):
            raise ValueError("invalid pinned Git object IDs")
        records = r["overlay"]
        if not isinstance(records, list) or r["overlay_count"] != len(records):
            raise ValueError("overlay count mismatch")
        paths, expected_files, registry = set(), {"receipt.json", manifest_name, "source.bundle"}, {}
        payloads = {}
        for row in records:
            raw = base64.b64decode(row["path_b64"], validate=True)
            name = os.fsdecode(raw) if platform == "linux" else raw.decode("utf-8", "strict")
            if graph_policy and name == ".egp-workspace-root":
                raise ValueError("local custody marker is not a graph payload")
            if name != row["path"] or (not safe_path(name) and not graph_policy):
                raise ValueError("overlay byte path/display or deny mismatch")
            register(name, registry)
            if name in paths:
                raise ValueError("duplicate overlay path")
            paths.add(name)
            if row["action"] == "delete":
                if row["mode"] is not None or row["sha256"] is not None or row["bytes"] != 0:
                    raise ValueError("invalid deletion metadata")
            elif row["action"] in ("add", "replace"):
                mode = row["mode"]
                if type(mode) is not int or not 0 <= mode <= 0o7777:
                    raise ValueError("invalid authored mode")
                relative = "overlay/" + name
                if platform == "linux" and not (capture_dir / relative).exists():
                    # ZIP cannot encode arbitrary POSIX byte names in Unicode.
                    # This deterministic ASCII alias binds back to path_b64.
                    relative = "overlay-bytes/" + hashlib.sha256(raw).hexdigest() + ".blob"
                payload = capture_dir / relative
                if payload.stat().st_size != row["bytes"] or digest(payload) != row["sha256"]:
                    raise ValueError("payload hash/size mismatch")
                row = dict(row)  # Keep canonical manifest rows unmodified.
                payloads[name] = payload
                expected_files.add(relative)
            else:
                raise ValueError("unsupported overlay action")
        actual_files = {p.relative_to(capture_dir).as_posix() for p in capture_dir.rglob("*") if p.is_file()}
        if actual_files != expected_files:
            raise ValueError("unexpected or missing packet payload")
        # Quarantine clone has no checked-out source. Verify complete objects and
        # both exact named tips before creating NEWROOT or checking out any files.
        bare = stage / "verified.git"
        empty_template = stage / "empty-template"
        empty_template.mkdir()
        raw_shallow, _ = _history_boundaries(history, r["head"])
        if raw_shallow is None:
            run(stage, ["clone", "--bare", "--template=" + str(empty_template), str(bundle), str(bare)])
        else:
            _import_declared_shallow(stage, bare, bundle, empty_template, history, r["head"])
        run(bare, ["bundle", "verify", str(bundle)])
        tips = dict(line.split()[::-1] for line in run(bare, ["bundle", "list-heads", str(bundle)]).splitlines())
        if tips != {"refs/heads/capture-head": r["head"], "refs/heads/capture-base": r["base"]}:
            raise ValueError("bundle named base/HEAD refs mismatch")
        for role in ("head", "base"):
            if (run(bare, ["rev-parse", "--verify", f"refs/heads/capture-{role}^{{commit}}"])
                    != r[role]):
                raise ValueError("cloned base/HEAD commit refs mismatch")
        run(bare, ["fsck", "--full", "--no-reflogs"])
        tree, modes, registry, blobs = {}, {}, {}, {}
        for entry in run(bare, ["ls-tree", "-rz", "--full-tree", r["head"]], binary=True).split(b"\0"):
            if not entry:
                continue
            meta, raw = entry.split(b"\t", 1)
            mode, kind, oid = meta.split()
            name = os.fsdecode(raw) if platform == "linux" else raw.decode("utf-8", "strict")
            register(name, registry)
            if graph_policy and name == ".egp-workspace-root":
                raise ValueError("local custody marker must not be committed in a transported graph")
            if mode not in (b"100644", b"100755", b"120000", b"160000"):
                raise ValueError(f"nonregular Git tree entry rejected: path={name!r} mode={mode!r}")
            tree[name] = mode
            if mode != b"160000":
                modes[name] = (0o777 if platform == "linux" else 0o644) if mode == b"120000" else int(mode, 8) & 0o777
                blobs[name] = oid.decode("ascii")
        tracked_links = _tracked_link_plan(bare, tree, blobs, r["head"], platform)
        for row in records:
            if any(row["path"] == name or row["path"].startswith(name + "/") or name.startswith(row["path"] + "/") for name in tracked_links):
                raise ValueError("Authored overlay overlaps a committed tracked-link boundary")
        if graph_policy:
            for row in records:
                if not safe_path(row["path"]):
                    payload = payloads.get(row["path"])
                    if not _committed_equivalent(bare, row["path"], payload=payload, deletion=row["action"] == "delete"):
                        raise ValueError("graph denied input is not committed-equivalent")
        # Check aliases against committed paths, including names being deleted.
        for row in records:
            register(row["path"], registry)
        final_files = set(tree)
        final_files.difference_update(row["path"] for row in records if row["action"] == "delete")
        final_files.update(row["path"] for row in records if row["action"] != "delete")
        for name in final_files:
            if any("/".join(name.split("/")[:i]) in final_files for i in range(1, len(name.split("/")))):
                raise ValueError("final file/ancestor conflict")
        # Everything in the packet and tree has passed; only a new output can be
        # mutated from here. A failed run remains partial without a completion receipt.
        _no_links(output)
        output.mkdir(exist_ok=False)
        source = output / "source"
        run(stage, ["clone", "--no-checkout", "--no-local", "--template=" + str(empty_template),
                    "--branch", "capture-head", str(bare), str(source)])
        if platform == "windows" and tracked_links:
            run(source, ["config", "--local", "core.symlinks", "false"])
        # Detach HEAD and populate the genuine index without any worktree
        # checkout/filter pass. Fresh files are streamed from exact raw blobs.
        run(source, ["-c", "core.hooksPath=" + str(empty_template), "update-ref", "--no-deref", "HEAD", r["head"]])
        run(source, ["-c", "core.hooksPath=" + str(empty_template), "read-tree", r["head"]])
        _check_materialized_history(source, history, r["head"])
        _materialize_raw_blobs(source, tree, modes, blobs, platform)
        if run(source, ["rev-parse", "HEAD"]) != r["head"]:
            raise RuntimeError("materialized HEAD mismatch")
        for row in sorted((x for x in records if x["action"] == "delete"), key=lambda x: x["path"].count("/"), reverse=True):
            if platform == "linux":
                _posix_replay(source, row, None)
                modes.pop(row["path"], None)
                continue
            dest = source / row["path"]
            _no_links(dest)
            if dest.is_dir():
                # Gitlink placeholders only; never remove a populated directory.
                dest.rmdir()
            else:
                dest.unlink(missing_ok=True)
            ancestor = dest.parent
            while ancestor != source:
                try:
                    ancestor.rmdir()  # Prune only newly empty directories.
                except OSError:
                    break
                ancestor = ancestor.parent
            modes.pop(row["path"], None)
        for row in (x for x in records if x["action"] != "delete"):
            if platform == "linux":
                _posix_replay(source, row, payloads[row["path"]])
                modes[row["path"]] = row["mode"]
                continue
            dest = source / row["path"]
            _no_links(dest)
            if dest.is_dir():
                dest.rmdir()  # Empty directory after deletions, never recursive.
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                dest.chmod(0o600)
                dest.unlink()
            with (capture_dir / "overlay" / row["path"]).open("rb") as inp, dest.open("xb") as out:
                shutil.copyfileobj(inp, out)
            if digest(dest) != row["sha256"] or dest.stat().st_size != row["bytes"]:
                raise RuntimeError("materialized payload mismatch")
            dest.chmod(row["mode"])
            modes[row["path"]] = row["mode"]
        _finish_tracked_links(source, tracked_links, platform)
        result = {"schema": "egp-git-receive-1", "candidate_id": candidate,
                  "head": r["head"], "base": r["base"], "source": str(source),
                  "overlay_count": len(records), "modes": modes,
                  "mode_policy": "POSIX modes explicit; Windows chmod preserves writable flag only",
                  "scope": "root Git+overlay only; child gitlinks not populated"}
        if platform == "linux":
            result.update(platform="linux", filesystem="ext4", path_encoding="POSIX fsencode/surrogateescape",
                          mode_policy="native POSIX fchmod; exact authored permissions")
        result.update(project=project, owner=owner)
        if tracked_links:
            result["tracked_links"] = tracked_links
        if history is not None:
            result["source_history"] = history
        receipt = output / "receive-receipt.json"
        receipt.write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
        return result



def _committed_equivalent(root: Path, name: str, *, payload: Path | None = None,
                          deletion: bool | None = None) -> bool:
    # A graph-only false-positive exception: no new private/generated bytes.
    # Even deletions must name an exact ordinary file in the verified HEAD tree.
    try:
        _posix_path(name)
        if "\\" in name or ":" in name:
            return False
        head = "refs/heads/capture-head" if run(root, ["rev-parse", "--is-bare-repository"]) == "true" else "HEAD"
        rows = run(root, ["ls-tree", "-z", head, "--", name], binary=True).split(b"\0")
        rows = [r for r in rows if r]
        if len(rows) != 1:
            return False
        meta, raw = rows[0].split(b"\t", 1)
        mode, kind, oid = meta.split()
        if raw != os.fsencode(name) or mode not in (b"100644", b"100755"):
            return False
        if deletion is True:
            return True
        path = payload if payload is not None else root / name
        _no_links(path)
        if not path.exists():
            return deletion is None
        expected = run(root, ["cat-file", "blob", oid.decode("ascii")], binary=True)
        data = path.read_bytes()
        if data == expected or (b"\0" not in data and b"\0" not in expected
                                and data.replace(b"\r\n", b"\n") == expected.replace(b"\r\n", b"\n")):
            return True
        # Conventional output-directory names also occur in committed source.
        # Only verified tracked text source/docs may bypass those component
        # collisions; private/secret suffix/keyword rules remain in force.
        probe = "/".join("committed-source" if p.lower() in {"build", "bin", "obj", "cache", "dist"} else p
                         for p in name.split("/"))
        return (b"\0" not in data and b"\0" not in expected and safe_path(probe)
                and Path(name).suffix.lower() in {".c", ".h", ".cpp", ".hpp", ".cs", ".py", ".lua", ".sh", ".md", ".rst", ".txt"})
    except (OSError, RuntimeError, ValueError):
        return False


def _zip_add(archive: zipfile.ZipFile, source: Path, name: str) -> None:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100444 << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    info._compresslevel = 9
    with source.open("rb") as inp, archive.open(info, "w", force_zip64=True) as out:
        shutil.copyfileobj(inp, out)

def _gitlinks(root: Path, head: str = "HEAD") -> dict[str, str]:
    links = {}
    for entry in run(root, ["ls-tree", "-rz", "--full-tree", head], binary=True).split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if mode == b"160000":
            name = os.fsdecode(raw)
            _posix_path(name)
            if not safe_path(name):
                raise ValueError("graph gitlink contains excluded/private/generated path")
            links[name] = oid.decode("ascii")
    return links


def _pins(path: Path | None) -> dict:
    if path is None:
        return {}
    row = json.loads(path.read_bytes(), object_pairs_hook=_unique_json)
    if row.get("schema") != "egp-git-pins-1" or not isinstance(row.get("pins"), list):
        raise ValueError("explicit egp-git-pins-1 document required")
    pins = {}
    for pin in row["pins"]:
        name = _posix_path(pin["path"])
        if name in pins or not isinstance(pin.get("reason"), str) or not pin["reason"].strip():
            raise ValueError("duplicate or undocumented graph pin overlay")
        if not all(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", pin.get(k, "")) for k in ("expected", "head")):
            raise ValueError("exact expected/head graph pin OIDs required")
        pins[name] = dict(pin)
    return pins


def _graph_inventory(root: Path, pins: dict | None = None) -> list[dict]:
    pins = pins or {}
    used, seen, components = set(), set(), []
    def visit(repo, path, parent=None, link=None, expected=None):
        _no_links(repo)
        _no_links(repo / ".git")
        if not (repo / ".git").exists() or Path(run(repo, ["rev-parse", "--show-toplevel"])).resolve() != repo.resolve():
            raise ValueError(f"graph child is not a genuine checked-out repository: {path}")
        if repo.resolve() in seen:
            raise ValueError("graph repository alias/cycle")
        seen.add(repo.resolve())
        head = run(repo, ["rev-parse", "--verify", "HEAD^{commit}"])
        if run(repo, ["ls-tree", "-z", head, "--", ".egp-workspace-root"], binary=True):
            raise ValueError("local custody marker must not be committed in a transported graph")
        override = None
        if expected is not None and head != expected:
            override = pins.get(path)
            if not override or override["expected"] != expected or override["head"] != head:
                raise ValueError(f"child HEAD/gitlink mismatch requires explicit pin overlay: {path}")
            used.add(path)
        links = _gitlinks(repo, head)
        index_links = {}
        for field in run(repo, ["ls-files", "--stage", "-z"], binary=True).split(b"\0"):
            if not field:
                continue
            meta, raw = field.split(b"\t", 1)
            mode, oid, stage = meta.split()
            if mode == b"160000":
                if stage != b"0":
                    raise ValueError("unmerged graph gitlink")
                index_links[os.fsdecode(raw)] = oid.decode("ascii")
        if set(index_links) != set(links):
            raise ValueError("graph gitlink topology changes are not pin overlays")
        component = {"path": path, "path_b64": base64.b64encode(os.fsencode(path)).decode("ascii"),
                     "parent": parent, "gitlink": link, "expected": expected, "head": head,
                     "pin_overlay": override}
        components.append(component)
        for name, oid in sorted(links.items(), key=lambda x: os.fsencode(x[0])):
            full = name if path == "." else path + "/" + name
            child = repo / name
            visit(child, full, path, name, oid)
            child_head = run(child, ["rev-parse", "HEAD"])
            if index_links[name] not in (oid, child_head):
                raise ValueError("index gitlink is neither committed nor documented child HEAD")
    visit(root, ".")
    if set(pins) != used:
        raise ValueError("unused graph pin overlay")
    return components


def _zip_capture(directory: Path, packet: Path, receipt: dict) -> None:
    with zipfile.ZipFile(packet, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("receipt.json", receipt["manifest"]["path"], "source.bundle"):
            _zip_add(archive, directory / name, name)
        for row in receipt["overlay"]:
            if row["action"] == "delete":
                continue
            raw = base64.b64decode(row["path_b64"], validate=True)
            try:
                name = "overlay/" + raw.decode("utf-8", "strict")
            except UnicodeError:
                name = "overlay-bytes/" + hashlib.sha256(raw).hexdigest() + ".blob"
            _zip_add(archive, directory / "overlay" / os.fsdecode(raw), name)


def _graph_snapshot(repo: Path, links: dict) -> dict:
    changed = run(repo, ["diff", "HEAD", "--no-renames", "--name-only", "-z", "--"], binary=True)
    names = set(filter(None, changed.split(b"\0")))
    names.update(e["path"] for e in parse_porcelain(_status(repo)) if e["code"] == "??")
    names.difference_update(os.fsencode(name) for name in links)
    names.discard(b".egp-workspace-root")
    result = {}
    for raw in names:
        name = os.fsdecode(raw)
        if not safe_path(name) and not _committed_equivalent(repo, name):
            raise ValueError(f"graph dirty input violates authored path policy: {name!r}")
        _no_links(repo / name)
        try:
            st = (repo / name).lstat()
            result[name] = (st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_dev)
        except FileNotFoundError:
            result[name] = None
    return result


def capture_graph(root: Path, output: Path, pin_overlay: Path | None = None) -> dict:
    root, output = root.resolve(), output.resolve()
    if root == output or root in output.parents:
        raise ValueError("graph output must be outside source root")
    pins = _pins(pin_overlay)
    inventory = _graph_inventory(root, pins)
    source_history = capture_source_history(root, inventory)
    # Include per-repository content/status across the whole capture interval,
    # not just each component's shorter individual capture window.
    before = {c["path"]: (_status(root if c["path"] == "." else root / c["path"]),
                         _graph_snapshot(root if c["path"] == "." else root / c["path"],
                                         _gitlinks(root if c["path"] == "." else root / c["path"])))
              for c in inventory}
    output.mkdir(parents=True, exist_ok=False)
    captures, packets = output / "captures", output / "components"
    captures.mkdir()
    packets.mkdir()
    components = []
    for i, component in enumerate(inventory):
        repo = root if component["path"] == "." else root / component["path"]
        receipt = _capture(repo, captures / f"{i:04d}", component["head"],
                           {os.fsencode(name) for name in _gitlinks(repo)})
        packet = packets / f"{i:04d}.zip"
        _zip_capture(captures / f"{i:04d}", packet, receipt)
        components.append({**component, "candidate_id": receipt["candidate_id"],
                           "packet": {"path": f"components/{i:04d}.zip", "sha256": digest(packet),
                                      "bytes": packet.stat().st_size}})
    after = {c["path"]: (_status(root if c["path"] == "." else root / c["path"]),
                        _graph_snapshot(root if c["path"] == "." else root / c["path"],
                                        _gitlinks(root if c["path"] == "." else root / c["path"])))
             for c in inventory}
    if (before != after or _graph_inventory(root, pins) != inventory
            or capture_source_history(root, inventory) != source_history):
        raise RuntimeError("source graph changed during capture")
    graph = {"schema": "egp-git-graph-1", "head": inventory[0]["head"],
             "components": components, "component_count": len(components)}
    if any(record["shallow"] for record in source_history.values()):
        graph["source_history"] = source_history
    canonical = _canonical(graph)
    candidate = hashlib.sha256(canonical).hexdigest()
    manifest = f"graph-manifest-{candidate}.json"
    graph.update(candidate_id=candidate, manifest={"path": manifest, "sha256": candidate, "bytes": len(canonical)})
    (output / manifest).write_bytes(canonical)
    (output / "graph.json").write_text(json.dumps(graph, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
    packet = output / "graph.zip"
    with zipfile.ZipFile(packet, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("graph.json", manifest, *(c["packet"]["path"] for c in components)):
            _zip_add(archive, output / name, name)
    for path in (packet, output / manifest, output / "graph.json", *packets.iterdir()):
        path.chmod(0o444)
    packets.chmod(0o555)
    captures.chmod(0o555)
    output.chmod(0o555)
    return {"schema": "egp-git-graph-capture-1", "candidate_id": candidate,
            "head": inventory[0]["head"], "graph": graph,
            "packet": {"path": str(packet), "sha256": digest(packet), "bytes": packet.stat().st_size}}


def _verify_graph_files(source: Path, receipt: dict, platform: str, expected_links: dict | None = None) -> dict[str, int]:
    expected, gitlinks, tree, blobs = {}, set(), {}, {}
    for entry in run(source, ["ls-tree", "-rz", "--full-tree", receipt["head"]], binary=True).split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        name = os.fsdecode(raw)
        tree[name] = mode
        if mode == b"160000":
            gitlinks.add(name)
        else:
            blobs[name] = oid.decode()
            expected[name] = {"git_oid": oid.decode(), "mode": (0o777 if platform == "linux" else 0o644) if mode == b"120000" else int(mode, 8) & 0o777}
    tracked_links = _tracked_link_plan(source, tree, blobs, receipt["head"], platform)
    if expected_links is not None and expected_links != tracked_links:
        raise ValueError("Tracked link receipt differs from committed Git link plan")
    for row in receipt["overlay"]:
        if any(row["path"] == name or row["path"].startswith(name + "/") or name.startswith(row["path"] + "/") for name in tracked_links):
            raise ValueError("Overlay crosses tracked-link boundary during verification")
        if row["action"] == "delete":
            expected.pop(row["path"], None)
        else:
            expected[row["path"]] = row
    for row in receipt["overlay"]:
        deleted = source / row["path"]
        if row["action"] == "delete" and os.path.lexists(deleted):
            if not deleted.is_dir() or not any(name.startswith(row["path"] + "/") for name in expected):
                raise ValueError("graph deleted payload remains")
    actual = set()
    for current, dirs, files in os.walk(source, followlinks=False):
        if Path(current) == source:
            dirs[:] = [d for d in dirs if d != ".git"]
        for name in [*dirs, *files]:
            path = Path(current) / name
            relative = path.relative_to(source).as_posix()
            if platform == "linux" and relative in tracked_links:
                _check_tracked_link(source, relative, tracked_links[relative], platform)
                actual.add(relative)
            else:
                _no_links(path)
        dirs[:] = [name for name in dirs if (Path(current) / name).relative_to(source).as_posix() not in gitlinks | set(tracked_links)]
        for name in files:
            actual.add((Path(current) / name).relative_to(source).as_posix())
    if actual != set(expected):
        raise ValueError("graph physical file set mismatch")
    for name, record in expected.items():
        if name in tracked_links:
            _check_tracked_link(source, name, tracked_links[name], platform)
            if platform == "linux":
                continue  # readlink bytes checked; never open/follow this leaf.
        path = source / name
        _no_links(path)
        st = path.lstat()
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("graph nonregular materialized file")
        h = hashlib.sha256() if "sha256" in record else hashlib.new("sha1" if len(record["git_oid"]) == 40 else "sha256")
        if "git_oid" in record:
            h.update(f"blob {st.st_size}\0".encode("ascii"))
        with path.open("rb") as inp:
            for block in iter(lambda: inp.read(1024 * 1024), b""):
                h.update(block)
        actual = h.hexdigest()
        expected_digest = record.get("sha256", record.get("git_oid"))
        if actual != expected_digest:
            kind = "sha256" if "sha256" in record else "oid"
            raise ValueError(f"graph physical content hash mismatch: repository={str(source)!r} path={name!r} "
                             f"expected_{kind}={expected_digest} actual_{kind}={actual}")
        if platform == "linux" and stat.S_IMODE(st.st_mode) != record["mode"]:
            raise ValueError("graph physical mode mismatch")
    return {name: row["mode"] for name, row in expected.items()}


def materialize_graph(packet: Path, output: Path, candidate: str, platform: str = "windows",
                      project: str = "egp", owner: str = "EGP-Sync") -> dict:
    _project_owner(project, owner)
    if platform not in ("windows", "linux") or not re.fullmatch(r"[0-9a-f]{64}", candidate):
        raise ValueError("exact graph candidate/platform required")
    if ".." in output.parts:
        raise ValueError("graph output traversal")
    packet, output = Path(os.path.abspath(packet)), Path(os.path.abspath(output))
    _no_links(packet)
    _no_links(output)
    if os.path.lexists(output):
        raise FileExistsError("graph output already exists")
    if not output.parent.is_dir():
        raise ValueError("graph output parent must exist")
    if platform == "linux":
        _linux_output(output, project, owner)
    with tempfile.TemporaryDirectory(prefix="egp-graph-receive-", dir=output.parent) as temporary:
        stage = Path(temporary)
        with zipfile.ZipFile(packet) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("duplicate graph packet entry")
            graph = json.loads(archive.read("graph.json"), object_pairs_hook=_unique_json)
            canonical = _canonical(graph)
            manifest = f"graph-manifest-{candidate}.json"
            if (graph.get("schema") != "egp-git-graph-1" or graph.get("candidate_id") != candidate
                    or hashlib.sha256(canonical).hexdigest() != candidate
                    or graph.get("manifest") != {"path": manifest, "sha256": candidate, "bytes": len(canonical)}
                    or archive.read(manifest) != canonical):
                raise ValueError("graph candidate/canonical manifest mismatch")
            components = graph["components"]
            if not components or graph["component_count"] != len(components) or graph["head"] != components[0]["head"]:
                raise ValueError("graph component count mismatch")
            source_history = graph.get("source_history", {})
            if not isinstance(source_history, dict) or (source_history and set(source_history) != {c["path"] for c in components}):
                raise ValueError("Source history must qualify exactly all graph components")
            for c in components:
                _history_boundaries(source_history.get(c["path"]), c["head"])
            expected_names = {"graph.json", manifest}
            paths, registry, receipts, staged, receiver_receipts = {}, {}, {}, {}, {}
            register = _register_path if platform == "windows" else _posix_path
            for i, c in enumerate(components):
                name = c["path"]
                if base64.b64decode(c["path_b64"], validate=True) != os.fsencode(name):
                    raise ValueError("graph path bytes mismatch")
                if i == 0:
                    if name != "." or any(c[k] is not None for k in ("parent", "gitlink", "expected", "pin_overlay")):
                        raise ValueError("graph must begin with root component")
                else:
                    register(name, registry)
                    if name in paths or c["parent"] not in paths:
                        raise ValueError("duplicate/unordered graph component")
                    register(c["gitlink"], {})
                    expected_path = c["gitlink"] if c["parent"] == "." else c["parent"] + "/" + c["gitlink"]
                    if name != expected_path:
                        raise ValueError("graph child path/parent mismatch")
                    pin = c["pin_overlay"]
                    if c["head"] != c["expected"]:
                        if (not isinstance(pin, dict) or pin.get("path") != name
                                or pin.get("expected") != c["expected"] or pin.get("head") != c["head"]
                                or not isinstance(pin.get("reason"), str) or not pin["reason"].strip()):
                            raise ValueError("undocumented graph pin override")
                    elif pin is not None:
                        raise ValueError("unused graph pin override")
                paths[name] = c
                relative = f"components/{i:04d}.zip"
                descriptor = c["packet"]
                if descriptor["path"] != relative:
                    raise ValueError("noncanonical graph packet path")
                expected_names.add(relative)
                component_packet = stage / f"{i:04d}.zip"
                with archive.open(relative) as inp, component_packet.open("xb") as out:
                    shutil.copyfileobj(inp, out)
                if component_packet.stat().st_size != descriptor["bytes"] or digest(component_packet) != descriptor["sha256"]:
                    raise ValueError("graph component packet hash/size mismatch")
                with zipfile.ZipFile(component_packet) as sub:
                    receipt = json.loads(sub.read("receipt.json"), object_pairs_hook=_unique_json)
                if receipt["head"] != c["head"] or receipt["candidate_id"] != c["candidate_id"]:
                    raise ValueError("graph component identity mismatch")
                receipts[name] = receipt
                result = _materialize(component_packet, stage / f"repo-{i:04d}", c["candidate_id"], platform, project, owner, graph_policy=True,
                                      history=source_history.get(name))
                staged[name] = Path(result["source"])
                receiver_receipts[name] = result
                verified_modes = _verify_graph_files(staged[name], receipt, platform, expected_links=result.get("tracked_links", {}))
                if result["modes"] != verified_modes:
                    raise ValueError("graph explicit mode metadata mismatch")
            if set(names) != expected_names:
                raise ValueError("unexpected graph packet entries")
        # Exact closure: no declared child omitted and no invented child admitted.
        for name, source in staged.items():
            actual_links = _gitlinks(source)
            children = {c["gitlink"]: c["expected"] for c in components if c["parent"] == name}
            if actual_links != children:
                raise ValueError("graph committed gitlink closure mismatch")
            for row in receipts[name]["overlay"]:
                if any(row["path"] == link or row["path"].startswith(link + "/") or link.startswith(row["path"] + "/")
                       for link in actual_links):
                    raise ValueError("graph overlay overlaps gitlink boundary")
        # Only fully verified physical repos are composed; moves stay on one FS.
        _no_links(output)
        output.mkdir(exist_ok=False)
        staged["."].rename(output / "source")
        for c in components[1:]:
            target = output / "source" / c["path"]
            _no_links(target)
            if target.exists():
                target.rmdir()  # Gitlink checkout placeholder must be empty.
            target.parent.mkdir(parents=True, exist_ok=True)
            staged[c["path"]].rename(target)
        result = {"schema": "egp-git-graph-receive-1", "candidate_id": candidate, "head": graph["head"],
                  "source": str(output / "source"), "platform": platform, "project": project, "owner": owner,
                  "components": components, "component_count": len(components),
                  "graph": graph, "capture_receipts": receipts,
                  "repositories": {name: {**receiver_receipts[name],
                    "source": str(output / "source" if name == "." else output / "source" / name)}
                    for name in staged}}
        (output / "receive-receipt.json").write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
        return result


def verify_graph(output: Path, candidate: str, platform: str = "windows",
                 project: str = "egp", owner: str = "EGP-Sync", packet: Path | None = None) -> dict:
    """Read-only admission of a previously received immutable graph."""
    _project_owner(project, owner)
    if platform not in ("windows", "linux") or not re.fullmatch(r"[0-9a-f]{64}", candidate):
        raise ValueError("exact graph verification candidate/platform required")
    if ".." in output.parts:
        raise ValueError("graph verification output traversal")
    output = Path(os.path.abspath(output))
    _no_links(output)
    if platform == "linux":
        _linux_output(output, project, owner)
    receipt_path = output / "receive-receipt.json"
    _no_links(receipt_path)
    receipt = json.loads(receipt_path.read_bytes(), object_pairs_hook=_unique_json)
    if any(receipt.get(k) != v for k, v in {"schema": "egp-git-graph-receive-1", "candidate_id": candidate,
                                          "platform": platform, "project": project, "owner": owner,
                                          "source": str(output / "source")}.items()):
        raise ValueError("retained graph receipt binding mismatch")
    graph = receipt["graph"]
    canonical = _canonical(graph)
    manifest = f"graph-manifest-{candidate}.json"
    if (graph.get("schema") != "egp-git-graph-1" or graph.get("candidate_id") != candidate
            or hashlib.sha256(canonical).hexdigest() != candidate
            or graph.get("manifest") != {"path": manifest, "sha256": candidate, "bytes": len(canonical)}):
        raise ValueError("retained graph candidate mismatch")
    if packet is not None:
        _no_links(packet.absolute())
        with zipfile.ZipFile(packet) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("duplicate retained graph packet entry")
            packet_graph = json.loads(archive.read("graph.json"), object_pairs_hook=_unique_json)
            if packet_graph != graph or archive.read(manifest) != canonical:
                raise ValueError("retained graph packet manifest mismatch")
    components = graph["components"]
    if (not components or graph["component_count"] != len(components)
            or graph["head"] != components[0]["head"] or receipt["components"] != components
            or receipt["component_count"] != len(components)):
        raise ValueError("retained graph component metadata mismatch")
    source_history = graph.get("source_history", {})
    if not isinstance(source_history, dict) or (source_history and set(source_history) != {c["path"] for c in components}):
        raise ValueError("Retained source history component set mismatch")
    for c in components:
        source = output / "source" if c["path"] == "." else output / "source" / c["path"]
        _check_materialized_history(source, source_history.get(c["path"]), c["head"])
    pins = {c["path"]: c["pin_overlay"] for c in components if c["pin_overlay"] is not None}
    inventory = _graph_inventory(output / "source", pins)
    keys = ("path", "path_b64", "parent", "gitlink", "expected", "head", "pin_overlay")
    if inventory != [{k: c[k] for k in keys} for c in components]:
        raise ValueError("retained graph physical gitlink/HEAD closure mismatch")
    paths = {c["path"] for c in components}
    if set(receipt["capture_receipts"]) != paths or set(receipt["repositories"]) != paths:
        raise ValueError("retained graph receipt component set mismatch")
    for c in components:
        name = c["path"]
        original = receipt["capture_receipts"][name]
        canonical = _canonical(original)
        identity = hashlib.sha256(canonical).hexdigest()
        if (original.get("schema") != "egp-git-overlay-1" or identity != c["candidate_id"]
                or original.get("candidate_id") != identity or original.get("head") != c["head"]
                or original.get("manifest") != {"path": f"manifest-{identity}.json", "sha256": identity,
                                                "bytes": len(canonical)}):
            raise ValueError("retained component capture identity mismatch")
        source = output / "source" if name == "." else output / "source" / name
        if receipt["repositories"][name]["source"] != str(source):
            raise ValueError("retained repository source path mismatch")
        modes = _verify_graph_files(source, original, platform, expected_links=receipt["repositories"][name].get("tracked_links", {}))
        if receipt["repositories"][name]["modes"] != modes:
            raise ValueError("retained graph explicit mode metadata mismatch")
    return receipt


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="action", required=True)
    capture_cli = commands.add_parser("capture")
    capture_cli.add_argument("--root", type=Path, required=True)
    capture_cli.add_argument("--output", type=Path, required=True)
    capture_cli.add_argument("--base", required=True)
    graph_cli = commands.add_parser("capture-graph")
    graph_cli.add_argument("--root", type=Path, required=True)
    graph_cli.add_argument("--output", type=Path, required=True)
    graph_cli.add_argument("--pin-overlay", type=Path)
    receive_cli = commands.add_parser("receive")
    receive_cli.add_argument("--packet", type=Path, required=True)
    receive_cli.add_argument("--output", type=Path, required=True)
    receive_cli.add_argument("--candidate", required=True)
    receive_cli.add_argument("--platform", choices=("windows", "linux"), default="windows")
    receive_cli.add_argument("--project", choices=("egp", "dwp"), default="egp")
    receive_cli.add_argument("--owner", default="EGP-Sync")
    receive_graph_cli = commands.add_parser("receive-graph", parents=[receive_cli], add_help=False)
    verify_cli = commands.add_parser("verify-graph")
    verify_cli.add_argument("--packet", type=Path)
    verify_cli.add_argument("--output", type=Path, required=True)
    verify_cli.add_argument("--candidate", required=True)
    verify_cli.add_argument("--platform", choices=("windows", "linux"), default="windows")
    verify_cli.add_argument("--project", choices=("egp", "dwp"), default="egp")
    verify_cli.add_argument("--owner", default="EGP-Sync")
    ns = p.parse_args(argv)
    try:
        if ns.action == "capture":
            result = capture(ns.root, ns.output, ns.base)
        elif ns.action == "capture-graph":
            result = capture_graph(ns.root, ns.output, ns.pin_overlay)
        elif ns.action == "verify-graph":
            result = verify_graph(ns.output, ns.candidate, ns.platform, ns.project, ns.owner, ns.packet)
        else:
            receiver = materialize_graph if ns.action == "receive-graph" else materialize
            result = receiver(ns.packet, ns.output, ns.candidate, ns.platform, ns.project, ns.owner)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as exc:
        print(f"git_sync: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
