#pragma once

#include "authoring_image_cases.h"
#include "core/egp_world/authoring_record.h"

#include <cstdint>
#include <iostream>
#include <optional>

namespace egp::native_world_test::authoring_record_cases {

using namespace documents;
namespace image_cases = authoring_image_cases;

inline constexpr StableId lower = UINT64_C(9007199254740992);
inline constexpr StableId upper = lower + 1;
inline constexpr StableId root_id = UINT64_MAX - 1;
inline constexpr Instance instance{ UINT64_MAX };
inline constexpr Placement outer{ root_id };
inline constexpr Object object{ upper };
inline const Key frame{ instance, { outer }, object };
inline const Key first{ instance, { outer, Placement{ upper } }, object };
inline const Key second{ instance, { outer, Placement{ lower } }, object };
inline const Target local{ first, Component::transform, Field::local, {} };
inline const Target element_zero{ first, Component::transform, Field::local, Element{ 0 } };
inline const Target orphan{ { instance, first.path, Object{ root_id } }, Component{ upper }, Field{ root_id }, Element{ upper } };
inline constexpr Vec3 inherited{ 1.25, -2, 3 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring record: " << description << '\n';
	}
	return condition;
}

inline AuthoringImage expected_image(bool include_nonzero = false) {
	const Pin entry{ Doc{ root_id }, upper };
	const Pin parent{ Doc{ upper }, lower };
	const Pin leaf{ Doc{ lower }, root_id };
	AuthoringImage image;
	image.revision = upper;
	image.high_water = UINT64_MAX;
	// Authored siblings run in the opposite order to their sorted binding keys.
	image.scene = Scene{ entry, instance, {
		{ entry, {}, { { outer, parent, {}, Cell{ upper } } } },
		{ parent, { { object, {}, {}, "Frame" } }, {
			{ Placement{ upper }, leaf, object, Cell{ lower } },
			{ Placement{ lower }, leaf, object, Cell{ upper } },
		} },
		{ leaf, { { object, {}, inherited, "Nested leaf" } }, {} },
	} };
	image.bindings = { { frame, root_id }, { second, lower }, { first, upper } };
	image.overrides = { { local, inherited }, { element_zero, {} }, { orphan, { 4, 5, 6 } } };
	image.retained = {
		{ lower, 2, true, {} },
		{ upper, 3, false, {
			{ Field{ 2 }, false, std::int32_t{ 0 } },
			{ Field{ 3 }, false, 0.0 },
			{ Field{ 4 }, false, Vec3{} },
			{ Field{ 5 }, false, OpaqueField{ UINT64_MAX, {} } },
			{ Field{ lower }, false, Vec3{ -1.5, 0, 2.25 } },
			{ Field{ upper }, false, OpaqueField{ upper, { 0, 255, 0, 128 } } },
		} },
	};
	// Keep the shared JSON writer input stable. The record trace also checks
	// exact values that would lose precision through a float intermediary.
	if (include_nonzero) {
		auto &fields = image.retained.back().optional;
		fields.insert(fields.begin() + 4, {
			{ Field{ 6 }, false, std::int32_t{ -16777217 } },
			{ Field{ 7 }, false, 16777216.25 },
		});
	}
	return image;
}

inline std::optional<AuthoringRecord> capture_record() {
	const auto source = decode_authoring(expected_image(true));
	if (!source) {
		return {};
	}
	const auto image = encode_authoring(*source);
	if (!image || !image_cases::same_image(*image, expected_image(true))) {
		return {};
	}
	return make_authoring_record(*image);
}

inline bool named_values(const AuthoringRecord &record) {
	if (record.retained.size() != 2 || !record.retained[0].optional.empty() ||
			record.retained[1].local_required || record.retained[1].optional.size() != 8) {
		return false;
	}
	const auto &fields = record.retained[1].optional;
	return fields[0].integer == std::int32_t{ 0 } && fields[1].real == 0.0 &&
			fields[2].vector == Vec3{} && fields[3].opaque == OpaqueField{ UINT64_MAX, {} } &&
			fields[4].integer == std::int32_t{ -16777217 } && fields[5].real == 16777216.25 &&
			fields[6].vector == Vec3{ -1.5, 0, 2.25 } &&
			fields[7].opaque == OpaqueField{ upper, { 0, 255, 0, 128 } };
}

inline std::optional<AuthoringImage> restore_image() {
	const auto record = capture_record();
	if (!check(record && named_values(*record), "preserve typed zero, nonzero and aggregate payloads after source destruction")) {
		return {};
	}
	auto invalid = *record;
	++invalid.version;
	if (!check(!make_authoring_image(invalid), "reject unsupported record version")) {
		return {};
	}
	invalid = *record;
	// Fail on the last field after a complete group and seven valid payloads.
	auto &last = invalid.retained.back().optional.back();
	last.opaque.reset();
	if (!check(!make_authoring_image(invalid), "reject a field without a payload")) {
		return {};
	}
	last.integer = 0;
	last.real = 0.0;
	if (!check(!make_authoring_image(invalid), "reject two engaged zero payloads")) {
		return {};
	}
	return make_authoring_image(*record);
}

inline bool run() {
	const auto image = restore_image();
	if (!check(image && image_cases::same_image(*image, expected_image(true)),
				"restore every ordered value from the untouched record after rejected copies")) {
		return false;
	}
	const auto history = decode_authoring(*image);
	if (!check(history && history->revision() == 1 && !history->undo_count() && !history->redo_count(),
				"reconstruct a fresh History from the restored image")) {
		return false;
	}
	const Draft &draft = history->current();
	const auto a = draft.member(upper);
	const auto b = draft.member(lower);
	const Target sibling{ second, Component::transform, Field::local, {} };
	if (!check(a && b && a->order == 0 && b->order == 1 && a->placed_root == root_id && b->placed_root == root_id &&
						a->cell == Cell{ upper } && b->cell == Cell{ upper } && draft.id(first) == upper &&
						draft.id(second) == lower && draft.high_water() == UINT64_MAX && draft.revision() == upper &&
						draft.explicit_value(local) == inherited && !draft.explicit_value(sibling),
				"keep authored sibling order, wide identities, explicit equality and inheritance distinct")) {
		return false;
	}
	const auto &conflicts = draft.conflicts();
	if (!check(conflicts.size() == 2 && conflicts[0].reason == ConflictReason::UnsupportedField &&
						image_cases::same_ordered_key(conflicts[0].target, element_zero) &&
						conflicts[1].reason == ConflictReason::MissingObject &&
						image_cases::same_ordered_key(conflicts[1].target, orphan) &&
						draft.explicit_value(element_zero) == Vec3{} && !draft.activation_snapshot(),
				"element zero stays distinct from an absent element and both unresolved targets block activation")) {
		return false;
	}
	const auto again = encode_authoring(*history);
	return check(again && image_cases::same_image(*again, *image), "re-encode the reconstructed Draft without loss");
}

} // namespace egp::native_world_test::authoring_record_cases

inline bool run_authoring_record_cases() {
	return egp::native_world_test::authoring_record_cases::run();
}
