#pragma once

#include "core/egp_world/change_stream.h"

#include <iostream>

namespace egp::native_world_test::tag_delta_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world tag delta: " << description << '\n';
	}
	return condition;
}

inline bool tag_only(const StateDelta &delta, std::uint64_t epoch, const std::vector<TagColumnChange> &expected,
		TagRevisions revisions) {
	return delta.records.before_epoch == epoch && delta.records.after_epoch == epoch &&
			delta.records.changes.empty() && delta.components.empty() &&
			delta.retired_added.empty() && delta.retired_removed.empty() &&
			delta.before_tags_configured && delta.after_tags_configured &&
			delta.tags == expected && delta.tag_revisions == revisions;
}

inline bool ready(const ChangeRead &item, std::uint64_t epoch, std::uint64_t sequence,
		const std::vector<TagColumnChange> &expected, TagRevisions revisions) {
	return item.status == ChangeStatus::Ready && item.position.epoch == epoch &&
			item.position.sequence == sequence && item.state && item.delta.get() == &item.state->records &&
			tag_only(*item.state, epoch, expected, revisions);
}

inline bool caught_up(const ChangeRead &item, std::uint64_t epoch, std::uint64_t sequence) {
	return item.status == ChangeStatus::CaughtUp && item.position.epoch == epoch &&
			item.position.sequence == sequence && !item.delta && !item.state;
}

inline bool exercise() {
	constexpr TagId first{ 8 };
	constexpr TagId second{ 9 };
	TypeRegistry types;
	if (!check(types.freeze(), "freeze the schema for the tag policy")) {
		return false;
	}
	CheckpointScene scene(types);
	const Handle a = scene.world().create(10);
	const Handle b = scene.world().create(20);
	const Handle c = scene.world().create(30);
	if (!check(scene.configure_tags({ second, first }, 6) && scene.tags() != nullptr,
					"configure two tags on the real checkpoint scene in reverse order")) {
		return false;
	}
	auto &tags = *scene.tags();
	if (!check(tags.add(b, second) && tags.add(c, first) && tags.add(a, first),
					"seed baseline memberships out of canonical order")) {
		return false;
	}

	const auto epoch = scene.world().epoch();
	const auto baseline = scene.capture(0);
	const auto initial_events = scene.world().events();
	const auto baseline_revision = tags.revision();
	const TagSnapshot initial_tags{ { first, { 10, 30 } }, { second, { 20 } } };
	ChangeStream stream(2, epoch);
	SaveCursor save;
	QueryCursor query;
	const auto origin = stream.position();
	if (!check(baseline && baseline->tags == initial_tags &&
					stream.resync(save, origin) && stream.resync(query, origin),
					"install the ordered baseline at independent reader cursors")) {
		return false;
	}

	if (!check(tags.remove(b, second) && tags.add(c, second) && tags.add(a, second) &&
					tags.remove(a, first) && tags.add(b, first),
					"edit the higher tag first and insert its owners in descending order")) {
		return false;
	}
	const auto updated = scene.capture(1);
	const auto update_revision = tags.revision();
	const TagRevisions first_revisions{ baseline_revision, update_revision };
	const TagSnapshot updated_tags{ { first, { 20, 30 } }, { second, { 10, 30 } } };
	const std::vector<TagColumnChange> first_changes{
		{ first, true, true, { 20 }, { 10 } }, { second, true, true, { 10, 30 }, { 20 } },
	};
	if (!check(updated && updated->tags == updated_tags && updated->records == baseline->records &&
					updated->components == baseline->components && updated->retired_ids == baseline->retired_ids &&
					scene.world().epoch() == epoch && scene.world().events() == initial_events &&
					update_revision == baseline_revision + 5,
					"five tag edits leave the entity projection, component data and journal unchanged")) {
		return false;
	}
	const StateDelta first_delta = diff_checkpoints(*baseline, epoch, *updated, epoch, first_revisions);
	const StateDelta without_counters = diff_checkpoints(*baseline, epoch, *updated, epoch);
	if (!check(tag_only(first_delta, epoch, first_changes, first_revisions) &&
					tag_only(without_counters, epoch, first_changes, {}) &&
					first_delta.before_tick == 0 && first_delta.after_tick == 1 &&
					stream.publish_state(first_delta) == PublishStatus::Published,
					"publish canonical tag and owner ordering with independent optional revision metadata")) {
		return false;
	}

	const auto held = stream.read(query);
	const auto save_first = stream.read(save);
	if (!check(ready(held, epoch, 1, first_changes, first_revisions) &&
					ready(save_first, epoch, 1, first_changes, first_revisions) && held.state == save_first.state &&
					!stream.acknowledge(query, save_first) && stream.acknowledge(save, save_first) &&
					caught_up(stream.read(save), epoch, 1) && ready(stream.read(query), epoch, 1, first_changes, first_revisions),
					"readers share immutable payloads but only the owning cursor can acknowledge")) {
		return false;
	}

	if (!check(tags.add(b, first) && tags.remove(b, second) && tags.revision() == update_revision,
					"already-satisfied add and remove preserve the live tag revision")) {
		return false;
	}
	const auto no_op = scene.capture(1);
	if (!check(no_op == updated &&
					tag_only(diff_checkpoints(*updated, epoch, *no_op, epoch, { update_revision, update_revision }),
							epoch, {}, { update_revision, update_revision }) &&
					stream.position().sequence == 1 && caught_up(stream.read(save), epoch, 1),
					"caller skips an empty same-barrier diff and emits no notification")) {
		return false;
	}

	WorldCheckpoint malformed = *updated;
	malformed.tags->front().members.push_back(malformed.tags->front().members.back());
	if (!check(!scene.restore(malformed, malformed.tick) && scene.world().epoch() == epoch &&
					scene.capture(1) == updated && scene.world().events() == initial_events &&
					scene.tags()->revision() == update_revision && stream.position().sequence == 1 &&
					caught_up(stream.read(save), epoch, 1) && ready(stream.read(query), epoch, 1, first_changes, first_revisions),
					"reject duplicate checkpoint membership without changing World, live counters or either cursor")) {
		return false;
	}

	if (!check(scene.tags()->remove(c, second) && scene.tags()->add(b, second),
					"make a second tag-only edit without consuming the delayed reader")) {
		return false;
	}
	const auto final = scene.capture(2);
	const auto final_revision = scene.tags()->revision();
	const TagRevisions second_revisions{ update_revision, final_revision };
	const std::vector<TagColumnChange> second_changes{ { second, true, true, { 20 }, { 30 } } };
	if (!check(final && final->records == baseline->records &&
					final->tags == TagSnapshot{ { first, { 20, 30 } }, { second, { 10, 20 } } } &&
					final_revision == update_revision + 2,
					"capture the second membership change with the same live records")) {
		return false;
	}
	const StateDelta second_delta = diff_checkpoints(*updated, epoch, *final, scene.world().epoch(), second_revisions);
	if (!check(tag_only(second_delta, epoch, second_changes, second_revisions) &&
					stream.publish_state(second_delta) == PublishStatus::Published && stream.live_payloads() == 2,
					"retain exactly two tag-only publications in the bounded window")) {
		return false;
	}
	const auto save_second = stream.read(save);
	if (!check(ready(save_second, epoch, 2, second_changes, second_revisions) &&
					stream.acknowledge(save, save_second) && caught_up(stream.read(save), epoch, 2) &&
					ready(held, epoch, 1, first_changes, first_revisions) &&
					ready(stream.read(query), epoch, 1, first_changes, first_revisions) &&
					stream.acknowledge(query, held),
					"save catches up while query keeps and acknowledges its original immutable receipt")) {
		return false;
	}
	const auto query_second = stream.read(query);
	return check(ready(query_second, epoch, 2, second_changes, second_revisions) &&
					query_second.state == save_second.state && !stream.acknowledge(query, save_second) &&
					stream.acknowledge(query, query_second) && caught_up(stream.read(query), epoch, 2),
			"query independently receives the same second payload and catches up");
}

} // namespace egp::native_world_test::tag_delta_cases

inline bool run_tag_delta_cases() {
	return egp::native_world_test::tag_delta_cases::exercise();
}
