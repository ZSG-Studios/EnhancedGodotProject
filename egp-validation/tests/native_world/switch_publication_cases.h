#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/level_transition.h"
#include "core/egp_world/structural_batch.h"
#include "core/egp_world/world_runtime.h"

#include <iostream>
#include <limits>
#include <utility>
#include <vector>

namespace egp::native_world_test::switch_publication_cases {

inline constexpr TypeId velocity = 41;
inline constexpr StableId enabled_id = 10;
inline constexpr StableId disabled_id = 11;
inline constexpr Vec3 enabled_value{ 1, 2, 3 };
inline constexpr Vec3 disabled_value{ 4, 5, 6 };
inline constexpr ComponentSwitch off{ false };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world switch_publication: " << description << '\n';
	}
	return condition;
}

inline TypeDescriptor descriptor() {
	return { velocity, "test.switch.velocity", 1, ValueKind::Vec3 };
}

inline ComponentSnapshot expected_components() {
	return { { descriptor(), { { enabled_id, enabled_value }, { disabled_id, disabled_value, off } } } };
}

inline bool has_mixed_rows(const World &world, const ComponentStore &store) {
	const Handle a = world.find(enabled_id);
	const Handle b = world.find(disabled_id);
	return world.alive(a) && world.alive(b) && store.find(a, velocity) == ComponentValue{ enabled_value } &&
			store.find(b, velocity) == ComponentValue{ disabled_value } &&
			store.activation(a, velocity) == ComponentSwitch{} && store.activation(b, velocity) == off;
}

inline bool check_startup() {
	RuntimeConfig config;
	config.scene = { { enabled_id, 0, { 2, 0, 0 } }, { disabled_id, enabled_id, { 0, 3, 0 } } };
	config.types = { descriptor() };
	config.components = {
		{ enabled_id, velocity, enabled_value },
		{ disabled_id, velocity, disabled_value, off },
	};
	auto invalid = config;
	invalid.components.back().value = Vec3{ 0, std::numeric_limits<double>::infinity(), 0 };
	WorldRuntime failed;
	if (!check(!failed.start(std::move(invalid)) && !failed.running() && !failed.world() &&
						!failed.components() && !failed.clock() && !failed.registry() && !capture_runtime_checkpoint(failed),
				"fresh startup rejects a last disabled nonfinite row and exposes no providers")) {
		return false;
	}

	WorldRuntime runtime;
	if (!check(runtime.start(std::move(config)) && runtime.running() && runtime.world() && runtime.components(),
				"start a fresh runtime with omitted and explicit disabled activation")) {
		return false;
	}
	const auto saved = capture_runtime_checkpoint(runtime);
	const std::vector<Event> journal{ { EventKind::Created, enabled_id, 0 }, { EventKind::Created, disabled_id, enabled_id } };
	return check(has_mixed_rows(*runtime.world(), *runtime.components()) && saved && saved->tick == 0 &&
							saved->components == expected_components() && runtime.world()->events() == journal,
					"startup retains both values and activation flags with only baseline creation events");
}

inline bool check_structural_rollback() {
	TypeRegistry registry;
	if (!check(registry.register_type(descriptor()) == RegistrationResult::Added && registry.freeze(),
				"freeze the structural component schema")) {
		return false;
	}
	World world;
	ComponentStore store(world, registry);
	const Handle anchor = world.create(50, { 2, 0, 0 });
	const Handle retired = world.create(60);
	const Vec3 anchor_value{ 9, 8, 7 };
	if (!check(world.alive(anchor) && world.destroy(retired) && store.insert(anchor, velocity, anchor_value, off),
				"seed an existing disabled row and a reusable slot")) {
		return false;
	}
	constexpr TemporaryId a{ 1 };
	constexpr TemporaryId b{ 2 };
	const std::vector<SpawnRow> rows{
		{ b, disabled_id, { 0, 3, 0 }, a },
		{ a, enabled_id, {}, anchor },
	};
	const std::vector<SpawnSeed> seeds{ { a, velocity, enabled_value }, { b, velocity, disabled_value, off } };
	auto invalid = seeds;
	invalid.back().value = Vec3{ std::numeric_limits<double>::quiet_NaN(), 0, 0 };
	const auto snapshot = world.snapshot();
	const auto hash = world.state_hash();
	const auto epoch = world.epoch();
	const auto events = world.events();
	const auto reservations = world.retired_ids();
	const auto prior_rows = store.snapshot(velocity);
	const auto unchanged = [&] {
		return world.snapshot() == snapshot && world.state_hash() == hash && world.epoch() == epoch &&
				world.events() == events && world.retired_ids() == reservations && world.find(50) == anchor &&
				world.children(anchor).empty() && world.find(enabled_id) == Handle{} &&
				world.find(disabled_id) == Handle{} && store.snapshot(velocity) == prior_rows &&
				store.activation(anchor, velocity) == off;
	};
	const auto rejected = commit_structural_batch(world, store, rows, invalid);
	if (!check(rejected.status == BatchStatus::ComponentRejected && rejected.bindings.empty() && unchanged(),
				"disabled NaN still rejects the whole fresh structural batch")) {
		return false;
	}
	auto duplicate = seeds;
	duplicate.push_back({ a, velocity, enabled_value, off });
	const auto repeated = commit_structural_batch(world, store, rows, duplicate);
	if (!check(repeated.status == BatchStatus::ComponentRejected && repeated.bindings.empty() && unchanged(),
				"opposite switches do not make a duplicated owner/type publishable")) {
		return false;
	}

	auto expected_events = events;
	expected_events.push_back({ EventKind::Created, enabled_id, 50 });
	expected_events.push_back({ EventKind::Created, disabled_id, enabled_id });
	const auto accepted = commit_structural_batch(world, store, rows, seeds);
	const auto fresh_rows = store.snapshot(velocity);
	return check(accepted.status == BatchStatus::Committed && accepted.bindings.size() == 2 &&
							accepted.bindings.front().handle == world.find(enabled_id) &&
							accepted.bindings.front().handle.slot == retired.slot &&
							accepted.bindings.front().handle.generation == retired.generation + 1 &&
							!world.alive(retired) && world.find(50) == anchor && world.epoch() == epoch &&
							world.events() == expected_events && has_mixed_rows(world, store) && fresh_rows.size() == 3 &&
							store.find(anchor, velocity) == ComponentValue{ anchor_value } && store.activation(anchor, velocity) == off,
					"retry uses the untouched slot and publishes hierarchy and switches with one event per entity");
}

inline documents::Draft make_level(documents::Instance instance, Vec3 origin) {
	using namespace documents;
	const Pin pin{ Doc{ 1 }, 1 };
	return Draft(Scene{ pin, instance, { { pin, {
		{ Object{ 1 }, {}, origin, "root" },
		{ Object{ 2 }, Object{ 1 }, { 0, 3, 0 }, "child" },
	}, {} } } }, enabled_id);
}

inline bool check_handoff() {
	using namespace documents;
	TypeRegistry registry;
	if (!check(registry.register_type(descriptor()) == RegistrationResult::Added && registry.freeze(),
				"freeze the level handoff schema")) {
		return false;
	}
	FixedStep clock(10, 2);
	LevelTransition levels(registry, clock);
	const auto source = make_level(Instance{ 1 }, { 2, 0, 0 });
	const auto target = make_level(Instance{ 2 }, { 7, 0, 0 });
	const std::vector<Cell> cells{ Cell{ 1 } };
	const auto level_rows = expected_components();
	const std::vector<Event> created{ { EventKind::Created, enabled_id, 0 }, { EventKind::Created, disabled_id, enabled_id } };
	const auto start = levels.prepare(source, cells, level_rows);
	if (!check(start && levels.publish(start) && levels.world() && levels.components(),
				"publish the source level with mixed activation")) {
		return false;
	}
	const Handle old_child = levels.world()->find(disabled_id);
	const auto saved = levels.capture();
	if (!check(saved && saved->components == level_rows && levels.world()->events() == created &&
						levels.components()->activation(old_child, velocity) == off,
				"capture the original mixed rows and one creation event per member")) {
		return false;
	}

	auto bad_rows = saved->components;
	bad_rows.front().rows.back().value = Vec3{ 0, 0, -std::numeric_limits<double>::infinity() };
	const auto unchanged = [&] {
		return levels.instance() == Instance{ 1 } && levels.world()->epoch() == start &&
				levels.world()->find(disabled_id) == old_child && levels.world()->events() == created && levels.capture() == saved;
	};
	const auto cancelled = levels.prepare(target, cells, saved->components);
	if (!check(cancelled && unchanged() && levels.cancel(cancelled) && !levels.publish(cancelled) &&
						!levels.prepare(target, cells, bad_rows) && unchanged(),
				"cancelled and invalid destination seeds preserve the source level and its journal")) {
		return false;
	}
	const auto next = levels.prepare(target, cells, saved->components);
	if (!check(next && next != cancelled && unchanged() && levels.publish(next) && !levels.publish(next) &&
						levels.instance() == Instance{ 2 } && levels.world()->epoch() == next && !levels.world()->alive(old_child),
				"publish captured source rows once in a new destination epoch")) {
		return false;
	}

	const Handle new_child = levels.world()->find(disabled_id);
	const Handle new_root = levels.world()->find(enabled_id);
	const auto destination = levels.capture();
	if (!check(destination && destination->components == level_rows && levels.world()->events() == created &&
						levels.world()->world_position(new_child) == Vec3{ 7, 3, 0 } &&
						levels.components()->find(new_child, velocity) == ComponentValue{ disabled_value } &&
						levels.components()->activation(new_child, velocity) == off &&
						levels.components()->activation(new_root, velocity) == ComponentSwitch{},
				"destination retains the disabled payload without a second publication event")) {
		return false;
	}
	CheckpointScene restored(registry);
	return check(restored.restore(*destination, destination->tick) && restored.capture(destination->tick) == destination &&
							!restored.world().alive(new_child) && has_mixed_rows(restored.world(), restored.components()) &&
							restored.world().events() == std::vector<Event>{ { EventKind::Restored, 0, 0 } },
					"checkpoint restore rebinds disabled rows and emits only one restore event");
}

} // namespace egp::native_world_test::switch_publication_cases

inline bool run_switch_publication_cases() {
	using namespace egp::native_world_test::switch_publication_cases;
	return check_startup() && check_structural_rollback() && check_handoff();
}
