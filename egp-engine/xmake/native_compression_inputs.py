"""Opt-in Zstandard subset of the native core plan. Never activates a product."""

import hashlib
import json
import sys
from pathlib import Path

import native_core_inputs


_COMMON = {"gdextension_interface_dump": ["core/extension/gdextension_interface_dump.gen.h"]}
_EDITOR = {
    "documentation": ["editor/doc/doc_data_compressed.gen.h"],
    **{
        category + "_translations": [
            f"editor/translations/{category}_translations.gen.{ext}" for ext in ("h", "cpp")
        ]
        for category in ("editor", "property", "doc", "extractable")
    },
}


def _provider(gen, opts):
    # Match support.compress_buffer_zstd's preference and exercise its actual options.
    try:
        from compression import zstd
    except ImportError:
        try:
            import zstandard as zstd
        except ImportError as exc:
            raise RuntimeError("native compression requires compression.zstd or zstandard") from exc
        version = zstd.__version__
        library = ".".join(map(str, zstd.ZSTD_VERSION))
        decompress = zstd.ZstdDecompressor().decompress
    else:
        version = sys.version.split()[0]
        library = zstd.zstd_version
        decompress = zstd.decompress

    sample = b"native compression input"
    if decompress(gen.support.compress_buffer_zstd(sample, opts)) != sample:
        raise RuntimeError("native Zstandard round trip failed")
    return dict(module=zstd.__name__, version=version, library=library)


def generate(source: Path, output: Path, selection: dict, commit: dict, inventory: Path):
    """Write only compression outputs in a new leaf separate from core generation."""
    import generate as gen

    if not output.is_absolute() or ".egp-data" not in output.parent.parts:
        raise ValueError("expected an absolute native output below .egp-data")
    output = gen.validate_output_root(output)
    if output.exists():
        raise FileExistsError(output)
    source = source.resolve()
    jobs, opts, plan = native_core_inputs.plan(source, output, selection, commit, inventory)
    editor = plan["name"] == "native_editor"
    expected = _COMMON | _EDITOR if editor else _COMMON
    selected = [job for job in jobs if job["name"] in expected]
    if [job["name"] for job in selected] != list(expected):
        raise ValueError("native compression job order or membership changed")

    runnable = []
    outputs = []
    for job in selected:
        name = job["name"]
        targets = [Path(item) for item in job["outputs"]]
        relative = [path.relative_to(output).as_posix() for path in targets]
        if relative != expected[name] or not job["inputs"] or job["values"]:
            raise ValueError(f"unexpected native compression contract for {name}")
        for path in targets:
            gen.validate_output_path(path, output)
        builder = getattr(gen.load(source / job["helper"]), job["function"], None)
        if not callable(builder):
            raise ValueError(f"missing native compression builder for {name}")
        runnable.append((job, builder))
        outputs.extend(relative)

    identity = json.dumps({"plan": plan, "options": opts, "selection": selection},
                          sort_keys=True, separators=(",", ":")).encode()
    receipt = dict(
        name=plan["name"], mode=plan["mode"], platform=plan["platform"], commit=plan["commit"],
        configuration_id=hashlib.sha256(identity).hexdigest(), product_enabled=False,
        provider=_provider(gen, opts), compression_status="incomplete",
        compression_outputs=outputs, produced_outputs=[], missing_outputs=outputs.copy(),
        omitted_outputs=[] if editor else [item for group in _EDITOR.values() for item in group],
        output_sha256={},
    )
    record = output / "compression-generation.json"
    output.mkdir(parents=True)
    with record.open("x", encoding="utf-8") as file:
        json.dump(receipt, file, sort_keys=True)
    try:
        for job, builder in runnable:
            for filename in job["outputs"]:
                Path(filename).parent.mkdir(parents=True, exist_ok=True)
            builder(job["outputs"], [gen.Input(item) for item in job["inputs"]], opts)
            for filename in job["outputs"]:
                path = Path(filename)
                relative = path.relative_to(output).as_posix()
                if not path.is_file() or not path.stat().st_size:
                    raise ValueError(f"missing native compression output: {relative}")
                with path.open("rb") as file:
                    receipt["output_sha256"][relative] = hashlib.file_digest(file, "sha256").hexdigest()
                receipt["produced_outputs"].append(relative)
                receipt["missing_outputs"].remove(relative)
    except Exception:
        receipt.update(compression_status="failed", failed_job=job["name"])
        raise
    else:
        receipt["compression_status"] = "complete"
    finally:
        record.write_text(json.dumps(receipt, sort_keys=True), encoding="utf-8")
    return receipt
