#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/cell_link_values.h"
#include "core/egp_world/timers.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp::native_world_test::cell_timer_contrast_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
using Events = std::vector<TimerEvent>;
inline constexpr documents::Field field{ 73 };
inline constexpr TimerEvent first{ 1, f::west_root, f::west_child, 1, 77 };

struct Saved {
	CellLinkPlan plan;
	WorldCheckpoint west;
	LevelResume before;
	LevelResume after;
	TimerSnapshot pending;
	TimerSnapshot cancelled;
	Handle old_target;
};

inline bool dormant(LevelTransition &level, Handle source) {
	return input::source_intact(level, source) && input::absent(level, { f::east_root, f::east_child }) &&
			level.resolve_link(source, input::reference_id.id, field) == CellLinkResult{ CellLinkFailure::Unloaded };
}

inline std::optional<Saved> capture_pair() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	const documents::Draft draft(f::fixture_scene(), f::west_root);
	const auto refs = input::endpoints(draft);
	if (!clock || !refs || !input::register_types(types)) {
		return std::nullopt;
	}
	const CellLinkPlan plan{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
		{ { refs->source, refs->target } } };
	LevelTransition level(types, *clock);
	const auto epoch = level.prepare_linked(draft, { f::west, f::east }, input::seeds(), plan);
	if (!epoch || !level.publish(epoch) || !level.world()) {
		return std::nullopt;
	}
	const auto source = level.world()->find(f::west_child);
	const auto target = level.world()->find(f::east_child);
	TimerQueue queue(*level.world(), *clock);
	if (!input::target_matches(level, target) ||
			level.resolve_link(source, input::reference_id.id, field) != CellLinkResult{ target } ||
			queue.schedule(f::west_root, f::west_child, 1, 77, 2) != 1 ||
			queue.schedule(f::west_root, f::west_child, 1, 78, 2) != 2 || !queue.cancel(2) ||
			!level.deactivate_for_resume_with_links(f::east) || !dormant(level, source)) {
		return std::nullopt;
	}
	const auto west = level.capture();
	const auto before = level.capture_resume();
	const auto pending = queue.capture();
	if (!west || !before || before->tick() != 7 || !pending ||
			*pending != TimerSnapshot{ 7, 10, 2, { { first, 20 } } } || !queue.cancel(1)) {
		return std::nullopt;
	}
	const auto after = level.capture_resume();
	const auto cancelled = queue.capture();
	if (!after || after->tick() != 7 || !cancelled || *cancelled != TimerSnapshot{ 7, 10, 2, {} } ||
			level.capture() != west || !dormant(level, source)) {
		return std::nullopt;
	}
	return Saved{ plan, *west, *before, *after, *pending, *cancelled, target };
}

enum class Branch { LevelOnly, Pending, Cancelled };

inline bool recover(const Saved &saved, Branch branch) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !input::register_types(types)) {
		return false;
	}
	LevelTransition level(types, *clock);
	const auto epoch = level.prepare_resume_linked(branch == Branch::Cancelled ? saved.after : saved.before, saved.plan);
	if (!epoch || epoch == saved.old_target.epoch || !level.publish(epoch) || !level.world() || !level.cells() ||
			level.capture() != saved.west) {
		return false;
	}
	const auto source = level.world()->find(f::west_child);
	const bool fresh = branch == Branch::LevelOnly;
	const bool deliver = branch == Branch::Pending;
	const auto &snapshot = deliver ? saved.pending : saved.cancelled;
	auto queue = fresh ? std::make_unique<TimerQueue>(*level.world(), *clock) :
			TimerQueue::restore(*level.world(), *clock, snapshot);
	if (!queue || !dormant(level, source) ||
			queue->capture() != (fresh ? TimerSnapshot{ 7, 10, 0, {} } : snapshot)) {
		return false;
	}

	for (FixedStep::Count tick = 8; tick <= 9; ++tick) {
		const Events expected = deliver && tick == 9 ? Events{ first } : Events{};
		if (!clock->advance(10) || clock->begin_tick() != tick || !clock->complete_tick(tick) ||
				queue->poll() != expected || queue->poll() != Events{} || !dormant(level, source)) {
			return false;
		}
	}
	const TimerId next = fresh ? 1 : 3;
	if (queue->schedule(f::west_root, f::west_child, 1, 79, 2) != next) {
		return false;
	}
	const auto ticket = level.cells()->prepare(f::east);
	if (!ticket || !level.activate_for_resume_with_links(epoch, f::east, ticket)) {
		return false;
	}
	const auto target = level.world()->find(f::east_child);
	const TimerEvent newer{ next, f::west_root, f::west_child, 1, 79 };
	return input::fresh_target(level, saved.old_target, target, epoch) && input::source_intact(level, source) &&
			level.resolve_link(source, input::reference_id.id, field) == CellLinkResult{ target } &&
			!queue->cancel(2) && queue->poll() == Events{} &&
			queue->capture() == TimerSnapshot{ 9, 10, next, { { newer, 20 } } };
}

} // namespace egp::native_world_test::cell_timer_contrast_cases

inline bool run_cell_timer_contrast_cases() {
	namespace cases = egp::native_world_test::cell_timer_contrast_cases;
	const auto saved = cases::capture_pair();
	if (!saved) {
		return false;
	}
	const bool level_only = cases::recover(*saved, cases::Branch::LevelOnly);
	const bool pending = cases::recover(*saved, cases::Branch::Pending);
	const bool cancelled = cases::recover(*saved, cases::Branch::Cancelled);
	return level_only && pending && cancelled;
}
