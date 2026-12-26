"""Regenerate managed wrappers from an isolated installed addon set."""
import argparse
import sys
sys.dont_write_bytecode = True
from paths import data_root, build_env, engine_tool_args
import bindings_projection
import hashlib
import json
import os
from pathlib import Path
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["root", "editor", "prefix", "output", "generator"]:
        p.add_argument("--" + name, required=True)
    p.add_argument("--data-root")
    p.add_argument("--mode", choices=("debug", "release"), required=True)
    p.add_argument("--platform", choices=("linux", "windows"), required=True)
    p.add_argument("--arch", required=True)
    p.add_argument("--precision", choices=("single", "double"), required=True)
    p.add_argument("--prebuilt-inputs")
    p.add_argument("--prebuilt-sha256")
    args = p.parse_args()
    root, prefix, output = (Path(x).resolve() for x in [args.root, args.prefix, args.output])
    data = data_root(root, args.data_root)
    prebuilt = None
    if bool(args.prebuilt_inputs) != bool(args.prebuilt_sha256):
        raise ValueError("Prebuilt bindings require manifest plus pinned SHA256")
    if args.prebuilt_inputs:
        import bindings_prebuilt
        prebuilt = bindings_prebuilt.validate(args.prebuilt_inputs, args.prebuilt_sha256, mode=args.mode,
            platform=args.platform, arch=args.arch, precision=args.precision, prefix=prefix, editor=args.editor)
        if Path(args.generator).resolve() != Path(prebuilt["generator"]):
            raise ValueError("Generator conflicts with pinned prebuilt csgen closure")
    if not prefix.is_relative_to(data) or not output.is_relative_to(data):
        raise ValueError("Binding input/output must be isolated under .egp-data")
    if prebuilt and output.is_relative_to(prefix):
        raise ValueError("Prebuilt input prefix is read-only; select separate generated binding output")
    if not Path(args.editor).is_file():
        raise ValueError("Matching editor missing")
    manifests = sorted((prefix / "addons").rglob("*.gdextension"))
    if not manifests:
        raise ValueError("No installed addon manifests; build selected addons first")
    projection = bindings_projection.plan(prefix, manifests, args.mode, args.platform, args.arch, args.precision)
    inputs = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (prefix / "addons").rglob("*") if p.is_file() and p.resolve() != output}
    inputs.update({str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (root / "egp-tools/gde-csgen").glob("*") if p.suffix in (".cs", ".csproj")})
    inputs[str(Path(args.generator).resolve())] = hashlib.sha256(Path(args.generator).read_bytes()).hexdigest()
    inputs[str(Path(__file__).with_name("paths.py").resolve())] = hashlib.sha256(Path(__file__).with_name("paths.py").read_bytes()).hexdigest()
    inputs[str(Path(__file__).resolve())] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    helper = Path(bindings_projection.__file__).resolve()
    inputs[str(helper)] = bindings_projection.digest(helper)
    inputs[str(Path(args.editor).resolve())] = hashlib.sha256(Path(args.editor).read_bytes()).hexdigest()
    if prebuilt:
        inputs[prebuilt["manifest"]["path"]] = prebuilt["manifest"]["sha256"]
        inputs[str(Path(bindings_prebuilt.__file__).resolve())] = bindings_projection.digest(bindings_prebuilt.__file__)
    key = hashlib.sha256(json.dumps({"inputs": inputs, "projection": projection}, sort_keys=True).encode()).hexdigest()
    build = data / "build/xmake/bindings" / key
    logs = data / "logs/xmake/bindings" / key
    scratch = data / "tests/xmake/bindings" / key
    for path in [build, logs, scratch]:
        path.mkdir(parents=True, exist_ok=True)
    receipt = logs / "receipt.json"
    if receipt.is_file() and output.is_file():
        saved = json.loads(receipt.read_text())
        if saved.get("exit") == 0 and saved.get("projection") == projection and saved.get("output_sha256") == hashlib.sha256(output.read_bytes()).hexdigest():
            return
    bindings_projection.stage(prefix, scratch)
    bindings_projection.apply(prefix, scratch, projection)
    (scratch / "project.godot").write_text('config_version=5\n[physics]\n2d/physics_engine="Dummy"\n3d/physics_engine="Dummy"\n')
    (scratch / ".godot").mkdir(exist_ok=True)
    (scratch / ".godot/extension_list.cfg").write_text("".join("res://" + str(p.relative_to(prefix)).replace(os.sep, "/") + "\n" for p in manifests))
    commands = [
        [str(Path(args.editor).resolve()), *engine_tool_args(), "--path", str(scratch), "--log-file", str(logs / "engine.log"), "--dump-extension-api", "--quit"],
        ["dotnet", str(Path(args.generator).resolve()), str(scratch / "extension_api.json"), str(output)],
    ]
    saved = {"inputs": inputs, "projection": projection, "prebuilt_inputs": prebuilt, "tooling_args": engine_tool_args(), "scratch": str(scratch), "commands": []}
    for index, command in enumerate(commands):
        if prebuilt:
            # Revalidate sealed inputs before each child, not merely at graph load.
            bindings_prebuilt.validate(args.prebuilt_inputs, args.prebuilt_sha256, mode=args.mode,
                platform=args.platform, arch=args.arch, precision=args.precision, prefix=prefix, editor=args.editor)
            output.parent.mkdir(parents=True, exist_ok=True)
        with (logs / f"{index}.log").open("w") as log:
            result = subprocess.run(command, cwd=scratch, env=build_env(data), stdout=log, stderr=subprocess.STDOUT)
        saved["commands"].append({"command": command, "cwd": str(scratch), "exit": result.returncode, "log": str(logs / f"{index}.log")})
        saved["exit"] = result.returncode
        receipt.write_text(json.dumps(saved, indent=2))
        if result.returncode:
            raise RuntimeError(f"Binding generation failed exit {result.returncode}; {logs / f'{index}.log'}")
        if index == 0:
            api = json.loads((scratch / "extension_api.json").read_text())
            if prebuilt:
                expected_core = json.loads(Path(prebuilt["core_api"]["path"]).read_text())
                engine_api = bindings_prebuilt.engine_only_api(api, expected_core)
                if engine_api != expected_core:
                    saved["exit"] = 1
                    receipt.write_text(json.dumps(saved, indent=2))
                    raise RuntimeError("Collected core API differs from pinned prebuilt editor/API")
            present = {c["name"] for c in api["classes"] if c.get("api_type") == "extension"}
            sentinels = {"gde_litenet": "LiteNetTransportBridge", "gde_friflo_ecs": "FrifloEcsHost",
                         "gde_limboai": "BTPlayer", "gde_opus": "OpusCodec", "gde_glaze": "GlazeJSON"}
            expected = {sentinels[p.parent.parent.name] for p in manifests if p.parent.parent.name in sentinels}
            missing = sorted(expected - present)
            saved["extension_classes"] = len(present)
            saved["required_classes"] = sorted(expected)
            saved["missing_classes"] = missing
            if missing or "ERROR:" in (logs / "0.log").read_text():
                saved["exit"] = 1
                receipt.write_text(json.dumps(saved, indent=2))
                raise RuntimeError(f"Installed addon API load failed; missing classes {missing}; see {logs / '0.log'}")
    saved["output_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
    receipt.write_text(json.dumps(saved, indent=2))


if __name__ == "__main__":
    main()
