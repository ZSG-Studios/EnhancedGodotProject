"""Ideal pixel-centre masks for the committed Forward+ directional-shadow scene."""

from fractions import Fraction as F
import math
import unittest

from test_shadow_scene import SCENE, HEIGHT, WIDTH, scene_sections


def vector(text, constructor):
    prefix = constructor + "("
    if not text.startswith(prefix) or not text.endswith(")"):
        raise ValueError(f"expected {constructor}: {text}")
    return tuple(F(component) for component in text[len(prefix):-1].split(","))


def axes(transform):
    # Transform3D stores rows in text. Local +X, +Y and +Z are columns.
    return tuple(transform[i:9:3] for i in range(3))


def rectangle(left, top, right, bottom):
    return {(u, v) for v in range(top, bottom) for u in range(left, right)}


class ShadowReferenceTests(unittest.TestCase):
    def setUp(self):
        self.sections = scene_sections(SCENE.read_text(encoding="utf-8"))
        camera = self.properties("Camera", "Camera3D")
        self.assertEqual((camera["projection"], camera["keep_aspect"], camera["current"]), ("1", "1", "true"))
        self.view = vector(camera["transform"], "Transform3D")
        self.scale = F(camera["size"]) / HEIGHT
        self.near, self.far = F(camera["near"]), F(camera["far"])

        receiver = self.properties("Receiver", "MeshInstance3D")
        self.assertEqual(receiver["cast_shadow"], "0")
        self.assertNotIn("transform", receiver)
        self.plane_width, self.plane_depth = self.mesh_size(receiver, "PlaneMesh", "Vector2")
        caster = self.properties("Caster", "MeshInstance3D")
        self.assertEqual(caster["cast_shadow"], "1")
        box = vector(caster["transform"], "Transform3D")
        self.assertEqual(box[:9], (1, 0, 0, 0, 1, 0, 0, 0, 1))
        sizes = self.mesh_size(caster, "BoxMesh", "Vector3")
        self.low = tuple(position - size / 2 for position, size in zip(box[9:], sizes))
        self.high = tuple(position + size / 2 for position, size in zip(box[9:], sizes))

        light = self.properties("KeyLight", "DirectionalLight3D")
        self.assertEqual((light["shadow_enabled"], light["light_angular_distance"]), ("true", "0.0"))
        self.assertEqual((light["light_bake_mode"], light["directional_shadow_mode"]), ("0", "0"))
        self.assertGreater(F(light["light_energy"]), 0)
        self.light = vector(light["transform"], "Transform3D")

    def properties(self, name, node_type):
        actual_type, properties = self.sections[name]
        self.assertEqual(actual_type, node_type, name)
        return properties

    def mesh_size(self, node, node_type, constructor):
        resource = node["mesh"].removeprefix('SubResource("').removesuffix('")')
        return vector(self.properties(resource, node_type)["size"], constructor)

    def test_projection_and_incident_light(self):
        self.assertEqual((WIDTH, HEIGHT), (384, 288))
        self.assertEqual(self.scale, F(1, 48))
        self.assertEqual(self.view[9:], (0, 8, 0))
        self.assertEqual((WIDTH * self.scale, HEIGHT * self.scale), (8, 6))
        self.assertGreaterEqual(self.plane_width, WIDTH * self.scale)
        self.assertGreaterEqual(self.plane_depth, HEIGHT * self.scale)
        self.assertLess(self.near, self.view[10] - self.high[1])
        self.assertLess(self.view[10], self.far)
        self.assertEqual(self.low, (-2, 0, F(-1, 2)))
        self.assertEqual(self.high, (-1, F(3, 2), F(1, 2)))
        toward = axes(self.light)[2]
        self.assertEqual(-toward[0] / toward[1], 2)
        cosine = float(toward[1]) / math.hypot(*toward)
        self.assertAlmostEqual(cosine, 1 / math.sqrt(5))

    def masks(self, view, light):
        right, up, back = axes(view)
        forward = tuple(-component for component in back)
        cx, cy, cz = view[9:]
        # Only this axis-aligned orthographic fixture admits the separable
        # per-column and per-row intersections below.
        self.assertEqual(right, (1, 0, 0))
        self.assertEqual(up[:2], (0, 0))
        self.assertEqual(abs(up[2]), 1)
        self.assertEqual((forward[0], abs(forward[1]), forward[2]), (0, 1, 0))
        distance = -cy / forward[1]
        if not self.near <= distance <= self.far:
            raise ValueError("receiver outside camera depth range")
        self.assertEqual(up[2], -1)
        self.assertLessEqual(self.near, (self.high[1] - cy) / forward[1])
        self.assertLessEqual((self.low[1] - cy) / forward[1], distance)

        lx, ly, lz = axes(light)[2]
        if ly <= 0:
            raise ValueError("light below receiver horizon")
        self.assertEqual(lz, 0)
        slope = -lx / ly
        self.assertGreater(slope, 0)

        # At each pixel centre P = origin + right*dx + up*dy + forward*distance.
        # Image rows increase downwards. Both rays hold Z constant, and the
        # light ray crosses the box where low.x <= x - slope*y <= high.x.
        columns = [cx + right[0] * F(2 * u + 1 - WIDTH, 2) * self.scale for u in range(WIDTH)]
        rows = [cz + up[2] * F(HEIGHT - 2 * v - 1, 2) * self.scale for v in range(HEIGHT)]
        self.assertLessEqual(max(map(abs, columns)), self.plane_width / 2)
        self.assertLessEqual(max(map(abs, rows)), self.plane_depth / 2)
        caster_columns = [u for u, x in enumerate(columns) if self.low[0] <= x <= self.high[0]]
        light_hit_columns = [
            u for u, x in enumerate(columns)
            if max(0, self.low[1], (x - self.high[0]) / slope)
            <= min(self.high[1], (x - self.low[0]) / slope)
        ]
        hit_rows = [v for v, z in enumerate(rows) if self.low[2] <= z <= self.high[2]]
        caster = {(u, v) for u in caster_columns for v in hit_rows}
        footprint = {(u, v) for u in light_hit_columns for v in hit_rows}
        return caster, footprint

    def test_old_camera_faces_away_with_correct_light(self):
        old_view = (1, 0, 0, 0, 0, -1, 0, 1, 0) + self.view[9:]
        with self.assertRaisesRegex(ValueError, "receiver outside camera depth range"):
            self.masks(old_view, self.light)

    def test_old_light_faces_up_with_correct_camera(self):
        old_light = vector(
            "Transform3D(0.4472136, 0.8944272, 0, 0, 0, -1, -0.8944272, 0.4472136, 0, 0, 0, 0)",
            "Transform3D",
        )
        with self.assertRaisesRegex(ValueError, "light below receiver horizon"):
            self.masks(self.view, old_light)

    def test_full_visible_receiver_mask(self):
        caster, footprint = self.masks(self.view, self.light)
        shadowed_receiver = footprint - caster
        lit_receiver = rectangle(0, 0, WIDTH, HEIGHT) - footprint - caster

        self.assertEqual(caster, rectangle(96, 120, 144, 168))
        self.assertEqual(footprint, rectangle(96, 120, 288, 168))
        self.assertEqual(shadowed_receiver, rectangle(144, 120, 288, 168))
        self.assertEqual((len(caster), len(shadowed_receiver), len(lit_receiver)), (2304, 6912, 101376))
        self.assertLessEqual(rectangle(208, 132, 248, 156), shadowed_receiver)
        self.assertLessEqual(rectangle(208, 204, 248, 228), lit_receiver)


if __name__ == "__main__":
    unittest.main()
