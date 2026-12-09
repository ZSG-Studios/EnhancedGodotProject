"""Capture transport bytes once; describe supported source profiles explicitly."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import zipfile

SKIP = {".git", ".godot", ".egp-data", ".xmake", "__pycache__", "build", "bin", "obj"}
BINARY = {".exe", ".dll", ".pdb", ".so", ".dylib", ".a", ".lib", ".nupkg", ".pyc"}
ENGINE_TARGETS = {"egp-engine", "egp-engine-contract", "egp-engine-generated", "egp-engine-console"}
VALIDATION_TARGETS = {"egp-test-glaze", "egp-test-glaze-formats"}


def safe_relative(value):
    p = PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or ":" in value or "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("Unsafe source path: " + value)
    if not p.parts or any(part in SKIP for part in p.parts):
        raise ValueError("Generated/private path is not a source input: " + value)
    return p


def physical_input(root, value):
    """Reject linked ancestors as well as linked leaves before opening inputs."""
    root = root.resolve()
    source = root
    for part in PurePosixPath(value).parts:
        source = source / part
        if source.is_symlink():
            raise ValueError("Source symlink requires a physical copy: " + value)
    if not source.resolve().is_relative_to(root):
        raise ValueError("Source escapes workspace: " + value)
    return source


def fbx_inputs(root):
    """Graph-loading closure for the released first-party FBX component."""
    tool = "egp-tools/fbx2gltf/"
    required = [tool + name for name in ("xmake.lua", "build.lua", "build.py", "dependencies.json")]
    spec_path = physical_input(root, tool + "dependencies.json")
    if not spec_path.is_file():
        raise ValueError("FBX graph requires its dependency/source specification")
    spec = json.loads(spec_path.read_text())
    for field, prefix in (("converter_sources", "src"), ("benchmark_sources", "bench")):
        for value in spec[field]:
            rel = safe_relative(value)
            if rel.parts[0] != prefix or rel.suffix not in {".c", ".cc", ".cpp"}:
                raise ValueError("Unexpected FBX first-party source: " + value)
            required.append(tool + value)
    for directory in ("src", "bench"):
        for suffix in ("*.h", "*.hpp"):
            required.extend(p.relative_to(root).as_posix() for p in (root / tool / directory).glob(suffix))
    engine = list(spec["engine_sources"]) + ["thirdparty/ufbx/ufbx.h", "thirdparty/meshoptimizer/meshoptimizer.h"]
    engine += [name for name in spec["license_install"] if name.startswith("thirdparty/")]
    for value in engine:
        rel = safe_relative(value)
        if len(rel.parts) < 3 or rel.parts[:2] not in {("thirdparty", "ufbx"), ("thirdparty", "meshoptimizer")}:
            raise ValueError("Unexpected FBX engine input: " + value)
        if rel.suffix.lower() not in {".c", ".cc", ".cpp", ".h", ".hpp"} and rel.name not in {"LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"}:
            raise ValueError("FBX input must be codec source/header or license: " + value)
        required.append("egp-engine/" + value)
    return required


def allowed_target(profile, target, clearance=None):
    if target in ENGINE_TARGETS or target.startswith("egp-engine-vendor-"):
        return profile in {"engine", "root", "base"}
    if profile == "validation":
        return target in VALIDATION_TARGETS
    if profile == "root":
        return target == "egp-help"
    if profile == "base" and clearance:
        return target in clearance.get("targets", [])
    return False


def source_plan(root, profile, clearance_path=None):
    """Root is graph-complete for configuration, not an addon source checkout."""
    required = ["egp-tools/xmake/platforms/options.lua", "egp-tools/xmake/platforms/spec.lua",
                "egp-tools/xmake/remote/inspect.lua"]
    files = set()
    for base in ["egp-tools/xmake", "egp-engine/xmake", "egp-gde/xmake"]:
        for p in (root / base).rglob("*"):
            if p.is_file() and not p.is_symlink() and p.suffix in {".lua", ".py", ".json"}:
                rel = p.relative_to(root).as_posix()
                if not any(part in SKIP for part in PurePosixPath(rel).parts):
                    files.add(rel)
    if profile in {"engine", "root", "base"}:
        required += ["egp-engine/xmake.lua", "egp-engine/xmake/graph.lua", "egp-engine/xmake/paths.lua", "egp-engine/xmake/vendor.lua",
                     "egp-engine/xmake/vendors.lua", "egp-engine/xmake/snapshot.py", "egp-engine/xmake/generate.py",
                     "egp-tools/xmake/dependencies/engine.lua", "egp-tools/xmake/dependencies/engine-lists.json",
                     "egp-tools/xmake/dependencies/engine_extra.lua", "egp-tools/xmake/dependencies/engine_modules.lua",
                     "egp-tools/xmake/dependencies/engine-modules.json"]
    if profile in {"root", "base"}:
        required += ["xmake.lua", "egp-gde/xmake.lua", "egp-gde/xmake/addons.lua",
                     "egp-tools/xmake/packaging/xmake.lua", "egp-tools/xmake/managed/xmake.lua",
                     "egp-tools/xmake/validation/xmake.lua", "egp-tools/xmake/dependencies/xmake.lua"]
        required += [p.relative_to(root).as_posix() for p in sorted((root / "egp-gde").glob("gde-*/xmake.lua"))]
        if not any(p.startswith("egp-gde/gde-") for p in required):
            raise ValueError("Root configuration requires first-party gde-*/xmake.lua definitions")
        required += fbx_inputs(root)
        # Matrix requests use explicit prepared projects; ship their complete control closure.
        required += ["egp-tools/run-test-matrix.ps1", "egp-tools/check-test-matrix.ps1",
                     "egp-tools/run-test.ps1", "egp-tools/run-readiness.ps1",
                     "egp-tools/resolve-test-project.ps1", "egp-tools/test-matrix.json",
                     "egp-tools/xmake/docs/resolve-runtime-editor.ps1",
                     "egp-tools/xmake/docs/build-runtime-project.ps1",
                     "egp-tools/xmake/validation/lifecycle.ps1"]
    if profile == "validation":
        required += ["egp-tools/xmake/validation/xmake.lua", "egp-gde/gde-glaze/tests/test_glaze.cpp",
                     "egp-gde/gde-glaze/tests/test_glaze_formats.cpp"]
        for name in ("LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING"):
            license_file = root / "egp-gde/gde-glaze/glaze" / name
            if license_file.is_file():
                files.add(license_file.relative_to(root).as_posix())
        headers = list((root / "egp-gde/gde-glaze/glaze/include").rglob("*"))
        files.update(p.relative_to(root).as_posix() for p in headers if p.is_file() and not p.is_symlink())
        if not any(p.startswith("egp-gde/gde-glaze/glaze/include/") for p in files):
            raise ValueError("Glaze fixture profile requires its exact vendor headers")
    clearance = None
    if profile == "base":
        if not clearance_path:
            raise ValueError("Base/addon staging requires --addon-clearance from coordinator at owner safe boundary; root profile is graph-only")
        if clearance_path.suffix.lower() == ".md":
            assignment = clearance_path.resolve()
            text = assignment.read_text()
            # A Markdown clearance is accepted only from the directory and owner the
            # maintainer names in the environment; a JSON receipt needs neither.
            clearance_dir = os.environ.get("EGP_SOURCE_CLEARANCE_DIR")
            clearance_owner = os.environ.get("EGP_SOURCE_CLEARANCE_OWNER")
            if not clearance_dir or not clearance_owner:
                raise ValueError("Markdown source clearance needs EGP_SOURCE_CLEARANCE_DIR and EGP_SOURCE_CLEARANCE_OWNER; use a JSON clearance receipt otherwise")
            if not assignment.is_relative_to(Path(clearance_dir).resolve()) or "Owner " + clearance_owner not in text or "Base addon source-profile staging now authorized" not in text:
                raise ValueError("Markdown source clearance must be the explicit owning coordinator assignment")
            clearance = dict(coordinator="EGP-Coordinator", capture_authorized=True, paths=["egp-gde"],
                targets=["egp-base", "egp-base-native", "egp-addons-all"],
                authorization={"path":str(assignment), "sha256":hashlib.sha256(assignment.read_bytes()).hexdigest(),
                    "scope":"read-only immutable capture of actual EGP-GDE authored/vendor source; preserves active runs"})
        else:
            clearance = json.loads(clearance_path.read_text())
        if clearance.get("coordinator") not in {"EGP-Coordinator", "SlangNRI-Coordinator"} or not (clearance.get("safe_boundary") is True or clearance.get("capture_authorized") is True) or not clearance.get("paths") or not clearance.get("targets"):
            raise ValueError("Addon clearance needs coordinator, safe_boundary, paths, and explicit targets")
        cleared = []
        for value in clearance["paths"]:
            rel = safe_relative(value)
            gde = rel.parts[0] == "egp-gde" and (len(rel.parts) >= 2 or clearance.get("capture_authorized"))
            pipeline = clearance.get("capture_authorized") and any(
                rel.is_relative_to(PurePosixPath(scope))
                for scope in ("egp-engine/modules/mono", "egp-tools/fbx2gltf"))
            if not (gde or pipeline):
                raise ValueError("Only explicitly cleared GDE, Mono or FBX source roots may be staged")
            base = physical_input(root, value)
            if not base.is_dir() or base.is_symlink():
                raise ValueError("Cleared addon source root is absent or a symlink: " + value)
            cleared.append((rel, base))
        for rel, base in cleared:
            for p in base.rglob("*"):
                relative = p.relative_to(root).as_posix()
                if rel.is_relative_to(PurePosixPath("egp-engine/modules/mono")) and (
                        "Generated" in p.relative_to(base).parts or p.name == "SdkPackageVersions.props"):
                    continue
                if p.is_file() and not p.is_symlink() and not any(part in SKIP for part in PurePosixPath(relative).parts) and p.suffix.lower() not in BINARY:
                    files.add(relative)
    missing = [value for value in required if not physical_input(root, str(safe_relative(value))).is_file()]
    if missing:
        raise ValueError("Unresolved cross-file graph prerequisites: " + ", ".join(missing))
    files.update(required)
    return sorted(files), clearance


def capture(root, files, folder, profile, clearance=None, receipt_fields=None):
    """Stat guards detect concurrent writers; ZIP hashes use captured bytes only."""
    if len(set(files)) != len(files):
        raise ValueError("Duplicate source manifest path")
    if receipt_fields and set(receipt_fields) & {"schema", "profile", "files", "archive_sha256"}:
        raise ValueError("Cannot replace captured transport identity fields")
    sources = {}
    for value in files:
        safe_relative(value)
        source = physical_input(root, value)
        if not source.is_file():
            raise ValueError("Missing physical source input: " + value)
        sources[value] = source
    rows, stamps = [], {}
    archive = folder / "graph-inputs.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as out:
        for value in files:
            source = sources[value]
            before = source.stat()
            data = source.read_bytes()
            after = source.stat()
            identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            if identity(before) != identity(after):
                raise ValueError("Source changed while capturing: " + value)
            stamps[value] = identity(after)
            entry = zipfile.ZipInfo(value, (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = (stat.S_IMODE(after.st_mode) | stat.S_IFREG) << 16
            out.writestr(entry, data)
            rows.append(dict(path=value, bytes=len(data), mode=oct(stat.S_IMODE(after.st_mode)),
                             sha256=hashlib.sha256(data).hexdigest()))
    for value, old in stamps.items():
        s = (root / value).stat()
        if (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) != old:
            raise ValueError("Concurrent source writer changed graph during capture: " + value)
    # Verify the exact bytes that will be transported, without reading live inputs again.
    with zipfile.ZipFile(archive) as check:
        assert set(check.namelist()) == {row["path"] for row in rows}
        for row in rows:
            if hashlib.sha256(check.read(row["path"])).hexdigest() != row["sha256"]:
                raise ValueError("Immutable ZIP/manifest mismatch: " + row["path"])
    receipt = dict(schema=2, profile=profile, files=rows, clearance=clearance,
                   archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                   provenance="Captured dirty-source bytes; transfer integrity is not Git/release provenance")
    if receipt_fields:
        if set(receipt_fields) & {"schema", "profile", "files", "archive_sha256"}:
            raise ValueError("Cannot replace captured transport identity fields")
        receipt.update(receipt_fields)
    manifest = folder / "source-manifest.json"
    manifest.write_text(json.dumps(receipt, indent=2) + "\n")
    archive.chmod(0o444)
    manifest.chmod(0o444)
    return archive, manifest, receipt
