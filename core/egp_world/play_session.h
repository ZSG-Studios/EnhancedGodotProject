#pragma once

#include "world.h"

#include <memory>

namespace egp {

namespace documents {
class History;
class PlaySession;
} // namespace documents

// Runtime callers borrow this facade from the session. No mutable World or
// authoring references escape, and cancellation leaves the facade inactive.
class PlayRuntime {
	friend class documents::PlaySession;
	std::unique_ptr<World> world;

	PlayRuntime() = default;

public:
	PlayRuntime(const PlayRuntime &) = delete;
	PlayRuntime &operator=(const PlayRuntime &) = delete;

	std::uint64_t epoch() const;
	Snapshot snapshot() const;
	Handle find(StableId id) const;
	bool alive(Handle handle) const;

	// Creation has no required handle, so explicitly bind it to a Play epoch.
	Handle create(std::uint64_t expected_epoch, StableId id, Vec3 local = {}, Handle parent = {});
	bool reparent(Handle child, Handle parent, Preserve mode);
	bool destroy(Handle handle);
};

namespace documents {

// Editor owner. Start and cancellation are synchronous structural barriers.
// The caller retains History and can destroy it as soon as start returns.
class PlaySession {
	PlayRuntime simulation;
	std::uint64_t revision = 0;

public:
	bool start(const History &author);
	bool cancel(std::uint64_t expected_epoch);

	bool active() const { return simulation.epoch() != 0; }
	std::uint64_t source_revision() const { return revision; }
	PlayRuntime &runtime() { return simulation; }
	const PlayRuntime &runtime() const { return simulation; }
};

} // namespace documents
} // namespace egp
