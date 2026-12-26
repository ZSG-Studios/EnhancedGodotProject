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


def basis_axes(matrix):
    # VariantParser passes the nine serialized values to the scalar Basis
    # constructor, which stores rows. Godot obtains each world axis by column.
    return tuple(matrix[column:9:3] for column in range(3))


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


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


        root = props("ForwardShadow", "Node3D")
        self.assertEqual(transform(root), IDENTITY, "shadow fixture root transform")
        for node in ("Camera", "KeyLight", "Caster", "Receiver"):
            self.assertRegex(source, rf'(?m)^\[node name="{node}"[^\n]* parent="\."\]$',
                             f"{node} must be a direct child of the fixture root")
        camera = props("Camera", "Camera3D")
        light = props("KeyLight", "DirectionalLight3D")
        caster = props("Caster", "MeshInstance3D")
        receiver = props("Receiver", "MeshInstance3D")
        self.assertEqual(camera["current"], "true")
        self.assertEqual((camera["projection"], camera["keep_aspect"]), ("1", "1"))
        camera_transform = transform(camera)
        right, up, back = basis_axes(camera_transform)
        forward = tuple(-value for value in back)
        self.assertEqual(forward, (0, -1, 0), "camera forward must point down")
        self.assertEqual((right, up), ((1, 0, 0), (0, 0, -1)), "camera right and up axes")
        for setting in ("h_offset", "v_offset"):
            self.assertEqual(float(camera.get(setting, 0)), 0, f"camera {setting}")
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
            self.assertEqual(mesh.get("flip_faces", "false"), "false", f"{mesh_type} front faces")
            if mesh_type == "PlaneMesh":
                self.assertEqual(mesh.get("orientation", "1"), "1", "receiver must face +Y")
                self.assertEqual(mesh.get("center_offset", "Vector3(0, 0, 0)"),
                                 "Vector3(0, 0, 0)", "receiver mesh center")
            return tuple(map(float, mesh["size"].removeprefix(vector_type + "(").removesuffix(")").split(",")))

        plane_width, plane_depth = mesh_size(receiver, "PlaneMesh", "Vector2")
        box_size = mesh_size(caster, "BoxMesh", "Vector3")
        box_center = transform(caster)[9:]
        lo = tuple(center - size / 2 for center, size in zip(box_center, box_size))
        hi = tuple(center + size / 2 for center, size in zip(box_center, box_size))
        camera_origin = camera_transform[9:]
        camera_x, _, camera_z = camera_origin
        plane_x, plane_y, plane_z = transform(receiver)[9:]
        self.assertAlmostEqual(lo[1], plane_y, msg="caster meets the ground")

        near, far = float(camera["near"]), float(camera["far"])
        plane_depth_from_camera = (plane_y - camera_origin[1]) / forward[1]
        caster_top = (box_center[0], hi[1], box_center[2])
        caster_near_depth = dot(tuple(value - origin for value, origin in zip(caster_top, camera_origin)), forward)
        self.assertLess(near, caster_near_depth, "caster within near plane")
        self.assertGreater(plane_depth_from_camera, near, "receiver in front of camera")
        self.assertLess(plane_depth_from_camera, far, "receiver within far plane")
        scale = float(camera["size"]) / HEIGHT
        self.assertGreaterEqual(plane_width / 2, abs(plane_x - camera_x) + WIDTH * scale / 2, "receiver fills view X")
        self.assertGreaterEqual(plane_depth / 2, abs(plane_z - camera_z) + HEIGHT * scale / 2, "receiver fills view Z")
        self.assertLess(abs(box_center[0] - camera_x) + box_size[0] / 2, WIDTH * scale / 2, "caster in view X")
        self.assertLess(abs(box_center[2] - camera_z) + box_size[2] / 2, HEIGHT * scale / 2, "caster in view Z")

        # Godot's light propagates opposite local +Z. Trace receiver rays back
        # toward the light at the first X intersection with the caster.
        _, _, toward_light = basis_axes(transform(light))
        for actual, expected in zip(toward_light, (-2 / math.sqrt(5), 1 / math.sqrt(5), 0)):
            self.assertAlmostEqual(actual, expected, msg="light +Z must point up and toward -X")
        slope = -toward_light[0] / toward_light[1]
        ground = tuple(origin + plane_depth_from_camera * direction for origin, direction in zip(camera_origin, forward))
        for rows, expected in ((range(132, 156), 960), (range(204, 228), 0)):
            visible = hits = 0
            for row in rows:
                vertical = (HEIGHT / 2 - row - 0.5) * scale
                for column in range(208, 248):
                    horizontal = (column + 0.5 - WIDTH / 2) * scale
                    x, _, z = tuple(
                        center + horizontal * across + vertical * above
                        for center, across, above in zip(ground, right, up)
                    )
                    inside_z = lo[2] <= z <= hi[2]
                    visible += not (inside_z and lo[0] <= x <= hi[0])
                    enter_y = plane_y + (x - hi[0]) / slope
                    exit_y = plane_y + (x - lo[0]) / slope
                    hits += inside_z and max(enter_y, lo[1], plane_y) <= min(exit_y, hi[1])
            self.assertEqual(visible, 960, "unoccluded receiver pixels")
            self.assertEqual(hits, expected, "reverse light-ray hits")

    def test_reference_geometry_and_probe_coverage(self):
        self.verify_scene(self.source)

    def test_original_inverted_bases_are_rejected_independently_and_together(self):
        original = {
            "Camera": "1, 0, 0, 0, 0, -1, 0, 1, 0",
            "KeyLight": "0.4472136, 0.8944272, 0, 0, 0, -1, -0.8944272, 0.4472136, 0",
        }
        scene = scene_sections(self.source)
        for names, reason in (
            (("Camera",), "camera forward"),
            (("KeyLight",), r"light \+Z"),
            (("Camera", "KeyLight"), "camera forward"),
        ):
            with self.subTest(nodes=names):
                mutated = self.source
                for name in names:
                    value = scene[name][1]["transform"]
                    origin = value.removesuffix(")").split(",")[-3:]
                    self.assertEqual(mutated.count(value), 1, name)
                    mutated = mutated.replace(
                        value, f"Transform3D({original[name]},{','.join(origin)})", 1
                    )
                self.assertNotEqual(mutated, self.source)
                with self.assertRaisesRegex(AssertionError, reason):
                    self.verify_scene(mutated)

    def test_rejects_disabled_or_displaced_inputs(self):
        mutations = (
            ("shadow_enabled = true", "shadow_enabled = false", "shadow enable"),
            ("light_energy = 1.0", "light_energy = 0.0", "light energy"),
            ("light_energy = 1.0", "visible = false\nlight_energy = 1.0", "light visibility"),
            ("cast_shadow = 1", "cast_shadow = 0", "caster shadow mode"),
            ("-1.5, 0.75, 0)", "-6, 0.75, 0)", "caster in view X"),
            ("Vector2(10, 8)", "Vector2(4, 8)", "receiver fills view X"),
            ('[node name="ForwardShadow" type="Node3D"]',
             '[node name="ForwardShadow" type="Node3D"]\n'
             'transform = Transform3D(1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1, 0)', "fixture root transform"),
            ("size = Vector2(10, 8)", "orientation = 2\nsize = Vector2(10, 8)", "receiver must face"),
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
