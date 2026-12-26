"""Check the authored directional shadow scene without launching Godot."""

import csv
import math
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[3]
SCENE = ROOT / "egp-validation/tests/rendering/forward_shadow.tscn"
TABLE = ROOT / "egp-validation/tests/continuity/shadow-cases.tsv"
IDENTITY = (1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)
WIDTH, HEIGHT = 384, 288


def transform(properties):
    value = properties.get("transform")
    if value is None:
        return IDENTITY
    return tuple(map(float, value.removeprefix("Transform3D(").removesuffix(")").split(",")))


def scene_sections(source):
    sections = {}
    current = {}
    for line in source.splitlines():
        if line.startswith("["):
            current = {}
            identifier = re.search(r'(?:^\[node name|\bid)="([^"]+)"', line)
            if identifier:
                sections[identifier[1]] = (
                    re.search(r'\btype="([^"]+)"', line)[1],
                    current,
                )
        elif " = " in line:
            key, value = line.split(" = ", 1)
            current[key] = value
    return sections


class ShadowSceneTests(unittest.TestCase):
    def setUp(self):
        self.source = SCENE.read_text(encoding="utf-8")

    def verify_scene(self, source):
        sections = scene_sections(source)

        def props(name, node_type):
            actual_type, properties = sections[name]
            self.assertEqual(actual_type, node_type, name)
            return properties

        camera = props("Camera", "Camera3D")
        light = props("KeyLight", "DirectionalLight3D")
        caster = props("Caster", "MeshInstance3D")
        receiver = props("Receiver", "MeshInstance3D")
        self.assertEqual(camera["current"], "true")
        self.assertEqual((camera["projection"], camera["keep_aspect"]), ("1", "1"))
        self.assertEqual(transform(camera)[:9], (1, 0, 0, 0, 0, -1, 0, 1, 0))
        self.assertEqual(light.get("visible", "true"), "true", "light visibility")
        self.assertGreater(float(light["light_energy"]), 0, "light energy")
        self.assertEqual(light.get("shadow_enabled"), "true", "shadow enable")
        self.assertEqual(caster.get("visible", "true"), "true", "caster visibility")
        self.assertEqual(caster.get("cast_shadow"), "1", "caster shadow mode")
        self.assertEqual(receiver.get("visible", "true"), "true", "receiver visibility")
        self.assertEqual(receiver.get("cast_shadow"), "0", "receiver shadow mode")
        self.assertEqual(transform(caster)[:9], IDENTITY[:9])
        self.assertEqual(transform(receiver)[:9], IDENTITY[:9])

        def mesh_size(node, mesh_type, vector_type):
            mesh_id = re.fullmatch(r'SubResource\("([^"]+)"\)', node["mesh"])[1]
            mesh = props(mesh_id, mesh_type)
            return tuple(map(float, mesh["size"].removeprefix(vector_type + "(").removesuffix(")").split(",")))

        plane_width, plane_depth = mesh_size(receiver, "PlaneMesh", "Vector2")
        box_size = mesh_size(caster, "BoxMesh", "Vector3")
        box_center = transform(caster)[9:]
        lo = tuple(center - size / 2 for center, size in zip(box_center, box_size))
        hi = tuple(center + size / 2 for center, size in zip(box_center, box_size))
        camera_x, camera_y, camera_z = transform(camera)[9:]
        plane_x, plane_y, plane_z = transform(receiver)[9:]
        self.assertAlmostEqual(lo[1], plane_y, msg="caster meets the ground")

        near, far = float(camera["near"]), float(camera["far"])
        self.assertLess(near, camera_y - hi[1], "caster within near plane")
        self.assertLess(camera_y - plane_y, far, "receiver within far plane")
        scale = float(camera["size"]) / HEIGHT
        self.assertGreaterEqual(plane_width / 2, abs(plane_x - camera_x) + WIDTH * scale / 2, "receiver fills view X")
        self.assertGreaterEqual(plane_depth / 2, abs(plane_z - camera_z) + HEIGHT * scale / 2, "receiver fills view Z")
        self.assertLess(abs(box_center[0] - camera_x) + box_size[0] / 2, WIDTH * scale / 2, "caster in view X")
        self.assertLess(abs(box_center[2] - camera_z) + box_size[2] / 2, HEIGHT * scale / 2, "caster in view Z")

        # Godot's light propagates opposite local +Z. Trace receiver rays back
        # toward the light at the first X intersection with the caster.
        light_axis = transform(light)[6:9]
        self.assertAlmostEqual(math.hypot(*light_axis), 1)
        self.assertGreater(light_axis[1], 0)
        slope = -light_axis[0] / light_axis[1]
        self.assertAlmostEqual(slope, 2)
        self.assertAlmostEqual(light_axis[2], 0)
        for rows, expected in ((range(132, 156), 960), (range(204, 228), 0)):
            visible = hits = 0
            for row in rows:
                z = camera_z + (row + 0.5 - HEIGHT / 2) * scale
                for column in range(208, 248):
                    x = camera_x + (column + 0.5 - WIDTH / 2) * scale
                    inside_z = lo[2] <= z <= hi[2]
                    visible += not (inside_z and lo[0] <= x <= hi[0])
                    enter_y = plane_y + (x - hi[0]) / slope
                    exit_y = plane_y + (x - lo[0]) / slope
                    hits += inside_z and max(enter_y, lo[1], plane_y) <= min(exit_y, hi[1])
            self.assertEqual(visible, 960, "unoccluded receiver pixels")
            self.assertEqual(hits, expected, "reverse light-ray hits")

    def test_reference_geometry_and_probe_coverage(self):
        self.verify_scene(self.source)

    def test_rejects_disabled_or_displaced_inputs(self):
        mutations = (
            ("shadow_enabled = true", "shadow_enabled = false", "shadow enable"),
            ("light_energy = 1.0", "light_energy = 0.0", "light energy"),
            ("light_energy = 1.0", "visible = false\nlight_energy = 1.0", "light visibility"),
            ("cast_shadow = 1", "cast_shadow = 0", "caster shadow mode"),
            ("-1.5, 0.75, 0)", "-6, 0.75, 0)", "caster in view X"),
            ("Vector2(10, 8)", "Vector2(4, 8)", "receiver fills view X"),
        )
        for original, replacement, reason in mutations:
            with self.subTest(reason=reason):
                self.assertEqual(self.source.count(original), 1)
                with self.assertRaisesRegex(AssertionError, reason):
                    self.verify_scene(self.source.replace(original, replacement, 1))

    def test_signal_recovery_and_smoke_input_paths(self):
        with TABLE.open(encoding="utf-8-sig", newline="") as stream:
            cases = {row["case_id"]: row for row in csv.DictReader(stream, delimiter="\t")}
        for case_id, project_dir in (("S0-SH01", "egp-project"), ("S0-SH02", "egp-validation/vulkan-core")):
            with self.subTest(case=case_id):
                paths = {entry.split("=", 1)[0] for entry in cases[case_id]["inputs"].split("|")}
                project = f"{project_dir}/project.godot"
                self.assertIn(project, paths)
                for path in paths:
                    self.assertTrue(path.startswith(project_dir + "/") and (ROOT / path).is_file(), path)
                config = (ROOT / project).read_text(encoding="utf-8")
                scene_path = re.search(r'^run/main_scene="res://([^"]+)"', config, re.MULTILINE)[1]
                self.assertIn(f"{project_dir}/{scene_path}", paths)


if __name__ == "__main__":
    unittest.main()
