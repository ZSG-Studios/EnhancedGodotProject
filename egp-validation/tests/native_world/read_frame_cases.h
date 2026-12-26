#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/read_frame.h"

#include <array>
#include <iostream>
#include <thread>
#include <vector>

namespace egp::native_world_test::read_frame_cases {

inline constexpr TypeId velocity = 3;
inline constexpr TypeId marker = 4;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world read frame: " << description << '\n';
	}
	return condition;
}

inline bool exercise(std::size_t workers) {
	TypeRegistry types;
	if (!check(types.register_type({ velocity, "test.velocity", 1, ValueKind::Vec3 }) == RegistrationResult::Added &&
						types.register_type({ marker, "test.marker", 1, ValueKind::StableId }) == RegistrationResult::Added &&
						types.freeze(),
				"freeze both component schemas")) {
		return false;
	}

	FixedStep clock(10, 1);
	CheckpointScene scene(types);
	const Handle high = scene.world().create(20);
	const Handle low = scene.world().create(10);
	const ReadOwner low_owner{ 10, low };
	const ReadOwner high_owner{ 20, high };
	const Vec3 original{ 1, 0, 0 }, updated{ 2, 0, 0 }, peer_value{ 7, 0, 0 };
	if (!check(scene.world().alive(high) && scene.world().alive(low) &&
						scene.components().insert(high, velocity, peer_value) &&
						scene.components().insert(low, velocity, original) &&
						scene.components().insert(low, marker, StableId{ 77 }),
				"seed identical local transforms and different component payloads")) {
		return false;
	}

	const auto records = scene.world().snapshot();
	const auto journal = scene.world().events();
	const auto hash = scene.world().state_hash();
	const auto old = ReadFrame::capture(scene, types, clock, { marker, velocity, local_position_type_id });
	const auto saved = scene.capture(clock.completed());
	ReadOwner wrong_generation = low_owner;
	++wrong_generation.handle.generation;
	const std::vector<ReadOwner> both{ low_owner, high_owner };
	if (!check(old && saved && old->tick() == clock.completed() && old->epoch() == scene.world().epoch() &&
						old->query({ velocity }) == both &&
						old->query({ velocity, marker }) == std::vector<ReadOwner>{ low_owner } &&
						old->query({ marker, velocity }) == std::vector<ReadOwner>{ low_owner } &&
						!old->query({ velocity, velocity }) && !old->query({}) &&
						!old->find({ 10, high }, velocity) && !old->find(wrong_generation, velocity),
				"query intersects selected columns in stable order and rejects mismatched identities and selections") ||
			!check(!ReadFrame::capture(scene, types, clock, {}) &&
							!ReadFrame::capture(scene, types, clock, { velocity, velocity }) &&
							!ReadFrame::capture(scene, types, clock, { 99 }),
					"capture rejects empty, duplicate and unknown read selections")) {
		return false;
	}
	const ComponentValue *historical_value = old->find(low_owner, velocity);
	if (!check(historical_value && *historical_value == ComponentValue{ original },
				"retain a pointer into the immutable frame")) {
		return false;
	}

	std::array<std::thread::id, 2> worker_threads{};
	std::vector<ReadOwner> observed;
	std::optional<ComponentValue> observed_low;
	bool velocity_restricted = false;
	bool parent_restricted = false;
	const auto coordinator = std::this_thread::get_id();
	Scheduler scheduler(workers);
	const ReadSystem reader{ 1, { velocity }, {}, [&](const ReadFrame &view) {
		worker_threads[0] = std::this_thread::get_id();
		const auto rows = view.query({ velocity });
		if (rows) {
			observed = *rows;
		}
		if (const auto *value = view.find(low_owner, velocity)) {
			observed_low = *value;
		}
		const auto *peer = view.find(high_owner, velocity);
		velocity_restricted = rows && peer && *peer == ComponentValue{ peer_value } &&
				view.descriptor(velocity) && !view.descriptor(marker) && !view.query({ marker }) &&
				!view.find(low_owner, marker) && !view.descriptor(local_position_type_id);
		return Commands{};
	} };
	ReadSystem structural{ 2, { parent_type_id }, {}, [&](const ReadFrame &view) {
		worker_threads[1] = std::this_thread::get_id();
		const auto *parent = view.find(low_owner, parent_type_id);
		parent_restricted = view.query({ parent_type_id }) == both &&
				parent && *parent == ComponentValue{ StableId{ 0 } } &&
				!view.descriptor(velocity) && !view.query({ velocity }) && !view.find(low_owner, velocity);
		return Commands{};
	} };

	const auto observe = [&](const std::vector<ReadOwner> &owners, std::optional<ComponentValue> value) {
		observed.clear();
		observed_low.reset();
		worker_threads = {};
		velocity_restricted = false;
		parent_restricted = false;
		return run_read_stage(scene, types, clock, scheduler, Phase::Prepare, { structural, reader }) &&
				observed == owners && observed_low == value && velocity_restricted && parent_restricted &&
				worker_threads[0] != std::thread::id{} && worker_threads[1] != std::thread::id{} &&
				worker_threads[0] != coordinator && worker_threads[1] != coordinator &&
				((worker_threads[0] == worker_threads[1]) == (workers == 1)) &&
				scene.world().snapshot() == records && scene.world().events() == journal && scene.world().state_hash() == hash;
	};
	if (!check(observe(both, ComponentValue{ original }), "workers read the seeded component values in restricted views") ||
			!check(scene.components().remove(low, velocity) && scene.components().insert(low, velocity, updated) &&
							observe(both, ComponentValue{ updated }),
					"fresh worker views see a component-only update without structural changes") ||
			!check(scene.components().remove(low, velocity) && observe({ high_owner }, std::nullopt),
					"fresh worker views omit the removed component while retaining other rows")) {
		return false;
	}

	structural.writes = { velocity };
	worker_threads = {};
	if (!check(!run_read_stage(scene, types, clock, scheduler, Phase::Prepare, { reader, structural }) &&
						worker_threads == std::array<std::thread::id, 2>{} &&
						scene.world().snapshot() == records && scene.world().events() == journal,
				"conflicting write declaration refuses the stage before either callback") ||
			!check(clock.advance(10) && clock.begin_tick() == 1 &&
							!ReadFrame::capture(scene, types, clock, { velocity }) && clock.complete_tick(1),
					"capture refuses an in-flight tick")) {
		return false;
	}

	if (!check(scene.restore(*saved, saved->tick), "restore the original checkpoint into a new World epoch")) {
		return false;
	}
	const auto fresh = ReadFrame::capture(scene, types, clock, { velocity });
	const Handle rebound = scene.world().find(10);
	const auto *current = fresh ? fresh->find({ 10, rebound }, velocity) : nullptr;
	return check(fresh && fresh->tick() == 1 && fresh->epoch() != old->epoch() &&
							scene.world().alive(rebound) && !scene.world().alive(low) &&
							!fresh->find(low_owner, velocity) && !old->find({ 10, rebound }, velocity) &&
							current && *current == ComponentValue{ original },
				   "fresh frame rejects stale handles and historical frame rejects new handles") &&
			check(old->find(low_owner, velocity) == historical_value &&
							*historical_value == ComponentValue{ original } && old->query({ velocity }) == both,
					"retained historical frame and its pointers survive component removal and World replacement");
}

inline bool check_deferred_removal() {
	TypeRegistry types;
	if (!check(types.register_type({ velocity, "test.velocity", 1, ValueKind::Vec3 }) == RegistrationResult::Added &&
						types.freeze(),
				"freeze the deferred-removal component schema")) {
		return false;
	}

	FixedStep clock(10, 1);
	CheckpointScene scene(types);
	World &world = scene.world();
	ComponentStore &store = scene.components();
	const Vec3 original{ 3, 4, 5 }, replacement_value{ 6, 7, 8 };
	const Handle removed = world.create(10);
	if (!check(world.alive(removed) && store.insert(removed, velocity, original),
				"seed a component on the deferred-removal owner")) {
		return false;
	}

	const ReadOwner historical_owner{ 10, removed };
	const auto historical = ReadFrame::capture(scene, types, clock, { velocity });
	const auto *copied = historical ? historical->find(historical_owner, velocity) : nullptr;
	if (!check(copied && *copied == ComponentValue{ original }, "retain an owned frame before the structural barrier")) {
		return false;
	}

	Scheduler scheduler(1);
	bool worker_read = false;
	const auto coordinator = std::this_thread::get_id();
	const ReadSystem remove_after_read{ 1, { velocity }, {}, [&](const ReadFrame &view) {
		const auto *value = view.find(historical_owner, velocity);
		worker_read = std::this_thread::get_id() != coordinator && value && *value == ComponentValue{ original };
		return worker_read ? Commands{ Destroy{ historical_owner.id } } : Commands{};
	} };
	if (!check(run_read_stage(scene, types, clock, scheduler, Phase::Prepare, { remove_after_read }) &&
						worker_read && !world.alive(removed) && world.find(10) == Handle{} &&
						world.events() == std::vector<Event>{ { EventKind::Created, 10, 0 }, { EventKind::Destroyed, 10, 0 } },
				"worker reads the component before its deferred Destroy publishes")) {
		return false;
	}
	const auto after_removal = ReadFrame::capture(scene, types, clock, { velocity });
	if (!check(after_removal && after_removal->query({ velocity }) == std::vector<ReadOwner>{} &&
						!after_removal->find(historical_owner, velocity) && !store.find(removed, velocity) &&
						store.prune_stale() == 1 && store.prune_stale() == 0,
				"fresh capture hides the removed owner's row before the coordinator prunes it")) {
		return false;
	}

	const Handle replacement = world.create(20);
	if (!check(world.alive(replacement) && replacement.epoch == removed.epoch && replacement.slot == removed.slot &&
						replacement.generation > removed.generation && store.insert(replacement, velocity, replacement_value),
				"a new generation reuses the destroyed owner's exact slot")) {
		return false;
	}
	const auto before_stale_write = scene.capture(clock.completed());
	const auto journal = world.events();
	const ReadOwner replacement_owner{ 20, replacement };
	const auto fresh = ReadFrame::capture(scene, types, clock, { velocity });
	const auto *live_value = fresh ? fresh->find(replacement_owner, velocity) : nullptr;
	return check(before_stale_write && live_value && *live_value == ComponentValue{ replacement_value } &&
							!store.insert(historical_owner.handle, velocity, Vec3{}) &&
							!store.remove(historical_owner.handle, velocity) && !world.destroy(historical_owner.handle) &&
							scene.capture(clock.completed()) == before_stale_write && world.events() == journal &&
							world.find(20) == replacement && world.alive(replacement) &&
							store.find(replacement, velocity) == ComponentValue{ replacement_value },
				   "stale live writes cannot alter the replacement component or World") &&
			check(historical->query({ velocity }) == std::vector<ReadOwner>{ historical_owner } &&
							historical->find(historical_owner, velocity) == copied && *copied == ComponentValue{ original } &&
							!historical->find(replacement_owner, velocity) && !fresh->find(historical_owner, velocity),
					"the older owned frame remains readable and distinct after prune and slot reuse");
}


} // namespace egp::native_world_test::read_frame_cases

inline bool run_read_frame_cases() {
	using egp::native_world_test::read_frame_cases::exercise;
	return exercise(1) && exercise(2) && egp::native_world_test::read_frame_cases::check_deferred_removal();
}
