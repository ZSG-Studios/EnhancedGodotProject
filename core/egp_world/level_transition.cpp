#include "level_transition.h"

#include <algorithm>
#include <set>
#include <utility>

namespace egp {

LevelTransition::Level::Level(TypeRegistry &types, const documents::Draft &draft) :
		instance(draft.scene().instance), scene(types), cells(scene.world(), draft) {}

LevelTransition::LevelTransition(TypeRegistry &types, FixedStep &timer) :
		registry(types), clock(timer) {}

bool LevelTransition::at_boundary() const {
	return clock.valid() && clock.begun() == clock.completed();
}

std::uint64_t LevelTransition::active_epoch() const {
	return active ? active->scene.world().epoch() : 0;
}

LevelTransition::Ticket LevelTransition::prepare(const documents::Draft &draft,
		std::vector<documents::Cell> requested, const ComponentSnapshot &seeds) {
	if (pending || !registry.frozen() || !at_boundary() || requested.empty()) {
		return 0;
	}
	std::sort(requested.begin(), requested.end());
	if (std::adjacent_find(requested.begin(), requested.end()) != requested.end()) {
		return 0;
	}

	// Never expose a partial activation. The World address remains fixed from
	// construction through publication, including all component owner handles.
	auto candidate = std::make_unique<Level>(registry, draft);
	for (const auto cell : requested) {
		const auto ticket = candidate->cells.prepare(cell);
		if (!ticket || !candidate->cells.activate(ticket)) {
			return 0;
		}
	}

	// Restoring a whole checkpoint here would invalidate the cell controller.
	// Bind only the destination rows to handles from the activated cells.
	auto &scene = candidate->scene;
	std::set<TypeId> seen;
	for (const auto &column : seeds) {
		const auto *type = registry.find(column.type.id);
		if (!type || *type != column.type || column.rows.empty() || !seen.insert(type->id).second) {
			return 0;
		}
		for (const auto &row : column.rows) {
			if (!scene.components().insert(scene.world().find(row.owner), type->id, row.value, row.activation)) {
				return 0;
			}
		}
	}
	// Apply the checkpoint's finite-value policy before accepting seeded data.
	if (!seeds.empty() && !scene.capture(clock.completed())) {
		return 0;
	}

	prepared_tick = clock.completed();
	source_epoch = active_epoch();
	pending = std::move(candidate);
	return pending->scene.world().epoch();
}

bool LevelTransition::cancel(Ticket ticket) {
	if (!pending || pending->scene.world().epoch() != ticket) {
		return false;
	}
	pending.reset();
	return true;
}

bool LevelTransition::publish(Ticket ticket) {
	if (!pending || pending->scene.world().epoch() != ticket || !at_boundary() ||
			clock.completed() != prepared_tick || active_epoch() != source_epoch) {
		return false;
	}
	active.swap(pending);
	pending.reset();
	return true;
}

documents::Instance LevelTransition::instance() const {
	return active ? active->instance : documents::Instance{};
}

World *LevelTransition::world() {
	return active ? &active->scene.world() : nullptr;
}

ComponentStore *LevelTransition::components() {
	return active ? &active->scene.components() : nullptr;
}

CellLifecycle *LevelTransition::cells() {
	return active ? &active->cells : nullptr;
}

std::optional<WorldCheckpoint> LevelTransition::capture() const {
	if (!active || !at_boundary() || !active->cells.valid()) {
		return std::nullopt;
	}
	return active->scene.capture(clock.completed());
}

} // namespace egp
