#pragma once

#include "cell_tag_resume_cases.h"
#include "core/egp_world/runtime_restore.h"

#include <optional>

namespace egp::native_world_test::cell_resume_continuity_cases {

using namespace cell_cases;
namespace fixture = cell_tag_resume_cases;
using fixture::marker;

struct Captures {
	WorldCheckpoint resident;
	LevelResume complete;
	Handle old_child;
};

inline std::optional<Captures> capture_pair(const RuntimeTags &initial, const WorldCheckpoint &full,
		const WorldCheckpoint &dormant) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, full.tick);
	if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return std::nullopt;
	}
	LevelTransition donor(types, *clock);
	const Draft draft(fixture_scene(), west_root);
	const auto ticket = donor.prepare_tagged(draft, { east, west }, initial, full.components);
	if (!ticket || !donor.publish(ticket) || !donor.world()) {
		return std::nullopt;
	}
	auto &world = *donor.world();
	const auto old_child = world.find(east_child);
	const auto temporary = world.create(cell_resume_cases::unrelated);
	if (!world.alive(old_child) || !world.destroy(temporary) ||
			!world.apply_root_translations({ { east_root, world.find(east_root), fixture::moved } }) ||
			donor.capture() != full || !donor.deactivate_for_resume_with_tags(east, &marker)) {
		return std::nullopt;
	}
	// Same completed barrier, with no intervening mutation.
	const auto resident = donor.capture();
	const auto complete = donor.capture_resume();
	if (!resident || !complete || *resident != dormant || complete->tick() != resident->tick) {
		return std::nullopt;
	}
	return Captures{ *resident, *complete, old_child };
}

inline bool exercise(bool populated) {
	RuntimeTags initial;
	auto full = fixture::expected(true, false, false);
	auto dormant = fixture::expected(true, true, false);
	if (populated) {
		initial.policy = { { fixture::a, fixture::b, fixture::c }, 4 };
		initial.seeds = { { fixture::a, west_child }, { fixture::a, east_root },
			{ fixture::b, east_root }, { fixture::b, east_child } };
	} else {
		full.tags = TagSnapshot{};
		dormant.tags = TagSnapshot{};
	}
	const auto saved = capture_pair(initial, full, dormant);
	TypeRegistry types;
	if (!saved || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}

	// One live pair fits even though three more are held by the level proof.
	auto live_policy = initial.policy;
	if (populated) {
		live_policy.capacity = 1;
	}
	{
		const auto runtime = RestoredRuntime::from_checkpoint(types, saved->resident, 10, 2, 1, {}, live_policy);
		if (!runtime || !runtime->world() || !runtime->tags() || !runtime->components() ||
				runtime->capture() != saved->resident || runtime->tags()->size() != (populated ? 1u : 0u) ||
				runtime->world()->find(east_root) != Handle{} || runtime->world()->find(east_child) != Handle{} ||
				runtime->world()->alive(saved->old_child) || runtime->components()->snapshot(marker.id).size() != 1) {
			return false;
		}
	}

	auto clock = FixedStep::from_completed(10, 2, saved->complete.tick());
	if (!clock) {
		return false;
	}
	LevelTransition level(types, *clock);
	if (level.prepare_resume(saved->complete) || (populated && level.prepare_resume_tagged(saved->complete, live_policy)) ||
			!cell_resume_cases::hidden(level) || level.tags()) {
		return false;
	}
	const auto epoch = level.prepare_resume_tagged(saved->complete, initial.policy);
	if (!epoch || !level.publish(epoch) || !level.world() || !level.cells() || !level.tags() || !level.components() ||
			level.capture() != saved->resident || level.world()->epoch() != epoch) {
		return false;
	}
	const auto survivor = level.world()->find(west_child);
	const auto request = level.cells()->prepare(east);
	if (!request || level.cells()->activate(request) ||
			!level.activate_for_resume_with_tags(epoch, east, request, &marker)) {
		return false;
	}
	const auto child = level.world()->find(east_child);
	return level.capture() == full && level.capture_resume().has_value() && level.world()->alive(child) &&
			!level.world()->alive(saved->old_child) && level.world()->find(west_child) == survivor &&
			owns(*level.cells(), east_child, east_root, east) && level.world()->world_position(child) == Vec3{ 9, 4, 0 } &&
			level.components()->find(child, marker.id) == ComponentValue{ StableId{ 92 } } &&
			level.components()->activation(child, marker.id) == ComponentSwitch{ false } &&
			level.tags()->size() == (populated ? 4u : 0u) && (!populated || level.tags()->contains(child, fixture::b));
}

} // namespace egp::native_world_test::cell_resume_continuity_cases

inline bool run_cell_resume_continuity_cases() {
	namespace cases = egp::native_world_test::cell_resume_continuity_cases;
	const bool populated = cases::exercise(true);
	const bool empty = cases::exercise(false);
	return populated && empty;
}
