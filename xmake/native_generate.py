"""Render the native module slice from a trusted native_module_graph.describe result.

The adapter has no discovery fallback. Its caller owns staging and compilation.
"""
import argparse
import json
import sys
from pathlib import Path, PurePosixPath

from generators.support import generate_copyright_header


# Reviewed registration order, not a source of defaults. Require an exact match
# so profile drift, absent providers or reordered dependencies stop generation.
_EDITOR_ORDER = """
zip xatlas_unwrap webp visual_shader vhacd tinyexr tilemap tga texture_streaming raycast openxr
ogg objectdb_profiler noise navigation_3d navigation_2d mp3 meshoptimizer mbedtls
lightmapper_rd jpg jolt_physics interactive_music hdr gridmap glslang freetype
etcpak dds cvtt csg camera bmp betsy bcdec basis_universal astcenc vorbis theora
svg msdfgen ktx gltf fbx text_server_adv
""".split()
# A contract assertion only. Membership and platform filenames come from the
# service record supplied by the native xmake selector.
_RESERVED = {"camera", "mbedtls", "openxr", "tilemap", "zip"}
_EDITOR_ONLY = {"betsy", "cvtt", "lightmapper_rd", "xatlas_unwrap"}
_MODES = {
    "native_editor": ("debug", "release"),
    "native_template_debug": ("debug",),
    "native_template_release": ("release",),
}


def _validate(root: Path, selection: dict) -> None:
    services = selection.get("service_profile")
    if selection.get("product_enabled") is not False:
        raise ValueError("expected a module-only selection")
    if services is None:
        if selection.get("enabled") is not True or selection.get("platform") is not None:
            raise ValueError("expected an enabled base module selection")
    elif (not isinstance(services, dict) or selection.get("enabled") is not False
          or selection.get("module_inputs_ready") is not True
          or selection.get("platform") not in ("windows", "linux")
          or services.get("name") != selection.get("name")
          or any(services.get(key) is not False for key in (
              "enabled", "product_enabled", "startup_verified", "full_vendor_closure_known",
              "platform_link_closure_verified", "mono", "gde", "engine_tests"))
          or services.get("reserved_modules") != sorted(_RESERVED)):
        raise ValueError("expected a disabled reviewed service candidate")
    name, mode = selection.get("name"), selection.get("mode")
    if mode not in _MODES.get(name, ()):
        raise ValueError("unsupported native profile or mode")
    omitted = set() if name == "native_editor" else _EDITOR_ONLY
    if name == "native_template_release":
        omitted = omitted | {"objectdb_profiler"}
    if services is None:
        omitted = omitted | _RESERVED
    expected = [module for module in _EDITOR_ORDER if module not in omitted]
    if selection.get("modules") != expected:
        raise ValueError("native registration order or membership differs from reviewed profile")

    if services is not None and services.get("modules") != sorted(expected):
        raise ValueError("service profile membership mismatch")

    sources = selection.get("sources")
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) for s in sources):
        raise ValueError("expected an explicit native source list")
    if sources != sorted(set(sources)):
        raise ValueError("native sources must be sorted and unique")
    if services is not None:
        camera = services.get("camera_sources", {}).get(selection["platform"])
        if not camera or sorted(f"modules/camera/{file}" for file in camera) != [
            file for file in sources if file.startswith("modules/camera/")
        ]:
            raise ValueError("camera sources differ from the platform selection")
        prefix = "modules/openxr/extensions/platform/openxr_"
        backends = [file for file in sources if file.startswith(prefix) and file.endswith("_extension.cpp")]
        if backends != [prefix + "vulkan_extension.cpp"]:
            raise ValueError("expected the Vulkan OpenXR backend only")
    for source in sources:
        path = PurePosixPath(source)
        if (len(path.parts) < 3 or path.parts[0] != "modules" or path.parts[1] not in expected
                or path.as_posix() != source or "\\" in source or ".." in path.parts
                or path.suffix != ".cpp" or ".gen." in source or "/tests/" in source
                or "/.scu/" in source or source.startswith("modules/text_server_adv/icu_data/")
                or (name != "native_editor" and "/editor/" in source)):
            raise ValueError(f"unexpected native module source: {source}")
        if not (root / path).is_file():
            raise ValueError(f"missing native module source: {source}")

    for module in expected:
        directory = root / "modules" / module
        for marker in ("register_types.h", "config.py"):
            if not (directory / marker).is_file():
                raise ValueError(f"missing {module}/{marker}")
        if module not in ("freetype", "msdfgen") and f"modules/{module}/register_types.cpp" not in sources:
            raise ValueError(f"missing registration source for {module}")


def _preamble(filename: str) -> str:
    return generate_copyright_header(filename) + "\n/* THIS FILE IS GENERATED. EDITS WILL BE LOST. */\n\n"


def render(root: Path, selection: dict) -> dict:
    """Return the compiler inputs and two generated files as in-memory text."""
    _validate(root, selection)
    modules = selection["modules"]
    header = "modules/modules_enabled.gen.h"
    registration = "modules/register_module_types.gen.cpp"
    flags = _preamble(header) + "#pragma once\n\n// IWYU pragma: always_keep\n\n"
    flags += "".join(f"#define MODULE_{module.upper()}_ENABLED\n" for module in sorted(modules))
    body = [
        _preamble(registration) + '#include "register_module_types.h"',
        '#include "modules/modules_enabled.gen.h"',
        "",
        "// IWYU pragma: begin_keep.",
        *(f'#include "modules/{module}/register_types.h"' for module in modules),
        "// IWYU pragma: end_keep.",
    ]
    # All declarations and calls come from the same exact selection.
    for action, order in (("initialize", modules), ("uninitialize", reversed(modules))):
        body.extend(["", f"void {action}_modules(ModuleInitializationLevel p_level) {{"])
        body.extend(f"\t{action}_{module}_module(p_level);" for module in order)
        body.append("}")
    return {
        "name": selection["name"],
        "platform": selection.get("platform"),
        "enabled": selection["enabled"],
        "mode": selection["mode"],
        "product_enabled": False,
        "modules": list(modules),
        "sources": list(selection["sources"]),
        "files": {header: flags, registration: "\n".join(body) + "\n"},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--selection", required=True, type=Path)
    args = parser.parse_args()
    try:
        selection = json.loads(args.selection.read_text(encoding="utf-8"))
        if not isinstance(selection, dict):
            raise ValueError("expected a native module selection object")
        result = render(args.source, selection)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
