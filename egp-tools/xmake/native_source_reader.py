"""Read-only local Git objects for explicitly selected tracked source paths.

No checkout, index, remote or writer. Caller owns source eligibility and store
admission. Selection is mandatory; arbitrary blob IDs cannot be read.
"""
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import subprocess
import native_source_mirror as mirror


@dataclass(frozen=True)
class Store:
    mount: str
    commit: str
    git_dir: str
    paths: tuple[str, ...]


class LocalReader:
    def __init__(self, executable: str, stores: tuple[Store, ...]):
        if not Path(executable).is_absolute():
            raise ValueError("Absolute Git executable required")
        self.executable = executable
        self.stores = {}; self.allowed = {}; self.cache = {}
        for row in stores:
            if not isinstance(row, Store) or not Path(row.git_dir).is_absolute():
                raise ValueError("Explicit absolute object store required")
            mirror._path(row.mount, mount=True); mirror._oid(row.commit)
            if row.mount in self.stores or not row.paths or not isinstance(row.paths, tuple):
                raise ValueError("Unique store with selected paths required")
            for path in row.paths: mirror._path(path)
            if len(set(row.paths)) != len(row.paths): raise ValueError("Repeated selection")
            self.stores[row.mount] = row

    def _run(self, row, args):
        # Reject indirection out of the explicitly admitted local object store.
        directory = Path(row.git_dir)
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Missing or indirect object store")
        if any(p.is_symlink() for p in (directory / "objects", *(directory.parents))):
            raise ValueError("Indirect object store unsupported")
        for rel in ("objects/info/alternates", "objects/info/http-alternates", "commondir"):
            if (directory / rel).exists():
                raise ValueError("Indirect object store unsupported")
        # No inherited credentials/config/object directories or executable search.
        env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
               "GIT_NO_REPLACE_OBJECTS": "1", "GIT_NO_LAZY_FETCH": "1",
               "GIT_TERMINAL_PROMPT": "0", "GIT_LITERAL_PATHSPECS": "1"}
        result = subprocess.run([self.executable, "--no-replace-objects", "--git-dir=" + row.git_dir,
                                 "-c", "protocol.allow=never", *args],
                                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=15, check=False)
        if result.returncode:
            raise ValueError("Pinned local Git object unavailable")
        return result.stdout

    def tree(self, mount, commit):
        row = self.stores.get(mount)
        if row is None or row.commit != commit:
            raise ValueError("Unassigned repository or commit")
        if mount in self.cache: return self.cache[mount]
        if mount:
            parent = mirror._owner(mount, [m for m in self.stores if m != mount])
            relative = mount[len(parent)+1:] if parent else mount
            edges = self.tree(parent, self.stores[parent].commit)
            if not any(e.path == relative and e.mode == "160000" and e.oid == commit for e in edges):
                raise ValueError("Missing matching parent gitlink")
        if self._run(row, ["cat-file", "-t", commit]).strip() != b"commit":
            raise ValueError("Expected pinned commit object")
        entries = []
        # Query exact literal names individually, never recurse physical files.
        for selected in row.paths:
            data = self._run(row, ["ls-tree", "-z", "--full-tree", commit, "--", selected])
            records = data.split(b"\0")
            if len(records) != 2 or records[-1] != b"":
                raise ValueError("Missing or ambiguous tracked entry")
            metadata, name = records[0].split(b"\t", 1)
            mode, kind, oid = metadata.decode("ascii").split(" ")
            if name.decode("ascii") != selected:
                raise ValueError("Tracked name differs")
            mirror._oid(oid)
            if (mode, kind) not in {("100644", "blob"), ("100755", "blob"), ("160000", "commit")}:
                raise ValueError("Unsupported tracked object type")
            entries.append(mirror.Entry(selected, oid, mode))
        result = tuple(entries)
        self.cache[mount] = result
        self.allowed[mount] = frozenset(e.oid for e in result if e.mode in {"100644", "100755"})
        return result

    def blob(self, mount, oid):
        mirror._oid(oid)
        if oid not in self.allowed.get(mount, ()):
            raise ValueError("Blob lacks selected pinned tree membership")
        row = self.stores[mount]
        if self._run(row, ["cat-file", "-t", oid]).strip() != b"blob":
            raise ValueError("Expected blob object")
        data = self._run(row, ["cat-file", "blob", oid])
        digest = hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()
        if digest != oid: raise ValueError("Blob identity differs")
        return data

