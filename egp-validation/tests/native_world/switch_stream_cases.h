#pragma once

#include "core/egp_world/change_stream.h"

#include <iostream>

namespace egp::native_world_test::switch_stream_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world switch stream: " << description << '\n';
	}
	return condition;
}

inline bool component_only(const StateDelta &delta, std::uint64_t epoch,
		const std::vector<ComponentChange> &expected) {
	return delta.records.before_epoch == epoch && delta.records.after_epoch == epoch &&
			delta.records.changes.empty() && delta.components == expected &&
			delta.retired_added.empty() && delta.retired_removed.empty();
}

inline bool ready(const ChangeRead &item, std::uint64_t epoch, std::uint64_t sequence,
		const ComponentChange &expected) {
	return item.status == ChangeStatus::Ready && item.position.epoch == epoch &&
			item.position.sequence == sequence && item.state && item.delta.get() == &item.state->records &&
			component_only(*item.state, epoch, { expected });
}

inline bool caught_up(const ChangeRead &item, std::uint64_t epoch, std::uint64_t sequence) {
	return item.status == ChangeStatus::CaughtUp && item.position.epoch == epoch &&
			item.position.sequence == sequence && !item.delta && !item.state;
}

inline bool exercise() {
	const TypeDescriptor velocity{ 41, "test.switch_velocity", 1, ValueKind::Vec3 };
	const ComponentValue value{ Vec3{ 4, 5, 6 } };
	const ComponentValue stable_value{ Vec3{ 7, 8, 9 } };
	const ComponentSwitch enabled;
	const ComponentSwitch disabled{ false };
	TypeRegistry types;
	if (!check(types.register_type(velocity) == RegistrationResult::Added && types.freeze(),
					"freeze the schema for real checkpoint captures")) {
		return false;
	}
	CheckpointScene scene(types);
	const Handle owner = scene.world().create(10);
	const Handle unchanged_owner = scene.world().create(20);
	const Handle optional_owner = scene.world().create(30);
	auto &store = scene.components();
	if (!check(store.insert(owner, velocity.id, value) && store.insert(unchanged_owner, velocity.id, stable_value) &&
					scene.world().alive(optional_owner) && !store.activation(optional_owner, velocity.id) &&
					!store.find(optional_owner, velocity.id) &&
					store.set_enabled(optional_owner, velocity.id, false) == SwitchResult::Rejected,
					"an absent component on a live owner cannot be toggled")) {
		return false;
	}
	const auto epoch = scene.world().epoch();
	const auto initial_events = scene.world().events();
	const auto initial = scene.capture(0);
	const ComponentSnapshot enabled_rows{ { velocity, { { 10, value, enabled }, { 20, stable_value, enabled } } } };
	const ComponentSnapshot disabled_rows{ { velocity, { { 10, value, disabled }, { 20, stable_value, enabled } } } };
	if (!check(initial && initial->components == enabled_rows && initial->retired_ids.empty(),
					"capture the enabled baseline and an unchanged control row")) {
		return false;
	}
	ChangeStream stream(2, epoch);
	SaveCursor save;
	QueryCursor query;
	const auto baseline = stream.position();
	if (!check(stream.resync(save, baseline) && stream.resync(query, baseline) &&
					store.set_enabled(owner, velocity.id, false) == SwitchResult::Changed && scene.world().alive(owner) &&
					store.activation(owner, velocity.id) == disabled && store.find(owner, velocity.id) == value,
					"disable retains both the live owner and its original value")) {
		return false;
	}

	const auto off = scene.capture(1);
	if (!check(off && off->records == initial->records && off->components == disabled_rows &&
					off->retired_ids == initial->retired_ids,
					"checkpoint stores the disabled bit without altering the live entity projection")) {
		return false;
	}
	const ComponentChange turn_off{ velocity, 10, value, value, enabled, disabled };
	const ComponentChange no_switch{ velocity, 10, value, value, enabled, enabled };
	const StateDelta first = diff_checkpoints(*initial, epoch, *off, scene.world().epoch());
	if (!check(component_only(first, epoch, { turn_off }) && turn_off != no_switch &&
					first.before_tick == 0 && first.after_tick == 1 &&
					stream.publish_state(first) == PublishStatus::Published &&
					store.set_enabled(owner, velocity.id, false) == SwitchResult::Unchanged,
					"emit only the changed switch, and suppress repeated disable")) {
		return false;
	}

	const auto repeated = scene.capture(2);
	if (!check(repeated && repeated->records == off->records && repeated->components == off->components &&
					repeated->retired_ids == off->retired_ids && scene.world().events() == initial_events &&
					component_only(diff_checkpoints(*off, epoch, *repeated, scene.world().epoch()), epoch, {}) &&
					stream.position().sequence == 1,
					"no-op leaves no checkpoint change to publish and consumes no stream sequence")) {
		return false;
	}
	const auto held = stream.read(query);
	const auto save_first = stream.read(save);
	if (!check(ready(held, epoch, 1, turn_off) && ready(save_first, epoch, 1, turn_off) &&
					held.state == save_first.state && !stream.acknowledge(query, save_first) &&
					stream.acknowledge(save, save_first) && caught_up(stream.read(save), epoch, 1) &&
					ready(stream.read(query), epoch, 1, turn_off) &&
					store.set_enabled(owner, velocity.id, true) == SwitchResult::Changed,
					"save acknowledges disable independently and query retains the original receipt")) {
		return false;
	}

	const auto on = scene.capture(3);
	if (!check(on && on->records == initial->records && on->components == initial->components &&
					on->retired_ids == initial->retired_ids && scene.world().events() == initial_events &&
					component_only(diff_checkpoints(*initial, epoch, *on, scene.world().epoch()), epoch, {}),
					"identical start and end checkpoint payloads hide the intermediate switch in an endpoint diff")) {
		return false;
	}
	const ComponentChange turn_on{ velocity, 10, value, value, disabled, enabled };
	const StateDelta second = diff_checkpoints(*repeated, epoch, *on, scene.world().epoch());
	if (!check(component_only(second, epoch, { turn_on }) && second.before_tick == 2 && second.after_tick == 3 &&
					stream.publish_state(second) == PublishStatus::Published && stream.position().sequence == 2 &&
					ready(held, epoch, 1, turn_off),
					"publish exactly two transitions and keep the historical disabled payload immutable")) {
		return false;
	}
	const auto save_second = stream.read(save);
	if (!check(ready(save_second, epoch, 2, turn_on) && stream.acknowledge(save, save_second) &&
					caught_up(stream.read(save), epoch, 2) && !stream.acknowledge(save, save_second) &&
					ready(stream.read(query), epoch, 1, turn_off) && stream.acknowledge(query, held),
					"save consumes both transitions without consuming query's first receipt")) {
		return false;
	}
	const auto query_second = stream.read(query);
	if (!check(ready(query_second, epoch, 2, turn_on) && query_second.state == save_second.state &&
					!stream.acknowledge(query, save_second) && stream.acknowledge(query, query_second) &&
					caught_up(stream.read(query), epoch, 2) && caught_up(stream.read(save), epoch, 2),
					"query independently consumes both events in sequence and stops at two")) {
		return false;
	}

	if (!check(store.insert(optional_owner, velocity.id, value, disabled) &&
					store.activation(optional_owner, velocity.id) == disabled && store.find(optional_owner, velocity.id) == value,
					"explicitly disabled membership is present, unlike the initial absent row")) {
		return false;
	}
	const auto present = scene.capture(4);
	const ComponentChange add_disabled{ velocity, 30, std::nullopt, value, enabled, disabled };
	const ComponentChange remove_disabled{ velocity, 30, value, std::nullopt, disabled, enabled };
	if (!check(present && component_only(diff_checkpoints(*on, epoch, *present, scene.world().epoch()), epoch, { add_disabled }) &&
					store.remove(optional_owner, velocity.id) && scene.world().alive(optional_owner) &&
					!store.activation(optional_owner, velocity.id) && !store.find(optional_owner, velocity.id),
					"disabled membership can be added and removed without retiring its owner")) {
		return false;
	}
	const auto absent = scene.capture(5);
	if (!check(absent && absent->components == on->components && absent->retired_ids.empty() &&
					component_only(diff_checkpoints(*present, epoch, *absent, scene.world().epoch()), epoch, { remove_disabled }) &&
					store.insert(optional_owner, velocity.id, value, disabled),
					"component removal reports absent after with a canonical unused flag and no retirement")) {
		return false;
	}
	const auto before_retire = scene.capture(6);
	if (!check(before_retire && scene.world().destroy(optional_owner) && !scene.world().alive(optional_owner) &&
					!store.activation(optional_owner, velocity.id) && !store.find(optional_owner, velocity.id) &&
					store.set_enabled(optional_owner, velocity.id, true) == SwitchResult::Rejected,
					"retired owner cannot resolve or re-enable the formerly disabled component")) {
		return false;
	}
	const auto retired = scene.capture(7);
	if (!check(retired && retired->components == absent->components && retired->retired_ids == std::vector<StableId>{ 30 },
					"checkpoint distinguishes retired owner metadata from an absent component on a live owner")) {
		return false;
	}
	const StateDelta retirement = diff_checkpoints(*before_retire, epoch, *retired, scene.world().epoch());
	return check(!retirement.records.reset() && retirement.records.changes.size() == 1 &&
					retirement.records.changes.front().id == 30 && retirement.records.changes.front().before &&
					!retirement.records.changes.front().after && retirement.components == std::vector<ComponentChange>{ remove_disabled } &&
					retirement.retired_added == std::vector<StableId>{ 30 } && retirement.retired_removed.empty(),
			"retirement carries the entity removal, component removal and retired ID separately");
}

} // namespace egp::native_world_test::switch_stream_cases

inline bool run_switch_stream_cases() {
	return egp::native_world_test::switch_stream_cases::exercise();
}
