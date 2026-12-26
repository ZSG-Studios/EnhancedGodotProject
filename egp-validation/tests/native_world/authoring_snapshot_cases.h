#pragma once

#include "document_migration_cases.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <map>
#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::authoring_snapshot_cases {

using namespace documents;
using Status = DocumentMigrationStatus;
using document_migration_cases::translation;
using document_migration_cases::translation_schemas;

inline constexpr Pin entry_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object object{ 1 };
inline constexpr Placement left{ 10 };
inline constexpr Placement right{ 20 };
inline constexpr Placement nested{ 30 };
inline constexpr Field extension{ 99 };
inline constexpr Vec3 frame_local{ 2, 0, 0 };
inline constexpr Vec3 inherited{ 0, 3, 0 };
inline constexpr Vec3 migrated{ 0, 5, 0 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world authoring snapshot: " << description << '\n';
	}
	return condition;
}

inline const Key selected{ instance, { left, nested }, object };
inline const Key sibling{ instance, { right, nested }, object };

inline std::optional<Draft> make_draft() {
	Scene scene{ entry_pin, instance, {
		{ entry_pin, {}, { { right, frame_pin, {}, Cell{ 1 } }, { left, frame_pin, {}, Cell{ 1 } } } },
		{ frame_pin, { { object, {}, frame_local, "Frame" } }, { { nested, lamp_pin, object, Cell{ 1 } } } },
		{ lamp_pin, { { object, {}, inherited, "Lamp" } }, {} },
	} };
	std::map<Key, StableId> ids{
		{ { instance, { left }, object }, 90 },
		{ selected, 7 },
		{ { instance, { right }, object }, 42 },
		{ sibling, 63 },
	};
	return Draft::rehydrate(std::move(scene), std::move(ids), {}, 100);
}

inline AuthoredFields source_fields(Vec3 centimetres) {
	return { selected, Component::transform, 1, {
		{ Field::local, true, centimetres },
		{ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	} };
}

inline bool retained_state(const History &history, std::uint64_t history_revision, std::uint64_t draft_revision,
		std::size_t undo, std::size_t redo, std::optional<Vec3> explicit_local) {
	const Draft &draft = history.current();
	const auto fields = draft.authored_fields(selected);
	const auto local = explicit_local.value_or(inherited);
	const std::vector<AuthoredField> expected_fields{
		{ Field::local, true, local },
		{ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	};
	const Snapshot expected{
		{ 7, 90, local }, { 42, 0, frame_local }, { 63, 42, inherited }, { 90, 0, frame_local },
	};
	const auto &scene = draft.scene();
	if (scene.definitions.size() != 3 || scene.definitions[0].placements.size() != 2) {
		return false;
	}
	const auto &placements = scene.definitions[0].placements;
	return history.revision() == history_revision && draft.revision() == draft_revision &&
			history.undo_count() == undo && history.redo_count() == redo &&
			scene.entry.doc == entry_pin.doc && scene.entry.revision == entry_pin.revision &&
			scene.definitions[1].pin.doc == frame_pin.doc && scene.definitions[1].pin.revision == frame_pin.revision &&
			scene.definitions[2].pin.doc == lamp_pin.doc && scene.definitions[2].pin.revision == lamp_pin.revision &&
			placements[0].id == right && placements[1].id == left &&
			draft.id(selected) == StableId{ 7 } && draft.id(sibling) == StableId{ 63 } &&
			draft.explicit_value(translation(selected)) == explicit_local &&
			!draft.explicit_value(translation(sibling)) && !draft.authored_fields(sibling) &&
			fields && !(fields->key < selected) && !(selected < fields->key) &&
			fields->component == Component::transform && fields->version == 2 && fields->fields == expected_fields &&
			draft.activation_snapshot() == expected;
}

inline std::optional<Checkpoint> save_after_clear() {
	auto draft = make_draft();
	if (!check(draft.has_value(), "nested sparse fixture rehydrates")) {
		return {};
	}
	History history{ std::move(*draft) };
	const auto schemas = translation_schemas();
	const Target target = translation(selected);
	if (!check(apply_document_migration(history, 1, 7, source_fields({ 0, 500, 0 }), schemas).status == Status::Applied &&
						retained_state(history, 2, 2, 1, 0, migrated),
				"migration retains version and bytes on the nested target only") ||
			!check(history.commit(2, { Property{ target, migrated, std::nullopt } }) &&
							retained_state(history, 3, 3, 2, 0, {}),
					"clearing the local retains metadata and restores the inherited value") ||
			!check(history.undo(3) && retained_state(history, 4, 2, 1, 1, migrated) &&
							history.redo(4) && retained_state(history, 5, 3, 2, 0, {}),
					"undo and redo preserve exact fields at the selected Draft revision")) {
		return {};
	}
	auto saved = history.save_authoring();
	if (!check(saved.has_value() && retained_state(history, 5, 3, 2, 0, {}),
				"owner capture preserves the original revisions and cursor")) {
		return {};
	}
	return saved;
}

inline bool retained_roundtrip() {
	const auto saved = save_after_clear();
	if (!saved) {
		return false;
	}
	if (!check(!History::reopen_authoring(*saved, 0), "zero retained-field budget rejects the checkpoint")) {
		return false;
	}
	auto fresh = History::reopen_authoring(*saved);
	if (!check(fresh && retained_state(*fresh, 1, 3, 0, 0, {}),
				"reopen with sufficient budget succeeds after rejection and starts a fresh History")) {
		return false;
	}
	const auto schemas = translation_schemas();
	const auto matching = source_fields({ 0, 300, 0 });
	auto partial = matching;
	partial.fields.pop_back();
	if (!check(apply_document_migration(*fresh, 1, 7, partial, schemas).status == Status::UnsupportedGroup &&
						retained_state(*fresh, 1, 3, 0, 0, {}),
				"a partial migration cannot discard the retained optional field") ||
			!check(apply_document_migration(*fresh, 1, 7, matching, schemas).status == Status::Unchanged &&
							retained_state(*fresh, 1, 3, 0, 0, {}),
					"repeating the effective group is a no-op on retained data and History")) {
		return false;
	}
	const auto saved_again = fresh->save_authoring();
	fresh.reset();
	if (!check(saved_again.has_value(), "capture the reopened authoring state")) {
		return false;
	}
	const auto again = History::reopen_authoring(*saved_again);
	return check(again && retained_state(*again, 1, 3, 0, 0, {}),
			"second reopen preserves nested content after refused and unchanged migrations");
}

inline bool unresolved_roundtrip() {
	const Target missing = translation({ instance, { left, nested }, Object{ 999 } });
	const Vec3 value{ 4, 5, 6 };
	const auto saved = [&]() -> std::optional<Checkpoint> {
		auto draft = make_draft();
		if (!check(draft && draft->apply({ 1, missing, {}, value }).has_value() && draft->revision() == 2,
					"a trusted Draft can retain an unresolved target")) {
			return {};
		}
		const History history{ std::move(*draft) };
		return history.save_authoring();
	}();
	if (!check(saved.has_value(), "a conflict-bearing owner can be saved")) {
		return false;
	}
	const auto fresh = History::reopen_authoring(*saved, 0);
	if (!check(fresh && fresh->revision() == 1 && fresh->undo_count() == 0 && fresh->redo_count() == 0,
				"conflict without retained groups reopens at zero budget")) {
		return false;
	}
	const Draft &draft = fresh->current();
	const auto &conflicts = draft.conflicts();
	return check(draft.revision() == 2 && draft.explicit_value(missing) == value &&
					conflicts.size() == 1 && conflicts.front().reason == ConflictReason::MissingObject &&
					!(conflicts.front().target < missing) && !(missing < conflicts.front().target) &&
					draft.id(selected) == StableId{ 7 } && draft.id(sibling) == StableId{ 63 } &&
					!draft.activation_snapshot(),
			"reopen preserves the unresolved value and reason while activation remains blocked");
}

} // namespace egp::native_world_test::authoring_snapshot_cases

inline bool run_authoring_snapshot_cases() {
	using namespace egp::native_world_test::authoring_snapshot_cases;
	const bool retained = retained_roundtrip();
	const bool unresolved = unresolved_roundtrip();
	return retained && unresolved;
}
