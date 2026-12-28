"""Emit only the GLSL headers declared by a trusted native_core_inputs plan."""

import hashlib
from contextlib import chdir
from pathlib import Path


def generate(source: Path, output: Path, jobs: list[dict]) -> dict:
    """Run in an isolated, single-threaded generator process with one output owner.

    The returned paths cover only shader jobs and preserve plan order. The caller
    owns the full profile receipt. Discard an interrupted or failed output root.
    """
    import generate as gen

    if not source.is_absolute() or not source.is_dir():
        raise ValueError("expected an absolute engine source directory")
    if not output.is_absolute() or ".egp-data" not in output.parent.parts:
        raise ValueError("expected an absolute profile output below .egp-data")
    output = gen.validate_output_root(output)
    if output.resolve().is_relative_to(source.resolve()):
        raise ValueError("shader output must be outside the engine source tree")

    # Load only the in-tree implementation, never a helper from a staged scene.
    builders = gen.load(Path(__file__).resolve().parents[1] / "glsl_builders.py")
    selected = []
    targets = set()
    for job in jobs:
        if not job["name"].startswith("shader_"):
            continue
        if job["helper"] != "glsl_builders.py" or len(job["inputs"]) != 1 or len(job["outputs"]) != 1:
            raise ValueError(f"invalid shader job: {job['name']}")
        shader = Path(job["inputs"][0])
        relative, function = gen.shader_identity(shader, source)
        target = Path(job["outputs"][0])
        if (shader.suffix != ".glsl" or job["name"] != "shader_" + relative
                or job["function"] != function or target != output / (relative + ".gen.h")):
            raise ValueError(f"shader plan mismatch: {job['name']}")
        if target in targets:
            raise ValueError(f"duplicate shader output: {relative}")
        targets.add(target)
        gen.validate_output_path(target, output)
        if target.exists():
            raise FileExistsError(f"shader output already exists: {target}")
        for dependency in (shader, *map(Path, job.get("extra", ()))):
            if not dependency.is_absolute() or not dependency.is_file():
                raise FileNotFoundError(f"missing shader input: {dependency}")
        selected.append((shader, target, getattr(builders, function)))

    if not selected:
        raise ValueError("native plan contains no shader jobs")

    # The existing RD builder resolves thirdparty/ from the engine root and
    # nested local includes from their parent. Never use its in-place plural API.
    produced = []
    digests = {}
    with chdir(source):
        for shader, target, builder in selected:
            target.parent.mkdir(parents=True, exist_ok=True)
            builder(str(target), str(shader))
            if not target.is_file() or not target.stat().st_size:
                raise ValueError(f"missing shader output: {target}")
            name = target.relative_to(output).as_posix()
            with target.open("rb") as stream:
                digests[name] = hashlib.file_digest(stream, "sha256").hexdigest()
            produced.append(name)

    return {
        "product_enabled": False,
        "generation_status": "complete",
        "produced_outputs": produced,
        "output_sha256": digests,
    }
