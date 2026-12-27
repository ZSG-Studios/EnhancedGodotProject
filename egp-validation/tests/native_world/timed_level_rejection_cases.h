#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/timed_level.h"

#include <limits>
#include <vector>

namespace egp::native_world_test::timed_level_rejection_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
inline constexpr documents::Field field{ 73 };

inline bool matches(const TimedLevel &level, const WorldCheckpoint &world, const TimerSnapshot &timers) {
	const auto pair = level.capture();
	return pair && pair->timers() == timers && level.snapshot() == world;
}

inline bool required_refusals(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &required,
		const CellLinkPlan &deferred) {
	auto donor = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), required, 10, 12);
	if (!donor) {
		return false;
	}
	const auto old_owner = donor->find(f::west_root), old_target = donor->find(f::east_child);
	const TimerEvent event{ 1, f::west_root, f::east_child, 2, 81 };
	if (donor->schedule(old_owner, old_target, 2, 81, 1) != 1) {
		return false;
	}
	const auto saved = donor->capture();
	const auto resident = donor->snapshot();
	const TimerSnapshot pending{ 12, 10, 1, { { event, 10 } } };
	if (!saved || !resident || saved->timers() != pending || TimedLevel::restore(types, *saved, deferred) ||
			!matches(*donor, *resident, pending)) {
		return false;
	}
	auto level = TimedLevel::restore(types, *saved, required);
	if (!level) {
		return false;
	}
	const auto owner = level->find(f::west_root), target = level->find(f::east_child);
	const auto source = level->find(f::west_child);
	if (!owner.epoch || owner.epoch == old_owner.epoch || target.epoch != owner.epoch ||
			level->schedule(old_owner, target, 2, 82, 1) || level->schedule(owner, old_target, 2, 83, 1) ||
			level->cancel(0) || level->cancel(2) || level->unload(f::east) ||
			level->find(f::west_root) != owner || level->find(f::east_child) != target ||
			level->resolve_link(source, input::reference_id.id, field) != CellLinkResult{ target } ||
			!matches(*level, *resident, pending)) {
		return false;
	}
	const auto delivered = level->advance_one();
	if (!delivered || *delivered != std::vector<TimerEvent>{ event } || level->cancel(1) ||
			!matches(*donor, *resident, pending)) {
		return false;
	}

	// Failed completion must release its private cell request, including on a descriptor mismatch.
	if (!level->unload(f::west, &input::opaque) || !level->unload(f::east)) {
		return false;
	}
	const TimerSnapshot consumed{ 13, 10, 1, {} };
	const auto dormant = level->snapshot();
	if (!dormant || level->reload(f::west, &input::opaque) || !matches(*level, *dormant, consumed) ||
			!level->reload(f::east)) {
		return false;
	}
	const auto east_only = level->snapshot();
	if (!east_only || level->reload(f::west, &input::reference_id) || !matches(*level, *east_only, consumed) ||
			!level->reload(f::west, &input::opaque)) {
		return false;
	}
	auto expected = *resident;
	expected.tick = 13;
	const auto fresh = level->find(f::east_child);
	return fresh != target && fresh.epoch == target.epoch && level->find(f::west_child) != source &&
			level->resolve_link(level->find(f::west_child), input::reference_id.id, field) == CellLinkResult{ fresh } &&
			matches(*level, expected, consumed);
}

inline bool retirement(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &plan) {
	auto level = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, 3);
	if (!level) {
		return false;
	}
	const auto root = level->find(f::west_root), child = level->find(f::west_child), retired = level->find(f::east_child);
	if (level->schedule(root, retired, 1, 91, 1) != 1 || level->schedule(retired, child, 1, 92, 1) != 2 ||
			level->schedule(root, child, 1, 93, 1) != 3 || !level->unload(f::east)) {
		return false;
	}
	// Capture alone filters dead entries. Cancellation must already fail before any clock advance.
	const TimerEvent survivor{ 3, f::west_root, f::west_child, 1, 93 };
	const TimerSnapshot pending{ 3, 10, 3, { { survivor, 10 } } };
	const auto dormant = level->snapshot();
	if (!dormant || level->cancel(1) || level->cancel(2) || !matches(*level, *dormant, pending) ||
			!level->reload(f::east)) {
		return false;
	}
	const auto fresh = level->find(f::east_child);
	const auto resident = level->snapshot();
	if (!resident || fresh == retired || fresh.epoch != retired.epoch ||
			level->resolve_link(child, input::reference_id.id, field) != CellLinkResult{ fresh } ||
			level->schedule(retired, child, 1, 94, 1) || level->schedule(root, retired, 1, 95, 1) ||
			!matches(*level, *resident, pending)) {
		return false;
	}
	const auto due = level->advance_one();
	return due && *due == std::vector<TimerEvent>{ survivor } && level->schedule(root, fresh, 1, 96, 1) == 4 &&
			level->cancel(4) && !level->cancel(4);
}

inline bool exhausted(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &plan) {
	constexpr auto last = (std::numeric_limits<FixedStep::Count>::max)();
	if (TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 0, 0)) {
		return false;
	}
	auto level = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 1, last - 1);
	if (!level) {
		return false;
	}
	const auto owner = level->find(f::west_root), target = level->find(f::west_child);
	if (level->schedule(owner, target, 1, 101, 2) || level->schedule(owner, target, 1, 102, 1) != 1) {
		return false;
	}
	const auto due = level->advance_one();
	const auto final_image = level->snapshot();
	const TimerSnapshot final_queue{ last, 1, 1, {} };
	return due && *due == std::vector<TimerEvent>{ { 1, f::west_root, f::west_child, 1, 102 } } &&
			final_image && final_image->tick == last && !level->schedule(owner, target, 1, 103, 1) &&
			!level->advance_one() && !level->cancel(1) && matches(*level, *final_image, final_queue);
}

} // namespace egp::native_world_test::timed_level_rejection_cases

inline bool run_timed_level_rejection_cases() {
	using namespace egp;
	namespace cases = egp::native_world_test::timed_level_rejection_cases;
	namespace input = egp::native_world_test::cell_link_inputs;
	namespace f = egp::native_world_test::cell_cases;
	TypeRegistry types;
	const documents::Draft draft(f::fixture_scene(), f::west_root);
	const auto refs = input::endpoints(draft);
	if (!refs || !input::register_types(types)) {
		return false;
	}
	const CellLinkPlan required{ refs->entry, { input::reference_id, cases::field, LinkRequirement::Required },
		{ { refs->source, refs->target } } };
	const CellLinkPlan deferred{ refs->entry, { input::reference_id, cases::field, LinkRequirement::Deferred },
		{ { refs->source, refs->target } } };
	const bool refused = cases::required_refusals(types, draft, required, deferred);
	const bool retired = cases::retirement(types, draft, deferred);
	const bool terminal = cases::exhausted(types, draft, required);
	return refused && retired && terminal;
}
