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

inline bool check_disabled_whole_column() {
	const TypeDescriptor velocity{ 41, "test.switch_velocity", 1, ValueKind::Vec3 };
	const ComponentValue value{ Vec3{ 4, 5, 6 } };
	const ComponentSwitch enabled;
	const ComponentSwitch disabled{ false };
	TypeRegistry types;
	if (!check(types.register_type(velocity) == RegistrationResult::Added && types.freeze(),
					"freeze the schema for a sole disabled component column")) {
		return false;
	}

	CheckpointScene scene(types);
	const Handle owner = scene.world().create(10);
	const auto epoch = scene.world().epoch();
	const auto empty = scene.capture(0);
	if (!check(scene.world().alive(owner) && empty && empty->components.empty() &&
					scene.components().insert(owner, velocity.id, value, disabled),
					"add the only row of a previously absent column in disabled state")) {
		return false;
	}

	const auto present = scene.capture(1);
	const ComponentChange add{ velocity, 10, std::nullopt, value, enabled, disabled };
	if (!check(present && present->records == empty->records && present->retired_ids == empty->retired_ids &&
					present->components == ComponentSnapshot{ { velocity, { { 10, value, disabled } } } } &&
					component_only(diff_checkpoints(*empty, epoch, *present, scene.world().epoch()), epoch, { add }) &&
					scene.components().remove(owner, velocity.id),
					"whole-column addition carries the disabled bit only on the present side")) {
		return false;
	}

	const auto removed = scene.capture(2);
	const ComponentChange remove{ velocity, 10, value, std::nullopt, disabled, enabled };
	return check(removed && removed->components.empty() && removed->records == empty->records &&
					removed->retired_ids == empty->retired_ids && scene.world().alive(owner) &&
					!scene.components().activation(owner, velocity.id) &&
					component_only(diff_checkpoints(*present, epoch, *removed, scene.world().epoch()), epoch, { remove }),
			"whole-column removal preserves the owner and carries the disabled bit only on the old side");
}

inline bool check_identical_disabled_reset() {
	const TypeDescriptor velocity{ 41, "test.switch_velocity", 1, ValueKind::Vec3 };
	const ComponentValue value{ Vec3{ 4, 5, 6 } };
	const ComponentSwitch disabled{ false };
	TypeRegistry types;
	if (!check(types.register_type(velocity) == RegistrationResult::Added && types.freeze(),
					"freeze the schema for the disabled reset")) {
		return false;
	}

	CheckpointScene scene(types);
	const Handle owner = scene.world().create(10, { 2, 0, 0 });
	if (!check(scene.components().insert(owner, velocity.id, value, disabled), "seed one disabled component before restore")) {
		return false;
	}
	const auto old_epoch = scene.world().epoch();
	const auto before = scene.capture(4);
	const ComponentSnapshot expected{ { velocity, { { 10, value, disabled } } } };
	ChangeStream stream(2, old_epoch);
	SaveCursor save;
	QueryCursor query;
	const auto baseline = stream.position();
	if (!check(before && before->components == expected && stream.resync(save, baseline) &&
					stream.resync(query, baseline) && scene.restore(*before, before->tick),
					"bind both readers and restore the exact checkpoint into a fresh World")) {
		return false;
	}

	const Handle fresh = scene.world().find(10);
	const auto new_epoch = scene.world().epoch();
	const auto restored = scene.capture(4);
	if (!check(new_epoch != old_epoch && !scene.world().alive(owner) && scene.world().alive(fresh) &&
					scene.components().activation(fresh, velocity.id) == disabled &&
					scene.components().find(fresh, velocity.id) == value && restored == before &&
					component_only(diff_checkpoints(*before, old_epoch, *before, old_epoch), old_epoch, {}),
					"restore preserves the disabled checkpoint exactly, while the same-epoch control emits nothing")) {
		return false;
	}

	const StateDelta reset = diff_checkpoints(*before, old_epoch, *restored, new_epoch);
	const ComponentChange unchanged_disabled{ velocity, 10, value, value, disabled, disabled };
	if (!check(reset.records.reset() && reset.records.before_epoch == old_epoch &&
					reset.records.after_epoch == new_epoch && reset.before_tick == 4 && reset.after_tick == 4 &&
					reset.records.changes.size() == 1 && reset.records.changes.front().id == 10 &&
					reset.records.changes.front().before && reset.records.changes.front().after &&
					reset.components == std::vector<ComponentChange>{ unchanged_disabled } &&
					reset.retired_added.empty() && reset.retired_removed.empty(),
					"before resync the reset delta carries both identical values with both activation flags off") ||
			!check(stream.publish_state(reset) == PublishStatus::Published, "publish the epoch boundary")) {
		return false;
	}

	const auto save_reset = stream.read(save);
	const auto query_reset = stream.read(query);
	if (!check(save_reset.status == ChangeStatus::ResyncRequired && query_reset.status == ChangeStatus::ResyncRequired &&
					save_reset.position.epoch == new_epoch && query_reset.position.epoch == new_epoch &&
					save_reset.position.sequence == 1 && query_reset.position.sequence == 1 &&
					!save_reset.delta && !save_reset.state && !query_reset.delta && !query_reset.state &&
					!stream.resync(save, baseline),
					"reset is a baseline boundary for both readers, not a replayable delivery")) {
		return false;
	}
	const auto new_baseline = stream.position();
	return check(stream.resync(save, new_baseline) && caught_up(stream.read(save), new_epoch, 1) &&
					stream.read(query).status == ChangeStatus::ResyncRequired &&
					stream.resync(query, new_baseline) && caught_up(stream.read(query), new_epoch, 1),
			"readers resync independently at the restored disabled checkpoint");
}


} // namespace egp::native_world_test::switch_stream_cases

inline bool run_switch_stream_cases() {
	return egp::native_world_test::switch_stream_cases::exercise() &&
			egp::native_world_test::switch_stream_cases::check_disabled_whole_column() &&
			egp::native_world_test::switch_stream_cases::check_identical_disabled_reset();
}
