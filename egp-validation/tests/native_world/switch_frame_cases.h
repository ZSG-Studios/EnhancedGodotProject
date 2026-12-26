#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/read_frame.h"
#include "core/egp_world/world_runtime.h"

#include <array>
#include <iostream>
#include <thread>
#include <utility>
#include <vector>

namespace egp::native_world_test::switch_frame_cases {

inline const TypeDescriptor velocity{ 41, "test.velocity", 1, ValueKind::Vec3 };
inline const TypeDescriptor marker{ 42, "test.marker", 1, ValueKind::StableId };
inline const Vec3 low_value{ 1, 2, 3 };
inline const Vec3 high_value{ 4, 5, 6 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world switch frame: " << description << '\n';
	}
	return condition;
}

inline bool exercise(std::size_t workers) {
	TypeRegistry types;
	if (!check(types.register_type(velocity) == RegistrationResult::Added &&
						types.register_type(marker) == RegistrationResult::Added && types.freeze(),
				"freeze the component schemas")) {
		return false;
	}
	FixedStep clock(10, 1);
	CheckpointScene scene(types);
	const ReadOwner high{ 20, scene.world().create(20) };
	const ReadOwner low{ 10, scene.world().create(10) };
	const std::vector<ReadOwner> both{ low, high };
	const std::vector<ReadOwner> none;
	if (!check(scene.world().alive(low.handle) && scene.world().alive(high.handle) &&
						scene.components().insert(high.handle, velocity.id, high_value) &&
						scene.components().insert(low.handle, velocity.id, low_value) &&
						scene.components().insert(low.handle, marker.id, StableId{ 77 }),
				"seed two enabled rows and an independent marker")) {
		return false;
	}

	const auto records = scene.world().snapshot();
	const auto journal = scene.world().events();
	const auto hash = scene.world().state_hash();
	const auto structural_unchanged = [&] {
		return scene.world().snapshot() == records && scene.world().events() == journal &&
				scene.world().state_hash() == hash && scene.world().find(low.id) == low.handle &&
				scene.world().find(high.id) == high.handle && clock.completed() == 0;
	};
	const std::vector<TypeId> selected{ velocity.id, marker.id, parent_type_id, local_position_type_id };
	const auto active = ReadFrame::capture(scene, types, clock, selected);
	const auto *historical = active ? active->find(low, velocity.id) : nullptr;
	if (!check(historical && *historical == ComponentValue{ low_value } &&
						active->query({ velocity.id }) == both &&
						active->query({ marker.id, velocity.id }) == std::vector<ReadOwner>{ low },
				"retain a historical active frame ordered by stable ID") ||
			!check(scene.components().set_enabled(low.handle, velocity.id, false) == SwitchResult::Changed &&
							scene.components().set_enabled(low.handle, velocity.id, false) == SwitchResult::Unchanged &&
							structural_unchanged(),
					"disable one row without changing the World or repeating the switch")) {
		return false;
	}

	const auto partial = ReadFrame::capture(scene, types, clock, selected);
	const auto saved = scene.capture(clock.completed());
	if (!check(partial && saved && partial->tick() == active->tick() && partial->epoch() == active->epoch() &&
						partial->query({ velocity.id }) == std::vector<ReadOwner>{ high } &&
						partial->query({ velocity.id, marker.id }) == none &&
						partial->query({ marker.id }) == std::vector<ReadOwner>{ low } &&
						partial->query({ parent_type_id, local_position_type_id }) == both &&
						!partial->find(low, velocity.id) &&
						scene.components().find(low.handle, velocity.id) == ComponentValue{ low_value } &&
						scene.components().activation(low.handle, velocity.id) == ComponentSwitch{ false } &&
						active->find(low, velocity.id) == historical && *historical == ComponentValue{ low_value },
				"fresh capture filters the disabled row while raw storage and historical reads retain its value") ||
			!check(scene.components().set_enabled(high.handle, velocity.id, false) == SwitchResult::Changed,
					"disable the last active row")) {
		return false;
	}

	const auto empty = ReadFrame::capture(scene, types, clock, { velocity.id });
	const auto *schema = empty ? empty->descriptor(velocity.id) : nullptr;
	if (!check(schema && *schema == velocity && empty->query({ velocity.id }) == none &&
						!empty->query({ marker.id }) && !empty->find(low, velocity.id) && !empty->find(high, velocity.id) &&
						structural_unchanged(),
				"fully disabled projection is typed and empty, while an undeclared query is absent")) {
		return false;
	}

	std::array<std::thread::id, 2> threads{};
	bool velocity_ok = false;
	bool parent_ok = false;
	std::vector<ReadOwner> expected;
	const auto coordinator = std::this_thread::get_id();
	Scheduler scheduler(workers);
	const ReadSystem reader{ 1, { velocity.id }, {}, [&](const ReadFrame &view) {
		threads[0] = std::this_thread::get_id();
		const auto *type = view.descriptor(velocity.id);
		const auto *value = view.find(low, velocity.id);
		velocity_ok = type && *type == velocity && view.query({ velocity.id }) == expected &&
				!view.query({ parent_type_id }) && !view.find(high, velocity.id) &&
				(expected.empty() ? value == nullptr : value && *value == ComponentValue{ low_value });
		return Commands{};
	} };
	ReadSystem peer{ 2, { parent_type_id }, {}, [&](const ReadFrame &view) {
		threads[1] = std::this_thread::get_id();
		parent_ok = view.query({ parent_type_id }) == both &&
				!view.descriptor(velocity.id) && !view.query({ velocity.id }) && !view.find(low, velocity.id);
		return Commands{};
	} };
	const auto observe = [&] {
		threads = {};
		velocity_ok = false;
		parent_ok = false;
		return run_read_stage(scene, types, clock, scheduler, Phase::Prepare, { peer, reader }) &&
				velocity_ok && parent_ok && threads[0] != std::thread::id{} && threads[1] != std::thread::id{} &&
				threads[0] != coordinator && threads[1] != coordinator &&
				((threads[0] == threads[1]) == (workers == 1)) && structural_unchanged();
	};

	if (!check(observe(), "workers distinguish an empty declared component column from an undeclared one")) {
		return false;
	}
	peer.writes = { velocity.id };
	threads = {};
	if (!check(!run_read_stage(scene, types, clock, scheduler, Phase::Prepare, { reader, peer }) &&
						threads == std::array<std::thread::id, 2>{} && structural_unchanged(),
				"an empty column still participates in read/write conflict checks")) {
		return false;
	}
	peer.writes.clear();
	expected = { low };
	if (!check(scene.components().set_enabled(low.handle, velocity.id, true) == SwitchResult::Changed &&
						scene.components().set_enabled(low.handle, velocity.id, true) == SwitchResult::Unchanged &&
						observe() && empty->query({ velocity.id }) == none,
				"workers see the original value after re-enable and the older empty frame stays empty") ||
			!check(scene.restore(*saved, saved->tick), "restore the checkpoint containing the disabled low row")) {
		return false;
	}

	const ReadOwner rebound_low{ low.id, scene.world().find(low.id) };
	const ReadOwner rebound_high{ high.id, scene.world().find(high.id) };
	const auto restored = ReadFrame::capture(scene, types, clock, selected);
	if (!check(restored && restored->epoch() != active->epoch() &&
						restored->query({ velocity.id }) == std::vector<ReadOwner>{ rebound_high } &&
						!restored->find(rebound_low, velocity.id) && !restored->find(high, velocity.id) &&
						scene.components().set_enabled(low.handle, velocity.id, true) == SwitchResult::Rejected &&
						!active->find(rebound_low, velocity.id) && active->find(low, velocity.id) == historical &&
						*historical == ComponentValue{ low_value } && partial->query({ velocity.id }) == std::vector<ReadOwner>{ high },
				"restore preserves activation under fresh handles and historical frames retain their original bindings")) {
		return false;
	}
	if (!check(scene.components().set_enabled(rebound_low.handle, velocity.id, true) == SwitchResult::Changed,
				"re-enable the restored row via its fresh handle")) {
		return false;
	}
	const auto reenabled = ReadFrame::capture(scene, types, clock, { velocity.id });
	const auto *value = reenabled ? reenabled->find(rebound_low, velocity.id) : nullptr;
	return check(value && *value == ComponentValue{ low_value } &&
							reenabled->query({ velocity.id }) == std::vector<ReadOwner>{ rebound_low, rebound_high },
			"re-enabled restored projection contains both original rows");
}

inline bool check_runtime_seed() {
	RuntimeConfig config;
	config.scene = { { 10, 0, {} } };
	config.types = { velocity };
	config.components = { { 10, velocity.id, low_value, ComponentSwitch{ false } } };
	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)), "start a real runtime with an initially disabled component")) {
		return false;
	}
	const auto frame = ReadFrame::capture(runtime, { velocity.id });
	const auto *schema = frame ? frame->descriptor(velocity.id) : nullptr;
	const Handle owner = runtime.world()->find(10);
	return check(schema && *schema == velocity && frame->query({ velocity.id }) == std::vector<ReadOwner>{} &&
							!frame->find({ 10, owner }, velocity.id) &&
							runtime.components()->find(owner, velocity.id) == ComponentValue{ low_value },
			"runtime capture preserves a typed empty view while raw storage retains the seed");
}

} // namespace egp::native_world_test::switch_frame_cases

inline bool run_switch_frame_cases() {
	using namespace egp::native_world_test::switch_frame_cases;
	return exercise(1) && exercise(2) && check_runtime_seed();
}
