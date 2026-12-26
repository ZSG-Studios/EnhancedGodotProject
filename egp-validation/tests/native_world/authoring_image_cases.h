#pragma once

#include "authoring_snapshot_cases.h"
#include "core/egp_world/authoring_image.h"
#include "core/egp_world/scene_operations.h"

#include <cstddef>
#include <iostream>
#include <memory>

namespace egp::native_world_test::authoring_image_cases {

using namespace documents;
namespace fixture = authoring_snapshot_cases;

inline constexpr StableId allocation_floor = 141;
inline constexpr Vec3 edited_frame{ 6, 0, 0 };
inline constexpr Field frame_extension{ 77 };
inline const Key right_frame{ fixture::instance, { fixture::right }, fixture::object };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring image: " << description << '\n';
	}
	return condition;
}

inline std::unique_ptr<History> prepare_source() {
	const auto draft = fixture::make_draft();
	if (!check(draft.has_value(), "prepare a nested scene with sparse authored bindings")) {
		return {};
	}
	auto source = std::make_unique<History>(*draft);
	const auto schemas = fixture::translation_schemas();
	auto frame_fields = fixture::source_fields({ 600, 0, 0 });
	frame_fields.key = right_frame;
	frame_fields.fields[1].value = OpaqueField{ 11, { 128, 0, 1 } };
	frame_fields.fields.push_back({ frame_extension, false, OpaqueField{ 13, { 17, 0, 255 } } });
	if (!check(apply_document_migration(*source, 1, 42, frame_fields, schemas).status ==
						DocumentMigrationStatus::Applied &&
						apply_document_migration(*source, 2, 7, fixture::source_fields({ 0, 500, 0 }), schemas).status ==
								DocumentMigrationStatus::Applied,
				"retain two distinct optional groups in reverse stable-owner order")) {
		return {};
	}

	const auto candidate = stage_scene(*source, 3, 0, InsertNode{ {}, "Discarded branch" }, allocation_floor - 1);
	if (!check(candidate && candidate->selection_after == allocation_floor &&
						source->commit_bound_scene(3, *candidate) && source->undo(4) &&
						source->current().high_water() == 100 && source->redo_count() == 1,
				"undo an allocation while retaining its reservation in History")) {
		return {};
	}
	if (!check(source->commit(5, {
						Property{ fixture::translation(right_frame), edited_frame, fixture::frame_local },
						Property{ fixture::translation(fixture::selected), fixture::migrated, fixture::inherited },
				}) && fixture::retained_state(*source, 6, 5, 3, 0, fixture::inherited) &&
						source->current().high_water() == 100,
				"replace the redo branch with two explicit-equal overrides in reverse Key order")) {
		return {};
	}
	return source;
}


inline bool same_pin(Pin a, Pin b) {
	return a.doc == b.doc && a.revision == b.revision;
}

inline bool same_scene(const Scene &a, const Scene &b) {
	if (!same_pin(a.entry, b.entry) || a.instance != b.instance || a.definitions.size() != b.definitions.size()) {
		return false;
	}
	for (std::size_t i = 0; i < a.definitions.size(); ++i) {
		const auto &left = a.definitions[i];
		const auto &right = b.definitions[i];
		if (!same_pin(left.pin, right.pin) || left.nodes.size() != right.nodes.size() ||
				left.placements.size() != right.placements.size()) {
			return false;
		}
		for (std::size_t j = 0; j < left.nodes.size(); ++j) {
			const auto &x = left.nodes[j];
			const auto &y = right.nodes[j];
			if (x.id != y.id || x.parent != y.parent || x.local != y.local || x.label != y.label) {
				return false;
			}
		}
		for (std::size_t j = 0; j < left.placements.size(); ++j) {
			const auto &x = left.placements[j];
			const auto &y = right.placements[j];
			if (x.id != y.id || !same_pin(x.source, y.source) || x.parent != y.parent || x.cell != y.cell) {
				return false;
			}
		}
	}
	return true;
}

template <class T>
inline bool same_ordered_key(const T &a, const T &b) {
	return !(a < b) && !(b < a);
}

inline bool same_image(const AuthoringImage &a, const AuthoringImage &b) {
	if (a.version != b.version || a.revision != b.revision || a.high_water != b.high_water ||
			!same_scene(a.scene, b.scene) || a.bindings.size() != b.bindings.size() ||
			a.overrides.size() != b.overrides.size() || a.retained.size() != b.retained.size()) {
		return false;
	}
	for (std::size_t i = 0; i < a.bindings.size(); ++i) {
		if (!same_ordered_key(a.bindings[i].key, b.bindings[i].key) || a.bindings[i].id != b.bindings[i].id) {
			return false;
		}
	}
	for (std::size_t i = 0; i < a.overrides.size(); ++i) {
		if (!same_ordered_key(a.overrides[i].target, b.overrides[i].target) ||
				a.overrides[i].value != b.overrides[i].value) {
			return false;
		}
	}
	for (std::size_t i = 0; i < a.retained.size(); ++i) {
		const auto &x = a.retained[i];
		const auto &y = b.retained[i];
		if (x.owner != y.owner || x.version != y.version || x.local_required != y.local_required ||
				x.optional != y.optional) {
			return false;
		}
	}
	return true;
}

inline bool expected_values(const AuthoringImage &image, const Scene &authored_scene) {
	const Key left_frame{ fixture::instance, { fixture::left }, fixture::object };
	return image.version == 1 && image.revision == 5 && image.high_water == allocation_floor &&
			same_scene(image.scene, authored_scene) && image.bindings.size() == 4 &&
			same_ordered_key(image.bindings[0].key, left_frame) && image.bindings[0].id == 90 &&
			same_ordered_key(image.bindings[1].key, fixture::selected) && image.bindings[1].id == 7 &&
			same_ordered_key(image.bindings[2].key, right_frame) && image.bindings[2].id == 42 &&
			same_ordered_key(image.bindings[3].key, fixture::sibling) && image.bindings[3].id == 63 &&
			image.overrides.size() == 2 &&
			same_ordered_key(image.overrides[0].target, fixture::translation(fixture::selected)) &&
			image.overrides[0].value == fixture::inherited &&
			same_ordered_key(image.overrides[1].target, fixture::translation(right_frame)) &&
			image.overrides[1].value == fixture::frame_local &&
			image.retained.size() == 2 && image.retained[0].owner == 7 && image.retained[1].owner == 42 &&
			image.retained[0].version == 2 && image.retained[0].local_required &&
			image.retained[1].version == 2 && image.retained[1].local_required &&
			image.retained[0].optional == std::vector<AuthoredField>{
				{ fixture::extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
			} &&
			image.retained[1].optional == std::vector<AuthoredField>{
				{ frame_extension, false, OpaqueField{ 13, { 17, 0, 255 } } },
				{ fixture::extension, false, OpaqueField{ 11, { 128, 0, 1 } } },
			};
}

inline std::optional<AuthoringImage> capture_value_only() {
	const auto source = prepare_source();
	if (!source) {
		return {};
	}
	const auto authored = fixture::make_draft();
	auto first = encode_authoring(*source);
	const auto second = encode_authoring(*source);
	if (!check(authored && first && second && expected_values(*first, authored->scene()) &&
						same_image(*first, *second) &&
						fixture::retained_state(*source, 6, 5, 3, 0, fixture::inherited),
				"encode exact authored order and sorted owned rows twice without changing the source")) {
		return {};
	}
	return first;
}

inline bool run() {
	// All Drafts, Histories, candidates and any internally created opaque
	// checkpoints used to encode the source have gone out of scope.
	const auto image = capture_value_only();
	if (!image) {
		return false;
	}
	const auto reopened = decode_authoring(*image);
	if (!check(reopened && fixture::retained_state(*reopened, 1, 5, 0, 0, fixture::inherited) &&
						reopened->current().high_water() == allocation_floor &&
						reopened->current().explicit_value(fixture::translation(right_frame)) == fixture::frame_local,
				"decode the owned values alone with a fresh cursor and the exact selected Draft state")) {
		return false;
	}
	const auto encoded_again = encode_authoring(*reopened);
	World fresh;
	const auto expected = reopened->current().activation_snapshot();
	if (!check(encoded_again && same_image(*image, *encoded_again) && expected &&
						reopened->current().publish(fresh) && fresh.snapshot() == *expected,
				"re-encode every field identically and publish the exact stable records to a fresh World")) {
		return false;
	}
	const auto next = stage_scene(*reopened, 1, 0, InsertNode{ {}, "Next root" });
	return check(next && next->selection_after == allocation_floor + 1 &&
					next->high_water == allocation_floor + 1 && reopened->revision() == 1 &&
					reopened->undo_count() == 0 && reopened->redo_count() == 0,
				"the next allocation skips the discarded ID and staging leaves the fresh cursor unchanged");
}

} // namespace egp::native_world_test::authoring_image_cases

inline bool run_authoring_image_cases() {
	return egp::native_world_test::authoring_image_cases::run();
}
