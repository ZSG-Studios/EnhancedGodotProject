#pragma once

#include "core/egp_world/restored_sequence.h"
#include "core/egp_world/sequence_capture.h"
#include "standalone_sequence_cases.h"

#include <algorithm>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::sequence_capture_cases {

namespace live = standalone_sequence_cases;
namespace fixture = behavior_sequence_cases;
using Route = live::Route;
using Status = SequenceStatus;
using Event = SequenceEvent;

inline const TypeDescriptor marker{ 41, "capture.marker", 2, ValueKind::StableId };
inline const TypeDescriptor unused{ 42, "capture.unused", 1, ValueKind::Vec3 };
inline constexpr TagId marked{ 51 }, empty_tag{ 52 };

inline bool launch(Standalone &session, Route route) {
	const auto product = fixture::cook(fixture::Shape::Ordered);
	auto config = live::settings(1, route);
	config.types = { unused, marker };
	config.components = { { 20, marker.id, StableId{ 212 }, ComponentSwitch{ false } } };
	config.tags = RuntimeTags{ { { marked, empty_tag }, 4 }, { { marked, 70 }, { marked, 20 } } };
	return product && session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) &&
			session.advance(10) && live::committed(session, 1) &&
			live::at(session, 70, session.world()->find(70), Status::Running, 1,
					live::Trace(live::fast.begin(), live::fast.begin() + 2)) &&
			live::at(session, 20, session.world()->find(20), Status::Running, 1,
					live::Trace(live::slow.begin(), live::slow.begin() + 1));
}

// Recreate the same snapshot jobs at the receiver. The bundle owns no callbacks.
inline std::vector<TickSystem> systems(Route route) {
	std::vector<TickSystem> result;
	auto config = live::settings(2, route);
	for (auto &system : config.systems) {
		result.push_back({ system.job.phase, system.job.producer,
				[produce = std::move(system.job.produce)](const TickInput &input) {
					return produce(input.snapshot);
				}, std::move(system.reads), std::move(system.writes), std::move(system.after) });
	}
	return result;
}

inline bool matches(const Standalone &control, const RestoredSequence &view, StableId id, Handle restored) {
	const auto expected = control.sequence(id);
	const auto actual = view.sequence(id);
	return expected && actual && actual->actor == restored && actual->actor != expected->actor &&
			actual->status == expected->status && actual->last_tick == expected->last_tick &&
			actual->trace == expected->trace;
}

inline bool fork(Route route) {
	Handle old_fast{}, old_slow{};
	auto bundle = [&]() -> std::optional<SequenceCapture> {
		Standalone source;
		if (!launch(source, route)) {
			return {};
		}
		old_fast = source.world()->find(70);
		old_slow = source.world()->find(20);
		return source.capture_sequences();
	}();
	// Only copied handles and the real capture survive the source scope.
	if (!bundle) {
		return false;
	}
	const auto &schema = bundle->schema();
	const auto &image_at_one = bundle->checkpoint();
	const auto &policy = bundle->policy();
	const auto &rows = bundle->rows();
	const ComponentSnapshot components{ { marker, { { 20, StableId{ 212 }, ComponentSwitch{ false } } } } };
	if (bundle->duration() != 10 || bundle->max_ticks_per_batch() != 2 || image_at_one.tick != 1 ||
			image_at_one.components != components || image_at_one.tags != TagSnapshot{ { marked, { 20, 70 } }, { empty_tag, {} } } ||
			!policy || policy->capacity != 4 || policy->declarations != std::vector<TagId>{ marked, empty_tag } ||
			rows.size() != 2 || rows[0].actor != 20 || rows[0].target != 70 || rows[0].state.next != 1 ||
			rows[1].actor != 70 || rows[1].target || rows[1].state.next != 2 ||
			schema.size() != 4 || schema[2] != marker || schema[3] != unused) {
		return false;
	}
	TypeRegistry registry;
	if (registry.register_type(schema[2]) != RegistrationResult::Added ||
			registry.register_type(schema[3]) != RegistrationResult::Added || !registry.freeze() ||
			!std::ranges::equal(registry.view(), schema)) {
		return false;
	}
	Standalone control;
	auto runtime = RestoredRuntime::from_checkpoint(registry, image_at_one, bundle->duration(),
			bundle->max_ticks_per_batch(), 2, systems(route), policy);
	if (!runtime || !runtime->world() || runtime->capture() != image_at_one || !launch(control, route)) {
		return false;
	}
	const auto view = RestoredSequence::attach(*runtime, bundle->product(), rows);
	if (!view || !runtime->world()) {
		return false;
	}
	const auto fast = runtime->world()->find(70);
	const auto slow = runtime->world()->find(20);
	if (runtime->world()->alive(old_fast) || runtime->world()->alive(old_slow) ||
			!runtime->world()->alive(fast) || !runtime->world()->alive(slow)) {
		return false;
	}
	// End all caller-owned capture storage before even the first trace comparison.
	bundle.reset();
	for (FixedStep::Count tick = 1; tick <= 5; ++tick) {
		// A refused partial-tick capture must not disturb the uninterrupted control.
		if (tick == 2 && (!control.advance(5) || control.capture_sequences() || !live::committed(control, 1, 0, 5))) {
			return false;
		}
		if (tick > 1 && (!control.advance(tick == 2 ? 5 : 10) || !runtime->advance(10))) {
			return false;
		}
		if (tick == 3) {
			const auto first = control.sequence(70);
			const auto second = control.sequence(20);
			if (!first || !second || !live::committed(control, 3)) {
				return false;
			}
			if (route == Route::Normal) {
				if (first->status != Status::Succeeded || second->status != Status::Running ||
						first->last_tick != 3 || second->last_tick != 3) {
					return false;
				}
			} else if (first->status != Status::Cancelled || second->status != Status::Cancelled ||
					first->last_tick != 2 || second->last_tick != 2) {
				return false;
			}
			if (control.capture_sequences()) {
				return false;
			}
		}
		const auto image = runtime->capture();
		const bool lost = route == Route::Replace && tick >= 2;
		const TagSnapshot tags{ { marked, lost ? std::vector<StableId>{ 20 } : std::vector<StableId>{ 20, 70 } },
			{ empty_tag, {} } };
		if (!live::committed(control, tick) || !image || image->tick != tick ||
				image->records != control.world()->snapshot() || image->retired_ids != control.world()->retired_ids() ||
				image->components != components || image->tags != tags || !runtime->tags() ||
				runtime->tags()->capacity() != 4 || !runtime->tags()->contains(slow, marked) ||
				!runtime->world()->alive(slow) || runtime->world()->alive(fast) == lost ||
				!matches(control, *view, 70, fast) || !matches(control, *view, 20, slow)) {
			return false;
		}
	}
	const auto a = view->sequence(70);
	const auto b = view->sequence(20);
	if (!a || !b) {
		return false;
	}
	if (route == Route::Replace) {
		// The surviving actor loses its original target, even though 71 reuses the slot.
		const auto replacement = runtime->world()->find(71);
		return runtime->world()->alive(replacement) && replacement.slot == fast.slot &&
				replacement.generation != fast.generation && !view->sequence(71) &&
				a->status == Status::Cancelled && a->last_tick == 2 &&
				a->trace == live::Trace{ live::fast[0], live::fast[1], { 2, Event::Cancelled, "zeta", 1 } } &&
				b->status == Status::Cancelled && b->last_tick == 2 &&
				b->trace == live::Trace{ live::slow[0], { 2, Event::Cancelled, "start", 0 } };
	}
	return a->status == Status::Succeeded && a->last_tick == 3 && a->trace == live::fast &&
			b->status == Status::Succeeded && b->last_tick == 5 && b->trace == live::slow;
}

} // namespace egp::native_world_test::sequence_capture_cases

inline bool run_sequence_capture_cases() {
	namespace cases = egp::native_world_test::sequence_capture_cases;
	const bool normal = cases::fork(cases::Route::Normal);
	const bool loss = cases::fork(cases::Route::Replace);
	return normal && loss;
}
