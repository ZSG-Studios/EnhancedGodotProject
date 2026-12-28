#include "play_session.h"

#include "document_history.h"

#include <utility>

namespace egp {

std::uint64_t PlayRuntime::epoch() const {
	return world ? world->epoch() : 0;
}

Snapshot PlayRuntime::snapshot() const {
	return world ? world->snapshot() : Snapshot{};
}

Handle PlayRuntime::find(StableId id) const {
	return world ? world->find(id) : Handle{};
}

bool PlayRuntime::alive(Handle handle) const {
	return world && world->alive(handle);
}

Handle PlayRuntime::create(std::uint64_t expected_epoch, StableId id, Vec3 local, Handle parent) {
	if (!world || expected_epoch != world->epoch()) {
		return {};
	}
	return world->create(id, local, parent);
}

bool PlayRuntime::reparent(Handle child, Handle parent, Preserve mode) {
	return world && world->reparent(child, parent, mode);
}

bool PlayRuntime::destroy(Handle handle) {
	return world && world->destroy(handle);
}

namespace documents {

bool PlaySession::start(const History &author) {
	if (active()) {
		return false;
	}

	// Draft::spawn copies records into independent storage synchronously.
	// Even an empty batch needs a usable epoch for cancellation and restart.
	auto staged = std::make_unique<World>();
	if (!staged->epoch() || !author.current().spawn(*staged)) {
		return false;
	}
	revision = author.revision();
	simulation.world = std::move(staged);
	return true;
}

bool PlaySession::cancel(std::uint64_t expected_epoch) {
	if (!expected_epoch || expected_epoch != simulation.epoch()) {
		return false;
	}
	simulation.world.reset();
	revision = 0;
	return true;
}

} // namespace documents
} // namespace egp
