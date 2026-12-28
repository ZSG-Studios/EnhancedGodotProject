"""Select an installed native mode for editor tooling without changing its prefix."""
import configparser
import hashlib
import io
import json
import os
import re
import shutil
import stat
import tempfile
from pathlib import Path, PurePosixPath

_WINDOWS = os.name == "nt"


def _replace_scratch(temporary, destination):
    # Windows forbids replacing a readonly destination. Only owned, unshared
    # scratch inodes may have that attribute cleared; restore it on failure.
    mode = None
    if _WINDOWS and destination.exists():
        if destination.is_symlink() or destination.stat().st_nlink != 1:
            raise ValueError("Scratch replacement refuses linked destination")
        mode = stat.S_IMODE(destination.stat().st_mode)
        os.chmod(destination, mode | stat.S_IWUSR)
    try:
        os.replace(temporary, destination)
    except BaseException:
        if mode is not None:
            os.chmod(destination, mode)
        raise


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def plan(prefix, manifests, mode, platform, arch, precision):
    """Validate producer receipts and return hash-bound scratch postimages."""
    if mode not in ("debug", "release") or platform not in ("linux", "windows"):
        raise ValueError("Bindings require an explicit supported native mode/platform")
    arch = {"x64": "x86_64"}.get(arch, arch)
    if precision not in ("single", "double") or not re.fullmatch(r"[A-Za-z0-9_]+", arch):
        raise ValueError("Invalid binding ABI selection")
    prefix = Path(prefix).resolve()
    double = ".double" if precision == "double" else ""
    selected = f"{platform}.{mode}{double}.{arch}"
    generic = f"{platform}{double}.{arch}"
    rows = []
    for manifest in manifests:
        manifest = Path(manifest)
        if not manifest.resolve().is_relative_to(prefix):
            raise ValueError(f"Installed descriptor escapes prefix: {manifest}")
        relative = manifest.relative_to(prefix).as_posix()
        receipt_path = manifest.parent.parent / "xmake-install-receipt.json"
        if not receipt_path.resolve().is_relative_to(prefix):
            raise ValueError(f"Producer receipt escapes prefix: {receipt_path}")
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("platform") != platform or {"x64": "x86_64"}.get(receipt.get("arch"), receipt.get("arch")) != arch or receipt.get("precision") != precision:
            raise ValueError(f"Installed producer ABI conflicts with binding selection: {manifest}")
        files = receipt.get("files", {})
        # Windows producer receipts use native separators; normalize keys only.
        normalized = {}
        for key, value in files.items():
            key = key.replace("\\", "/")
            if key in normalized and normalized[key] != value:
                raise ValueError(f"Conflicting producer file hashes: {receipt_path}")
            normalized[key] = value
        files = normalized
        before = digest(manifest)
        if files.get(relative) != before:
            raise ValueError(f"Installed descriptor is not bound by its producer receipt: {manifest}")
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(manifest.read_text())
        if config.defaults():
            raise ValueError(f"Descriptor defaults are not supported for mode selection: {manifest}")
        if not config.has_section("libraries") or not config.has_option("libraries", selected):
            raise ValueError(f"Missing genuine {selected} selector: {manifest}")
        value = config.get("libraries", selected).strip()
        for key, other in config.items("libraries"):
            if set(key.split(".")) == set(selected.split(".")) and other.strip() != value:
                raise ValueError(f"Conflicting native-mode selectors: {manifest}")
        if len(value) < 2 or value[0] != '"' or value[-1] != '"' or not value[1:-1].startswith("res://"):
            raise ValueError(f"Selected library must be a quoted res:// path: {manifest}")
        resource = PurePosixPath(value[1:-1][6:])
        if resource.is_absolute() or ".." in resource.parts or "\\" in str(resource):
            raise ValueError(f"Selected library escapes project: {manifest}")
        library = prefix.joinpath(*resource.parts)
        if not library.resolve().is_relative_to(prefix) or not library.is_file():
            raise ValueError(f"Missing/escaping selected library: {library}")
        suffix = ".dll" if platform == "windows" else ".so"
        if not library.name.endswith(f".{platform}.template_{mode}{double}.{arch}{suffix}"):
            raise ValueError(f"Selected library filename does not identify its native mode: {library}")
        library_hash = digest(library)
        if files.get(resource.as_posix()) != library_hash:
            raise ValueError(f"Selected library is not bound by its producer receipt: {library}")
        # Scratch has exactly one mode-neutral route, never a fake debug alias.
        # All other configuration/dependencies remain present.
        config.remove_section("libraries")
        config.add_section("libraries")
        config.set("libraries", generic, value)
        stream = io.StringIO()
        config.write(stream)
        postimage = stream.getvalue()
        rows.append({"manifest": relative, "installed_sha256": before,
                     "producer_receipt": receipt_path.relative_to(prefix).as_posix(),
                     "producer_receipt_sha256": digest(receipt_path),
                     "selected_selector": selected, "scratch_selector": generic,
                     "library": resource.as_posix(), "library_sha256": library_hash,
                     "scratch_text": postimage,
                     "scratch_sha256": hashlib.sha256(postimage.encode()).hexdigest()})
    return {"schema": 1, "mode": mode, "platform": platform, "arch": arch,
            "precision": precision, "manifests": rows}


def _disjoint(prefix, scratch):
    prefix, scratch = Path(prefix).resolve(), Path(scratch).resolve()
    if prefix == scratch or prefix.is_relative_to(scratch) or scratch.is_relative_to(prefix):
        raise ValueError("Binding scratch and installed prefix must be disjoint")
    return prefix, scratch


def stage(prefix, scratch):
    """Copy into owned scratch atomically, including retries over readonly files."""
    prefix, scratch = _disjoint(prefix, scratch)

    def copy(source, destination):
        destination = Path(destination)
        if not destination.parent.resolve().is_relative_to(scratch):
            raise ValueError("Scratch copy destination escapes scratch")
        fd, temporary = tempfile.mkstemp(prefix=".binding-copy-", dir=destination.parent)
        os.close(fd)
        try:
            shutil.copy2(source, temporary)
            _replace_scratch(temporary, destination)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return str(destination)

    # A Windows debug DLL's PDB travels with it: the engine copies both for hot reload
    # and warns when the PDB is missing. install.py installs PDBs for debug builds only.
    shutil.copytree(prefix / "addons", scratch / "addons", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("~*", "*.ilk"), copy_function=copy)


def apply(prefix, scratch, projection):
    """Check the copied payload before replacing scratch descriptors only."""
    prefix, scratch = _disjoint(prefix, scratch)
    pending = []
    for row in projection["manifests"]:
        installed = prefix / row["manifest"]
        receipt = prefix / row["producer_receipt"]
        library = scratch / row["library"]
        target = scratch / row["manifest"]
        if digest(installed) != row["installed_sha256"] or digest(receipt) != row["producer_receipt_sha256"]:
            raise ValueError("Installed inputs changed after binding projection planning")
        if not library.resolve().is_relative_to(scratch) or digest(library) != row["library_sha256"]:
            raise ValueError("Scratch library differs from the selected producer bytes")
        if not target.resolve().is_relative_to(scratch) or digest(target) != row["installed_sha256"]:
            raise ValueError("Scratch descriptor differs from the installed predecessor")
        pending.append((target, row["scratch_text"]))
    # Validate every predecessor before the first scratch mutation.
    for target, text in pending:
        fd, temporary = tempfile.mkstemp(prefix=".binding-manifest-", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(text.encode())
            # Only the new owned inode is made writable; installed modes stay intact.
            os.chmod(temporary, stat.S_IMODE(target.stat().st_mode) | stat.S_IWUSR)
            _replace_scratch(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
