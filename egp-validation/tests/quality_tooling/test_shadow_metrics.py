"""Synthetic reference checks for the shadow-region metric."""

from dataclasses import replace
import unittest

from shadow_metrics import Limits, Phase, compare_shadow


class ShadowMetricsTests(unittest.TestCase):
    def setUp(self):
        self.on = Phase([0.30] * 9, [0.65] * 9, [0.50] * 9, [0.50] * 9)
        self.off = replace(self.on, shadow=[0.62] * 9)

    def test_both_repeat_orders(self):
        for repeat_is_on in (True, False):
            with self.subTest(repeat_is_on=repeat_is_on):
                repeat = replace(self.on, shadow=[0.31] * 9) if repeat_is_on else self.off
                result = compare_shadow(on=self.on, off=self.off, repeat=repeat, repeat_is_on=repeat_is_on)
                self.assertEqual(result.failures, ())
                self.assertAlmostEqual(result.contrast, 0.31 if repeat_is_on else 0.32)
                self.assertEqual(result.contrast_fraction, 1.0)

    def test_flat_reversed_and_sparse_signals_fail(self):
        for shadow in ([0.30] * 9, [0.10] * 9, [0.62] * 5 + [0.30] * 4):
            off = replace(self.off, shadow=shadow)
            self.assertEqual(
                compare_shadow(on=self.on, off=off, repeat=self.on, repeat_is_on=True).failures,
                ("shadow contrast",),
            )

    def test_repeat_noise_can_exceed_contrast(self):
        off = replace(self.off, shadow=[0.37] * 9)
        repeat = replace(self.on, shadow=[0.26] * 8 + [0.21])
        result = compare_shadow(
            on=self.on, off=off, repeat=repeat, repeat_is_on=True,
            limits=Limits(maximum_color_delta=0.1),
        )
        self.assertEqual(result.failures, ("shadow contrast",))

    def test_repeat_lit_and_both_depth_controls(self):
        for change, failure in (
            ({"shadow": [0.35] * 9}, "repeated shadow region"),
            ({"lit": [0.65] * 8 + [0.68]}, "lit control"),
            ({"shadow_depth": [0.50] * 8 + [0.51]}, "depth control"),
            ({"lit_depth": [0.50] * 8 + [0.51]}, "depth control"),
        ):
            with self.subTest(change=change):
                repeat = replace(self.on, **change)
                self.assertEqual(
                    compare_shadow(on=self.on, off=self.off, repeat=repeat, repeat_is_on=True).failures,
                    (failure,),
                )

    def test_invalid_samples_and_lengths(self):
        for change in (
            {"shadow": []}, {"lit": [0.5] * 8}, {"lit_depth": [0.5] * 10},
            {"shadow": [float("nan")] * 9}, {"lit": [float("inf")] * 9},
            {"shadow_depth": [-0.001] * 9}, {"lit": [1.001] * 9},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare_shadow(on=self.on, off=replace(self.off, **change), repeat=self.on, repeat_is_on=True)

    def test_invalid_limits(self):
        for limits in (Limits(minimum_pixels=0), Limits(minimum_contrast=0), Limits(minimum_contrast_fraction=1.1)):
            with self.subTest(limits=limits), self.assertRaises(ValueError):
                compare_shadow(on=self.on, off=self.off, repeat=self.on, repeat_is_on=True, limits=limits)


if __name__ == "__main__":
    unittest.main()
