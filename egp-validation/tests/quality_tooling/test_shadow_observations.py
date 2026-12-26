"""Exercise the typed Forward+ observation adapter with synthetic receiver samples."""

from dataclasses import replace
import unittest

from shadow_metrics import Limits, compare_shadow
from shadow_observations import FrameRef, ProbeRegion, ShadowObservation, compare_observations
from test_shadow_controls import LIT, SHADOW, analytic_phase, pixel_centres


def observation(name, frame_index, *, shadow_enabled=False):
    phase = analytic_phase(shadow_enabled)
    return ShadowObservation(
        name=name,
        frame=FrameRef("synthetic-sequence", frame_index),
        internal_extent=(384, 288),
        output_extent=(384, 288),
        shadow_enabled=shadow_enabled,
        shadow=ProbeRegion(SHADOW, phase.shadow, phase.shadow_depth, (True,) * len(SHADOW)),
        lit=ProbeRegion(LIT, phase.lit, phase.lit_depth, (True,) * len(LIT)),
    )


class ShadowObservationTests(unittest.TestCase):
    def setUp(self):
        self.off = observation("off", 10)
        self.on = observation("on", 11, shadow_enabled=True)
        self.restored = observation("restored", 12)

    def test_clean_control_preserves_observations_and_matches_region_metric(self):
        limits = Limits()
        observations = (self.off, self.on, self.restored)
        result = compare_observations(*observations, limits=limits)
        direct = compare_shadow(
            off=analytic_phase(False), on=analytic_phase(True), repeat=analytic_phase(False),
            repeat_is_on=False, limits=limits,
        )
        for supplied, returned in zip(observations, result.observations, strict=True):
            self.assertIs(returned, supplied)
        self.assertIs(result.limits, limits)
        self.assertEqual(result.metrics, direct)
        self.assertEqual(result.metrics.failures, ())
        self.assertAlmostEqual(result.metrics.contrast, 0.32)
        self.assertEqual(
            (result.metrics.contrast_fraction, result.metrics.repeat_delta,
             result.metrics.lit_delta, result.metrics.depth_delta),
            (1.0, 0.0, 0.0, 0.0),
        )

    def test_distinct_captures_can_share_a_frame_index(self):
        on = replace(self.on, frame=FrameRef("synthetic-on", 10))
        restored = replace(self.restored, frame=FrameRef("synthetic-restored", 10))
        result = compare_observations(self.off, on, restored)
        self.assertEqual(result.metrics.failures, ())
        self.assertEqual(tuple(item.frame.frame_index for item in result.observations), (10, 10, 10))

    def test_noise_in_restored_off_phase_is_reported_despite_contrast(self):
        shadow = replace(self.restored.shadow, luminance=(0.68,) + self.restored.shadow.luminance[1:])
        restored = replace(self.restored, shadow=shadow)
        metrics = compare_observations(self.off, self.on, restored).metrics
        self.assertAlmostEqual(metrics.contrast, 0.32)
        self.assertAlmostEqual(metrics.repeat_delta, 0.04)
        self.assertEqual(metrics.failures, ("repeated shadow region",))

    def test_aligned_foreground_depth_change_fails_metric_despite_contrast(self):
        on = replace(self.on, shadow=replace(self.on.shadow, depth=(0.45,) * len(SHADOW)))
        metrics = compare_observations(self.off, on, self.restored).metrics
        self.assertAlmostEqual(metrics.contrast, 0.32)
        self.assertAlmostEqual(metrics.depth_delta, 0.10)
        self.assertEqual(metrics.failures, ("depth control",))

    def test_each_extent_must_match_the_scene(self):
        for extent_field in ("internal_extent", "output_extent"):
            with self.subTest(field=extent_field), self.assertRaisesRegex(ValueError, "384x288"):
                compare_observations(self.off, replace(self.on, **{extent_field: (383, 288)}), self.restored)

    def test_capture_rejects_reused_and_backwards_frames(self):
        for frame_index in (10, 9):
            on = replace(self.on, frame=FrameRef("synthetic-on", 11))
            restored = replace(self.restored, frame=FrameRef(self.off.frame.capture_id, frame_index))
            with self.subTest(frame_index=frame_index), self.assertRaisesRegex(ValueError, "advance the frame"):
                compare_observations(self.off, on, restored)

    def test_phase_order_and_shadow_state_are_required(self):
        for on in (replace(self.on, shadow_enabled=False), replace(self.on, name="off")):
            with self.subTest(name=on.name, enabled=on.shadow_enabled):
                with self.assertRaisesRegex(ValueError, "only the middle shadow enabled"):
                    compare_observations(self.off, on, self.restored)

    def test_reversed_or_unrelated_addresses_do_not_register(self):
        for pixels in (SHADOW[::-1], pixel_centres(96, 132, 136, 156)):
            on = replace(self.on, shadow=replace(self.on.shadow, pixels=pixels))
            with self.subTest(first_address=pixels[0]), self.assertRaisesRegex(ValueError, "row-major probe pixels"):
                compare_observations(self.off, on, self.restored)

    def test_missing_depth_sample_is_rejected_before_metric(self):
        on = replace(self.on, lit=replace(self.on.lit, depth=self.on.lit.depth[:-1]))
        with self.assertRaisesRegex(ValueError, "on lit samples and mask must align"):
            compare_observations(self.off, on, self.restored)

    def test_false_receiver_membership_is_rejected_at_the_registered_probe(self):
        shadow = replace(self.on.shadow, receiver_mask=(False,) + self.on.shadow.receiver_mask[1:])
        with self.assertRaisesRegex(ValueError, "on shadow must cover the same receiver"):
            compare_observations(self.off, replace(self.on, shadow=shadow), self.restored)

    def test_nonfinite_aligned_samples_are_rejected_by_metric(self):
        for field in ("luminance", "depth"):
            values = (float("nan"),) + getattr(self.on.shadow, field)[1:]
            on = replace(self.on, shadow=replace(self.on.shadow, **{field: values}))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "samples must be finite"):
                compare_observations(self.off, on, self.restored)


if __name__ == "__main__":
    unittest.main()
