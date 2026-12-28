#!/usr/bin/env python3
"""Managed source/metadata and artifact helpers; xmake owns build sequencing.

No engine build-system imports. All writes are restricted to workspace .egp-data.
The run subcommand is a transparent, receipt-producing process boundary, not a
second build graph: each compiler invocation is selected by xmake's components.
"""
import argparse
import ast
import base64
import datetime
import getpass
import hashlib
import io
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import zipfile
_dotnet_spec = importlib.util.spec_from_file_location("egp_root_dotnet_contract", Path(__file__).with_name("dotnet_contract.py"))
dotnet_contract = importlib.util.module_from_spec(_dotnet_spec)
_dotnet_spec.loader.exec_module(dotnet_contract)


SKIP = {"bin", "obj", ".git", ".godot", ".vs", "__pycache__", "Generated"}
API_FILES = {"GodotSharp.dll", "GodotSharp.pdb", "GodotSharp.xml",
             "GodotSharpEditor.dll", "GodotSharpEditor.pdb", "GodotSharpEditor.xml",
             "GodotPlugins.dll", "GodotPlugins.pdb", "GodotPlugins.runtimeconfig.json"}
PACKAGES = ("GodotSharp", "GodotSharpEditor", "Godot.NET.Sdk", "Godot.SourceGenerators")
FRIFLO_REV = "3929d8ea29c1f80baa48fc21866969a198f321c9"
FRIFLO_URL = "https://github.com/friflo/Friflo.Engine.ECS.git"
# EGP's patches to the pinned Friflo source, applied in name order to a copy of the export (friflo_patch).
FRIFLO_PATCHES = "egp-gde/gde-friflo-ecs/upstream-patches"
THIRD_PARTY_LOCK = "third-party-packages.lock.json"
FRIFLO_FILES = ["Friflo.Engine.ECS.dll", "Friflo.Json.Burst.dll", "Friflo.Json.Fliox.dll",
                "Friflo.Json.Fliox.Annotation.dll"]


def sha(p):
    with Path(p).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def generated_root(root, explicit=None):
    if explicit is None:
        return (root / ".egp-data").resolve()
    explicit = Path(explicit)
    if not explicit.is_absolute() or explicit.name != ".egp-data":
        raise RuntimeError("Explicit data root must be an absolute .egp-data directory")
    result = explicit.resolve()
    if result.name != ".egp-data" or result.parent == result.parent.parent:
        raise RuntimeError("Data root must remain an isolated .egp-data directory")
    return result


def output(root, p, data_root=None):
    p = Path(p).resolve()
    p.relative_to(generated_root(root, data_root))
    return p


def write(p, data):
    p = Path(p)
    data = data.encode() if isinstance(data, str) else data
    if not p.is_file() or p.read_bytes() != data:
        p.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=p.parent, prefix=p.name + ".", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        try:
            os.replace(temporary, p)
        finally:
            temporary.unlink(missing_ok=True)


def record(p, data):
    write(p, json.dumps(data, indent=2, sort_keys=True) + "\n")


def remove_other_versions(directory, version):
    """Deletes this build's own packages of any other version. The build folder is reused, so after a version change the
    old packages would otherwise be delivered beside the new ones."""
    for path in sorted(Path(directory).glob("*nupkg")):
        for name in PACKAGES:
            rest = path.name.removeprefix(name + ".")
            if rest != path.name and rest[:1].isdigit() and rest not in (f"{version}.nupkg", f"{version}.snupkg"):
                path.unlink()
                print(f"Removed the package of another version: {path.name}")
                break


def copy(src, dst):
    write(dst, Path(src).read_bytes())
    Path(dst).chmod(Path(src).stat().st_mode & 0o777)


def snapshot(src, dst, *, generated=False):
    """Copy authored inputs byte-for-byte; update only manifest-owned stale files."""
    src, dst = Path(src), Path(dst)
    manifest = dst / ".egp-inputs.json"
    old = json.loads(manifest.read_text()) if manifest.exists() else []
    rows = []
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file() or p.is_symlink() or any(x in SKIP for x in rel.parts):
            continue
        if not generated and (".gen." in p.name or p.suffix in {".o", ".obj", ".dll", ".pdb", ".pyc"}):
            continue
        data = p.read_bytes()
        write(dst / rel, data)
        rows.append({"path": rel.as_posix(), "sha256": hashlib.sha256(data).hexdigest()})
    current = {r["path"] for r in rows}
    for row in old:
        if row["path"] not in current:
            (dst / row["path"]).unlink(missing_ok=True)
    record(manifest, rows)
    return rows


def versions(engine):
    tree = ast.parse((engine / "version.py").read_text())
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            values[node.targets[0].id] = ast.literal_eval(node.value)
    status = os.environ.get("GODOT_VERSION_STATUS", values["status"])
    base = "{major}.{minor}.{patch}".format(**values)
    if status == "stable":
        version, dotnet = base, ".*"
    else:
        match = re.search(r"\d+$", status)
        if match:
            label, number = status[:match.start()], status[match.start():]
            version = base + "-" + label + "." + number
            dotnet = base + "-" + ("alpha" if label == "dev" else label) + "." + number
        else:
            version, dotnet = base + "-" + status, base + "-dev"
    major, minor, patch = (values[x] for x in ("major", "minor", "patch"))
    constants = [f"GODOT{major}", f"GODOT{major}_{minor}", f"GODOT{major}_{minor}_{patch}"]
    constants += [f"GODOT{i}_OR_GREATER" for i in range(4, major + 1)]
    constants += [f"GODOT{major}_{i}_OR_GREATER" for i in range(minor + 1)]
    constants += [f"GODOT{major}_{minor}_{i}_OR_GREATER" for i in range(patch + 1)]
    return version, dotnet, constants, values["docs"]


def native_file(row):
    """Verify a pinned input, never a caller's provenance boolean."""
    if not isinstance(row, dict) or not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
        raise RuntimeError("Native proof requires an exact SHA256 file descriptor")
    if not isinstance(row.get("path"), str) or not row["path"]:
        raise RuntimeError("Native proof requires a nonempty absolute file path")
    p = Path(row["path"])
    if not p.is_absolute() or not p.is_file() or sha(p) != row["sha256"]:
        raise RuntimeError("Native proof input missing or changed: " + str(p))
    if "bytes" in row and p.stat().st_size != row["bytes"]:
        raise RuntimeError("Native proof byte length mismatch")
    return p


def native_json(row):
    return json.loads(native_file(row).read_text())


def native_terminal(terminal, platform, source_hash, candidate):
    request = terminal.get("request", terminal)
    if terminal.get("state") != "DONE" or type(terminal.get("exit")) is not int or terminal["exit"] != 0:
        raise RuntimeError("Native producer is not a successful terminal")
    if request.get("source_receipt_sha256") != source_hash or request.get("candidate") != candidate:
        raise RuntimeError("Native terminal source/candidate mismatch")
    if request.get("platform") != platform or request.get("kind") != "compile":
        raise RuntimeError("Native terminal platform/kind mismatch")
    if platform == "linux":
        if terminal.get("remaining_pids") != [] or terminal.get("error") is not None:
            raise RuntimeError("Native Linux producer did not drain naturally")
    else:
        cleanup = terminal.get("job_cleanup_proof", {})
        if terminal.get("job_assigned") is not True or cleanup.get("active_processes") != 0 or cleanup.get("forced_termination") is not False:
            raise RuntimeError("Native Windows Job did not drain naturally")


def native_interface(proof):
    interface = native_json(proof["interface"])
    if proof["platform"] == "linux":
        return interface
    # Windows published API and generated glue were captured in two preserved phases.
    # Admit each actual phase, retaining the predecessor's unrelated failed glue attempt.
    previous = native_json(proof["api_generation"])
    pointer = interface["actual_checks"]["version_help_api_predecessor"]
    if Path(pointer).resolve() != Path(proof["api_generation"]["path"]).resolve():
        raise RuntimeError("Windows native API predecessor pin mismatch")
    old_api, api = previous["API"], interface["API"]
    native_file(old_api)
    if old_api["sha256"] != api["sha256"] or api.get("predecessor_sha256") != old_api["sha256"]:
        raise RuntimeError("Windows captured API changed between interface phases")
    native_rows = interface["native"]
    if not any(row["sha256"] == proof["editor"]["sha256"] for row in native_rows):
        raise RuntimeError("Windows API/glue native editor mismatch")
    files = {}
    for row in interface["glue_files"]:
        key = Path(row["path"]).as_posix()
        if key in files:
            raise RuntimeError("Duplicate Windows generated glue member")
        files[key] = row["sha256"]
    return {"native": proof["editor"], "api": {"path": api["path"], "sha256": api["sha256"]},
            "source_receipt_sha256": interface["source_freeze_sha256"],
            "phases": [phase for phase in previous["phases"] if "--dump-extension-api" in phase.get("argv", [])]
                      + [phase for phase in interface["actual_checks"]["metadata_phases"] if "--generate-mono-glue" in phase.get("argv", [])],
            "glue": {"root": interface["glue_root"], "count": len(files), "files": files}}


def admit_native(a, source_editor=None):
    proof_path = getattr(a, "native_receipt", None)
    proof_hash = getattr(a, "native_receipt_sha256", None)
    if not proof_path and not proof_hash:
        if a.baseline:
            return None
        raise RuntimeError("Verified native receipt and exact SHA256 required; no inferred native provenance")
    if a.baseline or not proof_path or not proof_hash:
        raise RuntimeError("Native proof requires both pins and cannot be baseline")
    descriptor = {"path": str(proof_path.resolve()), "sha256": proof_hash}
    proof = native_json(descriptor)
    if not isinstance(proof, dict) or not isinstance(proof.get("platform"), str):
        raise RuntimeError("Native admission envelope must be an object with scalar platform")
    platform = proof.get("platform")
    if proof.get("schema") != "egp-native-sdk-admission-1" or platform not in {"linux", "windows"}:
        raise RuntimeError("Unsupported native SDK admission schema/platform")
    if platform != ("windows" if os.name == "nt" else "linux"):
        raise RuntimeError("Native SDK must be compiled on its actual platform")
    editor = native_file(proof["editor"])
    if source_editor is not None and (editor.resolve() != source_editor.resolve() or sha(source_editor) != proof["editor"]["sha256"]):
        raise RuntimeError("Native proof/editor capture mismatch")
    source = native_json(proof["source"])
    producer = native_json(proof["producer"])
    terminal = native_json(proof["terminal"])
    native_terminal(terminal, platform, proof["source"]["sha256"], proof["candidate"])
    native_file(proof["configuration"])
    if not proof.get("tools"):
        raise RuntimeError("Native tool identity closure missing")
    for tool in proof["tools"]:
        native_file(tool)
    if platform == "linux":
        if producer.get("target") != "editor" or producer.get("tests") is not False or producer.get("mono") is not True:
            raise RuntimeError("Native SDK requires the Mono editor production profile")
        if producer.get("source_receipt_sha256") != proof["source"]["sha256"]:
            raise RuntimeError("Native producer source mismatch")
        if not any(r.get("sha256") == proof["editor"]["sha256"] for r in producer.get("files", [])):
            raise RuntimeError("Native editor absent from sealed producer")
        phases = {r["label"]: r for r in producer.get("phases", [])}
        for label in ("configure", "compile"):
            phase = phases.get(label, {})
            if phase.get("exit") != 0 or not phase.get("pid") or "xmake" not in Path(phase.get("argv", [""])[0]).name:
                raise RuntimeError("Actual xmake native compile/configuration proof missing")
        if "egp-engine" not in phases["compile"]["argv"]:
            raise RuntimeError("Native compile target mismatch")
        closure = native_json(proof["compile_proof"])
        if closure.get("kind") != "exact-current-final-link-compiler-dependency-closure" or closure.get("artifact", {}).get("sha256") != proof["editor"]["sha256"]:
            raise RuntimeError("Native current-link proof/editor mismatch")
        if closure.get("source_receipt_sha256") != proof["source"]["sha256"] or closure.get("actual_profile_flags") != {"TOOLS_ENABLED": True, "DEBUG_ENABLED": True, "TESTS_ENABLED": False}:
            raise RuntimeError("Native source/profile proof mismatch")
        if not closure.get("units") or len(closure["units"]) != closure.get("link_object_count") or not closure.get("actual_dependencies"):
            raise RuntimeError("Native current-link dependency closure incomplete")
        for field in ("link_metadata", "source_snapshot", "main_compiler_metadata", "raw_actual_xmake_decoded_metadata"):
            native_file(closure[field])
    else:
        if producer.get("candidate") != proof["candidate"] or producer.get("freeze_sha256") != proof["source"]["sha256"]:
            raise RuntimeError("Windows native source/candidate mismatch")
        profile = producer["profiles"]["editor"]
        if not any(r.get("sha256") == proof["editor"]["sha256"] for r in profile.get("artifacts", [])):
            raise RuntimeError("Windows native editor absent from sealed producer")
        if profile.get("original_native_terminal") != terminal:
            raise RuntimeError("Windows sealed producer/terminal mismatch")
        compile_proof = profile["compile_profile_link_reused"]
        native_file({"path": compile_proof["log"], "sha256": compile_proof["sha256"]})
        native_file({"path": compile_proof["stderr"], "sha256": compile_proof["stderr_sha256"]})
        if compile_proof.get("compile_commands", 0) < 1 or compile_proof.get("link_commands", 0) < 1 or compile_proof.get("mode_assertions_pass") is not True:
            raise RuntimeError("Windows actual native compile/link/profile missing")
    interface = native_interface(proof)
    if interface.get("native", {}).get("sha256") != proof["editor"]["sha256"] or interface.get("api") != proof["api"]:
        raise RuntimeError("Native API/interface/editor mismatch")
    native_file(proof["api"])
    if interface.get("source_receipt_sha256") != proof["source"]["sha256"]:
        raise RuntimeError("Native interface/source mismatch")
    phases = interface.get("phases", [])
    for option in ("--dump-extension-api", "--generate-mono-glue"):
        if not any(r.get("exit") == 0 and option in r.get("argv", []) for r in phases):
            raise RuntimeError("Fresh actual API/glue generation proof missing")
    glue = interface.get("glue", {})
    if glue.get("root") != proof["glue_root"] or not glue.get("files") or len(glue["files"]) != glue.get("count"):
        raise RuntimeError("Native generated-glue map incomplete")
    root = Path(proof["glue_root"]).resolve()
    for relative, digest in glue["files"].items():
        member = (root / relative).resolve()
        member.relative_to(root)
        native_file({"path": str(member), "sha256": digest})
    return {"schema": proof["schema"], "receipt": descriptor, "platform": platform,
            "candidate": proof["candidate"], "source": proof["source"], "editor": proof["editor"],
            "api": proof["api"], "interface": proof["interface"], "glue_root": proof["glue_root"],
            **({"api_generation": proof["api_generation"]} if platform == "windows" else {})}


def capture_editor(a):
    source = a.editor.resolve()
    admission = admit_native(a, source)
    before = sha(source)
    destination = output(a.root, a.out / "editor-inputs" / before / source.name, a.data_root)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if sha(destination) != before:
            raise RuntimeError("Corrupt immutable editor capture; preserve it for diagnosis")
    else:
        descriptor, temporary_name = tempfile.mkstemp(prefix=".capture-", dir=destination.parent)
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            shutil.copy2(source, temporary)
            if sha(temporary) != before or sha(source) != before:
                raise RuntimeError("Native editor changed during capture; retry only after owner release")
            temporary.chmod(temporary.stat().st_mode & ~0o222)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    after = sha(source)
    if after != before or sha(destination) != before:
        raise RuntimeError("Native editor identity changed across capture")
    receipt = {"schema": 1, "source_editor": str(source), "source_sha256_before": before,
               "source_sha256_after": after, "editor": str(destination), "editor_sha256": before,
               "native_xmake_provenance": admission is not None, "native_admission": admission}
    record(a.out / "editor-input-receipt.json", receipt)
    print(json.dumps(receipt))


def validate_editor(a, prepared=False):
    receipt = json.loads((a.out / "editor-input-receipt.json").read_text())
    captured = output(a.root, receipt["editor"], a.data_root)
    expected = receipt["editor_sha256"]
    if a.editor and a.editor.resolve() != captured:
        raise RuntimeError("Editor phase path differs from immutable captured identity")
    if sha(captured) != expected or receipt["source_sha256_before"] != expected or receipt["source_sha256_after"] != expected:
        raise RuntimeError("Editor capture hash mismatch")
    if receipt.get("native_xmake_provenance"):
        admission = admit_native(a)
        if admission != receipt.get("native_admission") or admission["editor"]["sha256"] != expected:
            raise RuntimeError("Native admission changed across SDK phases")
    if prepared:
        info = json.loads((a.out / "source-receipt.json").read_text())
        if info["editor"] != str(captured) or info["editor_sha256"] != expected or info.get("editor_capture") != receipt:
            raise RuntimeError("Prepared SDK source/editor phase mismatch")
    return receipt


def prepare_sdk(a):
    selection = json.loads((a.engine / "modules/mono/global.json").read_text())
    if selection != dotnet_contract.SDK_POLICY:
        raise RuntimeError("Engine source must select stable .NET11.0.101/latestPatch with prerelease disabled")
    captured = validate_editor(a)
    mono = a.engine / "modules/mono"
    dst = a.out / "source/modules/mono"
    rows = []
    for rel in ("glue/GodotSharp", "editor/GodotTools", "editor/Godot.NET.Sdk"):
        rows.append({"scope": rel, "files": snapshot(mono / rel, dst / rel)})
    for name in ("global.json", "Directory.Build.props"):
        copy(mono / name, dst / name)
    # Packaging remains in product csproj; xmake copies package artifacts itself.
    write(dst / "Directory.Build.targets", "<Project />\n")
    version, dotnet, constants, docs = versions(a.engine)
    props = ET.Element("Project")
    group = ET.SubElement(props, "PropertyGroup")
    for name, value in {"PackageVersion_GodotSharp": version, "PackageVersion_Godot_NET_Sdk": version,
                        "PackageVersion_Godot_SourceGenerators": version, "PackageVersion_GodotDotNet": dotnet,
                        "_GodotVersionConstants": ";".join(constants)}.items():
        ET.SubElement(group, name).text = value
    ET.indent(props, space="  ")
    write(dst / "SdkPackageVersions.props", ET.tostring(props, encoding="unicode") + "\n")
    write(dst / "editor/Godot.NET.Sdk/Godot.SourceGenerators/Generated/Common.Constants.cs",
          # Same modifiers as Common.cs (public static partial class Common), so IDE0040 has nothing to report.
          'namespace Godot.SourceGenerators\n{\n'
          '    public static partial class Common\n    {\n        public const string VersionDocsUrl = '
          f'"https://docs.godotengine.org/en/{docs}";\n    }}\n}}\n')
    editor_hash = sha(a.editor)
    info = {"schema": 1, "version": version, "editor": str(a.editor), "editor_sha256": editor_hash,
            "source_workspace": str(a.root), "generated_root": str(a.data_root),
            "engine_source": str(a.engine), "inputs": rows, "sdk_product_metadata_retained": True, "editor_capture": captured}
    stamp = a.out / "glue-receipt.json"
    prior = json.loads(stamp.read_text()) if stamp.exists() else {}
    generated = dst / "glue/GodotSharp/GodotSharp/Generated/GeneratedIncludes.props"
    core = dst / "glue/GodotSharp"
    damaged = [row["path"] for row in prior.get("files", [])
               if not (core / row["path"]).is_file() or sha(core / row["path"]) != row["sha256"]]
    info["glue_cache_validation"] = {"files_checked": len(prior.get("files", [])), "damaged": damaged}
    info["glue_required"] = prior.get("editor_sha256") != editor_hash or prior.get("editor_capture") != captured or not generated.exists() or bool(damaged)
    record(a.out / "source-receipt.json", info)
    print(json.dumps({k: v for k, v in info.items() if k != "inputs"}))


def mark_glue(a):
    captured = validate_editor(a, prepared=True)
    core = a.out / "source/modules/mono/glue/GodotSharp"
    required = [core / name / "Generated/GeneratedIncludes.props" for name in ("GodotSharp", "GodotSharpEditor")]
    for p in required:
        if not p.is_file():
            raise RuntimeError(f"Matching editor did not generate {p}")
    rows = [{"path": p.relative_to(core).as_posix(), "sha256": sha(p)}
            for p in sorted(core.rglob("*")) if p.is_file() and "Generated" in p.parts]
    if captured.get("native_admission"):
        interface = native_interface(captured["native_admission"])
        expected = interface["glue"]["files"]
        # Native generator writes below GodotSharp/, whereas SDK snapshots start there.
        expected = {k.removeprefix("GodotSharp/"): v for k, v in expected.items()}
        if {r["path"]: r["sha256"] for r in rows} != expected:
            raise RuntimeError("SDK generated glue differs from native-bound interface")
    record(a.out / "glue-receipt.json", {"editor_sha256": captured["editor_sha256"], "editor_capture": captured, "files": rows})


def reset_glue(a):
    for name in ("GodotSharp", "GodotSharpEditor"):
        directory = a.out / "source/modules/mono/glue/GodotSharp" / name / "Generated"
        if directory.is_dir():
            shutil.rmtree(directory)


def collect_api(a):
    api = a.out / "source/modules/mono/glue/GodotSharp"
    for name in API_FILES:
        matches = [p for p in api.rglob(name) if "bin" in p.parts and a.configuration in p.parts and "ref" not in p.parts]
        if not matches:
            raise RuntimeError(f"Missing API output {a.configuration}/{name}")
        copy(matches[0], a.out / "sdk/GodotSharp/Api" / a.configuration / name)


def windows_cli_publish(a):
    publish = a.out / "cli-publish/win-x64"
    name = "GodotTools.IdeMessaging.CLI"
    executable = publish / (name + ".exe")
    with executable.open("rb") as stream:
        header = stream.read(64)
        if header[:2] != b"MZ" or len(header) != 64:
            raise RuntimeError("Windows IDE CLI is not a native PE apphost")
        offset = int.from_bytes(header[60:64], "little")
        if offset < 64 or offset > executable.stat().st_size - 26:
            raise RuntimeError("Windows IDE CLI invalid PE offset")
        stream.seek(offset)
        pe = stream.read(26)
    if pe[:4] != b"PE\0\0" or int.from_bytes(pe[4:6], "little") != 0x8664 or int.from_bytes(pe[24:26], "little") != 0x20b:
        raise RuntimeError("Windows IDE CLI requires AMD64 PE32+ apphost")
    runtime = dotnet_contract.runtime_config(publish / (name + ".runtimeconfig.json"))
    deps = json.loads((publish / (name + ".deps.json")).read_text())
    runtime_target = deps.get("runtimeTarget", {}).get("name", "")
    if not runtime_target.endswith("/win-x64") or ".NETCoreApp,Version=v11.0" not in runtime_target:
        raise RuntimeError("Windows IDE CLI publish runtime target mismatch")
    for target in deps.get("targets", {}).values():
        for library in target.values():
            for relative in library.get("runtime", {}):
                if relative.endswith(".dll") and not (publish / Path(relative).name).is_file():
                    raise RuntimeError("Windows IDE CLI runtime dependency missing: " + relative)
    phases = []
    for path in sorted((a.out / "logs").glob("*.receipt.json")):
        phase = json.loads(path.read_text())
        command = phase.get("command", [])
        if "publish" in command and "win-x64" in command and any(Path(v).resolve() == publish.resolve() for v in command if isinstance(v, str) and not v.startswith("-")):
            if phase.get("exit") != 0 or "Release" not in command or "-p:UseAppHost=true" not in command:
                raise RuntimeError("Windows IDE CLI actual publish did not succeed")
            phases.append({"path": str(path), "sha256": sha(path), "command": command})
    if not phases:
        raise RuntimeError("Windows IDE CLI lacks actual Release publish receipt")
    for item in sorted(publish.iterdir()):
        if item.is_file():
            copy(item, a.out / "sdk/GodotSharp/Tools" / item.name)
    return {"platform": "windows", "rid": "win-x64", "configuration": "Release", "PE": "AMD64 PE32+",
            "apphost_sha256": sha(executable), "runtime": runtime, "publish_phases": phases}


def collect_sdk(a):
    captured = validate_editor(a, prepared=True)
    glue = json.loads((a.out / "glue-receipt.json").read_text())
    if glue.get("editor_capture") != captured or glue["editor_sha256"] != captured["editor_sha256"]:
        raise RuntimeError("Glue/SDK editor identity mismatch")
    if captured["native_xmake_provenance"] != (not a.baseline):
        raise RuntimeError("SDK native provenance differs from captured editor")
    if captured.get("native_admission"):
        interface = native_interface(captured["native_admission"])
        expected = {k.removeprefix("GodotSharp/"): v for k, v in interface["glue"]["files"].items()}
        core = a.out / "source/modules/mono/glue/GodotSharp"
        if {r["path"]: r["sha256"] for r in glue["files"]} != expected:
            raise RuntimeError("Collected SDK/native glue map mismatch")
        for row in glue["files"]:
            if sha(core / row["path"]) != row["sha256"]:
                raise RuntimeError("Compiled SDK glue input changed after native binding")
    version = json.loads((a.out / "source-receipt.json").read_text())["version"]
    runtime_contracts = [dotnet_contract.runtime_config(p) for p in sorted((a.out / "sdk").rglob("*.runtimeconfig.json"))]
    if not runtime_contracts:
        raise RuntimeError(".NET 11 SDK runtimeconfig closure missing")
    for name in PACKAGES:
        p = a.out / "packages/Release" / f"{name}.{version}.nupkg"
        if not p.is_file():
            raise RuntimeError(f"Missing SDK package: {p}")
    for directory in ("packages/Debug", "packages/Release", "feed", "sdk/GodotSharp/Tools/nupkgs"):
        remove_other_versions(a.out / directory, version)
    for p in sorted((a.out / "packages/Release").glob("*nupkg")):
        copy(p, a.out / "feed" / p.name)
        copy(p, a.out / "sdk/GodotSharp/Tools/nupkgs" / p.name)
    cli_publish = None
    if (captured.get("native_admission") or {}).get("platform") == "windows":
        cli_publish = windows_cli_publish(a)
    else:
        cli = a.out / "source/modules/mono/editor/GodotTools/GodotTools.IdeMessaging.CLI/bin/Release/net11.0"
        for item in cli.glob("*"):
            if item.is_file():
                copy(item, a.out / "sdk/GodotSharp/Tools" / item.name)
    for name in ("GodotTools.dll", "GodotTools.IdeMessaging.CLI.dll", "Godot.SourceGenerators.dll"):
        if not list((a.out / "source/modules/mono/editor").rglob(name)) and not (a.out / "sdk/GodotSharp/Tools" / name).exists():
            raise RuntimeError(f"Missing editor/generator output: {name}")
    package_manifest = a.out / "sdk/GodotSharp/Tools/nupkgs/egp-package-inputs.json"
    record(package_manifest, dotnet_contract.package_inputs(package_manifest.parent, version))
    runtime_contracts = [dotnet_contract.runtime_config(p) for p in sorted((a.out / "sdk").rglob("*.runtimeconfig.json"))]
    for name in ("GodotSharp", "GodotSharpEditor"):
        with zipfile.ZipFile(a.out / "packages/Release" / f"{name}.{version}.nupkg") as package:
            if f"lib/net11.0/{name}.dll" not in package.namelist():
                raise RuntimeError("SDK package lacks .NET11 API target: " + name)
    rows = [{"path": p.relative_to(a.out).as_posix(), "sha256": sha(p)}
            for directory in (a.out / "sdk", a.out / "feed") for p in sorted(directory.rglob("*")) if p.is_file()]
    observed_toolchain = json.loads((a.out / "dotnet-toolchain.json").read_text())
    dotnet_contract.sdk_version(observed_toolchain["sdk"])
    record(a.out / "sdk-receipt.json", {"version": version, "artifacts": rows, "windows_cli_publish": cli_publish,
                                        "selected_toolchain": observed_toolchain,
                                        "toolchain_receipt_sha256": sha(a.out / "dotnet-toolchain.json"),
                                        "dotnet_contract": {"framework": dotnet_contract.FRAMEWORK, "sdk_baseline": dotnet_contract.SDK_VERSION, "runtime_baseline": dotnet_contract.RUNTIME_VERSION},
                                        "runtime_configs": runtime_contracts,
                                        "package_selection": {"policy": "content-bound-v1", "manifest": package_manifest.relative_to(a.out).as_posix(), "sha256": sha(package_manifest)},
                                        "editor_sha256": captured["editor_sha256"], "editor_capture": captured, "native_xmake_provenance": captured["native_xmake_provenance"], "native_admission": captured.get("native_admission"), "platform": (captured.get("native_admission") or {}).get("platform")})


def nuget(a):
    (a.out / "feed").mkdir(parents=True, exist_ok=True)
    conf = ET.Element("configuration")
    sources = ET.SubElement(conf, "packageSources")
    ET.SubElement(sources, "clear")
    ET.SubElement(sources, "add", key="egp-generated", value=str(a.out / "feed"))
    if a.offline:
        # Cold builds restore third-party packages only from the hash-locked package cache (package_cache.py).
        caches = _package_sources(a)
        if not caches:
            raise RuntimeError("--offline needs the package cache: pass --package-source or set EGP_MANAGED_PACKAGE_SOURCE")
        for index, cache in enumerate(caches):
            ET.SubElement(sources, "add", key=f"egp-package-cache-{index}", value=str(cache))
    else:
        ET.SubElement(sources, "add", key="nuget.org", value="https://api.nuget.org/v3/index.json")
    ET.indent(conf, space="  ")
    write(a.out / "NuGet.Config", ET.tostring(conf, encoding="unicode") + "\n")


def prepare_bundled_sdk(a):
    receipt_path = a.bundle_receipt.resolve(strict=True)
    bundle = receipt_path.parent
    raw = receipt_path.read_bytes()
    receipt = json.loads(raw)
    editor = (bundle / receipt["editor"]).resolve(strict=True)
    editor.relative_to(bundle)
    if editor != a.editor.resolve(strict=True) or sha(editor) != receipt["editor_sha256"]:
        raise ValueError("Selected editor does not match the SDK bundle receipt")
    version = receipt["sdk_version"]
    if not re.fullmatch(r"[0-9A-Za-z.+-]+", version):
        raise ValueError("Invalid SDK package version")
    artifacts = {row["path"]: row["sha256"] for row in receipt["artifacts"]}
    a.out = output(a.root, a.out / "bundled-consumers" / hashlib.sha256(raw).hexdigest(), a.data_root)
    packages = {}
    for name in PACKAGES:
        package = editor.parent / "GodotSharp/Tools/nupkgs" / f"{name}.{version}.nupkg"
        package.resolve(strict=True).relative_to(bundle)
        data = package.read_bytes()
        if hashlib.sha256(data).hexdigest() != artifacts.get(package.relative_to(bundle).as_posix()):
            raise ValueError(f"SDK package differs from bundle receipt: {name}")
        packages[package.name] = data
    # Hash-consistent historical bundles may still contain CLR10 SDK packages.
    # Admit the actual package family before creating the new consumer feed.
    package_contract = dotnet_contract.package_inputs(editor.parent / "GodotSharp/Tools/nupkgs", version)
    for row in package_contract["packages"]:
        if row["sha256"] != hashlib.sha256(packages[row["file"]]).hexdigest():
            raise ValueError("SDK package changed during bundle admission: " + row["file"])
    for name, data in packages.items():
        write(a.out / "feed" / name, data)
    record(a.out / "source-receipt.json", {"version": version, "bundle_receipt": str(receipt_path),
                                         "editor_sha256": receipt["editor_sha256"],
                                         "dotnet_contract": {"framework": dotnet_contract.FRAMEWORK,
                                                             "sdk_baseline": dotnet_contract.SDK_VERSION,
                                                             "runtime_baseline": dotnet_contract.RUNTIME_VERSION},
                                         "package_inputs": package_contract})
    nuget(a)
    print(json.dumps({"out": str(a.out)}))


def projected_files(source, *, addon=False):
    """Prune generated directories before enumeration, including nested import caches."""
    ignored = {".godot"} if addon else {".git", ".godot", ".egp-data", ".dw-data", "obj", ".vs"}
    files = []
    def propagate(error):
        raise error
    for folder, dirs, names in os.walk(source, onerror=propagate):
        directory = Path(folder)
        dirs[:] = [d for d in dirs if d not in ignored and
                   (addon or directory != source or d != "bin")]
        for d in dirs:
            if (directory / d).is_symlink():
                raise RuntimeError(f"Runtime snapshot requires a physical directory: {directory / d}")
        for name in names:
            if name in ignored or (not addon and name.startswith("~")):
                continue
            item = directory / name
            if item.is_symlink():
                raise RuntimeError(f"Runtime snapshot requires a physical file: {item}")
            if item.is_file():
                files.append(item)
    return sorted(files)


def copy_input(src, dst, relative):
    data = src.read_bytes()
    write(dst, data)
    mode = src.stat().st_mode & 0o777
    if dst.stat().st_mode & 0o777 != mode:
        dst.chmod(mode)
    return {"path": relative.as_posix(), "sha256": hashlib.sha256(data).hexdigest()}


def prepare_consumer(a):
    version = json.loads((a.out / "source-receipt.json").read_text())["version"]
    dst = a.out / "consumer"
    rows = []
    if a.project:
        project = a.project.resolve()
        if project.is_dir():
            choices = list(project.glob("*.csproj"))
            if len(choices) != 1:
                raise RuntimeError("Select one .csproj consumer explicitly")
            project = choices[0]
        dotnet_contract.project_framework(project)
        identity = str(project) + "\n" + str(a.prefix or "")
        dst = a.out / "consumers" / hashlib.sha256(identity.encode()).hexdigest()[:16]
        # Physical runtime copy includes authored scenes/resources and installed
        # native/managed addon files. Imported state is prepared explicitly.
        for p in projected_files(project.parent):
            rel = p.relative_to(project.parent)
            rows.append(copy_input(p, dst / rel, rel))
        prior = dst / ".egp-project-files.json"
        current = {row["path"] for row in rows}
        for row in json.loads(prior.read_text()) if prior.exists() else []:
            if row["path"] not in current:
                (dst / row["path"]).unlink(missing_ok=True)
        record(prior, rows)
        record(a.out / "project-source-receipt.json", {"input_project": str(project), "scratch_project": str(dst),
               "files": rows, "fingerprint": hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
               "imported_state_copied": False})
        project_path = dst / project.name
    else:
        project_path = dst / "Smoke.csproj"
        write(project_path, f'<Project Sdk="Godot.NET.Sdk/{version}"><PropertyGroup><TargetFramework>net11.0</TargetFramework><RuntimeFrameworkVersion>11.0.1</RuntimeFrameworkVersion><RollForward>LatestPatch</RollForward>'
              '<EnableDynamicLoading>true</EnableDynamicLoading><EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>'
              '<CompilerGeneratedFilesOutputPath>generated</CompilerGeneratedFilesOutputPath>'
              '<DefaultItemExcludes>$(DefaultItemExcludes);generated/**</DefaultItemExcludes></PropertyGroup></Project>\n')
        write(dst / "Smoke.cs", 'using Godot;\n[GlobalClass] public partial class Smoke : Node {\n'
              ' [Export] public string Label { get; set; } = "xmake";\n'
              ' public Vector3 PositionProbe() => Vector3.Zero;\n}\n')
        write(dst / "project.godot", '[application]\nconfig/name="Managed xmake smoke"\n')
    copy(a.out / "NuGet.Config", dst / "NuGet.Config")
    overlay = []
    if a.prefix and a.prefix.is_dir():
        # Preserve native addon bin directories, including .so/.dll/.dylib.
        for item in projected_files(a.prefix, addon=True):
            rel = item.relative_to(a.prefix)
            overlay.append(copy_input(item, dst / "addons" / rel, rel))
    overlay_manifest = dst / ".egp-addon-overlay.json"
    current = {row["path"] for row in overlay}
    authored = {row["path"] for row in rows}
    for row in json.loads(overlay_manifest.read_text()) if overlay_manifest.exists() else []:
        if row["path"] not in current and "addons/" + row["path"] not in authored:
            (dst / "addons" / row["path"]).unlink(missing_ok=True)
    record(overlay_manifest, overlay)
    prepared = {"scratch_project": str(dst), "project_file": str(project_path),
           "input_project": str(a.project) if a.project else "generated-smoke",
           "addon_prefix": str(a.prefix) if a.prefix else None, "addon_overlay": overlay}
    record(dst / "consumer-input.json", prepared)
    record(a.out / "consumer-input.json", prepared)
    print(json.dumps({"project_file": str(project_path), "scratch_project": str(dst),
                      "receipt": str(dst / "consumer-receipt.json")}))


def check_consumer(a):
    prepared_path = (a.consumer / "consumer-input.json") if a.consumer else a.out / "consumer-input.json"
    prepared = json.loads(prepared_path.read_text())
    scratch = Path(prepared["scratch_project"])
    runtime_output = scratch / ".godot/mono/temp/bin/Debug"
    assemblies = list(runtime_output.rglob("*.dll"))
    generated = list((scratch / "generated").rglob("*.cs"))
    if not assemblies or (not a.project and not generated):
        raise RuntimeError("Consumer must produce assemblies and execute the Godot source generator")
    packages = []
    version = json.loads((a.out / "source-receipt.json").read_text())["version"]
    cache = a.out / "consumer-packages" / feed_digest(a.out)
    assets_path = scratch / ".godot/mono/temp/obj/project.assets.json"
    if not assets_path.is_file():
        # MSBuild permits a custom intermediate directory. Project references
        # can leave other assets files in the same scratch tree.
        matches = []
        for candidate in scratch.rglob("project.assets.json"):
            restore = json.loads(candidate.read_bytes()).get("project", {}).get("restore", {})
            if restore.get("projectPath") and Path(restore["projectPath"]).resolve() == Path(prepared["project_file"]).resolve():
                matches.append(candidate)
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous restore assets for the selected project")
        assets_path = matches[0]
    assets = json.loads(assets_path.read_bytes())
    restore = assets["project"]["restore"]
    if (Path(restore["projectPath"]).resolve() != Path(prepared["project_file"]).resolve()
            or Path(restore["packagesPath"]).resolve() != cache.resolve()):
        raise ValueError("Project restore did not use the selected scratch project and SDK cache")
    selected = assets["libraries"]
    for name in PACKAGES:
        package = a.out / "feed" / f"{name}.{version}.nupkg"
        expected = base64.b64encode(hashlib.sha512(package.read_bytes()).digest()).decode()
        # MSBuild resolves Godot.NET.Sdk as a project SDK. The other SDK
        # packages must also be the versions NuGet selected for this project.
        if name != "Godot.NET.Sdk":
            ids = [identity for identity in selected if identity.split("/", 1)[0].casefold() == name.casefold()]
            if ids or name == "GodotSharp":
                if len(ids) != 1 or ids[0].split("/", 1)[1] != version or selected[ids[0]].get("sha512") != expected:
                    raise ValueError(f"Project assets did not resolve the matching {name} package")
        actual = cache / name.lower() / version.lower() / f"{name.lower()}.{version.lower()}.nupkg.sha512"
        if not actual.is_file() or actual.read_text().strip() != expected:
            raise RuntimeError(f"Consumer restored a stale/missing same-version package: {name}")
        # The archive and NuGet's .sha512 marker can both survive a damaged
        # extraction. Verify the binaries and MSBuild inputs the compiler uses.
        with zipfile.ZipFile(package) as archive:
            checked = []
            for member in archive.namelist():
                if member.lower().endswith((".dll", ".props", ".targets")):
                    installed = actual.parent / member
                    installed.resolve().relative_to(actual.parent.resolve())
                    if not installed.is_file() or installed.read_bytes() != archive.read(member):
                        raise ValueError(f"Restored SDK input differs from the selected package: {name}/{member}")
                    checked.append(member)
        packages.append({"id": name, "version": version, "sha512": expected,
                         "cache": str(actual.parent), "verified_inputs": checked})
    receipt = {"editor": str(a.editor) if a.editor else None, "editor_sha256": sha(a.editor) if a.editor else None,
               "project": str(a.project) if a.project else "generated-smoke", "configuration": "Debug",
                                            "assemblies": [str(p.relative_to(a.out)) for p in assemblies],
                                            "generated_sources": [str(p.relative_to(a.out)) for p in generated],
                                            "scratch_project": str(scratch), "project_file": prepared["project_file"],
                                            "runtime_project": str(scratch),
                                            "runtime_output": str(runtime_output),
                                            "local_packages_verified": packages,
                                            "input_receipt": str(prepared_path),
                                            "imported_state": "not_prepared; use egp-project-import explicitly",
                                            "runtime_executed": False}
    record(scratch / "consumer-receipt.json", receipt)
    record(a.out / "consumer-receipt.json", receipt)


def mark_project_import(a):
    phase = json.loads(a.import_log.with_suffix(".receipt.json").read_text())
    if phase["exit"] != 0 or "ERROR:" in a.import_log.read_text(errors="replace"):
        raise RuntimeError("Project import failed or emitted engine errors; runtime remains unqualified")
    path = (a.consumer / "consumer-receipt.json") if a.consumer else a.out / "consumer-receipt.json"
    receipt = json.loads(path.read_text())
    receipt["imported_state"] = "prepared"
    if os.environ.get("EGP_RUNTIME_CHECK_ID"):
        receipt["runtime_check_id"] = os.environ["EGP_RUNTIME_CHECK_ID"]
    receipt["import_editor_sha256"] = sha(a.editor)
    receipt["import_log"] = str(a.import_log)
    record(path, receipt)
    record(a.out / "consumer-receipt.json", receipt)


def prepare_import(a):
    path = (a.consumer / "consumer-receipt.json") if a.consumer else a.out / "consumer-receipt.json"
    receipt = json.loads(path.read_text())
    scratch = Path(receipt["scratch_project"])
    manifests = sorted((scratch / "addons").rglob("*.gdextension"))
    write(scratch / ".godot/extension_list.cfg", "".join('res://' + p.relative_to(scratch).as_posix() + '\n' for p in manifests))
    prepared = {"project": str(scratch),
                "manifests": [{"path": p.relative_to(scratch).as_posix(), "sha256": sha(p)} for p in manifests]}
    record(scratch / "project-import-input.json", prepared)
    record(a.out / "project-import-input.json", prepared)


def checkout_fingerprint(repo):
    status = subprocess.check_output(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"])
    # Cover every dirty tracked/untracked file, not just the status strings.
    paths = subprocess.check_output(["git", "-C", str(repo), "diff", "--name-only", "-z", "HEAD"]).split(b"\0")
    paths += subprocess.check_output(["git", "-C", str(repo), "ls-files", "--others", "--exclude-standard", "-z"]).split(b"\0")
    rows = [{"path": p.decode(), "sha256": sha(repo / p.decode()) if (repo / p.decode()).is_file() else "absent"}
            for p in sorted(set(paths)) if p]
    return {"status": status.decode(), "files": rows}


def committed_friflo(a, repo, dst):
    before = checkout_fingerprint(repo)
    # Export only the complete ECS component and its committed parent metadata.
    # The unrelated Unity test tree contains symlinks and is not a build input.
    scopes = ["LICENSE", "README.md", "src/ECS", "src/Directory.Build.props", "src/package-icon.png"]
    archive_command = ["git", "-C", str(repo), "archive", "--format=tar", FRIFLO_REV] + scopes
    archive = subprocess.check_output(archive_command)
    tree = subprocess.check_output(["git", "-C", str(repo), "rev-parse", FRIFLO_REV + "^{tree}"]).decode().strip()
    treefiles = {}
    rawtree = subprocess.check_output(["git", "-C", str(repo), "ls-tree", "-r", "-z", FRIFLO_REV])
    for row in rawtree.split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            mode, kind, oid = meta.split()
            treefiles[name.decode()] = (kind.decode(), oid.decode(), mode.decode())
    receipt_path = a.out / "friflo-export-receipt.json"
    files = []
    entries = []
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
        for member in tar:
            rel = Path(member.name)
            if rel.drive or rel.is_absolute() or ".." in rel.parts or member.issym() or member.islnk():
                raise RuntimeError(f"Unsafe committed archive member: {member.name}")
            if member.isdir():
                continue
            if not member.isfile():
                raise RuntimeError(f"Unsupported committed archive member: {member.name}")
            data = tar.extractfile(member).read()
            blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            if treefiles.get(member.name, ())[:2] != ("blob", blob):
                raise RuntimeError(f"Committed archive differs from pinned Git tree: {member.name}")
            files.append({"path": member.name, "sha256": hashlib.sha256(data).hexdigest(), "git_blob": blob,
                          "mode": member.mode & 0o777, "git_mode": treefiles[member.name][2]})
            entries.append((rel, data, member.mode))
    if not dst.exists():
        for rel, data, mode in entries:
            write(dst / rel, data)
            (dst / rel).chmod(mode)
    # Existing export must be verified, never silently repaired after damage.
    for row in files:
        if not (dst / row["path"]).is_file() or sha(dst / row["path"]) != row["sha256"]:
            raise RuntimeError(f"Damaged committed Friflo export: {row['path']}")
    after = checkout_fingerprint(repo)
    if before != after:
        raise RuntimeError("Live vendor changes changed during export; preserve state and retry at owner boundary")
    record(receipt_path, {"input_selection": "committed-export", "repository": str(repo), "revision": FRIFLO_REV,
           "origin": FRIFLO_URL, "tree": tree, "archive_sha256": hashlib.sha256(archive).hexdigest(),
           "archive_command": archive_command, "export_scopes": scopes,
           "archive": str(a.out / "friflo-committed-source.tar"), "source": str(dst), "files": files,
           "checkout_before": before, "checkout_after": after, "live_checkout_pristine": not before["status"],
           "qualified_committed_export": True})
    write(a.out / "friflo-committed-source.tar", archive)


def verify_friflo(a):
    imported = a.out / "friflo-qualified-input.json"
    if a.friflo_input == "qualified-export":
        previous = json.loads(imported.read_text())
        import_qualified_friflo(a)
        if json.loads(imported.read_text()) != previous:
            raise RuntimeError("Qualified input identity changed after preparation")
        verify_friflo_patch(a)
        return
    receipt = json.loads((a.out / "friflo-export-receipt.json").read_text())
    if receipt["revision"] != FRIFLO_REV or receipt["origin"] != FRIFLO_URL:
        raise RuntimeError("Incorrect committed Friflo export revision/origin")
    archive = Path(receipt["archive"])
    if sha(archive) != receipt["archive_sha256"]:
        raise RuntimeError("Committed Friflo archive hash mismatch")
    source = Path(receipt["source"])
    for row in receipt["files"]:
        if not (source / row["path"]).is_file() or sha(source / row["path"]) != row["sha256"]:
            raise RuntimeError(f"Damaged committed Friflo export: {row['path']}")
    repo = Path(receipt["repository"])
    for args, expected in [(["rev-parse", "HEAD"], FRIFLO_REV), (["remote", "get-url", "origin"], FRIFLO_URL),
                           (["rev-parse", FRIFLO_REV + "^{tree}"], receipt["tree"])]:
        if subprocess.check_output(["git", "-C", str(repo)] + args).decode().strip() != expected:
            raise RuntimeError("Pinned Friflo commit/tree/direct origin changed after export")
    if checkout_fingerprint(repo) != receipt["checkout_before"]:
        raise RuntimeError("Dirty live Friflo checkout changed from preserved source receipt")
    verify_friflo_patch(a)
    record(a.out / "friflo-export-verification.json", {"revision": FRIFLO_REV, "files": len(receipt["files"]),
           "source": str(source), "original_dirty_checkout_unchanged": True, "exit": 0})


def bundle_friflo(a):
    from friflo_export import manifest, verify
    verify_friflo(a)
    receipt_path = a.out / "friflo-export-receipt.json"
    receipt = json.loads(receipt_path.read_text())
    destination = output(a.root, a.bundle_output, a.data_root)
    contents = {"source-receipt.json": receipt_path.read_bytes(),
                "source.tar": Path(receipt["archive"]).read_bytes(),
                "manifest.json": (json.dumps(manifest(receipt, sha(receipt_path)), sort_keys=True, indent=2) + "\n").encode()}
    destination.mkdir(parents=True, exist_ok=True)
    for name, data in contents.items():
        p = destination / name
        if p.exists() and p.read_bytes() != data:
            raise RuntimeError("Qualified bundle already exists with different bytes: " + str(p))
        if not p.exists():
            write(p, data)
            p.chmod(0o444)
    verify(destination, sha(receipt_path), receipt["archive_sha256"])
    print(json.dumps({"bundle": str(destination), "receipt_sha256": sha(receipt_path),
                      "archive_sha256": receipt["archive_sha256"], "files": len(receipt["files"])}))


def import_qualified_friflo(a):
    from friflo_export import verify, materialize
    if not a.friflo_export:
        raise RuntimeError("qualified-export requires an explicit bundle directory")
    receipt, manifest, entries = verify(a.friflo_export, a.friflo_receipt_sha256, a.friflo_archive_sha256)
    destination = output(a.root, a.out / "addon-source/friflo-ecs/upstream", a.data_root)
    materialize(destination, entries)
    record(a.out / "friflo-qualified-input.json", {"input_selection": "qualified-export",
           "bundle": str(a.friflo_export.resolve()), "receipt_sha256": a.friflo_receipt_sha256,
           "archive_sha256": a.friflo_archive_sha256, "source": str(destination), "manifest": manifest,
           "original_verification_receipt": receipt, "new_git_checkout": False})


def tree_rows(root):
    """Every regular file under root, as {path, sha256}; the snapshot manifest is not part of the source."""
    root = Path(root)
    rows = []
    for p in sorted(root.rglob("*")):
        if p.is_symlink():
            raise RuntimeError(f"Symlink in Friflo source tree: {p}")
        if p.is_file() and p.relative_to(root).as_posix() != ".egp-inputs.json":
            rows.append({"path": p.relative_to(root).as_posix(), "sha256": sha(p)})
    return rows


def friflo_patches(root, tests=False):
    """The product's Friflo patches in application order (upstream-patches/*.patch), then with tests=True the
    test-only patches (upstream-patches/tests/*.patch), which the shipped addon never receives."""
    patches = sorted((root / FRIFLO_PATCHES).glob("*.patch"))
    if not patches:
        raise RuntimeError(f"No Friflo patches in {root / FRIFLO_PATCHES}")
    if tests:
        extra = sorted((root / FRIFLO_PATCHES / "tests").glob("*.patch"))
        if not extra:
            raise RuntimeError(f"--tests given but no test patches in {root / FRIFLO_PATCHES / 'tests'}")
        patches += extra
    return patches


def friflo_patch(a, pristine, patched, tests=False, receipt_path=None):
    """Apply every EGP patch to a fresh copy of the verified Friflo export; the export itself stays pristine.

    The copy is rebuilt only when its inputs (pristine tree, patch files, pin) change. When they are unchanged,
    the copy must still hold exactly the recorded patched files: a changed copy is damage and fails.
    The product build and the vendor test gates (patch-source --tests) both use this one patch step.
    """
    pristine, patched = Path(pristine), Path(patched)
    patches = friflo_patches(a.root, tests)
    command = ["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn"]
    inputs = {"revision": FRIFLO_REV, "pristine": tree_rows(pristine), "command": command,
              "patches": [{"path": p.relative_to(a.root).as_posix(), "sha256": sha(p)} for p in patches]}
    receipt_path = Path(receipt_path) if receipt_path else a.out / "friflo-patch-receipt.json"
    if patched.exists():
        receipt = json.loads(receipt_path.read_text()) if receipt_path.is_file() else {}
        if {k: receipt.get(k) for k in inputs} == inputs:
            if tree_rows(patched) != receipt.get("patched"):
                raise RuntimeError(f"Damaged patched Friflo source: {patched}")
            return receipt
        shutil.rmtree(patched)
    staging = patched.with_name(patched.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(pristine, staging, ignore=shutil.ignore_patterns(".egp-inputs.json"))
    # The output tree lies inside the integration checkout; the ceiling keeps git apply from finding that
    # repository, so it patches this folder as plain files, with each file's own line endings kept.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(staging.parent))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(name, None)
    applied = []
    for patch in patches:
        process = subprocess.run(command + [str(patch)], cwd=staging, env=env, capture_output=True, text=True)
        applied.append({"path": patch.relative_to(a.root).as_posix(), "exit": process.returncode,
                        "stderr": process.stderr.strip()})
        if process.returncode:
            record(receipt_path, dict(inputs, applied=applied, result="FAILED"))
            raise RuntimeError(f"Friflo patch does not apply: {patch.name}: {process.stderr.strip()}")
    targets = staging / "src/Directory.Build.targets"
    found = re.findall(r"<EgpFrifloRevision>([0-9a-f]{40})</EgpFrifloRevision>", targets.read_text(encoding="utf-8")) \
        if targets.is_file() else []
    if found != [FRIFLO_REV]:
        raise RuntimeError(f"Patched src/Directory.Build.targets must name the Friflo pin {FRIFLO_REV} once; found {found}")
    receipt = dict(inputs, applied=applied, patched=tree_rows(staging), result="OK")
    staging.rename(patched)
    record(receipt_path, receipt)
    return receipt


def patch_source(a):
    """patch-source: the product's patch step on a scratch copy, for the vendor test gates.

    Copies --source (a pristine export at the pin) to --dest, applies upstream-patches/*.patch and, with --tests,
    upstream-patches/tests/*.patch, and writes <dest>.patch-receipt.json (patch sha256s, patched tree)."""
    if a.module != "friflo-ecs":
        raise RuntimeError("patch-source supports --module friflo-ecs only")
    if not a.source or not a.dest:
        raise RuntimeError("patch-source needs --source and --dest")
    source = Path(a.source).resolve()
    dest = output(a.root, a.dest, a.data_root)
    if not source.is_dir():
        raise RuntimeError(f"--source is not a folder: {source}")
    receipt = friflo_patch(a, source, dest, tests=a.tests, receipt_path=dest.with_name(dest.name + ".patch-receipt.json"))
    print(json.dumps({"dest": str(dest), "patches": [p["path"] for p in receipt["patches"]], "result": receipt["result"]}))


def verify_friflo_patch(a):
    """The patched copy the build compiled still holds exactly the recorded files."""
    receipt = json.loads((a.out / "friflo-patch-receipt.json").read_text())
    patched = a.out / "addon-source/friflo-ecs/upstream-patched"
    if receipt.get("result") != "OK" or receipt.get("revision") != FRIFLO_REV or tree_rows(patched) != receipt["patched"]:
        raise RuntimeError(f"Patched Friflo source changed after preparation: {patched}")


def prepare_tool(a):
    dotnet_contract.project_framework(a.root / "egp-tools/gde-csgen/gde-csgen.csproj")
    snapshot(a.root / "egp-tools/gde-csgen", a.out / "tools/gde-csgen")


def prepare_tests(a):
    from runner_eligibility import check
    eligibility = check({"linux": "linux", "win32": "windows"}.get(sys.platform))
    mono = a.out / "source/modules/mono"
    project = mono / "editor/Godot.NET.Sdk/Godot.SourceGenerators.Tests/Godot.SourceGenerators.Tests.csproj"
    info = json.loads((a.out / "source-receipt.json").read_text())
    original = Path(info["engine_source"]) / "modules/mono/editor/Godot.NET.Sdk/Godot.SourceGenerators.Tests/Godot.SourceGenerators.Tests.csproj"
    if sha(project) != sha(original):
        raise RuntimeError("Test project metadata differs from the owning engine source")
    testdata = project.parent / "TestData"
    files = [{"path": str(p.relative_to(project.parent)), "sha256": sha(p)}
             for p in sorted(testdata.rglob("*")) if p.is_file()]
    if not files:
        raise RuntimeError("Source-generator fixture input set is empty")
    tests = a.out / "source-generator-tests" / a.configuration
    (tests / "results").mkdir(parents=True, exist_ok=True)
    (tests / "packages").mkdir(parents=True, exist_ok=True)
    record(tests / "inputs.json", {"project": str(project), "project_sha256": sha(project),
           "original_project": str(original), "original_metadata_unchanged": True,
           "configuration": a.configuration, "framework": "net11.0", "fixtures": files,
           "runner_eligibility": eligibility})


def qualify_test_packages(a):
    tests = a.out / "source-generator-tests" / a.configuration
    version = json.loads((a.out / "source-receipt.json").read_text())["version"]
    names = {"Godot.SourceGenerators": "analyzers/dotnet/cs/Godot.SourceGenerators.dll",
             "GodotSharp": "lib/net11.0/GodotSharp.dll"}
    rows = []
    for name, entry in names.items():
        package = tests / "packages" / f"{name}.{version}.nupkg"
        binaries = list((tests / "artifacts/bin" / name).rglob(name + ".dll"))
        if not binaries and name == "GodotSharp":
            binaries = list((tests / "artifacts/bin/Godot.SourceGenerators.Tests").rglob(name + ".dll"))
        if len(binaries) != 1:
            raise RuntimeError(f"Expected one built {name} binary, found {len(binaries)}")
        with zipfile.ZipFile(package) as archive:
            nuspec = ET.fromstring(archive.read(name + ".nuspec"))
            identity = {p.tag.rsplit('}', 1)[-1]: p.text for p in nuspec.iter()}
            if identity.get("id") != name or identity.get("version") != version:
                raise RuntimeError(f"Wrong package identity/version: {package}")
            if hashlib.sha256(archive.read(entry)).hexdigest() != sha(binaries[0]):
                raise RuntimeError(f"Packaged binary differs from actual test build: {name}")
            if name == "Godot.SourceGenerators":
                props = a.out / "source/modules/mono/editor/Godot.NET.Sdk/Godot.SourceGenerators/Godot.SourceGenerators.props"
                if archive.read("build/Godot.SourceGenerators.props") != props.read_bytes():
                    raise RuntimeError("Packaged generator props differ from public source contract")
        rows.append({"id": name, "version": version, "package": str(package), "sha256": sha(package),
                     "binary": str(binaries[0]), "binary_sha256": sha(binaries[0]), "entry": entry})
    binaries = list((tests / "artifacts/bin/Godot.SourceGenerators.Tests").rglob("Godot.SourceGenerators.Tests.dll"))
    if len(binaries) != 1:
        raise RuntimeError("Missing or ambiguous source-generator test assembly")
    record(binaries[0].parent / "xunit.runner.json", {"parallelizeAssembly": False,
           "parallelizeTestCollections": False, "maxParallelThreads": 1})
    record(tests / "package-qualification.json", {"configuration": a.configuration, "packages": rows,
           "test_assembly": str(binaries[0]), "test_parallelism": 1})


def collect_tests(a):
    tests = a.out / "source-generator-tests" / a.configuration
    phase = json.loads(a.log.with_suffix(".receipt.json").read_text())
    trx = tests / "results/source-generators.trx"
    tree = ET.parse(trx)
    counters = next((e for e in tree.iter() if e.tag.rsplit('}', 1)[-1] == "Counters"), None)
    if counters is None:
        raise RuntimeError("Test run emitted no counters")
    totals = {k: int(v) for k, v in counters.attrib.items()}
    record(tests / "receipt.json", {"phase": phase, "configuration": a.configuration, "framework": "net11.0",
           "totals": totals, "trx": str(trx), "packages": str(tests / "package-qualification.json")})
    if phase["exit"] != 0 or totals.get("total", 0) == 0 or totals.get("passed") != totals.get("total"):
        raise RuntimeError(f"Source-generator tests did not all pass: {totals}")
    print(f"Source-generator tests: {totals['passed']}/{totals['total']} passed")


LITENET_REV = "9a9308eb9c5ad7bbc23bb4f7d55948236b0393e6"


def prepare_transport(a, gde):
    """Use committed bytes on both hosts, independent of checkout filters and ignored files."""
    vendor = gde / "gde-litenet/LiteNetLib"
    link = subprocess.check_output(["git", "-C", str(gde.parent), "ls-tree", "HEAD", "--", "egp-gde/gde-litenet/LiteNetLib"],
                                   text=True).split()
    git = ["git", "-C", str(vendor), "--no-replace-objects"]
    head = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
    if link != ["160000", "commit", LITENET_REV, "egp-gde/gde-litenet/LiteNetLib"] or head != LITENET_REV:
        raise RuntimeError(f"LiteNetLib requires gitlink and checkout {LITENET_REV}, got {link} and {head}")
    if subprocess.check_output(git + ["status", "--porcelain", "--untracked-files=all"]):
        raise RuntimeError("LiteNetLib checkout has local changes")
    dest = a.out / "addon-source/litenet-transport"
    if dest.exists():
        shutil.rmtree(dest)
    listing = subprocess.check_output(git + ["ls-tree", "-rz", LITENET_REV, "--",
                                             "LiteNetLib", "LICENSE.txt", "README.md", "LNL.png"])
    blobs = {}
    for entry in listing.rstrip(b"\0").split(b"\0"):
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        rel = Path(name.decode())
        if mode != b"100644" or kind != b"blob" or rel.drive or rel.is_absolute() or ".." in rel.parts:
            raise RuntimeError(f"Unexpected LiteNetLib input {entry!r}")
        blobs[rel] = oid
    raw = io.BytesIO(subprocess.check_output(git + ["cat-file", "--batch"], input=b"\n".join(blobs.values()) + b"\n"))
    for rel, oid in blobs.items():
        actual, kind, size = raw.readline().split()
        data = raw.read(int(size))
        if actual != oid or kind != b"blob" or len(data) != int(size) or raw.read(1) != b"\n":
            raise RuntimeError(f"Invalid LiteNetLib blob {rel}")
        write(dest / rel, data)
    project = ET.parse(dest / "LiteNetLib/LiteNetLib.csproj")
    if project.findtext(".//PackageVersion") != "2.1.6" or project.findtext(".//AssemblyVersion") != "2.1.6":
        raise RuntimeError("Unexpected LiteNetLib version")
    record(a.out / "litenet-transport-source.json", {"revision": head, "files": tree_rows(dest)})


# The LiteEntitySystem commit that EGP's patches and the addon's notice are written for.
LITEENTITY_REV = "81d047aaa7c379983564cec9d07d435b54fb282b"


def litenet_patch(a, gde):
    """A fresh copy of the pinned LiteEntitySystem sources with EGP's patches; the submodule stays as pinned.

    The addon takes the analyzer and the dependencies from the published package, but
    LiteEntitySystem.dll only from the build of this copy (install_addon). Every way of losing the
    patches on the road stops the build.
    """
    module = gde / "gde-litenet"
    vendor = module / "LiteEntitySystem/LiteEntitySystem"
    patches = sorted((module / "upstream-patches").glob("*.patch"))
    if not patches:
        raise RuntimeError(f"No LiteEntitySystem patches in {module / 'upstream-patches'}; the addon must not ship without them")
    if not (vendor / "LiteEntitySystem.csproj").is_file():
        raise RuntimeError(f"No LiteEntitySystem sources in {vendor}; check out the submodule")
    packaged = re.findall(r'<PackageReference Include="LiteEntitySystem" Version="([^"]+)"',
                          (module / "src/GodotLiteNet.csproj").read_text(encoding="utf-8-sig"))
    pinned = re.findall(r"<Version>([^<]+)</Version>", (vendor / "LiteEntitySystem.csproj").read_text(encoding="utf-8-sig"))
    if len(packaged) != 1 or packaged != pinned:
        raise RuntimeError(f"LiteEntitySystem package {packaged} and pinned sources {pinned} differ: the patched "
                           "build would replace the package's library with another version. Move both together.")
    # The version text says nothing about a moved or edited submodule: check the commit and the files.
    checkout = ["git", "-C", str(module / "LiteEntitySystem")]
    head = subprocess.check_output(checkout + ["rev-parse", "HEAD"], text=True).strip()
    edited = subprocess.check_output(checkout + ["status", "--porcelain", "--", "LiteEntitySystem"], text=True).strip()
    if head != LITEENTITY_REV or edited:
        raise RuntimeError(f"LiteEntitySystem must be the unchanged pinned commit {LITEENTITY_REV}; found {head}"
                           f"{' with local changes: ' + edited[:300] if edited else ''}")
    patched = a.out / "addon-source" / "litenet-entity-system"
    if patched.exists():
        shutil.rmtree(patched)
    shutil.copytree(vendor, patched / "LiteEntitySystem", ignore=shutil.ignore_patterns("bin", "obj"))
    # A Windows checkout has CRLF files (core.autocrlf), the patches are LF. LF on every host also gives every
    # host the same source.
    for path in patched.rglob("*"):
        if path.suffix in (".cs", ".csproj"):
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    # As for Friflo: the ceiling keeps git apply from finding the integration checkout around the copy,
    # where it would skip the patch and report success.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(patched.parent))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(name, None)
    for patch in patches:
        before = tree_rows(patched)
        process = subprocess.run(["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", str(patch)],
                                 cwd=patched, env=env, capture_output=True, text=True)
        if process.returncode or tree_rows(patched) == before:
            raise RuntimeError(f"EGP's LiteEntitySystem patch {patch.name} did not apply to the pinned sources. The "
                               "library was probably updated: port the patch or show with "
                               "gde-litenet/tests/entity-removal that upstream has fixed it. "
                               f"git apply: {process.stderr.strip() or 'no file changed'}")


def prepare_addon(a):
    gde = a.root / "egp-gde"
    firstparty = {"litenet": "gde-litenet/src/GodotLiteNet.csproj", "friflo-ecs": "gde-friflo-ecs/managed/GodotFrifloEcs.csproj", "friflo-ln-compat": "gde-friflo-ln-compat/src/FrifloLiteNet.csproj"}
    dotnet_contract.project_framework(gde / firstparty[a.module])
    dst = a.out / "addon-source" / a.module
    if a.module == "friflo-ecs":
        vendor = gde / "gde-friflo-ecs/Friflo.Engine.ECS"
        if a.friflo_input == "qualified-export":
            import_qualified_friflo(a)
        else:
            rows = []
            for args, expected in [(["rev-parse", "HEAD"], FRIFLO_REV), (["remote", "get-url", "origin"], FRIFLO_URL),
                                   (["status", "--porcelain", "--untracked-files=all"], "")]:
                cmd = ["git", "-C", str(vendor)] + args
                p = subprocess.run(cmd, capture_output=True, text=True)
                rows.append({"command": cmd, "exit": p.returncode, "expected": expected,
                             "observed": p.stdout.strip(), "stderr": p.stderr})
            record(a.out / "friflo-source-gate.json", rows)
            if any(r["exit"] or r["observed"] != r["expected"] for r in rows[:2]):
                raise RuntimeError("Friflo requires exact upstream pin and direct origin")
            if a.friflo_input == "committed-export":
                committed_friflo(a, vendor, dst / "upstream")
            elif any(r["exit"] or r["observed"] != r["expected"] for r in rows):
                raise RuntimeError("Friflo requires pristine exact upstream pin/direct origin; see friflo-source-gate.json")
            else:
                snapshot(vendor, dst / "upstream")
        friflo_patch(a, dst / "upstream", dst / "upstream-patched")
        snapshot(gde / "gde-friflo-ecs/managed", dst / "adapter")
    elif a.module == "litenet":
        snapshot(gde / "gde-litenet/src", dst)
        prepare_transport(a, gde)
        litenet_patch(a, gde)
    elif a.module == "friflo-ln-compat":
        snapshot(gde / "gde-friflo-ln-compat/src", dst)


def install_addon(a):
    prefix = a.prefix or a.out / "addons"
    addon = prefix / ("gde_" + a.module.replace("-", "_"))
    built = a.out / "addon-build" / a.module
    if a.module == "litenet":
        transport = a.out / "addon-build/litenet-transport/LiteNetLib.dll"
        inputs = a.out / "addon-source/litenet-transport"
        receipt = json.loads((a.out / "litenet-transport-source.json").read_text(encoding="utf-8"))
        if receipt != {"revision": LITENET_REV, "files": tree_rows(inputs)}:
            raise RuntimeError("LiteNetLib build inputs changed after source preparation")
        digest = sha(transport)
        if sha(built / "LiteNetLib.dll") != digest:
            raise RuntimeError("GodotLiteNet resolved a different LiteNetLib than the pinned source build")
        copy(transport, addon / "managed/LiteNetLib.dll")
        copy(inputs / "LICENSE.txt", addon / "licenses/LiteNetLib.txt")
        record(addon / "managed/litenetlib-provenance.json",
               {"revision": LITENET_REV, "sha256": digest, "license_sha256": sha(inputs / "LICENSE.txt")})
        for name in ("GodotLiteNet", "LiteEntitySystem", "RefMagic", "K4os.Compression.LZ4"):
            # The package's LiteEntitySystem.dll lies in "built" too and must never be the one installed.
            source = a.out / "addon-build/litenet-entity-system" if name == "LiteEntitySystem" else built
            copy(source / (name + ".dll"), addon / "managed" / (name + ".dll"))
        copy(a.root / "egp-gde/gde-litenet/upstream-patches/NOTICE-EGP.txt", addon / "licenses/LiteEntitySystem.EGP-changes.txt")
        copy(built / "analyzers/LiteEntitySystemAnalyzer.dll", addon / "analyzers/LiteEntitySystemAnalyzer.dll")
        copy(a.root / "egp-gde/gde-litenet/packaging/GodotLiteNet.References.props", addon / "GodotLiteNet.References.props")
        for src, dest in (("LiteEntitySystem/LICENSE", "LiteEntitySystem.txt"),
                          ("LiteEntitySystem/NOTICE", "LiteEntitySystem.NOTICE.txt")):
            copy(a.root / "egp-gde/gde-litenet" / src, addon / "licenses" / dest)
    elif a.module == "friflo-ecs":
        source = built / "upstream"
        actual = sorted(p.name for p in source.glob("*.dll"))
        if actual != sorted(FRIFLO_FILES):
            raise RuntimeError(f"Unexpected Friflo assembly set: {actual}")
        deps = json.loads((source / "Friflo.Engine.ECS.deps.json").read_text())["libraries"]
        keys = sorted(k for k in deps if k.startswith("Friflo.Json."))
        if keys != ["Friflo.Json.Burst/1.0.4", "Friflo.Json.Fliox.Annotation/1.0.4", "Friflo.Json.Fliox/1.0.4"]:
            raise RuntimeError(f"Unexpected Friflo runtime packages: {keys}")
        for name in FRIFLO_FILES:
            copy(source / name, addon / "managed" / name)
        copy(built / "adapter/GodotFrifloEcs.dll", addon / "managed/GodotFrifloEcs.dll")
        copy(a.root / "egp-gde/gde-friflo-ecs/managed/FrifloEcs.References.props", addon / "FrifloEcs.References.props")
        copy(a.out / "addon-source/friflo-ecs/upstream/LICENSE", addon / "managed/Friflo.Engine.ECS.LICENSE.txt")
        copy(a.root / "egp-gde/gde-friflo-ecs/managed/NOTICE.txt", addon / "managed/NOTICE.txt")
        identities = json.loads((built / "identities.json").read_text())
        record(addon / "managed/friflo-provenance.json", {"version": 1, "upstream": FRIFLO_URL,
               "revision": FRIFLO_REV, "framework": "net11.0", "configuration": a.configuration,
               "assemblies": [{"file": p.name, "identity": identities[p.name], "sha256": sha(p)}
                              for p in sorted((addon / "managed").glob("*.dll"))],
               "runtimePackages": [{"idAndVersion": k, "nugetSha512": deps[k]["sha512"]} for k in keys],
               "inputSelection": a.friflo_input,
               # EGP's patches to the pinned source (file name and sha256), applied in this order.
               "patches": [{"file": Path(r["path"]).name, "sha256": r["sha256"]}
                           for r in json.loads((a.out / "friflo-patch-receipt.json").read_text())["patches"]],
               # A file name in the managed build output, not a path: this file is installed with the addon.
               "sourceReceipt": "friflo-export-receipt.json" if a.friflo_input == "committed-export" else "friflo-qualified-input.json" if a.friflo_input == "qualified-export" else "friflo-source-gate.json"})
    else:
        copy(built / "FrifloLiteNet.dll", addon / "managed/FrifloLiteNet.dll")
    record(a.out / (a.module + "-receipt.json"), {"prefix": str(prefix), "configuration": a.configuration,
           "files": [{"path": str(p.relative_to(prefix)), "sha256": sha(p)} for p in sorted(addon.rglob("*")) if p.is_file()]})


def prepare_inspector(a):
    dst = a.out / "tools/inspector"
    write(dst / "inspector.csproj", '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
          '<TargetFramework>net11.0</TargetFramework><RuntimeFrameworkVersion>11.0.1</RuntimeFrameworkVersion><RollForward>LatestPatch</RollForward><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>\n')
    write(dst / "Program.cs", 'using System.Reflection; using System.Text.Json;\n'
          'var rows = args.Skip(1).ToDictionary(p => Path.GetFileName(p), p => AssemblyName.GetAssemblyName(p).FullName);\n'
          'File.WriteAllText(args[0], JsonSerializer.Serialize(rows));\n')


def compare(a):
    baseline = a.baseline_path
    version = json.loads((a.out / "source-receipt.json").read_text())["version"]
    rows = []
    for package in PACKAGES:
        name = f"{package}.{version}.nupkg"
        with zipfile.ZipFile(baseline / "GodotSharp/Tools/nupkgs" / name) as old, zipfile.ZipFile(a.out / "feed" / name) as new:
            oldnames, newnames = set(old.namelist()), set(new.namelist())
            public = [p for p in oldnames if p.startswith(("Sdk/", "build/"))]
            equal = all(p in newnames and old.read(p) == new.read(p) for p in public)
            # Version props XML whitespace is immaterial; compare parsed values.
            if "Sdk/SdkPackageVersions.props" in public:
                p = "Sdk/SdkPackageVersions.props"
                equal = all(old.read(x) == new.read(x) for x in public if x != p)
                equal &= {e.tag: e.text for e in ET.fromstring(old.read(p)).iter() if e.text and not list(e)} == {
                    e.tag: e.text for e in ET.fromstring(new.read(p)).iter() if e.text and not list(e)}
            rows.append({"package": package, "public_sdk_files_equal": equal})
    for config in ("Debug", "Release"):
        for name in ("GodotSharp.xml", "GodotSharpEditor.xml"):
            left = ET.parse(baseline / "GodotSharp/Api" / config / name)
            right = ET.parse(a.out / "sdk/GodotSharp/Api" / config / name)
            before = {e.attrib["name"] for e in left.findall(".//member")}
            after = {e.attrib["name"] for e in right.findall(".//member")}
            rows.append({"api": config + "/" + name, "equal": before == after,
                         "baseline_members": len(before), "actual_members": len(after)})
    record(a.out / "baseline-comparison.json", rows)
    if any(not r.get("equal", r.get("public_sdk_files_equal")) for r in rows):
        raise RuntimeError("SDK baseline public interface comparison failed")


def _package_file(row):
    return f"{row['id'].lower()}.{row['version'].lower()}.nupkg"


def _fetch_package(origin, row, attempts=4):
    import time
    import urllib.request
    name = _package_file(row)
    url = f"{origin}/{row['id'].lower()}/{row['version'].lower()}/{name}"
    error = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read(), url
        except OSError as caught:
            error = caught
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Pinned package download failed: {url}: {error}")


def _package_sources(a):
    sources = [Path(p) for p in (a.package_source or [])]
    sources += [Path(p) for p in os.environ.get("EGP_MANAGED_PACKAGE_SOURCE", "").split(os.pathsep) if p]
    for source in sources:
        if not source.is_dir():
            raise RuntimeError("Offline package source is not a directory: " + str(source))
    return sources


def _required_here(row):
    """Build rows for this platform must be staged; rows for test projects or another platform are staged when present."""
    here = "windows" if os.name == "nt" else "linux"
    return row.get("scope", "build") == "build" and here in row.get("platforms", [here])


def seed_packages(a):
    """Stage the hash-pinned third-party NuGet inputs into the private restore feed.

    The offline (qualified-export) addon restore reads only <out>/feed. Each locked
    package is taken from an existing feed file, then from the supplied offline
    package directories, then (unless --offline) from the lock's public origin.
    Every byte source is checked against the lock; nothing unpinned is admitted.
    With --offline every build row for this platform must be found locally.
    """
    lock_path = Path(__file__).parent / THIRD_PARTY_LOCK
    lock = json.loads(lock_path.read_text())
    origin = lock["origin"].rstrip("/")
    rows = lock["packages"]
    names = [_package_file(row) for row in rows]
    if lock.get("schema") != 1 or len(set(names)) != len(names) or any(
            not re.fullmatch(r"[0-9A-Za-z._+-]+", name) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
            or name.startswith(tuple(p.lower() + "." for p in PACKAGES)) for name, row in zip(names, rows)):
        raise RuntimeError("Invalid third-party package lock: " + str(lock_path))
    sources = _package_sources(a)
    feed = a.out / "feed"
    feed.mkdir(parents=True, exist_ok=True)
    receipt = a.out / "third-party-feed.json"
    # Each managed addon target runs this step: keep the first recorded origin of a staged file.
    try:
        earlier = {row["file"]: row for row in json.loads(receipt.read_text())["packages"]}
    except (OSError, ValueError, KeyError, TypeError):
        earlier = {}

    def local(row, name):
        for source in sources:
            # Flat feed (either file-name case) or a NuGet global-packages layout.
            for candidate in (source / name, source / f"{row['id']}.{row['version']}.nupkg",
                              source / row["id"].lower() / row["version"].lower() / name):
                if candidate.is_file():
                    data = candidate.read_bytes()
                    if hashlib.sha256(data).hexdigest() != row["sha256"]:
                        raise RuntimeError("Offline package differs from the lock: " + str(candidate))
                    return data, str(candidate)
        return None

    def retry(action, *args):
        # The managed addon targets run this step concurrently. On Windows a replace can
        # collide with another process reading the same file: retry, then re-verify.
        import time
        for attempt in range(40):
            try:
                return action(*args)
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.25)

    def stage(pair):
        return retry(stage_once, pair)

    def stage_once(pair):
        row, name = pair
        target = feed / name
        if target.is_file():
            if sha(target) != row["sha256"]:
                raise RuntimeError("Staged package differs from the lock: " + str(target))
            known = earlier.get(name, {})
            return {"file": name, "sha256": row["sha256"],
                    "from": known.get("from", "feed") if known.get("sha256") == row["sha256"] else "feed"}
        found = local(row, name)
        if found is None:
            if a.offline:
                return {"file": name, "missing": True, "required": _required_here(row)}
            found = _fetch_package(origin, row)
            if hashlib.sha256(found[0]).hexdigest() != row["sha256"]:
                raise RuntimeError("Downloaded package differs from the lock: " + found[1])
        write(target, found[0])
        if sha(target) != row["sha256"]:
            raise RuntimeError("Staged package differs from the lock: " + str(target))
        return {"file": name, "sha256": row["sha256"], "from": found[1]}

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as pool:
        staged = list(pool.map(stage, zip(rows, names)))
    missing = [row["file"] for row in staged if row.get("missing") and row["required"]]
    staged = [row for row in staged if not row.get("missing")]
    not_staged = len(rows) - len(staged)
    if missing:
        raise RuntimeError("Offline restore feed lacks %d pinned package(s); supply egp_managed_package_source "
                           "or allow the pinned download: %s" % (len(missing), ", ".join(missing[:8])))
    retry(record, receipt, {"lock": lock_path.name, "lock_sha256": sha(lock_path), "origin": origin,
          "offline": bool(a.offline), "feed": str(feed), "packages": staged,
          "not_staged_test_or_other_platform_rows": not_staged})
    print(json.dumps({"feed": str(feed), "packages": len(staged),
                      "downloaded": sum(1 for row in staged if row["from"].startswith("https://"))}))


def feed_digest(out):
    digest = hashlib.sha256()
    for package in sorted((out / "feed").glob("*.nupkg")):
        digest.update(bytes.fromhex(sha(package)))
    return digest.hexdigest()[:20]


def _seen_spellings(spellings, seen):
    """Windows: MSBuild derives obj/PDB paths from the spelling on the command line and
    the working directory, and Roslyn's PathMap match is ordinal (case-sensitive). Return
    each root as it is spelled (any case, either separator) inside those strings."""
    keys = {s.rstrip("/").rstrip(chr(92)).replace("/", chr(92)).lower() for s in spellings}
    found = set()
    for value in seen:
        for part in {str(value)} | {str(value).split("=", 1)[1]} if "=" in str(value) else {str(value)}:
            part = part.strip('"')
            norm = part.replace("/", chr(92)).lower()
            for key in keys:
                if norm.startswith(key) and (len(norm) == len(key) or norm[len(key)] == chr(92)):
                    found.add(part[:len(key)])
    return found


def deterministic_env(a, seen=()):
    """MSBuild properties that map build-host roots out of C# outputs (PDB paths, CallerFilePath).

    Set as environment variables for every process run launches, so GodotSharp, the SDK packages,
    addon assemblies and tools all compile with the same map while argv and receipts stay exact.
    Most specific roots first: Roslyn applies the first matching prefix.
    """
    roots = [(a.out, "/_/egp-build"), (a.data_root, "/_/egp-data"), (a.root, "/_/egp")]
    pairs = []
    for root, mapped in roots:
        # Windows tools may spell a root with either separator or a different case than the
        # resolved path; map every spelling seen by xmake and by the filesystem.
        spellings = {str(root), str(Path(root).resolve())}
        if sys.platform == "win32":
            spellings |= _seen_spellings(spellings, seen)
            spellings |= {s.replace("\\", "/") for s in spellings} | {s.replace("/", "\\") for s in spellings}
        pairs += [f"{spelled.rstrip('/').rstrip(chr(92))}={mapped}" for spelled in sorted(spellings)]
    if any("," in pair or ";" in pair for pair in pairs):
        raise RuntimeError("Deterministic PathMap roots must not contain ',' or ';'")
    return {"Deterministic": "true", "ContinuousIntegrationBuild": "true", "PathMap": ",".join(pairs)}


def run(a):
    cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
    if not cmd:
        raise RuntimeError("run requires a command")
    from runner_eligibility import check, is_sdk_test_command
    eligibility = None
    if is_sdk_test_command(cmd):
        # Recheck at the real process boundary, including direct metadata calls.
        eligibility = check({"linux": "linux", "win32": "windows"}.get(sys.platform))
    log = output(a.root, a.log, a.data_root)
    log.parent.mkdir(parents=True, exist_ok=True)
    start = datetime.datetime.now(datetime.timezone.utc).isoformat()
    env = os.environ.copy()
    owner = env.get("EGP_BUILD_OWNER", getpass.getuser())
    env.pop("PLATFORM", None)
    env.update({"DOTNET_CLI_HOME": str(a.out / "dotnet-home"), "NUGET_PACKAGES": str(a.out / "nuget-packages"),
                "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER": "1",
                "DOTNET_SKIP_FIRST_TIME_EXPERIENCE": "1", "DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE": "1",
                "DOTNET_GENERATE_ASPNET_CERTIFICATE": "false", "DOTNET_NOLOGO": "1"})
    env.update(deterministic_env(a, [a.cwd, *cmd]))
    temporary = a.out / "temp"
    temporary.mkdir(parents=True, exist_ok=True)
    env.update({key: str(temporary) for key in ("TMPDIR", "TMP", "TEMP")})
    env.update({"XDG_DATA_HOME": str(a.out / "xdg-data"), "XDG_CACHE_HOME": str(a.out / "xdg-cache"),
                "XDG_CONFIG_HOME": str(a.out / "xdg-config")})
    if any(any(marker in str(arg).replace("\\", "/") for marker in ("/consumer/", "/consumers/", "/addon-source/")) for arg in cmd):
        # Same-version SDK rebuilds cannot resolve stale packages from older feeds.
        env["NUGET_PACKAGES"] = str(a.out / "consumer-packages" / feed_digest(a.out))
    toolchain = None
    if Path(str(cmd[0]).replace("\\", "/")).name.lower() in ("dotnet", "dotnet.exe"):
        env.update(DOTNET_ROLL_FORWARD="LatestPatch", DOTNET_MULTILEVEL_LOOKUP="0")
        toolchain = dotnet_contract.probe(cmd[0], a.cwd, env)
        record(a.out / "dotnet-toolchain.json", toolchain)
        dotnet_contract.pin_sdk(a.out)
        if len(cmd) > 1 and str(cmd[1]).endswith(".dll"):
            dotnet_contract.runtime_config(Path(cmd[1]).with_suffix(".runtimeconfig.json"))
    with log.open("wb") as stream:
        p = subprocess.Popen(cmd, cwd=a.cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
        record(log.with_suffix(".running.json"), {"owner": owner, "tool": "egp-tools/xmake/managed", "pid": p.pid, "command": cmd,
                                                  "cwd": str(a.cwd), "start": start})
        code = p.wait()
    record(log.with_suffix(".receipt.json"), {"owner": owner, "tool": "egp-tools/xmake/managed", "command": cmd, "cwd": str(a.cwd),
           "source_workspace": str(a.root), "generated_root": str(a.data_root),
           "start": start, "exit": code, "log": str(log), "pid": p.pid,
           "parent_pid": os.getppid(), "dotnet_toolchain": toolchain,
           **({"runner_eligibility": eligibility} if eligibility is not None else {}),
           "environment": {key: env[key] for key in ("NUGET_PACKAGES", "DOTNET_CLI_HOME", "DOTNET_CLI_DO_NOT_USE_MSBUILD_SERVER",
                                                     "Deterministic", "ContinuousIntegrationBuild", "PathMap")},
           "finish": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    print(f"{cmd[0]} exit {code}; log {log}", flush=True)
    if code:
        print("\n".join(log.read_text(errors="replace").splitlines()[-35:]), flush=True)
    return code


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["bundle-friflo", "capture-editor", "prepare-sdk", "mark-glue", "reset-glue", "collect-api", "collect-sdk", "nuget",
                                     "prepare-bundled-sdk", "prepare-consumer", "check-consumer", "prepare-tool", "prepare-addon",
                                     "install-addon", "prepare-inspector", "compare", "run", "verify-friflo", "mark-project-import", "prepare-import",
                                     "prepare-tests", "qualify-test-packages", "collect-tests", "seed-packages", "patch-source"])
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--data-root", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--engine", type=Path)
    p.add_argument("--editor", type=Path)
    p.add_argument("--project", type=Path)
    p.add_argument("--consumer", type=Path)
    p.add_argument("--prefix", type=Path)
    p.add_argument("--module", choices=["litenet", "friflo-ecs", "friflo-ln-compat"])
    p.add_argument("--configuration", default="Debug")
    p.add_argument("--friflo-input", choices=["checkout", "committed-export", "qualified-export"], default="checkout")
    p.add_argument("--friflo-export", type=Path)
    p.add_argument("--friflo-receipt-sha256")
    p.add_argument("--friflo-archive-sha256")
    p.add_argument("--package-source", action="append", type=Path)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--source", type=Path)
    p.add_argument("--dest", type=Path)
    p.add_argument("--tests", action="store_true")
    p.add_argument("--bundle-receipt", type=Path)
    p.add_argument("--bundle-output", type=Path)
    p.add_argument("--import-log", type=Path)
    p.add_argument("--native-receipt", type=Path)
    p.add_argument("--native-receipt-sha256")
    p.add_argument("--baseline", action="store_true")
    p.add_argument("--baseline-path", type=Path)
    p.add_argument("--log", type=Path)
    p.add_argument("--cwd", type=Path)
    argv = sys.argv[1:]
    split = argv.index("--") if "--" in argv else len(argv)
    a = p.parse_args(argv[:split])
    a.command = argv[split + 1:]
    a.root = a.root.resolve()
    a.data_root = generated_root(a.root, a.data_root)
    a.out = output(a.root, a.out, a.data_root)
    if a.prefix:
        a.prefix = output(a.root, a.prefix, a.data_root)
    if a.consumer:
        a.consumer = output(a.root, a.consumer, a.data_root)
    action = globals()[a.action.replace("-", "_")]
    return action(a) or 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError) as error:
        print(f"managed metadata: {error}", file=sys.stderr)
        sys.exit(1)
