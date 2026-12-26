"""Join the committed shadow probe registration to the pure region metric."""

from dataclasses import replace
import unittest

from shadow_metrics import Phase, compare_shadow
from test_shadow_scene import SCENE, scene_sections


def pixel_centres(left, top, right, bottom):
    """Integer addresses in row-major order; each address denotes its centre."""
    return tuple((u, v) for v in range(top, bottom) for u in range(left, right))


SHADOW = pixel_centres(208, 132, 248, 156)
LIT = pixel_centres(208, 204, 248, 228)
PROBES = (SHADOW, LIT)


def analytic_phase(shadows_enabled):
    """Use ideal mask membership with illustrative floats, not rendered values."""
    def luminance(region):
        return tuple(
            0.40 if shadows_enabled and 144 <= u < 288 and 120 <= v < 168 else 0.72
            for u, v in region
        )

    return Phase(luminance(SHADOW), luminance(LIT), (0.55,) * len(SHADOW), (0.55,) * len(LIT))


def compare_registered(off, on, repeat, registrations):
    """Fixture-only check for the exact ordered pixel addresses of each phase."""
    if registrations != (PROBES, PROBES, PROBES):
        raise ValueError("expected authored receiver probes in all three phases")
    return compare_shadow(on=on, off=off, repeat=repeat, repeat_is_on=False)


class ShadowControlTests(unittest.TestCase):
    def setUp(self):
        self.off = analytic_phase(False)
        self.on = analytic_phase(True)
        self.registrations = (PROBES, PROBES, PROBES)

    def test_off_on_off_on_exact_probes_retains_materials(self):
        source = SCENE.read_text(encoding="utf-8")
        self.assertEqual(source.count("shadow_enabled = true"), 1)
        off_source = source.replace("shadow_enabled = true", "shadow_enabled = false", 1)
        on_state = scene_sections(source)
        off_state = scene_sections(off_source)
        differences = [name for name in on_state if off_state[name] != on_state[name]]
        self.assertEqual(differences, ["KeyLight"])
        self.assertEqual(
            off_state["KeyLight"][1], dict(on_state["KeyLight"][1], shadow_enabled="false")
        )
        for mesh, material, color in (
            ("PlaneMesh_receiver", "StandardMaterial3D_receiver", "Color(0.65, 0.65, 0.65, 1)"),
            ("BoxMesh_caster", "StandardMaterial3D_caster", "Color(0.24, 0.38, 0.55, 1)"),
        ):
            self.assertEqual(on_state[mesh][1]["material"], f'SubResource("{material}")')
            self.assertEqual(on_state[material][1]["albedo_color"], color)

        self.assertEqual((len(SHADOW), len(LIT)), (960, 960))
        result = compare_registered(self.off, self.on, self.off, self.registrations)
        self.assertEqual(result.failures, ())
        self.assertAlmostEqual(result.contrast, 0.32)
        self.assertEqual((result.contrast_fraction, result.repeat_delta, result.lit_delta, result.depth_delta),
                         (1.0, 0.0, 0.0, 0.0))

    def test_noisy_off_repeat_rejected_even_with_positive_contrast(self):
        repeat = replace(self.off, shadow=(0.68,) + self.off.shadow[1:])
        result = compare_registered(self.off, self.on, repeat, self.registrations)
        self.assertAlmostEqual(result.contrast, 0.32)
        self.assertAlmostEqual(result.repeat_delta, 0.04)
        self.assertEqual(result.failures, ("repeated shadow region",))

    def test_unrelated_caster_pixels_cannot_supply_receiver_contrast(self):
        # A 40x24 rectangle of the camera-visible box can carry identical
        # numeric contrast; the scalar metric cannot see its pixel addresses.
        caster_pixels = pixel_centres(96, 132, 136, 156)
        self.assertEqual(len(caster_pixels), len(SHADOW))
        self.assertTrue(set(caster_pixels).isdisjoint(SHADOW))
        result = compare_shadow(on=self.on, off=self.off, repeat=self.off, repeat_is_on=False)
        self.assertEqual(result.failures, ())
        with self.assertRaisesRegex(ValueError, "expected authored receiver probes"):
            compare_registered(self.off, self.on, self.off, ((caster_pixels, LIT),) * 3)

    def test_foreground_depth_change_fails_with_same_contrast(self):
        occluded = replace(self.on, shadow_depth=(0.45,) * len(SHADOW))
        result = compare_registered(self.off, occluded, self.off, self.registrations)
        self.assertAlmostEqual(result.contrast, 0.32)
        self.assertAlmostEqual(result.depth_delta, 0.10)
        self.assertEqual(result.failures, ("depth control",))


if __name__ == "__main__":
    unittest.main()
