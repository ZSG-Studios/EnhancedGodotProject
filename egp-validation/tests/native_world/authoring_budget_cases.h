#pragma once

#include "core/egp_world/authoring_image.h"
#include "authoring_snapshot_cases.h"

#include <algorithm>
#include <cstddef>
#include <iostream>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::authoring_budget_cases {

using namespace documents;
namespace fixture = authoring_snapshot_cases;

inline const Key left_frame{ fixture::instance, { fixture::left }, fixture::object };
inline const Key right_frame{ fixture::instance, { fixture::right }, fixture::object };
inline constexpr Vec3 right_local{ 2.5, 0, -1 };
inline const std::vector<AuthoredField> left_optional{
	{ Field{ 99 }, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
};
inline const std::vector<AuthoredField> right_optional{
	{ Field{ 77 }, false, OpaqueField{ 13, { 128, 0, 64 } } },
	{ Field{ 99 }, false, OpaqueField{ 11, { 254, 32, 0 } } },
};

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring budget: " << description << '\n';
	}
	return condition;
}

inline bool same_key(const Key &left, const Key &right) {
	return !(left < right) && !(right < left);
}

inline bool same_target(const Target &left, const Target &right) {
	return !(left < right) && !(right < left);
}

inline std::optional<AuthoringImage> capture_two_owners() {
	auto draft = fixture::make_draft();
	if (!check(draft.has_value(), "prepare sparse bindings for two field owners")) {
		return {};
	}
	History history{ std::move(*draft) };
	const auto schemas = fixture::translation_schemas();
	const AuthoredFields right_source{ right_frame, Component::transform, 1, {
		{ Field::local, true, Vec3{ 250, 0, -100 } }, right_optional[0], right_optional[1],
	} };
	if (!check(apply_document_migration(history, 1, 42, right_source, schemas).status == DocumentMigrationStatus::Applied &&
						apply_document_migration(history, 2, 7, fixture::source_fields({ 0, 500, 0 }), schemas).status ==
								DocumentMigrationStatus::Applied,
				"migrate two independent groups in reverse stable-owner order")) {
		return {};
	}
	return encode_authoring(history);
}

inline bool expected_image(const AuthoringImage &image) {
	if (image.version != 1 || image.revision != 3 || image.high_water != 100 ||
			image.bindings.size() != 4 || image.overrides.size() != 2 || image.retained.size() != 2) {
		return false;
	}
	const auto &bindings = image.bindings;
	const auto &overrides = image.overrides;
	const auto &groups = image.retained;
	return same_key(bindings[0].key, left_frame) && bindings[0].id == 90 &&
			same_key(bindings[1].key, fixture::selected) && bindings[1].id == 7 &&
			same_key(bindings[2].key, right_frame) && bindings[2].id == 42 &&
			same_key(bindings[3].key, fixture::sibling) && bindings[3].id == 63 &&
			same_target(overrides[0].target, fixture::translation(fixture::selected)) &&
			overrides[0].value == fixture::migrated &&
			same_target(overrides[1].target, fixture::translation(right_frame)) && overrides[1].value == right_local &&
			groups[0].owner == 7 && groups[0].version == 2 && groups[0].local_required &&
			groups[0].optional == left_optional &&
			groups[1].owner == 42 && groups[1].version == 2 && groups[1].local_required &&
			groups[1].optional == right_optional;
}

inline std::optional<std::size_t> minimum_budget(const AuthoringImage &one_owner) {
	std::size_t low = 0;
	std::size_t high = Draft::field_budget;
	if (!decode_authoring(one_owner, high)) {
		return {};
	}
	while (low < high) {
		const auto middle = low + (high - low) / 2;
		if (decode_authoring(one_owner, middle)) {
			high = middle;
		} else {
			low = middle + 1;
		}
	}
	return low;
}

inline bool cumulative_budget() {
	const auto image = capture_two_owners();
	if (!check(image && expected_image(*image), "encode both stable owners and exact bytes after the source leaves scope")) {
		return false;
	}

	auto left_only = *image;
	left_only.retained.resize(1);
	auto right_only = *image;
	right_only.retained.erase(right_only.retained.begin());
	const auto left_min = minimum_budget(left_only);
	const auto right_min = minimum_budget(right_only);
	if (!check(left_min && right_min && *left_min > 0 && *right_min > 0 &&
						!decode_authoring(left_only, *left_min - 1) && !decode_authoring(right_only, *right_min - 1),
				"find a nonzero minimum accepted budget for each isolated owner")) {
		return false;
	}

	const auto largest = std::max(*left_min, *right_min);
	const auto exact = *left_min + *right_min;
	if (!check(decode_authoring(left_only, largest) && decode_authoring(right_only, largest) &&
						!decode_authoring(*image, largest) && !decode_authoring(*image, exact - 1) &&
						expected_image(*image),
				"reject a shared budget that fits either owner in isolation but is short in aggregate")) {
		return false;
	}

	const auto reopened = decode_authoring(*image, exact);
	const Snapshot records{
		{ 7, 90, fixture::migrated }, { 42, 0, right_local }, { 63, 42, fixture::inherited }, { 90, 0, fixture::frame_local },
	};
	if (!check(reopened && reopened->revision() == 1 && reopened->undo_count() == 0 && reopened->redo_count() == 0 &&
						reopened->current().activation_snapshot() == records,
				"retry the unchanged two-owner image at the exact combined budget and keep the runtime IDs")) {
		return false;
	}
	const auto roundtrip = encode_authoring(*reopened);
	return check(roundtrip && expected_image(*image) && expected_image(*roundtrip),
			"exact-fit reconstruction preserves both retained byte vectors, bindings and revisions");
}

} // namespace egp::native_world_test::authoring_budget_cases

inline bool run_authoring_budget_cases() {
	return egp::native_world_test::authoring_budget_cases::cumulative_budget();
}
