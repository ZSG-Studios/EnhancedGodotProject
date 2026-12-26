#pragma once

#include "presentation.h"

namespace egp::documents {

struct ViewportRay {
	Vec3 origin;
	Vec3 direction;
};

struct LocalBounds {
	Vec3 lower;
	Vec3 upper;
};

// Capture with the displayed editor frame and its Inspector hierarchy.
struct ViewportBounds {
	std::uint64_t epoch;
	std::uint64_t revision;
	std::map<StableId, LocalBounds> boxes;
};

struct ViewportHit {
	StableId id;
	double distance; // World metres from the ray origin, zero inside.
};

enum class PickStatus { Hit, Miss, StaleEpoch, InvalidRay, InvalidBounds, InvalidTransform };

struct ViewportSelection {
	PickStatus status;
	std::uint64_t epoch;
	std::uint64_t tick;
	std::uint64_t revision;
	std::vector<ViewportHit> hits;
};

// Read only the displayed frame. Hits are ordered by distance, then ID.
// Recheck the editor epoch before Inspector::select(result.revision, hit.id).
ViewportSelection pick_viewport(const PresentationFrame &frame, const ViewportBounds &bounds,
		std::uint64_t current_epoch, ViewportRay ray);

} // namespace egp::documents
