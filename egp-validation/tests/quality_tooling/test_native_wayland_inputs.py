"""Read-only source checks for the native Linux Wayland protocol file set."""

import ast
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
ENGINE = ROOT / "egp-engine"
PLATFORMS = ROOT / "egp-tools/xmake/platforms"
WAYLAND = "platform/linuxbsd/wayland"
OUTPUT_DIR = f"{WAYLAND}/protocol"
MODES = [("client-header", "h"), ("private-code", "c")]

# Some output names preserve ABI-facing include spellings rather than the XML version suffix.
OUTPUT_ALIASES = {
    "tablet-v2": "tablet",
    "color-management-v1": "color_management",
    "cursor-shape-v1": "cursor_shape",
    "fractional-scale-v1": "fractional_scale",
    "xdg-activation-v1": "xdg_activation",
    "xdg-system-bell-v1": "xdg_system_bell",
    "xdg-toplevel-icon-v1": "xdg_toplevel_icon",
    "pointer-warp-v1": "pointer_warp",
    "idle-inhibit-unstable-v1": "idle_inhibit",
    "pointer-constraints-unstable-v1": "pointer_constraints",
    "pointer-gestures-unstable-v1": "pointer_gestures",
    "primary-selection-unstable-v1": "primary_selection",
    "relative-pointer-unstable-v1": "relative_pointer",
    "text-input-unstable-v3": "text_input",
    "xdg-decoration-unstable-v1": "xdg_decoration",
    "xdg-foreign-unstable-v1": "xdg_foreign_v1",
    "xdg-foreign-unstable-v2": "xdg_foreign_v2",
    "wayland-drm": "wayland-drm",
}


def authored_pairs():
    vendor = sorted((ENGINE / "thirdparty/wayland-protocols").rglob("*.xml"))
    vendor.append(ENGINE / "thirdparty/wayland/protocol/wayland.xml")
    local = ENGINE / WAYLAND / "godot-embedding-compositor.xml"
    pairs = [
        (OUTPUT_ALIASES.get(path.stem, path.stem.replace("-", "_")),
         "#" + path.relative_to(ENGINE).as_posix())
        for path in vendor
    ]
    return [*pairs, ("godot_embedding_compositor", local.name)]


def expected_outputs(pairs):
    return [f"{OUTPUT_DIR}/{name}.gen.{suffix}" for name, _ in pairs for _, suffix in MODES]


class NativeWaylandInputsTest(unittest.TestCase):
    def test_manifest_matches_authored_xml_and_consumer_headers(self):
        declared = json.loads((PLATFORMS / "wayland-protocols.json").read_text(encoding="utf-8"))
        expected = authored_pairs()
        self.assertEqual(len(expected), 28)
        self.assertCountEqual([tuple(pair) for pair in declared], expected)
        for _, source in expected:
            relative = source[1:] if source.startswith("#") else f"{WAYLAND}/{source}"
            self.assertTrue((ENGINE / relative).is_file(), relative)

        consumer = (ENGINE / WAYLAND / "wayland_embedder.h").read_text(encoding="utf-8")
        headers = set(re.findall(r'^#include "protocol/([\w-]+\.gen\.h)"', consumer, re.MULTILINE))
        self.assertSetEqual(headers, {f"{name}.gen.h" for name, _ in expected})

    def test_generator_declares_client_headers_and_private_c_units(self):
        source = (PLATFORMS / "wayland.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        loops = [node for node in ast.walk(tree) if isinstance(node, ast.For)]
        protocol_loop, = (loop for loop in loops if ast.unparse(loop.target) == "(name, source)")
        mode_loop, = (loop for loop in protocol_loop.body if isinstance(loop, ast.For)
                       and ast.unparse(loop.target) == "(mode, suffix)")
        self.assertEqual(ast.literal_eval(mode_loop.iter), MODES)
        self.assertIn("Path(__file__).with_name('wayland-protocols.json')", ast.unparse(protocol_loop.iter))
        self.assertIn(f"a.generated / '{OUTPUT_DIR}'", ast.unparse(tree))
        self.assertIn("[scanner, '-c', mode, str(src), str(raw)]", ast.unparse(mode_loop))
        self.assertIn("protocol / (name + '.gen.' + suffix)", ast.unparse(mode_loop))

    def test_linux_profile_routes_c_to_sources_and_h_to_generated_headers(self):
        spec = (PLATFORMS / "spec.lua").read_text(encoding="utf-8")
        wayland = spec.split("if opts.wayland ~= false then", 1)[1].split('elseif plat == "windows"', 1)[0]
        self.assertIn('s.wayland_manifest = path.join(tools, "wayland-protocols.json")', wayland)
        self.assertIn(f'table.insert(s.includedirs, path.join(generated, "{OUTPUT_DIR}"))', wayland)
        self.assertIn(
            f'table.insert(s.generated_sources, path.join(generated, "{OUTPUT_DIR}", pair[1] .. ".gen.c"))',
            wayland,
        )
        self.assertIn('pair[2]:sub(1, 1) == "#" and path.join(input_root, pair[2]:sub(2))', wayland)
        self.assertIn(f'or path.join(input_root, "{WAYLAND}", pair[2])', wayland)

        inventory = (ENGINE / "xmake/native_source_manifest.lua").read_text(encoding="utf-8")
        self.assertIn("loadfile(spec.wayland_manifest)", inventory)
        self.assertIn("#protocols == #spec.generated_sources", inventory)
        self.assertIn(f'local stem = "{OUTPUT_DIR}/" .. pair[1] .. ".gen."', inventory)
        self.assertIn('assert(seen[stem .. "c"]', inventory)
        self.assertIn('header(stem .. "h", true)', inventory)

    def test_removed_or_duplicate_protocol_rejected(self):
        expected = authored_pairs()
        for candidate in (expected[1:], [*expected[:-1], expected[0]]):
            with self.subTest(count=len(candidate)), self.assertRaises(AssertionError):
                self.assertCountEqual(candidate, expected)

    def test_missing_or_duplicate_generated_output_rejected(self):
        outputs = expected_outputs(authored_pairs())
        self.assertEqual(len(set(outputs)), 56)
        cases = {
            "missing header": outputs[1:],
            "missing C unit": [outputs[0], *outputs[2:]],
            "duplicate replacing missing C unit": [outputs[0], *outputs[:-1]],
            "unexpected scanner direction": [*outputs[:-1], outputs[-1].replace(".gen.c", ".server.gen.c")],
        }
        for label, candidate in cases.items():
            with self.subTest(label=label), self.assertRaises(AssertionError):
                self.assertCountEqual(candidate, outputs)


if __name__ == "__main__":
    unittest.main()
