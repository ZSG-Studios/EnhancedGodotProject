#pragma once

#include "authoring_image_conflict_cases.h"

namespace egp::native_world_test::authoring_discard_cases {

using namespace documents;
namespace seed = authoring_image_conflict_cases;
namespace fixture = authoring_snapshot_cases;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring conflict discard: " << description << '\n';
	}
	return condition;
}

inline bool has_cursor(const History &history, std::uint64_t revision, std::size_t undo, std::size_t redo) {
	return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo;
}

inline bool preserved(const Draft &draft) {
	const auto retained = draft.authored_fields(fixture::selected);
	const std::vector<AuthoredField> fields{
		{ Field::local, true, fixture::migrated },
		{ fixture::extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	};
	return draft.high_water() == 100 &&
			draft.id(fixture::selected) == StableId{ 7 } && draft.id(fixture::sibling) == StableId{ 63 } &&
			!draft.id(seed::missing.key) &&
			draft.explicit_value(fixture::translation(fixture::selected)) == fixture::migrated &&
			!draft.explicit_value(fixture::translation(fixture::sibling)) &&
			retained && retained->component == Component::transform && retained->version == 2 &&
			retained->fields == fields && !draft.authored_fields(fixture::sibling);
}

inline bool only_unsupported(const Draft &draft) {
	const auto &conflicts = draft.conflicts();
	return draft.revision() == 5 && preserved(draft) &&
			!draft.explicit_value(seed::missing) &&
			draft.explicit_value(seed::unsupported) == seed::unsupported_value &&
			conflicts.size() == 1 && conflicts.front().reason == ConflictReason::UnsupportedField &&
			seed::same_target(conflicts.front().target, seed::unsupported) &&
			!draft.activation_snapshot();
}

inline bool run() {
	const auto image = seed::capture_conflicted_image();
	const auto history = image ? decode_authoring(*image) : nullptr;
	if (!check(history && has_cursor(*history, 1, 0, 0) &&
						seed::conflict_state(history->current()) && preserved(history->current()),
				"decode both original conflicts into an empty History with activation blocked")) {
		return false;
	}

	const Conflict missing{ seed::missing, ConflictReason::MissingObject };
	const Conflict unsupported{ seed::unsupported, ConflictReason::UnsupportedField };
	if (!check(history->discard_conflict(1, missing, seed::missing_value) &&
						has_cursor(*history, 2, 1, 0) && only_unsupported(history->current()),
				"discard only the missing override in one undo step and leave activation blocked")) {
		return false;
	}
	const auto partial_image = encode_authoring(*history);
	const auto partial = partial_image ? decode_authoring(*partial_image) : nullptr;
	if (!check(partial && has_cursor(*partial, 1, 0, 0) && only_unsupported(partial->current()) &&
						has_cursor(*history, 2, 1, 0) && only_unsupported(history->current()),
				"reopening the partial image preserves only the unsupported override and leaves the owner intact")) {
		return false;
	}

	if (!check(history->undo(2) && has_cursor(*history, 3, 0, 1) &&
						seed::conflict_state(history->current()) && preserved(history->current()),
				"undo restores both exact conflicts and leaves one redo")) {
		return false;
	}
	if (!check(!history->discard_conflict(2, unsupported, seed::unsupported_value) &&
						!history->discard_conflict(3, unsupported, seed::missing_value) &&
						has_cursor(*history, 3, 0, 1) && seed::conflict_state(history->current()) &&
						preserved(history->current()),
				"stale revision and wrong prior value leave the restored conflicts and redo intact")) {
		return false;
	}
	if (!check(history->redo(3) && has_cursor(*history, 4, 1, 0) && only_unsupported(history->current()),
				"redo discards the missing override again and leaves activation blocked")) {
		return false;
	}
	if (!check(history->discard_conflict(4, unsupported, seed::unsupported_value) &&
						history->current().conflicts().empty() && preserved(history->current()) &&
						!history->current().explicit_value(seed::missing) &&
						!history->current().explicit_value(seed::unsupported) &&
						fixture::retained_state(*history, 5, 6, 2, 0, fixture::migrated),
				"discard the last conflict and recover the exact migrated activation snapshot")) {
		return false;
	}

	World world;
	const auto snapshot = history->current().activation_snapshot();
	return check(snapshot && history->current().publish(world) && world.snapshot() == *snapshot,
			"publish the repaired draft to a fresh in-memory World");
}

} // namespace egp::native_world_test::authoring_discard_cases

inline bool run_authoring_discard_cases() {
	return egp::native_world_test::authoring_discard_cases::run();
}
