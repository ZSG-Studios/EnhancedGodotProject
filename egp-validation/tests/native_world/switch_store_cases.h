#pragma once

#include "core/egp_world/checkpoint.h"

#include <iostream>
#include <vector>

namespace egp::native_world_test::switch_store_cases {

inline const TypeDescriptor velocity{ 41, "test.switch.velocity", 1, ValueKind::Vec3 };
inline const ComponentValue payload{ Vec3{ 1.25, -2.5, 3.75 } };
inline const ComponentValue distinct_payload{ Vec3{ -4, 0, 6 } };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world switch store: " << description << '\n';
	}
	return condition;
}

inline bool register_velocity(TypeRegistry &registry) {
	return check(registry.register_type(velocity) == RegistrationResult::Added && registry.freeze(),
			"freeze the velocity schema");
}

inline bool check_store_operations() {
	TypeRegistry registry;
	if (!register_velocity(registry)) {
		return false;
	}
	World world;
	World other_world;
	ComponentStore store(world, registry);
	const Handle owner = world.create(10);
	const Handle empty = world.create(20);
	const Handle foreign = other_world.create(10);
	const auto world_before = world.snapshot();
	const auto events_before = world.events();
	const ComponentSwitch disabled{ false };

	if (!check(world.id(owner) == 10 && world.id(empty) == 20 && other_world.id(foreign) == 10 &&
						store.insert(owner, velocity.id, payload) &&
						store.activation(owner, velocity.id) == ComponentSwitch{} &&
						store.set_enabled(owner, velocity.id, true) == SwitchResult::Unchanged &&
						store.snapshot(velocity.id) == std::vector<ComponentRow>{ { 10, owner, payload } },
				"legacy insert defaults to enabled and setting enabled again is unchanged")) {
		return false;
	}

	const std::vector<ComponentRow> expected_disabled{ { 10, owner, payload, disabled } };
	if (!check(store.set_enabled(owner, velocity.id, false) == SwitchResult::Changed &&
						store.activation(owner, velocity.id) == disabled &&
						store.find(owner, velocity.id) == payload &&
						store.snapshot(velocity.id) == expected_disabled,
				"disable changes activation and retains the original raw payload and owner") ||
			!check(store.set_enabled(owner, velocity.id, false) == SwitchResult::Unchanged &&
							!store.insert(owner, velocity.id, distinct_payload) &&
							store.snapshot(velocity.id) == expected_disabled,
					"repeated disable and duplicate insert preserve the disabled row") ||
			!check(store.set_enabled(empty, velocity.id, true) == SwitchResult::Rejected &&
							store.set_enabled(owner, parent_type_id, false) == SwitchResult::Rejected &&
							store.set_enabled(foreign, velocity.id, true) == SwitchResult::Rejected &&
							!store.activation(empty, velocity.id) && !store.activation(owner, parent_type_id) &&
							!store.activation(foreign, velocity.id) && !store.find(foreign, velocity.id) &&
							!store.remove(foreign, velocity.id) &&
							store.snapshot(velocity.id) == expected_disabled &&
							world.snapshot() == world_before && world.events() == events_before,
					"absent, built-in and foreign targets cannot mutate the store or World")) {
		return false;
	}

	if (!check(store.remove(owner, velocity.id) && !store.remove(owner, velocity.id) &&
						!store.find(owner, velocity.id) && !store.activation(owner, velocity.id) &&
						store.set_enabled(owner, velocity.id, true) == SwitchResult::Rejected &&
						store.snapshot(velocity.id).empty() && world.alive(owner),
				"remove a disabled row and leave its owner alive") ||
			!check(store.insert(owner, velocity.id, payload, disabled) &&
							store.snapshot(velocity.id) == expected_disabled && world.destroy(owner),
					"insert explicit disabled state and retire its owner")) {
		return false;
	}

	const Handle reused = world.create(30);
	return check(world.alive(reused) && reused.slot == owner.slot && reused.generation != owner.generation &&
							!store.find(owner, velocity.id) && !store.activation(owner, velocity.id) &&
							!store.activation(reused, velocity.id) && store.snapshot(velocity.id).empty() &&
							store.insert(reused, velocity.id, distinct_payload) &&
							store.set_enabled(owner, velocity.id, false) == SwitchResult::Rejected &&
							!store.remove(owner, velocity.id) &&
							store.snapshot(velocity.id) == std::vector<ComponentRow>{ { 30, reused, distinct_payload } },
					"an unpruned disabled row is invisible and stale handles cannot affect a reused slot");
}

inline bool check_checkpoint_round_trip() {
	TypeRegistry registry;
	if (!register_velocity(registry)) {
		return false;
	}
	CheckpointScene scene(registry);
	const Handle old_owner = scene.world().create(10, { 2, 0, 0 });
	const Handle old_peer = scene.world().create(20);
	const ComponentSwitch disabled{ false };
	constexpr std::uint64_t tick = 7;

	if (!check(scene.components().insert(old_owner, velocity.id, payload) &&
						scene.components().insert(old_peer, velocity.id, distinct_payload) &&
						scene.components().set_enabled(old_owner, velocity.id, false) == SwitchResult::Changed,
				"create one disabled row and one implicit enabled peer for checkpoint")) {
		return false;
	}

	const WorldCheckpoint expected{
		tick,
		{ { 10, 0, { 2, 0, 0 } }, { 20, 0, {} } },
		{ { velocity, { { 10, payload, disabled }, { 20, distinct_payload } } } },
	};
	const auto saved = scene.capture(tick);
	if (!check(saved == expected, "capture retains the disabled payload and the legacy enabled record") ||
			!check(scene.components().remove(old_owner, velocity.id) &&
							scene.components().insert(old_owner, velocity.id, distinct_payload) &&
							scene.capture(tick) != saved,
					"replace the live row with a different enabled payload before restore") ||
			!check(scene.restore(*saved, tick), "restore the captured checkpoint")) {
		return false;
	}

	const Handle owner = scene.world().find(10);
	const Handle peer = scene.world().find(20);
	auto &restored = scene.components();
	if (!check(scene.restored_tick() == tick && scene.world().alive(owner) && scene.world().alive(peer) &&
						owner.epoch != old_owner.epoch && !scene.world().alive(old_owner) &&
						!restored.find(old_owner, velocity.id) && !restored.activation(old_owner, velocity.id) &&
						restored.set_enabled(old_owner, velocity.id, true) == SwitchResult::Rejected &&
						restored.find(owner, velocity.id) == payload &&
						restored.activation(owner, velocity.id) == disabled &&
						restored.activation(peer, velocity.id) == ComponentSwitch{} &&
						scene.capture(tick) == expected,
				"restore exact values and activation under fresh handles and reject the old epoch")) {
		return false;
	}

	WorldCheckpoint enabled = expected;
	enabled.components.front().rows.front().activation = ComponentSwitch{};
	return check(restored.set_enabled(owner, velocity.id, true) == SwitchResult::Changed &&
							restored.set_enabled(owner, velocity.id, true) == SwitchResult::Unchanged &&
							restored.find(owner, velocity.id) == payload &&
							scene.capture(tick) == enabled && saved == expected,
					"re-enable the restored row without changing its payload, peer or saved checkpoint");
}

} // namespace egp::native_world_test::switch_store_cases

inline bool run_switch_store_cases() {
	using namespace egp::native_world_test::switch_store_cases;
	const bool store_passed = check_store_operations();
	const bool checkpoint_passed = check_checkpoint_round_trip();
	return store_passed && checkpoint_passed;
}
