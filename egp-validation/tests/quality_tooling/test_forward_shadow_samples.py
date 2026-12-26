"""Source and analytic checks for the uncompiled Forward+ sample binder."""

import re
import unittest

from shadow_observations import EXTENT, LIT_PIXELS, SHADOW_PIXELS, FrameRef, ProbeRegion
from shadow_observations import ShadowObservation, compare_observations
from test_forward_shadow_phases import compact
from test_shadow_controls import LIT, SHADOW, pixel_centres
from test_shadow_scene import SCENE
from test_world_driver_contracts import without_comments


SAMPLER = SCENE.with_name("ForwardShadowSamples.cs")


def srgb_to_linear(channel):
    """Independent analytic model of the required 8-bit sRGB inverse transfer."""
    normalized = channel / 255
    return normalized / 12.92 if normalized <= 0.04045 else ((normalized + 0.055) / 1.055) ** 2.4


def linear_luminance(red, green, blue):
    return 0.2126 * srgb_to_linear(red) + 0.7152 * srgb_to_linear(green) + 0.0722 * srgb_to_linear(blue)


class ForwardShadowSamplesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = without_comments(SAMPLER.read_text(encoding="utf-8"))
        cls.code = compact(cls.source)

    def expect_order(self, *fragments):
        cursor = 0
        for fragment in fragments:
            expected = compact(fragment)
            index = self.code.find(expected, cursor)
            self.assertNotEqual(index, -1, fragment)
            cursor = index + len(expected)

    def test_source_probe_bounds_match_authored_row_major_regions(self):
        values = {key: int(value) for key, value in re.findall(r"private const int (\w+)\s*=\s*(\d+);", self.source)}
        self.assertEqual((values["Width"], values["Height"]), EXTENT)
        self.assertEqual(values["Channels"], 4)
        self.assertEqual((values["ProbeWidth"], values["ProbeHeight"]), (40, 24))
        bounds = re.findall(
            r'CollectRegion\(color\.Rgba8, depth\.(Shadow|Lit),\s*(\d+),\s*(\d+),\s*"\w+"\)', self.source
        )
        self.assertEqual(bounds, [("Shadow", "208", "132"), ("Lit", "208", "204")])
        for (_, x, y), reference, typed in zip(bounds, (SHADOW, LIT), (SHADOW_PIXELS, LIT_PIXELS), strict=True):
            x, y = int(x), int(y)
            actual = pixel_centres(x, y, x + values["ProbeWidth"], y + values["ProbeHeight"])
            self.assertEqual(len(actual), 960)
            self.assertEqual(actual, reference)
            self.assertEqual(actual, typed)
            self.assertTrue(all(0 <= col < values["Width"] and 0 <= row < values["Height"] for col, row in actual))
        self.expect_order(
            "for (int row = 0; row < ProbeHeight; row++) {",
            "for (int column = 0; column < ProbeWidth; column++) {",
            "int x = left + column; int y = top + row;",
            "int index = row * ProbeWidth + column;",
            "ReceiverDepth measured = depth[index];",
            "int offset = (y * Width + x) * Channels;",
            "samples[index] = new Sample(x, y, luminance, measured.NormalizedDepth, measured.IsReceiver);",
        )

    def test_encoding_extent_frame_and_phase_guards_precede_sampling(self):
        self.expect_order(
            "ForwardShadowPhases.Observation color, ColorEncoding encoding, DepthReadback depth",
            "ArgumentNullException.ThrowIfNull(color);",
            "ArgumentNullException.ThrowIfNull(depth);",
            "if (encoding != ColorEncoding.TopLeftSrgbRgba8) throw",
            "if (color.ViewportSize.X != Width || color.ViewportSize.Y != Height || "
            "color.ReadbackSize.X != Width || color.ReadbackSize.Y != Height || "
            "depth.Width != Width || depth.Height != Height) throw",
            "if (color.FrameIndex < 0 || color.FrameIndex != depth.FrameIndex) throw",
            'if ((color.Phase, color.ShadowEnabled) is not (("off", false) or ("on", true) or ("restored", false))) throw',
            "if (color.Rgba8 is null || color.Rgba8.Length != Width * Height * Channels) throw",
            "return new PhaseSamples(color.Phase, color.ShadowEnabled, color.FrameIndex, Width, Height, encoding,",
            "CollectRegion(color.Rgba8, depth.Shadow",
            "CollectRegion(color.Rgba8, depth.Lit",
        )

    def test_receiver_and_depth_guards_do_not_fill_or_clamp_samples(self):
        self.expect_order(
            "int count = ProbeWidth * ProbeHeight;",
            "if (depth is null || depth.Count != count) throw",
            "ReceiverDepth measured = depth[index];",
            "if (measured.X != x || measured.Y != y || !measured.IsReceiver) throw",
            "if (!double.IsFinite(measured.NormalizedDepth) || measured.NormalizedDepth < 0 || "
            "measured.NormalizedDepth > 1) throw",
            "if (rgba[offset + 3] != byte.MaxValue) throw",
            "samples[index] = new Sample(x, y, luminance, measured.NormalizedDepth, measured.IsReceiver);",
            "return Array.AsReadOnly(samples);",
        )

    def test_source_decodes_rgb_before_linear_luminance_and_models_both_branches(self):
        self.expect_order(
            "double luminance = 0.2126 * SrgbToLinear(rgba[offset]) "
            "+ 0.7152 * SrgbToLinear(rgba[offset + 1]) + 0.0722 * SrgbToLinear(rgba[offset + 2]);",
            "private static double SrgbToLinear(byte channel) {",
            "double value = channel / 255.0;",
            "return value <= 0.04045 ? value / 12.92 : Math.Pow((value + 0.055) / 1.055, 2.4);",
        )
        for channel, expected in (
            (0, 0.0), (10, 0.003035269835488375), (11, 0.003346535763899161),
            (128, 0.21586050011389926), (255, 1.0),
        ):
            with self.subTest(channel=channel):
                self.assertAlmostEqual(srgb_to_linear(channel), expected, places=14)
        for rgb, expected in (((255, 0, 0), 0.2126), ((0, 255, 0), 0.7152), ((0, 0, 255), 0.0722)):
            with self.subTest(rgb=rgb):
                self.assertAlmostEqual(linear_luminance(*rgb), expected, places=14)

    def test_analytic_decoded_samples_satisfy_unchanged_python_metric(self):
        def region(pixels, gray):
            count = len(pixels)
            return ProbeRegion(pixels, (linear_luminance(gray, gray, gray),) * count,
                               (0.55,) * count, (True,) * count)

        def phase(name, index, enabled, shadow_gray):
            return ShadowObservation(name, FrameRef("synthetic-srgb-model", index), EXTENT, EXTENT, enabled,
                                     region(SHADOW, shadow_gray), region(LIT, 224))

        result = compare_observations(
            phase("off", 1, False, 224), phase("on", 2, True, 160), phase("restored", 3, False, 224)
        ).metrics
        self.assertEqual(result.failures, ())
        self.assertAlmostEqual(result.contrast, 0.39387161003994803)
        self.assertEqual((result.contrast_fraction, result.repeat_delta, result.lit_delta, result.depth_delta),
                         (1.0, 0.0, 0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
