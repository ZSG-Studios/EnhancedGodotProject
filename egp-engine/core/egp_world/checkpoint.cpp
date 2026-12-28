#include "checkpoint.h"

#include "world_runtime.h"

#include <cstring>
#include <limits>
#include <utility>

namespace egp {
namespace {

// Extra Vec3 components can be inserted without the World's position checks.
// Reject nonfinite values on both paths so accepted captures can round-trip.
bool finite_coordinate(double coordinate) {
	static_assert(sizeof(double) == sizeof(std::uint64_t) && std::numeric_limits<double>::is_iec559);
	std::uint64_t raw;
	std::memcpy(&raw, &coordinate, sizeof(raw));
	constexpr std::uint64_t exponent = UINT64_C(0x7ff0000000000000);
	return (raw & exponent) != exponent;
}

bool valid_values(const ComponentSnapshot &columns) {
	for (const auto &column : columns) {
		for (const auto &row : column.rows) {
			if (const auto *v = std::get_if<Vec3>(&row.value)) {
				if (!finite_coordinate(v->x) || !finite_coordinate(v->y) || !finite_coordinate(v->z)) {
					return false;
				}
			}
		}
	}
	return true;
}

} // namespace

CheckpointScene::CheckpointScene(TypeRegistry &types, std::uint32_t limit) :
		registry(types), generation_limit(limit), active(std::make_unique<State>(types, limit)) {}

CheckpointScene::CheckpointScene(TypeRegistry &types, terrain::GeneratorBinding binding, std::uint32_t limit) :
		registry(types), generation_limit(limit), active(std::make_unique<State>(types, binding, limit)) {}

bool CheckpointScene::configure_tags(const std::vector<TagId> &ids, std::size_t capacity) {
	if (active->tags) {
		return false;
	}
	active->tags = TagState::create(active->world, registry, ids, capacity);
	return active->tags != nullptr;
}

std::optional<WorldCheckpoint> CheckpointScene::capture(std::uint64_t completed_tick) const {
	auto columns = active->components.capture();
	if (!active->world.epoch() || !columns || !valid_values(*columns)) {
		return std::nullopt;
	}
	WorldCheckpoint result{ completed_tick, active->world.snapshot(), std::move(*columns), active->world.retired_ids() };
	result.generator = active->world.generator();
	if (active->tags) {
		result.tags = active->tags->capture();
	}
	return result;
}

bool CheckpointScene::restore(const WorldCheckpoint &saved, std::uint64_t expected_tick) {
	const auto &expected = active->world.generator();
	if (saved.tick != expected_tick || !registry.frozen() || saved.generator != expected ||
			saved.tags.has_value() != static_cast<bool>(active->tags) || !valid_values(saved.components)) {
		return false;
	}

	// ComponentState binds its store to a specific World address. Restore into
	// that final address first, then resolve every owner in the new epoch.
	std::unique_ptr<State> replacement;
	if (expected) {
		const auto binding = terrain::GeneratorBinding::make(*expected);
		if (!binding) {
			return false;
		}
		replacement = std::make_unique<State>(registry, *binding, generation_limit);
	} else {
		replacement = std::make_unique<State>(registry, generation_limit);
	}
	if (!replacement->world.restore_rows(saved.records, saved.retired_ids) ||
			!replacement->components.restore(saved.components)) {
		return false;
	}
	if (active->tags) {
		replacement->tags = active->tags->stage(replacement->world, saved.tags);
		if (!replacement->tags) {
			return false;
		}
	}
	replacement->tick = saved.tick;

	// All fallible work is complete. Retire the old view at the barrier
	// while its World still exists, then publish the entire replacement.
	active->tags.reset();
	active.swap(replacement);
	return true;
}

std::optional<WorldCheckpoint> capture_runtime_checkpoint(const WorldRuntime &runtime) {
	const FixedStep *clock = runtime.clock();
	const World *world = runtime.world();
	const TypeRegistry *registry = runtime.registry();
	const ComponentStore *store = runtime.components();
	if (!clock || !world || !registry || !store || !registry->frozen() || !world->epoch() ||
			clock->begun() != clock->completed()) {
		return std::nullopt;
	}

	// WorldRuntime owns a plain store. Read its live rows in the same schema
	// order as ComponentState::capture without constructing another live store.
	WorldCheckpoint result{ clock->completed(), world->snapshot(), {}, world->retired_ids() };
	result.generator = world->generator();
	for (const auto &type : registry->view()) {
		const auto rows = store->snapshot(type.id);
		if (rows.empty()) {
			continue;
		}
		ComponentColumn column{ type, {} };
		column.rows.reserve(rows.size());
		for (const auto &row : rows) {
			column.rows.push_back({ row.id, row.value, row.activation });
		}
		result.components.push_back(std::move(column));
	}
	if (!valid_values(result.components)) {
		return std::nullopt;
	}
	// A configured policy with no declarations still has a present snapshot.
	if (const TagState *tags = runtime.tag_state()) {
		result.tags = tags->capture();
	}
	return result;
}

} // namespace egp
