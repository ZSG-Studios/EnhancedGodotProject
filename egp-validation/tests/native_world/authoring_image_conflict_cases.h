#pragma once

#include "core/egp_world/authoring_image.h"
#include "authoring_snapshot_cases.h"

#include <algorithm>
#include <iostream>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::authoring_image_conflict_cases {

using namespace documents;
namespace fixture = authoring_snapshot_cases;

inline const Target missing = fixture::translation({ fixture::instance, { fixture::left, fixture::nested }, Object{ 999 } });
inline const Target unsupported{ fixture::selected, Component::transform, Field{ 77 }, {} };
inline constexpr Vec3 missing_value{ 4, 5, 6 };
inline constexpr Vec3 unsupported_value{ 7, 8, 9 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring image conflicts: " << description << '\n';
	}
	return condition;
}

inline bool same_target(const Target &left, const Target &right) {
	return !(left < right) && !(right < left);
}

inline bool conflict_state(const Draft &draft) {
	const auto &conflicts = draft.conflicts();
	const auto has_conflict = [&](const Target &target, ConflictReason reason) {
		return std::any_of(conflicts.begin(), conflicts.end(), [&](const Conflict &conflict) {
			return conflict.reason == reason && same_target(conflict.target, target);
		});
	};
	const auto retained = draft.authored_fields(fixture::selected);
	const std::vector<AuthoredField> fields{
		{ Field::local, true, fixture::migrated },
		{ fixture::extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	};
	return draft.revision() == 4 && draft.high_water() == 100 &&
			draft.id(fixture::selected) == StableId{ 7 } && draft.id(fixture::sibling) == StableId{ 63 } &&
			!draft.id(missing.key) && draft.explicit_value(missing) == missing_value &&
			draft.explicit_value(unsupported) == unsupported_value && conflicts.size() == 2 &&
			has_conflict(missing, ConflictReason::MissingObject) &&
			has_conflict(unsupported, ConflictReason::UnsupportedField) &&
			retained && retained->component == Component::transform && retained->version == 2 && retained->fields == fields &&
			!draft.authored_fields(fixture::sibling) && !draft.activation_snapshot();
}

inline std::optional<AuthoringImage> capture_conflicted_image() {
	auto draft = fixture::make_draft();
	if (!check(draft.has_value(), "prepare the existing nested scene and sparse bindings")) {
		return {};
	}
	History seeded{ std::move(*draft) };
	const auto schemas = fixture::translation_schemas();
	if (!check(apply_document_migration(seeded, 1, 7, fixture::source_fields({ 0, 500, 0 }), schemas).status ==
						DocumentMigrationStatus::Applied,
				"retain trusted optional data before creating authored conflicts")) {
		return {};
	}

	const auto saved = seeded.save_authoring();
	if (!check(saved.has_value(), "capture the migrated Draft for direct authoring edits")) {
		return {};
	}
	Draft conflicted(*saved);
	if (!check(conflicted.apply({ 2, missing, {}, missing_value }).has_value() &&
						conflicted.apply({ 3, unsupported, {}, unsupported_value }).has_value() &&
						conflict_state(conflicted),
				"real Draft edits create both exact conflict reasons and refuse activation")) {
		return {};
	}
	const History source{ std::move(conflicted) };
	return encode_authoring(source);
}

inline bool roundtrip_conflicts() {
	const auto image = capture_conflicted_image();
	if (!check(image && image->version == 1 && image->revision == 4 && image->high_water == 100 &&
						image->bindings.size() == 4 && image->overrides.size() == 3 && image->retained.size() == 1 &&
						image->retained.front().owner == 7 && image->retained.front().version == 2 &&
						image->retained.front().local_required,
				"standalone image owns bindings, overrides and retained metadata after the source leaves scope")) {
		return false;
	}
	auto wrong_version = *image;
	++wrong_version.version;
	if (!check(!decode_authoring(wrong_version) && !decode_authoring(*image, 0),
				"unsupported image version and insufficient retained budget both reject")) {
		return false;
	}

	const auto reopened = decode_authoring(*image, Draft::field_budget);
	if (!check(reopened && reopened->revision() == 1 && reopened->undo_count() == 0 && reopened->redo_count() == 0 &&
						conflict_state(reopened->current()),
				"the untouched image retries successfully with exact conflicts and blocked activation")) {
		return false;
	}
	const auto second = decode_authoring(*image, Draft::field_budget);
	return check(second && second.get() != reopened.get() && second->revision() == 1 &&
						second->undo_count() == 0 && second->redo_count() == 0 &&
						conflict_state(second->current()) && conflict_state(reopened->current()),
			"the same in-memory value reconstructs another owner without changing the first");
}

} // namespace egp::native_world_test::authoring_image_conflict_cases

inline bool run_authoring_image_conflict_cases() {
	return egp::native_world_test::authoring_image_conflict_cases::roundtrip_conflicts();
}
