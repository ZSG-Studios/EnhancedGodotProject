"""Offline metrics for aligned, synthetic shadow-region luminance and depth."""

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from statistics import median


@dataclass(frozen=True)
class Phase:
    """Each region uses the same pixel order across phases, with values in [0, 1]."""

    shadow: Sequence[float]
    lit: Sequence[float]
    shadow_depth: Sequence[float]
    lit_depth: Sequence[float]


@dataclass(frozen=True)
class Limits:
    """Provisional synthetic checks. Native parity limits require measured repeats."""

    minimum_pixels: int = 9
    minimum_contrast: float = 0.05
    minimum_contrast_fraction: float = 0.75
    maximum_color_delta: float = 0.02
    maximum_depth_delta: float = 0.001


@dataclass(frozen=True)
class Metrics:
    contrast: float
    contrast_fraction: float
    repeat_delta: float
    lit_delta: float
    depth_delta: float
    failures: tuple[str, ...]


def _normalized(value):
    return type(value) in (int, float) and 0 <= value <= 1 and isfinite(value)


def _validate_phase(phase, counts, minimum_pixels):
    for label, luminance, depth, count in (
        ("shadow", phase.shadow, phase.shadow_depth, counts[0]),
        ("lit", phase.lit, phase.lit_depth, counts[1]),
    ):
        if count < minimum_pixels or len(luminance) != count or len(depth) != count:
            raise ValueError(f"{label} region requires enough aligned luminance and depth samples")
        if not all(map(_normalized, luminance)) or not all(map(_normalized, depth)):
            raise ValueError(f"{label} samples must be finite numbers in [0, 1]")


def _maximum_span(*regions):
    return max(max(samples) - min(samples) for samples in zip(*regions))


def compare_shadow(
    *, on: Phase, off: Phase, repeat: Phase, repeat_is_on: bool, limits: Limits = Limits(),
) -> Metrics:
    """Measure a single scene's ON/OFF/ON or OFF/ON/OFF control sequence.

    Callers supply registered receiver pixels and comparable color and depth
    conversions. This function cannot establish visibility, atlas activity or parity.
    """
    if (
        type(repeat_is_on) is not bool
        or type(limits.minimum_pixels) is not int
        or limits.minimum_pixels < 1
        or not _normalized(limits.minimum_contrast)
        or not limits.minimum_contrast
        or not _normalized(limits.minimum_contrast_fraction)
        or not limits.minimum_contrast_fraction
        or not _normalized(limits.maximum_color_delta)
        or not _normalized(limits.maximum_depth_delta)
    ):
        raise ValueError("invalid phase selector or metric limits")

    counts = (len(on.shadow), len(on.lit))
    for phase in (on, off, repeat):
        _validate_phase(phase, counts, limits.minimum_pixels)

    repeated_phase = on if repeat_is_on else off
    repeat_delta = _maximum_span(repeated_phase.shadow, repeat.shadow)
    lit_delta = _maximum_span(on.lit, off.lit, repeat.lit)
    depth_delta = max(
        _maximum_span(on.shadow_depth, off.shadow_depth, repeat.shadow_depth),
        _maximum_span(on.lit_depth, off.lit_depth, repeat.lit_depth),
    )
    # Require the expected sign in both comparisons using each pixel's weaker delta.
    if repeat_is_on:
        deltas = [b - max(a, c) for a, b, c in zip(on.shadow, off.shadow, repeat.shadow)]
    else:
        deltas = [min(b, c) - a for a, b, c in zip(on.shadow, off.shadow, repeat.shadow)]

    contrast = median(deltas)
    fraction = sum(
        delta >= limits.minimum_contrast and delta > repeat_delta for delta in deltas
    ) / len(deltas)
    failures = []
    if contrast < limits.minimum_contrast or contrast <= repeat_delta or fraction < limits.minimum_contrast_fraction:
        failures.append("shadow contrast")
    if repeat_delta > limits.maximum_color_delta:
        failures.append("repeated shadow region")
    if lit_delta > limits.maximum_color_delta:
        failures.append("lit control")
    if depth_delta > limits.maximum_depth_delta:
        failures.append("depth control")
    return Metrics(contrast, fraction, repeat_delta, lit_delta, depth_delta, tuple(failures))
