"""Opt-in stock unconfigured system planning and private native generation."""
import hashlib
import json
import os
import sys
from pathlib import Path


OUTPUT = "core/script_encryption_key.gen.cpp"
POLICY = "stock-unconfigured"
PROFILES = {"native_editor", "native_template_debug", "native_template_release"}


def plan(source, output, selection, *, script_key_policy):
    """Return an inert job for the retained stock builder's no-value default.

    The receiving private native build owner must explicitly select this policy.
    Configured input handling is outside this planner. No environment/store probe,
    helper import, subprocess, output write, certificate selection or secret value.
    """
    source, output = Path(source), Path(output)
    if not source.is_absolute() or not output.is_absolute():
        raise ValueError("system plan requires absolute source/output")
    source, output = source.resolve(), output.resolve()
    if output == source or source in output.parents or output in source.parents:
        raise ValueError("system output must be separate from source")
    if ".egp-data" not in output.parts:
        raise ValueError("system output must be in an assigned .egp-data tree")
    if script_key_policy != POLICY:
        raise ValueError("configured system inputs require separate reviewed handling")
    if not isinstance(selection, dict) or selection.get("name") not in PROFILES:
        raise ValueError("unsupported native system profile")
    name, mode, platform = selection["name"], selection.get("mode"), selection.get("platform")
    if platform not in ("linux", "windows") or mode not in ("debug", "release"):
        raise ValueError("unsupported native platform/mode")
    if name != "native_editor" and name != "native_template_" + mode:
        raise ValueError("native system profile/mode mismatch")
    if any(selection.get(flag) is not False for flag in ("enabled", "product_enabled")):
        raise ValueError("system planning must retain disabled native candidate")
    inputs = ("core/core_builders.py", "xmake/generate.py",
              "xmake/generators/support.py", "xmake/native_system_inputs.py")
    hashes = {}
    for relative in inputs:
        path = source / relative
        if not path.is_file() or path.is_symlink():
            raise ValueError("missing authored system input: " + relative)
        hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "schema": "egp-native-system-plan-1", "status": "planned",
        "name": name, "mode": mode, "platform": platform,
        "enabled": False, "product_enabled": False, "startup_verified": False,
        "policy": POLICY, "source": str(source), "output": str(output),
        "input_sha256": hashes, "outputs": [OUTPUT], "generated_sources": [OUTPUT],
        "jobs": [{"name": "system_script_key", "helper": "core/core_builders.py",
                  "function": "encryption_key_builder", "outputs": [str(output / OUTPUT)],
                  "inputs": [], "values": [None],
                  "extra": [str(source / name) for name in inputs]}],
        "certificate_status": "separate-unplanned",
        "requirements": ["explicit clean unconfigured native-build admission",
                         "matched helper executor and private output ownership",
                         "physical generated-output receipt before compilation"],
    }


def generate(source, output, selection, *, script_key_policy, developer_context):
    """Generate only in an explicit clean developer context, never configured builds.

    Requires the already admitted in-tree generate/support executor. No ambient
    values are inspected: even an empty configured-key variable is refused.
    """
    if developer_context != "clean-unconfigured-developer":
        raise ValueError("explicit clean developer context required")
    # Iterate names only, not getenv/getitem or values. Never override settings.
    if {"SCRIPT_AES256_ENCRYPTION_KEY", "GODOT_SCRIPT_ENCRYPTION_KEY"} & set(os.environ):
        raise ValueError("configured or ambiguous system input context refused")
    gen = sys.modules.get("generate")
    source = Path(source)
    if not source.is_absolute():
        raise ValueError("absolute source required")
    source = source.resolve()
    if (gen is None or Path(getattr(gen, "__file__", "")).resolve() != source / "xmake/generate.py"
            or Path(getattr(getattr(gen, "support", None), "__file__", "")).resolve()
            != source / "xmake/generators/support.py"):
        raise ValueError("admitted in-tree generator/support executor required")
    if not Path(output).is_absolute():
        raise ValueError("absolute output required")
    output = gen.validate_output_root(Path(output))
    receipt_plan = plan(source, output, selection, script_key_policy=script_key_policy)
    if output.exists():
        raise FileExistsError("fresh isolated system output required")
    target = output / OUTPUT
    gen.validate_output_path(target, output)
    builder_module = gen.load(source / "core/core_builders.py")
    if Path(getattr(builder_module, "__file__", "")).resolve() != source / "core/core_builders.py":
        raise ValueError("in-tree stock system builder required")
    builder = getattr(builder_module, "encryption_key_builder", None)
    if not callable(builder):
        raise ValueError("stock system builder unavailable")
    receipt = {"schema": "egp-native-system-generation-1", "status": "incomplete",
               "name": selection["name"], "mode": selection["mode"], "platform": selection["platform"],
               "policy": POLICY, "enabled": False, "product_enabled": False,
               "startup_verified": False, "input_sha256": receipt_plan["input_sha256"],
               "outputs": [OUTPUT], "produced_outputs": [], "output_sha256": {}}
    output.mkdir(parents=True, exist_ok=False)
    record = output / "system-generation.json"
    def publish():
        record.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    publish()
    try:
        target.parent.mkdir(parents=True, exist_ok=False)
        # Same retained stock builder/default value, never synthetic output bytes.
        builder([str(target)], [gen.Value(None)], {})
        gen.validate_output_path(target, output)
        if not target.is_file() or target.is_symlink():
            raise ValueError("expected system output missing")
        found = {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()}
        if found != {OUTPUT, "system-generation.json"}:
            raise ValueError("unexpected system generation output")
        receipt["output_sha256"][OUTPUT] = hashlib.sha256(target.read_bytes()).hexdigest()
        receipt["produced_outputs"] = [OUTPUT]
        receipt["status"] = "complete"
        publish()
        return receipt
    except BaseException:
        receipt["status"] = "failed"
        receipt["reason"] = "stock-system-generation-did-not-complete"
        publish()
        raise RuntimeError("stock system generation failed; see redacted receipt") from None
