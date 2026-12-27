#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/runtime_tag_policy.h"
#include "core/egp_world/timed_level.h"

#include <initializer_list>
#include <limits>
#include <utility>
#include <vector>

namespace egp::native_world_test::timed_level_cases {

namespace f = cell_cases;
namespace input = cell_link_inputs;
using Events = std::vector<TimerEvent>;
inline constexpr documents::Field field{ 73 };
inline constexpr TimerEvent event{ 1, f::west_root, f::west_child, 1, 77 };

inline CellLinkResult link(TimedLevel &level, Handle source) {
	return level.resolve_link(source, input::reference_id.id, field);
}

inline bool matches(TimedLevel &level, const TimerSnapshot &expected) {
	const auto image = level.snapshot();
	const auto pair = level.capture();
	return image && image->tick == expected.tick && pair && pair->timers() == expected;
}

inline bool forks(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &plan,
		const CellLinkPlan &required) {
	const TagId tag{ 51 };
	const RuntimeTags tags{ { { tag }, 2 }, { { tag, f::west_child }, { tag, f::east_child } } };
	auto initial = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, 7, &tags);
	auto donor = std::move(initial);
	if (!donor) {
		return false;
	}
	const auto owner = donor->find(f::west_root), source = donor->find(f::west_child), target = donor->find(f::east_child);
	const auto full = donor->snapshot();
	if (!full || full->components != input::seeds() || full->tags != TagSnapshot{ { tag, { f::west_child, f::east_child } } } ||
			target == Handle{} || link(*donor, source) != CellLinkResult{ target } ||
			donor->schedule(owner, source, 1, 77, 2) != 1 || donor->schedule(owner, source, 1, 78, 2) != 2 ||
			!donor->cancel(2) || donor->cancel(2) || !donor->unload(f::east)) {
		return false;
	}
	const auto reduced = donor->snapshot();
	const auto pending = donor->capture();
	const TimerSnapshot due{ 7, 10, 2, { { event, 20 } } };
	const TimerSnapshot empty{ 7, 10, 2, {} };
	if (!reduced || reduced->tick != 7 || reduced->tags != TagSnapshot{ { tag, { f::west_child } } } ||
			reduced->retired_ids != std::vector<StableId>{ f::east_root, f::east_child } ||
			!pending || pending->timers() != due || link(*donor, source) != CellLinkResult{ CellLinkFailure::Unloaded } ||
			!donor->cancel(1) || donor->snapshot() != reduced) {
		return false;
	}
	const auto cancelled = donor->capture();
	donor.reset();
	if (!cancelled || cancelled->timers() != empty || pending->timers() != due ||
			TimedLevel::restore(types, *pending, required, &tags.policy) || TimedLevel::restore(types, *pending, plan)) {
		return false;
	}

	auto a = TimedLevel::restore(types, *pending, plan, &tags.policy);
	auto b = TimedLevel::restore(types, *cancelled, plan, &tags.policy);
	if (!a || !b || a->snapshot() != reduced || b->snapshot() != reduced) {
		return false;
	}
	const auto root = a->find(f::west_root), child = a->find(f::west_child);
	const auto peer_root = b->find(f::west_root), peer_child = b->find(f::west_child);
	if (!root.epoch || !peer_root.epoch || root.epoch == owner.epoch || peer_root.epoch == owner.epoch ||
			root.epoch == peer_root.epoch || link(*a, source) != CellLinkResult{ CellLinkFailure::InvalidSource } ||
			link(*a, child) != CellLinkResult{ CellLinkFailure::Unloaded } ||
			link(*b, peer_child) != CellLinkResult{ CellLinkFailure::Unloaded } ||
			a->schedule(owner, child, 1, 77, 1) || a->schedule(root, source, 1, 77, 1) ||
			a->schedule(peer_root, child, 1, 77, 1) || a->schedule(root, peer_child, 1, 77, 1) ||
			!matches(*a, due) || !matches(*b, empty)) {
		return false;
	}
	if (a->advance_one() != Events{} || !matches(*a, { 8, 10, 2, { { event, 10 } } }) ||
			!matches(*b, empty) || b->advance_one() != Events{} || !matches(*b, { 8, 10, 2, {} })) {
		return false;
	}
	const auto delivered = a->advance_one();
	const auto drained = a->capture();
	const TimerSnapshot at_nine{ 9, 10, 2, {} };
	if (delivered != Events{ event } || !drained || drained->timers() != at_nine || a->cancel(1) ||
			b->advance_one() != Events{} || !matches(*b, at_nine) || a->snapshot() != b->snapshot() ||
			link(*a, child) != CellLinkResult{ CellLinkFailure::Unloaded } ||
			a->schedule(root, child, 1, 79, 1) != 3 || !matches(*b, at_nine)) {
		return false;
	}
	a.reset();
	auto tail = TimedLevel::restore(types, *drained, plan, &tags.policy);
	if (!tail || tail->find(f::west_child).epoch == child.epoch ||
			link(*tail, child) != CellLinkResult{ CellLinkFailure::InvalidSource } ||
			delivered != Events{ event } || tail->advance_one() != Events{} ||
			!matches(*tail, { 10, 10, 2, {} }) || !matches(*b, at_nine) ||
			b->advance_one() != Events{} || !matches(*b, { 10, 10, 2, {} })) {
		return false;
	}
	auto returned = *full;
	returned.tick = 10;
	for (auto *level : { tail.get(), b.get() }) {
		const auto live = level->find(f::west_child);
		if (!level->reload(f::east) || level->snapshot() != returned || level->find(f::west_child) != live) {
			return false;
		}
		const auto fresh = level->find(f::east_child);
		if (fresh == Handle{} || fresh == target || fresh.epoch != live.epoch ||
				link(*level, live) != CellLinkResult{ fresh } || level->schedule(live, target, 1, 77, 1) ||
				level->schedule(level->find(f::west_root), live, 1, 79, 1) != 3) {
			return false;
		}
	}
	return pending->timers() == due && cancelled->timers() == empty;
}

inline bool departures(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &plan) {
	auto level = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, 7);
	if (!level) {
		return false;
	}
	const auto root = level->find(f::west_root), source = level->find(f::west_child), target = level->find(f::east_child);
	const auto full = level->snapshot();
	if (!full || level->schedule(root, target, 1, 80, 1) != 1 || level->schedule(target, source, 1, 81, 1) != 2) {
		return false;
	}
	if (plan.schema.requirement == LinkRequirement::Deferred) {
		// East is a target in one timer and an owner in the other.
		if (!level->unload(f::east) || level->cancel(1) || level->cancel(2) || !matches(*level, { 7, 10, 2, {} }) ||
				!level->reload(f::east) || level->snapshot() != full || level->find(f::east_child) == target ||
				level->schedule(target, source, 1, 81, 1) || level->schedule(root, target, 1, 80, 1)) {
			return false;
		}
		return link(*level, source) == CellLinkResult{ level->find(f::east_child) } &&
				level->advance_one() == Events{} && matches(*level, { 8, 10, 2, {} });
	}

	const Events both{ { 1, f::west_root, f::east_child, 1, 80 }, { 2, f::east_child, f::west_child, 1, 81 } };
	if (level->unload(f::east) || level->snapshot() != full || level->advance_one() != both ||
			!level->unload(f::west, &input::opaque) || !level->unload(f::east)) {
		return false;
	}
	const auto saved = level->capture();
	level.reset();
	if (!saved) {
		return false;
	}
	auto restored = TimedLevel::restore(types, *saved, plan);
	const TimerSnapshot quiet{ 8, 10, 2, {} };
	if (!restored || restored->reload(f::west, &input::opaque) || !matches(*restored, quiet) ||
			!restored->reload(f::east) || restored->reload(f::west, &input::reference_id) ||
			!matches(*restored, quiet) || !restored->reload(f::west, &input::opaque)) {
		return false;
	}
	const auto child = restored->find(f::west_child), east = restored->find(f::east_child);
	auto expected = *full;
	expected.tick = 8;
	return east != Handle{} && east != target && child != source && link(*restored, child) == CellLinkResult{ east } &&
			link(*restored, source) == CellLinkResult{ CellLinkFailure::InvalidSource } &&
			!restored->unload(f::east) && restored->snapshot() == expected && matches(*restored, quiet);
}

inline bool from_zero(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &plan) {
	auto first = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, 0);
	if (!first || !matches(*first, { 0, 10, 0, {} }) ||
			first->schedule(first->find(f::west_root), first->find(f::west_child), 1, 77, 1) != 1) {
		return false;
	}
	const auto saved = first->capture();
	first.reset();
	const TimerSnapshot waiting{ 0, 10, 1, { { event, 10 } } };
	if (!saved || saved->timers() != waiting) {
		return false;
	}
	auto receiver = TimedLevel::restore(types, *saved, plan);
	return receiver && matches(*receiver, waiting) && receiver->advance_one() == Events{ event } &&
			matches(*receiver, { 1, 10, 1, {} });
}

inline bool terminal_reopen(TypeRegistry &types, const documents::Draft &draft, const CellLinkPlan &plan) {
	constexpr auto last = (std::numeric_limits<FixedStep::Count>::max)();
	auto donor = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), plan, 10, last - 1);
	if (!donor || donor->schedule(donor->find(f::west_root), donor->find(f::west_child), 1, 77, 1) != 1 ||
			donor->advance_one() != Events{ event }) {
		return false;
	}
	// A drained queue still owns its watermark at the last representable tick.
	const auto previous = donor->find(f::west_child);
	const auto image = donor->snapshot();
	const auto saved = donor->capture();
	donor.reset();
	const TimerSnapshot exhausted{ last, 10, 1, {} };
	if (!image || image->tick != last || !saved || saved->timers() != exhausted) {
		return false;
	}
	auto receiver = TimedLevel::restore(types, *saved, plan);
	if (!receiver || receiver->snapshot() != image || !matches(*receiver, exhausted)) {
		return false;
	}
	const auto root = receiver->find(f::west_root), child = receiver->find(f::west_child);
	return root != Handle{} && child != Handle{} && child.epoch != previous.epoch &&
			!receiver->schedule(root, child, 1, 77, 1) && !receiver->advance_one() && !receiver->cancel(1) &&
			receiver->snapshot() == image && matches(*receiver, exhausted);
}

inline bool exercise() {
	TypeRegistry types;
	const documents::Draft draft(f::fixture_scene(), f::west_root);
	const auto refs = input::endpoints(draft);
	if (!refs || !input::register_types(types)) {
		return false;
	}
	const CellLinkPlan deferred{ refs->entry, { input::reference_id, field, LinkRequirement::Deferred },
		{ { refs->source, refs->target } } };
	const CellLinkPlan required{ refs->entry, { input::reference_id, field, LinkRequirement::Required }, deferred.bindings };
	constexpr auto last = (std::numeric_limits<FixedStep::Count>::max)();
	auto end = TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), deferred, 10, last);
	const bool invalid_duration = !TimedLevel::start(types, draft, { f::west, f::east }, input::seeds(), deferred, 0, 7);
	const bool exhausted = end && !end->schedule(end->find(f::west_root), end->find(f::west_child), 1, 77, 1) &&
			!end->advance_one() && matches(*end, { last, 10, 0, {} });
	const bool zero = from_zero(types, draft, deferred);
	const bool terminal = terminal_reopen(types, draft, deferred);
	const bool paired = forks(types, draft, deferred, required);
	const bool deferred_departure = departures(types, draft, deferred);
	const bool required_departure = departures(types, draft, required);
	return invalid_duration && exhausted && zero && terminal && paired && deferred_departure && required_departure;
}

} // namespace egp::native_world_test::timed_level_cases

inline bool run_timed_level_cases() {
	return egp::native_world_test::timed_level_cases::exercise();
}
