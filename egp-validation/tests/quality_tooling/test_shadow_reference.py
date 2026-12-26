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


def rectangle(left, top, right, bottom):
    return {(u, v) for v in range(top, bottom) for u in range(left, right)}


class ShadowReferenceTests(unittest.TestCase):
    def setUp(self):
        self.sections = scene_sections(SCENE.read_text(encoding="utf-8"))
        camera = self.properties("Camera", "Camera3D")
        self.assertEqual((camera["projection"], camera["keep_aspect"], camera["current"]), ("1", "1", "true"))
        view = vector(camera["transform"], "Transform3D")
        self.assertEqual(view[:9], (1, 0, 0, 0, 0, -1, 0, 1, 0))
        self.camera_x, self.camera_y, self.camera_z = view[9:]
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
        self.light_axis = vector(light["transform"], "Transform3D")[6:9]
        self.assertGreater(self.light_axis[1], 0)
        self.assertEqual(self.light_axis[2], 0)
        self.slope = -self.light_axis[0] / self.light_axis[1]
        self.assertGreater(self.slope, 0)

    def properties(self, name, node_type):
        actual_type, properties = self.sections[name]
        self.assertEqual(actual_type, node_type, name)
        return properties

    def mesh_size(self, node, node_type, constructor):
        resource = node["mesh"].removeprefix('SubResource("').removesuffix('")')
        return vector(self.properties(resource, node_type)["size"], constructor)

    def test_projection_and_incident_light(self):
        self.assertEqual(self.scale, F(1, 48))
        self.assertEqual((self.camera_x, self.camera_y, self.camera_z), (0, 8, 0))
        self.assertEqual((WIDTH * self.scale, HEIGHT * self.scale), (8, 6))
        self.assertGreaterEqual(self.plane_width, WIDTH * self.scale)
        self.assertGreaterEqual(self.plane_depth, HEIGHT * self.scale)
        self.assertLess(self.near, self.camera_y - self.high[1])
        self.assertLess(self.camera_y, self.far)
        self.assertEqual(self.low, (-2, 0, F(-1, 2)))
        self.assertEqual(self.high, (-1, F(3, 2), F(1, 2)))
        self.assertEqual(self.slope, 2)
        cosine = float(self.light_axis[1]) / math.hypot(*self.light_axis)
        self.assertAlmostEqual(cosine, 1 / math.sqrt(5))

    def test_full_visible_receiver_mask(self):
        # Pixel-centre X/Z mapping. The camera ray holds X/Z constant, while
        # the ray toward the light has X = x - slope*y and constant Z.
        def centre(index, extent, origin):
            return origin + F(2 * index + 1 - extent, 2) * self.scale

        columns = [centre(u, WIDTH, self.camera_x) for u in range(WIDTH)]
        rows = [centre(v, HEIGHT, self.camera_z) for v in range(HEIGHT)]
        caster_columns = [u for u, x in enumerate(columns) if self.low[0] <= x <= self.high[0]]
        light_hit_columns = [
            u for u, x in enumerate(columns)
            if max(0, self.low[1], (x - self.high[0]) / self.slope)
            <= min(self.high[1], (x - self.low[0]) / self.slope)
        ]
        hit_rows = [v for v, z in enumerate(rows) if self.low[2] <= z <= self.high[2]]
        caster = {(u, v) for u in caster_columns for v in hit_rows}
        footprint = {(u, v) for u in light_hit_columns for v in hit_rows}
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
