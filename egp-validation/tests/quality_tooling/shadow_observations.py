"""Adapt typed observations of the isolated Forward+ fixture to its region metric."""

from dataclasses import dataclass
from typing import Literal

from shadow_metrics import Limits, Metrics, Phase, compare_shadow


Pixel = tuple[int, int]
Extent = tuple[int, int]
PhaseName = Literal["off", "on", "restored"]
EXTENT = (384, 288)


def _pixels(left: int, top: int, right: int, bottom: int) -> tuple[Pixel, ...]:
    return tuple((x, y) for y in range(top, bottom) for x in range(left, right))


SHADOW_PIXELS = _pixels(208, 132, 248, 156)
LIT_PIXELS = _pixels(208, 204, 248, 228)


@dataclass(frozen=True)
class FrameRef:
    """A frame index in the producer's capture session."""

    capture_id: str
    frame_index: int


@dataclass(frozen=True)
class ProbeRegion:
    """Aligned pixel addresses, normalized samples and measured receiver membership."""

    pixels: tuple[Pixel, ...]
    luminance: tuple[float, ...]
    depth: tuple[float, ...]
    receiver_mask: tuple[bool, ...]


@dataclass(frozen=True)
class ShadowObservation:
    name: PhaseName
    frame: FrameRef
    internal_extent: Extent
    output_extent: Extent
    shadow_enabled: bool
    shadow: ProbeRegion
    lit: ProbeRegion


@dataclass(frozen=True)
class ShadowComparison:
    observations: tuple[ShadowObservation, ShadowObservation, ShadowObservation]
    limits: Limits
    metrics: Metrics


def _check_probe(region: ProbeRegion, expected: tuple[Pixel, ...], label: str) -> None:
    if region.pixels != expected:
        raise ValueError(f"{label} does not use the authored row-major probe pixels")
    count = len(expected)
    if (len(region.luminance) != count or len(region.depth) != count
            or len(region.receiver_mask) != count):
        raise ValueError(f"{label} samples and mask must align with every probe pixel")
    if any(member is not True for member in region.receiver_mask):
        raise ValueError(f"{label} must cover the same receiver at every probe pixel")


def compare_observations(
    off: ShadowObservation,
    on: ShadowObservation,
    restored: ShadowObservation,
    *,
    limits: Limits = Limits(),
) -> ShadowComparison:
    """Compare trusted off/on/off samples without resampling or changing values.

    The producer supplies comparable normalized luminance and depth, frame IDs
    and receiver masks. This adapter checks registration, not their provenance.
    """
    observations = (off, on, restored)
    last_frame: dict[str, int] = {}
    phases = []
    for observation, name, enabled in zip(
        observations, ("off", "on", "restored"), (False, True, False)
    ):
        if observation.name != name or observation.shadow_enabled is not enabled:
            raise ValueError("expected off/on/restored with only the middle shadow enabled")
        if observation.internal_extent != EXTENT or observation.output_extent != EXTENT:
            raise ValueError(f"{name} requires the authored 384x288 internal and output extents")

        frame = observation.frame
        if not frame.capture_id or type(frame.frame_index) is not int or frame.frame_index < 0:
            raise ValueError(f"{name} requires a capture identity and nonnegative frame index")
        if frame.frame_index <= last_frame.get(frame.capture_id, -1):
            raise ValueError(f"{name} must advance the frame index within its capture")
        last_frame[frame.capture_id] = frame.frame_index

        _check_probe(observation.shadow, SHADOW_PIXELS, f"{name} shadow")
        _check_probe(observation.lit, LIT_PIXELS, f"{name} lit")
        phases.append(Phase(
            observation.shadow.luminance, observation.lit.luminance,
            observation.shadow.depth, observation.lit.depth,
        ))

    off_phase, on_phase, restored_phase = phases
    metrics = compare_shadow(
        on=on_phase, off=off_phase, repeat=restored_phase, repeat_is_on=False, limits=limits
    )
    return ShadowComparison(observations, limits, metrics)
