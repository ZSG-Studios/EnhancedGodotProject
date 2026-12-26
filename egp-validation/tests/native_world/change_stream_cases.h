#pragma once

#include "core/egp_world/change_stream.h"

#include <iostream>
#include <optional>

namespace egp::native_world_test::change_stream_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world change stream: " << description << '\n';
	}
	return condition;
}

inline bool status_at(const ChangeRead &item, ChangeStatus status, std::uint64_t epoch, std::uint64_t sequence) {
	return item.status == status && item.position.epoch == epoch && item.position.sequence == sequence &&
			static_cast<bool>(item.delta) == (status == ChangeStatus::Ready);
}

inline bool added_at(const ChangeRead &item, std::uint64_t epoch, std::uint64_t sequence, Record record, Vec3 world) {
	if (!status_at(item, ChangeStatus::Ready, epoch, sequence) || item.delta->before_epoch != epoch ||
			item.delta->after_epoch != epoch || item.delta->changes.size() != 1) {
		return false;
	}
	const RecordChange &row = item.delta->changes.front();
	return row.id == record.id && !row.before && row.after && row.after->record == record && row.after->world == world;
}

inline bool exercise() {
	World world;
	const Handle root = world.create(10, { 2, 0, 0 });
	if (!check(world.alive(root), "create the authoritative baseline")) {
		return false;
	}
	const auto epoch = world.epoch();
	ChangeStream stream(2, epoch);
	DisplayCursor display;
	SaveCursor save;
	const auto baseline = stream.position();
	const Snapshot initial = world.snapshot();
	Snapshot displayed = initial;
	Snapshot saved = initial;
	if (!check(initial == Snapshot{ { 10, 0, { 2, 0, 0 } } } &&
					status_at(stream.read(display), ChangeStatus::ResyncRequired, epoch, 0) &&
					status_at(stream.read(save), ChangeStatus::ResyncRequired, epoch, 0) &&
					stream.resync(display, baseline) && stream.resync(save, baseline),
					"install the same authoritative snapshot independently at both cursors")) {
		return false;
	}

	const Record child_record{ 20, 10, { 0, 3, 0 } };
	const Handle child = world.create(child_record.id, child_record.local, root);
	const Snapshot with_child = world.snapshot();
	auto addition = diff_snapshots(initial, epoch, with_child, world.epoch());
	if (!check(world.alive(child) && with_child == Snapshot{ initial.front(), child_record } && stream.publish(addition),
					"publish the real child addition at sequence one")) {
		return false;
	}
	addition.changes.clear();
	const auto save_first = stream.read(save);
	const auto save_repeat = stream.read(save);
	const auto display_first = stream.read(display);
	const Vec3 child_world{ 2, 3, 0 };
	if (!check(added_at(save_first, epoch, 1, child_record, child_world) &&
					added_at(save_repeat, epoch, 1, child_record, child_world) &&
					added_at(display_first, epoch, 1, child_record, child_world) &&
					save_first.delta == save_repeat.delta && save_first.delta == display_first.delta &&
					!stream.acknowledge(display, save_first) && !stream.acknowledge(save, display_first),
					"reads share immutable values and cannot acknowledge across readers")) {
		return false;
	}
	saved.push_back(save_first.delta->changes.front().after->record);
	if (!check(saved == with_child && displayed == initial && stream.acknowledge(save, save_repeat) &&
					!stream.acknowledge(save, save_first) &&
					status_at(stream.read(save), ChangeStatus::CaughtUp, epoch, 1) &&
					added_at(stream.read(display), epoch, 1, child_record, child_world),
					"save acknowledges once while display retains its own first unread addition") ||
			!check(world.destroy(child) && world.snapshot() == initial &&
					stream.publish(diff_snapshots(with_child, epoch, world.snapshot(), world.epoch())),
					"publish the real child removal at sequence two")) {
		return false;
	}
	const auto save_removal = stream.read(save);
	if (!check(status_at(save_removal, ChangeStatus::Ready, epoch, 2) &&
					save_removal.delta->before_epoch == epoch && save_removal.delta->after_epoch == epoch &&
					save_removal.delta->changes.size() == 1,
					"save can read the retained removal independently")) {
		return false;
	}
	const auto &removed = save_removal.delta->changes.front();
	if (!check(removed.id == child_record.id && removed.before && !removed.after &&
					removed.before->record == child_record && removed.before->world == child_world &&
					added_at(stream.read(display), epoch, 1, child_record, child_world),
					"both publications fit the window and removal preserves its old pose")) {
		return false;
	}
	const Record replacement_record{ 30, 0, { 7, 0, 0 } };
	if (!check(world.alive(world.create(replacement_record.id, replacement_record.local)) &&
					stream.publish(diff_snapshots(initial, epoch, world.snapshot(), world.epoch())),
					"publish a third change to evict the oldest of two retained publications")) {
		return false;
	}
	const Snapshot retained_baseline = world.snapshot();
	const auto head_before_reset = stream.position();
	if (!check(retained_baseline == Snapshot{ initial.front(), replacement_record } &&
					status_at(stream.read(display), ChangeStatus::Expired, epoch, 3) &&
					status_at(stream.read(save), ChangeStatus::Ready, epoch, 2) &&
					stream.read(save).delta == save_removal.delta && !stream.acknowledge(display, display_first) &&
					added_at(display_first, epoch, 1, child_record, child_world) && !stream.resync(display, baseline),
					"expiry is reader-specific and an evicted payload stays readable but cannot be acknowledged")) {
		return false;
	}

	displayed = retained_baseline;
	if (!check(stream.resync(display, head_before_reset) &&
					status_at(stream.read(display), ChangeStatus::CaughtUp, epoch, 3) &&
					world.restore(retained_baseline),
					"recover display from the current snapshot, then restore the same records into a fresh World epoch")) {
		return false;
	}
	const auto new_epoch = world.epoch();
	const Snapshot restored = world.snapshot();
	const auto reset = diff_snapshots(retained_baseline, epoch, restored, new_epoch);
	if (!check(new_epoch != epoch && !world.alive(root) && restored == displayed && reset.reset() &&
					reset.changes.size() == restored.size() && stream.publish(reset) &&
					status_at(stream.read(display), ChangeStatus::ResyncRequired, new_epoch, 4) &&
					status_at(stream.read(save), ChangeStatus::ResyncRequired, new_epoch, 4) &&
					!stream.acknowledge(save, save_removal) && !stream.resync(save, head_before_reset),
					"reset advances sequence, discards replay and rejects old cursor receipts and baselines")) {
		return false;
	}

	const auto recovered = stream.position();
	displayed = restored;
	saved = restored;
	if (!check(stream.resync(display, recovered) && stream.resync(save, recovered) &&
					status_at(stream.read(display), ChangeStatus::CaughtUp, new_epoch, 4) &&
					status_at(stream.read(save), ChangeStatus::CaughtUp, new_epoch, 4),
					"both readers install the restored authoritative snapshot before continuing")) {
		return false;
	}

	const Record next_record{ 40, 10, { 0, 0, 4 } };
	if (!check(world.alive(world.create(next_record.id, next_record.local, world.find(10))) &&
					stream.publish(diff_snapshots(restored, new_epoch, world.snapshot(), world.epoch())),
					"publish a real addition against the fresh epoch")) {
		return false;
	}
	const auto display_next = stream.read(display);
	const auto save_next = stream.read(save);
	const Vec3 next_world{ 2, 0, 4 };
	if (!check(added_at(display_next, new_epoch, 5, next_record, next_world) &&
					added_at(save_next, new_epoch, 5, next_record, next_world),
					"both readers receive the next-epoch payload at sequence five")) {
		return false;
	}
	displayed.push_back(display_next.delta->changes.front().after->record);
	if (!check(displayed == world.snapshot() && saved == restored && stream.acknowledge(display, display_next) &&
					status_at(stream.read(display), ChangeStatus::CaughtUp, new_epoch, 5) &&
					added_at(stream.read(save), new_epoch, 5, next_record, next_world),
					"display acknowledgement after recovery does not consume the save update")) {
		return false;
	}
	saved.push_back(save_next.delta->changes.front().after->record);
	return check(saved == displayed && stream.acknowledge(save, save_next) &&
					status_at(stream.read(save), ChangeStatus::CaughtUp, new_epoch, 5),
			"save independently catches up to the recovered authoritative state");
}

inline bool check_state_only_publications() {
	const TypeDescriptor velocity{ 41, "test.change_velocity", 1, ValueKind::Vec3 };
	TypeRegistry types;
	if (!check(types.register_type(velocity) == RegistrationResult::Added && types.freeze(),
					"freeze the schema for authoritative checkpoint captures")) {
		return false;
	}
	CheckpointScene scene(types);
	const Handle owner = scene.world().create(10, { 2, 0, 0 });
	const auto epoch = scene.world().epoch();
	const auto baseline = scene.capture(0);
	if (!check(scene.world().alive(owner) && baseline &&
					baseline->records == Snapshot{ { 10, 0, { 2, 0, 0 } } } &&
					baseline->components.empty() && baseline->retired_ids.empty(),
					"capture a one-entity baseline with no component or retirement rows")) {
		return false;
	}

	ChangeStream stream(1, epoch);
	std::optional<DisplayCursor> display(std::in_place);
	SaveCursor save;
	const auto origin = stream.position();
	const ComponentValue value{ Vec3{ 4, 5, 6 } };
	if (!check(stream.resync(*display, origin) && stream.resync(save, origin) &&
					scene.components().insert(owner, velocity.id, value),
					"bind two readers and change only the owner's typed component")) {
		return false;
	}
	const auto with_component = scene.capture(1);
	if (!check(with_component && with_component->records == baseline->records &&
					with_component->retired_ids == baseline->retired_ids &&
					with_component->components == ComponentSnapshot{ { velocity, { { 10, value } } } },
					"component capture changes while the live entity projection stays identical")) {
		return false;
	}
	const auto component_added = diff_checkpoints(*baseline, epoch, *with_component, scene.world().epoch());
	if (!check(stream.publish_state(component_added) == PublishStatus::Published, "publish the component-only delta")) {
		return false;
	}

	std::shared_ptr<const StateDelta> held;
	{
		const auto save_add = stream.read(save);
		const auto display_add = stream.read(*display);
		if (!check(status_at(save_add, ChangeStatus::Ready, epoch, 1) &&
						status_at(display_add, ChangeStatus::Ready, epoch, 1) &&
						save_add.state && save_add.state == display_add.state && save_add.delta == display_add.delta &&
						save_add.delta.get() == &save_add.state->records && save_add.delta->changes.empty() &&
						save_add.state->before_tick == 0 && save_add.state->after_tick == 1 &&
						save_add.state->components.size() == 1 && save_add.state->retired_added.empty() &&
						save_add.state->retired_removed.empty(),
						"both readers see one immutable component change with an empty record projection")) {
			return false;
		}
		const auto &row = save_add.state->components.front();
		if (!check(row.type == velocity && row.owner == 10 && !row.before && row.after == value &&
						!stream.acknowledge(*display, save_add) && stream.acknowledge(save, save_add) &&
						status_at(stream.read(*display), ChangeStatus::Ready, epoch, 1),
						"save acknowledges its component receipt without consuming display's update")) {
			return false;
		}
		// Retain only the complete-state alias, not the ChangeRead or record alias.
		held = display_add.state;
	}
	const std::size_t first_bytes = stream.live_bytes();
	const Handle temporary = scene.world().create(20);
	if (!check(scene.world().alive(temporary) && scene.world().destroy(temporary),
					"create and remove a temporary entity between captures")) {
		return false;
	}
	const auto with_retirement = scene.capture(2);
	if (!check(with_retirement && with_retirement->records == with_component->records &&
					with_retirement->components == with_component->components &&
					with_retirement->retired_ids == std::vector<StableId>{ 20 },
					"retirement metadata changes while records and component rows stay identical")) {
		return false;
	}
	const auto retired = diff_checkpoints(*with_component, epoch, *with_retirement, scene.world().epoch());
	if (!check(stream.publish_state(retired) == PublishStatus::Published &&
					stream.live_payloads() == 2 && first_bytes > 0 && stream.live_bytes() > first_bytes &&
					status_at(stream.read(*display), ChangeStatus::Expired, epoch, 2) &&
					held->components.front().after == value,
					"eviction expires display's cursor but the state alias retains its payload within the two-window bound")) {
		return false;
	}
	{
		const auto save_retirement = stream.read(save);
		if (!check(status_at(save_retirement, ChangeStatus::Ready, epoch, 2) && save_retirement.state &&
						save_retirement.delta->changes.empty() && save_retirement.state->components.empty() &&
						save_retirement.state->before_tick == 1 && save_retirement.state->after_tick == 2 &&
						save_retirement.state->retired_added == std::vector<StableId>{ 20 } &&
						save_retirement.state->retired_removed.empty() && stream.acknowledge(save, save_retirement),
						"save receives and acknowledges the exact retirement-only publication")) {
			return false;
		}
	}

	if (!check(scene.components().remove(owner, velocity.id), "remove the component without changing the entity projection")) {
		return false;
	}
	const auto without_component = scene.capture(3);
	if (!check(without_component && without_component->records == baseline->records &&
					without_component->components.empty() && without_component->retired_ids == with_retirement->retired_ids,
					"capture the removal with unchanged records and retirement metadata")) {
		return false;
	}
	const auto removal = diff_checkpoints(*with_retirement, epoch, *without_component, scene.world().epoch());
	const auto head = stream.position();
	const auto bytes_before_retry = stream.live_bytes();
	if (!check(stream.publish_state(removal) == PublishStatus::Backpressure &&
					stream.position().epoch == epoch && stream.position().sequence == 2 &&
					stream.live_payloads() == 2 && stream.live_bytes() == bytes_before_retry &&
					status_at(stream.read(*display), ChangeStatus::Expired, epoch, 2) &&
					status_at(stream.read(save), ChangeStatus::CaughtUp, epoch, 2),
					"retained reader blocks a third live payload without changing head, cursors or accounting")) {
		return false;
	}

	display.reset();
	if (!check(status_at(stream.read(save), ChangeStatus::CaughtUp, epoch, 2) &&
					stream.live_payloads() == 2 && stream.live_bytes() == bytes_before_retry &&
					stream.publish_state(removal) == PublishStatus::Backpressure && stream.position().sequence == 2,
					"cancelling display leaves save intact and an outstanding payload still blocks publication")) {
		return false;
	}
	display.emplace();
	auto displayed = *with_retirement;
	if (!check(status_at(stream.read(*display), ChangeStatus::ResyncRequired, epoch, 2) &&
					displayed.records == without_component->records && stream.resync(*display, head) &&
					status_at(stream.read(save), ChangeStatus::CaughtUp, epoch, 2),
					"a replacement display cursor installs the accepted head without resetting save")) {
		return false;
	}
	held.reset();
	if (!check(stream.live_payloads() == 1 && stream.live_bytes() < bytes_before_retry &&
					stream.publish_state(removal) == PublishStatus::Published && stream.live_payloads() == 1,
					"release the evicted reader payload and retry the identical rejected publication")) {
		return false;
	}
	const auto display_remove = stream.read(*display);
	const auto save_remove = stream.read(save);
	if (!check(status_at(display_remove, ChangeStatus::Ready, epoch, 3) &&
					status_at(save_remove, ChangeStatus::Ready, epoch, 3) && display_remove.state &&
					display_remove.state == save_remove.state && display_remove.delta->changes.empty() &&
					display_remove.state->before_tick == 2 && display_remove.state->after_tick == 3 &&
					display_remove.state->components.size() == 1 && display_remove.state->retired_added.empty() &&
					display_remove.state->retired_removed.empty(),
					"both readers recover at the next sequence without a gap or a phantom record row")) {
		return false;
	}
	const auto &row = display_remove.state->components.front();
	return check(row.type == velocity && row.owner == 10 && row.before == value && !row.after &&
					stream.acknowledge(*display, display_remove) &&
					status_at(stream.read(save), ChangeStatus::Ready, epoch, 3) &&
					stream.acknowledge(save, save_remove) &&
					status_at(stream.read(*display), ChangeStatus::CaughtUp, epoch, 3) &&
					status_at(stream.read(save), ChangeStatus::CaughtUp, epoch, 3),
			"the component removal has its exact prior value and both observers acknowledge independently");
}


} // namespace egp::native_world_test::change_stream_cases

inline bool run_change_stream_cases() {
	return egp::native_world_test::change_stream_cases::exercise() &&
			egp::native_world_test::change_stream_cases::check_state_only_publications();
}
