#pragma once

#include "core/egp_world/runtime_restore.h"

#include <cstddef>
#include <memory>
#include <utility>
#include <vector>

namespace egp::native_world_test::terrain_restored_cases {

using Count = FixedStep::Count;
inline constexpr TagId marked{ 51 };
inline const TypeDescriptor payload{ 41, "terrain.restored", 1, ValueKind::StableId };

struct Image {
	WorldCheckpoint saved;
	Handle original{};
};

inline bool capture(CheckpointScene &scene, Image &out) {
	auto &world = scene.world();
	const auto root = world.create(10, { 2, 0, 0 });
	out.original = world.create(20, { 0, 3, 0 }, root);
	if (!world.alive(root) || !world.alive(out.original) || !world.destroy(world.create(90)) ||
			!scene.components().insert(out.original, payload.id, StableId{ 77 }, ComponentSwitch{ false }) ||
			!scene.configure_tags({ marked }, 2) || !scene.tags()->add(out.original, marked)) {
		return false;
	}
	const auto image = scene.capture(7);
	if (!image) {
		return false;
	}
	out.saved = *image;
	return true;
}

inline bool at(const FixedStep &clock, Count tick, Count debt, Count fraction, bool paused) {
	return clock.valid() && clock.duration() == 10 && clock.begun() == tick && clock.completed() == tick &&
			clock.scheduled() == tick + debt && clock.outstanding() == debt &&
			clock.remainder() == fraction && clock.paused() == paused;
}

// Only the submitted producer retains this token after jobs() returns.
struct Probe {
	std::weak_ptr<const Snapshot> retained;
	std::vector<Count> calls;

	std::vector<TickSystem> jobs(const Snapshot &rows) {
		auto expected = std::make_shared<const Snapshot>(rows);
		retained = expected;
		return { { Phase::Simulate, 1, [this, expected](const TickInput &input) {
			calls.push_back(input.delta == 10 && input.snapshot == *expected ? input.tick : 0);
			return Commands{};
		}, {}, {}, {} } };
	}

	bool discarded() const { return calls.empty() && retained.expired(); }
};

inline bool retry(TypeRegistry &types, const Image &image, Handle other, bool bound, bool paused, std::size_t workers) {
	const auto selected = terrain::GeneratorBinding::make(terrain::current_identity());
	const TagPolicy policy{ { marked }, 2 };
	auto clock = FixedStep::from_completed(10, 1, 7);
	if (!selected || !clock) {
		return false;
	}
	if (paused) {
		if (!clock->advance(23)) {
			return false;
		}
		clock->pause();
	}
	const auto *original = clock.get();
	const auto initial = [&](const FixedStep &value) {
		return &value == original && at(value, 7, paused ? 2 : 0, paused ? 3 : 0, paused);
	};
	const auto attempt = [&](bool checked, Probe &probe) {
		auto systems = probe.jobs(image.saved.records);
		return checked ? RestoredRuntime::create_bound(types, *selected, image.saved, clock, workers, std::move(systems), policy) :
						 RestoredRuntime::create(types, image.saved, clock, workers, std::move(systems), policy);
	};
	Probe rejected, accepted;
	if (!initial(*clock) || attempt(!bound, rejected) || !clock || !initial(*clock) || !rejected.discarded()) {
		return false;
	}
	// Same image and clock. Only the receiver selection changes.
	auto runtime = attempt(bound, accepted);
	if (!runtime || clock || !runtime->running() || !initial(runtime->clock()) || !runtime->world() ||
			!runtime->components() || !runtime->tags() || runtime->capture() != image.saved ||
			!accepted.calls.empty() || accepted.retained.expired()) {
		return false;
	}
	const auto &world = *runtime->world();
	const auto child = world.find(20);
	if (world.epoch() <= image.original.epoch || world.epoch() <= other.epoch || !world.alive(child) ||
			world.alive(image.original) || world.alive(other) || world.parent(child) != world.find(10) ||
			world.world_position(child) != Vec3{ 2, 3, 0 } || world.generator() != image.saved.generator ||
			world.events() != std::vector<Event>{ { EventKind::Restored, 0, 0 } } ||
			runtime->components()->activation(child, payload.id) != ComponentSwitch{ false } ||
			!runtime->tags()->contains(child, marked) || runtime->tags()->contains(image.original, marked)) {
		return false;
	}
	auto expected = image.saved;
	const auto committed = [&](Count tick, Count debt, Count fraction, const std::vector<Count> &calls) {
		expected.tick = tick;
		return runtime->running() && &runtime->clock() == original && at(runtime->clock(), tick, debt, fraction, false) &&
				accepted.calls == calls && rejected.discarded() && runtime->capture() == expected &&
				runtime->world()->find(20) == child;
	};
	if (paused) {
		if (!runtime->advance(100) || !initial(runtime->clock()) || !accepted.calls.empty() ||
				runtime->capture() != image.saved) {
			return false;
		}
		runtime->resume();
		if (!runtime->advance(0) || !committed(8, 1, 3, { 8 }) ||
				!runtime->advance(0) || !committed(9, 0, 3, { 8, 9 }) ||
				!runtime->advance(6) || !committed(9, 0, 9, { 8, 9 }) ||
				!runtime->advance(1) || !committed(10, 0, 0, { 8, 9, 10 })) {
			return false;
		}
	} else if (!runtime->advance(10) || !committed(8, 0, 0, { 8 })) {
		return false;
	}
	runtime.reset();
	return accepted.retained.expired() && rejected.discarded();
}

inline bool refusals(TypeRegistry &types, const WorldCheckpoint &saved, std::size_t workers) {
	const auto selected = terrain::GeneratorBinding::make(terrain::current_identity());
	const TagPolicy policy{ { marked }, 2 };
	auto clock = FixedStep::from_completed(10, 1, 7);
	Probe plain, changed, invalid;
	if (!selected || !clock || !saved.generator) {
		return false;
	}
	const auto branch = RestoredRuntime::from_checkpoint(types, saved, 10, 1, workers, plain.jobs(saved.records), policy);
	if (branch || !plain.discarded()) {
		return false;
	}
	const auto *original = clock.get();
	auto wrong = saved;
	++wrong.generator->algorithm_revision;
	const auto mismatch = RestoredRuntime::create_bound(types, *selected, wrong, clock, workers, changed.jobs(saved.records), policy);
	if (mismatch || clock.get() != original || !at(*clock, 7, 0, 0, false) || !changed.discarded()) {
		return false;
	}
	// Correct identity but a duplicate producer fails after private scene restore.
	auto duplicate = invalid.jobs(saved.records);
	duplicate.push_back(duplicate.front());
	const auto bad_graph = RestoredRuntime::create_bound(types, *selected, saved, clock, workers, std::move(duplicate), policy);
	return !bad_graph && clock.get() == original && at(*clock, 7, 0, 0, false) && invalid.discarded();
}

inline bool exercise(std::size_t workers) {
	TypeRegistry types;
	if (types.register_type(payload) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	Image plain, bound;
	{
		const auto binding = terrain::GeneratorBinding::make(terrain::current_identity());
		if (!binding) {
			return false;
		}
		CheckpointScene ordinary(types), selected(types, *binding);
		if (!capture(ordinary, plain) || !capture(selected, bound)) {
			return false;
		}
	}
	WorldCheckpoint expected{ 7, { { 10, 0, { 2, 0, 0 } }, { 20, 10, { 0, 3, 0 } } },
		{ { payload, { { 20, StableId{ 77 }, ComponentSwitch{ false } } } } }, { 90 }, TagSnapshot{ { marked, { 20 } } } };
	if (plain.saved != expected) {
		return false;
	}
	expected.generator = terrain::current_identity();
	if (bound.saved != expected) {
		return false;
	}
	const bool ordinary = retry(types, plain, bound.original, false, false, workers);
	const bool selected = retry(types, bound, plain.original, true, false, workers);
	const bool ordinary_paused = retry(types, plain, bound.original, false, true, workers);
	const bool selected_paused = retry(types, bound, plain.original, true, true, workers);
	const bool refused = refusals(types, bound.saved, workers);
	return ordinary && selected && ordinary_paused && selected_paused && refused;
}

} // namespace egp::native_world_test::terrain_restored_cases

inline bool run_terrain_restored_cases() {
	namespace cases = egp::native_world_test::terrain_restored_cases;
	const bool serial = cases::exercise(1);
	const bool parallel = cases::exercise(2);
	return serial && parallel;
}
