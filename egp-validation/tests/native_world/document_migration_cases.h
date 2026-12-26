#pragma once

#include "core/egp_world/document_migration.h"

#include <cstddef>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <vector>

namespace egp::native_world_test::document_migration_cases {

using namespace documents;
using Status = DocumentMigrationStatus;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin prefab_pin{ Doc{ 2 }, 1 };
inline constexpr Instance owner{ 1 };
inline constexpr Object node{ 1 };
inline constexpr Placement left{ 10 };
inline constexpr Placement right{ 20 };
inline constexpr Field extension{ 99 };
inline constexpr Vec3 inherited{ 1, 0, 0 };
inline constexpr Vec3 converted{ 2.5, 0, -1 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world document migration: " << description << '\n';
	}
	return condition;
}

inline Target translation(const Key &key) {
	return { key, Component::transform, Field::local, {} };
}

inline std::vector<FieldSchema> translation_schemas() {
	return {
		{ Component::transform, 1, { { Field::local, "position", Vec3{}, FieldUnit::Centimetres, true } }, {} },
		{ Component::transform, 2, { { Field::local, "local", Vec3{}, FieldUnit::Metres, true } },
			{ { Field::local, FieldConversion::CentimetresToMetres } } },
	};
}

inline bool check_draft(const History &history, std::uint64_t revision, std::size_t undo, std::size_t redo,
		std::optional<Vec3> override_value) {
	const Draft &draft = history.current();
	const Target selected = translation({ owner, { left }, node });
	const Target sibling = translation({ owner, { right }, node });
	const Snapshot expected{ { 41, 0, override_value.value_or(inherited) }, { 42, 0, inherited } };
	return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
			draft.scene().entry.doc == scene_pin.doc && draft.scene().entry.revision == scene_pin.revision &&
			draft.id(selected.key) == StableId{ 41 } && draft.id(sibling.key) == StableId{ 42 } &&
			draft.explicit_value(selected) == override_value && !draft.explicit_value(sibling) &&
			draft.conflicts().empty() && draft.activation_snapshot() == expected;
}

inline bool check_retained(const History &history, const Key &key, std::uint32_t version, Vec3 value) {
	const auto group = history.current().authored_fields(key);
	const std::vector<AuthoredField> expected{
		{ Field::local, true, value },
		{ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	};
	return group && !(group->key < key) && !(key < group->key) && group->component == Component::transform &&
			group->version == version && group->fields == expected &&
			!history.current().authored_fields({ owner, { right }, node });
}

inline bool check_retained_migration(const Scene &scene, const AuthoredFields &source,
		const std::vector<FieldSchema> &schemas) {
	const Key &key = source.key;
	History history{ Draft(scene, 41) };
	auto opaque = source;
	opaque.fields.push_back({ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } });
	const auto original_fields = opaque.fields;
	const auto applied = apply_document_migration(history, 1, 41, opaque, schemas);
	if (!check(applied.status == Status::Applied && !applied.failure && opaque.fields == original_fields &&
					check_draft(history, 2, 1, 0, converted) && check_retained(history, key, 2, converted),
				"migration stores exact optional bytes and version only on the selected placement")) {
		return false;
	}
	std::get<OpaqueField>(opaque.fields.back().value).bytes[0] = 42;
	const auto saved = history.current().save();
	const auto stored_v2 = history.current().authored_fields(key);
	if (!check(saved && stored_v2 && check_retained(history, key, 2, converted),
				"the Draft owns the input bytes independently")) {
		return false;
	}
	const Draft reopened(*saved);
	const auto reopened_group = reopened.authored_fields(key);
	if (!check(reopened_group && reopened_group->version == 2 && reopened_group->fields == stored_v2->fields &&
					reopened.id(key) == StableId{ 41 } && reopened.activation_snapshot() == history.current().activation_snapshot() &&
					apply_document_migration(history, 2, 41, *reopened_group, schemas).status == Status::Unchanged &&
					check_draft(history, 2, 1, 0, converted),
				"checkpoint reopen preserves optional fields and replay of the exact group is a no-op")) {
		return false;
	}

	auto next_schemas = schemas;
	next_schemas.push_back({ Component::transform, 3,
		{ { Field::local, "translation", Vec3{}, FieldUnit::Metres, true } }, {} });
	if (!check(apply_document_migration(history, 2, 41, *stored_v2, next_schemas).status == Status::Applied &&
					check_draft(history, 3, 2, 0, converted) && history.current().revision() == 3 &&
					check_retained(history, key, 3, converted) &&
					history.undo(3) && check_draft(history, 4, 1, 1, converted) &&
					history.current().revision() == 2 && check_retained(history, key, 2, converted) &&
					history.redo(4) && check_draft(history, 5, 2, 0, converted) &&
					history.current().revision() == 3 && check_retained(history, key, 3, converted),
				"a rename-only schema advance is an undoable version edit with exact bytes in both versions")) {
		return false;
	}

	const Vec3 moved{ 9, 8, 7 };
	if (!check(history.commit(5, { Property{ translation(key), converted, moved } }) &&
					check_draft(history, 6, 3, 0, moved) && check_retained(history, key, 3, moved) &&
					history.undo(6) && check_draft(history, 7, 2, 1, converted) && check_retained(history, key, 3, converted),
				"an ordinary translation edit keeps metadata and undo retains the redo branch")) {
		return false;
	}

	const auto stored_v3 = history.current().authored_fields(key);
	if (!check(stored_v3 != nullptr, "read the current full group before rejection cases")) {
		return false;
	}
	auto truncated = *stored_v3;
	truncated.fields.pop_back();
	const auto unchanged = [&] {
		return check_draft(history, 7, 2, 1, converted) && history.current().revision() == 3 &&
				check_retained(history, key, 3, converted);
	};
	if (!check(apply_document_migration(history, 7, 41, *stored_v2, schemas).status == Status::UnsupportedGroup &&
					unchanged(), "an older valid group cannot lower the persisted schema version") ||
			!check(apply_document_migration(history, 7, 41, truncated, next_schemas).status == Status::UnsupportedGroup &&
							unchanged(), "a partial group cannot silently erase a retained extension")) {
		return false;
	}

	auto invalid_inactive = next_schemas;
	invalid_inactive[1].rules.front().conversion = FieldConversion::IntToDouble;
	const auto inactive_failed = apply_document_migration(history, 7, 41, *stored_v3, invalid_inactive);
	if (!check(inactive_failed.status == Status::MigrationFailed && inactive_failed.failure &&
					inactive_failed.failure->error == MigrationError::InvalidRule &&
					inactive_failed.failure->field == Field::local && unchanged(),
				"an invalid inactive v1-to-v2 rule is rejected even with a v3 source")) {
		return false;
	}
	auto required = *stored_v3;
	required.fields.back().required = true;
	const auto required_failed = apply_document_migration(history, 7, 41, required, next_schemas);
	return check(required_failed.status == Status::MigrationFailed && required_failed.failure &&
						required_failed.failure->error == MigrationError::UnknownRequired &&
						required_failed.failure->field == extension && unchanged(),
				   "an unknown required update fails without replacing retained bytes or moving History") &&
			check(history.redo(7) && check_draft(history, 8, 3, 0, moved) &&
							history.current().revision() == 4 && check_retained(history, key, 3, moved),
					"redo after rejection restores the edited local with the same version and opaque bytes");
}

inline bool check_transaction() {
	const Scene scene{ scene_pin, owner, {
		{ scene_pin, {}, { { left, prefab_pin, {}, Cell{ 1 } }, { right, prefab_pin, {}, Cell{ 1 } } } },
		{ prefab_pin, { { node, {}, inherited, "Lamp" } }, {} },
	} };
	History history{ Draft(scene, 41) };
	const Key key{ owner, { left }, node };
	const AuthoredFields source{ key, Component::transform, 1, { { Field::local, true, Vec3{ 250, 0, -100 } } } };
	const auto schemas = translation_schemas();
	const auto apply = [&](std::uint64_t revision, StableId id, const AuthoredFields &group) {
		return apply_document_migration(history, revision, id, group, schemas);
	};
	if (!check(apply(1, 42, source).status == Status::IdentityMismatch && check_draft(history, 1, 0, 0, {}),
				"the sibling's stable ID cannot authorize migration of the selected placement") ||
			!check(apply(1, 41, source).status == Status::Applied && check_draft(history, 2, 1, 0, converted) &&
							history.current().revision() == 2,
					"one History edit applies the converted local to the selected placement only") ||
			!check(apply(1, 41, source).status == Status::StaleRevision &&
							apply(2, 41, source).status == Status::Unchanged && check_draft(history, 2, 1, 0, converted) &&
							history.undo(2) && check_draft(history, 3, 0, 1, {}) && history.current().revision() == 1,
					"stale and repeated requests add no edit; undo restores the inherited local")) {
		return false;
	}

	auto opaque_group = source;
	opaque_group.fields.push_back({ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } });
	const auto optional_input = opaque_group.fields;
	if (!check_retained_migration(scene, source, schemas) ||
			!check(opaque_group.fields == optional_input && check_draft(history, 3, 0, 1, {}) &&
							!history.current().authored_fields(key),
					"the independent retention branch leaves the original redo entry and unmigrated group intact")) {
		return false;
	}

	auto extra_schema = schemas;
	for (auto &schema : extra_schema) {
		schema.fields.push_back({ extension, "Extra optional", 0.0, FieldUnit::Unitless, false });
	}
	if (!check(apply_document_migration(history, 3, 41, source, extra_schema).status == Status::UnsupportedGroup &&
					check_draft(history, 3, 0, 1, {}),
				"an omitted extra schema field still makes the destination group unrepresentable")) {
		return false;
	}

	opaque_group.fields.back().required = true;
	const auto required_input = opaque_group.fields;
	const auto failed = apply(3, 41, opaque_group);
	if (!check(failed.status == Status::MigrationFailed && failed.failure &&
					failed.failure->error == MigrationError::UnknownRequired && failed.failure->field == extension &&
					opaque_group.fields == required_input && check_draft(history, 3, 0, 1, {}),
				"required unknown field reports precise migration failure without consuming redo") ||
			!check(history.redo(3) && check_draft(history, 4, 1, 0, converted) && history.current().revision() == 2,
					"redo restores the migrated value, original bindings and unaffected sibling")) {
		return false;
	}
	const auto saved = history.current().save();
	if (!check(saved.has_value(), "save the accepted typed Draft checkpoint")) {
		return false;
	}
	const Draft reopened(*saved);
	return check(reopened.id(key) == StableId{ 41 } &&
						reopened.id({ owner, { right }, node }) == StableId{ 42 } &&
						reopened.explicit_value(translation(key)) == converted &&
						reopened.activation_snapshot() == history.current().activation_snapshot(),
			"reopening the checkpoint retains the explicit translation and stable placement bindings");
}

inline bool check_storage_limits() {
	const Scene scene{ scene_pin, owner, {
		{ scene_pin, {}, { { left, prefab_pin, {}, Cell{ 1 } }, { right, prefab_pin, {}, Cell{ 1 } } } },
		{ prefab_pin, { { node, {}, inherited, "Lamp" } }, {} },
	} };
	constexpr std::size_t limit = 3 * sizeof(AuthoredField) + 8;
	History history{ Draft(scene, 41), limit };
	const Key left_key{ owner, { left }, node };
	const Key right_key{ owner, { right }, node };
	const auto schemas = translation_schemas();
	const AuthoredFields first{ left_key, Component::transform, 1, {
		{ Field::local, true, Vec3{ 250, 0, -100 } },
		{ extension, false, OpaqueField{ 7, { 0, 255, 0, 128 } } },
	} };
	const Vec3 future{ 4, 0, 0 };
	if (!check(history.retained_field_limit() == limit &&
					apply_document_migration(history, 1, 41, first, schemas).status == Status::Applied &&
					check_draft(history, 2, 1, 0, converted) && check_retained(history, left_key, 2, converted) &&
					history.commit(2, { Property{ translation(right_key), {}, future } }) && history.undo(3),
				"one small group fits the configured budget and undo leaves a redo entry")) {
		return false;
	}
	const auto unchanged = [&] {
		return check_draft(history, 4, 1, 1, converted) && history.current().revision() == 2 &&
				check_retained(history, left_key, 2, converted);
	};

	auto second = first;
	second.key = right_key;
	const auto too_many_groups = apply_document_migration(history, 4, 42, second, schemas);
	if (!check(too_many_groups.status == Status::CommitRejected && !too_many_groups.failure && unchanged(),
				"a second individually admissible group exceeds the aggregate limit without changing the checkpoint")) {
		return false;
	}

	// Exceed the input limit by one byte with only a small, ABI-sized payload.
	auto oversized = second;
	// If migration ran first, the required unknown field would report MigrationFailed.
	oversized.fields.back().required = true;
	auto &bytes = std::get<OpaqueField>(oversized.fields.back().value).bytes;
	bytes.resize(limit - oversized.fields.size() * sizeof(AuthoredField) + 1, 0x5a);
	const auto oversized_input = apply_document_migration(history, 4, 42, oversized, schemas);
	return check(oversized_input.status == Status::CommitRejected && !oversized_input.failure && unchanged(),
				   "one byte over the input limit is rejected with the Draft and redo intact") &&
			check(history.redo(4) && history.revision() == 5 && history.undo_count() == 2 && history.redo_count() == 0 &&
							history.current().revision() == 3 && check_retained(history, left_key, 2, converted) &&
							history.current().explicit_value(translation(right_key)) == future &&
							history.current().activation_snapshot() == Snapshot{ { 41, 0, converted }, { 42, 0, future } },
					"redo still applies the original pending edit after both budget refusals");
}

inline bool check_commit_rejection() {
	const double maximum = (std::numeric_limits<double>::max)();
	const Object child{ 2 };
	const Scene scene{ scene_pin, owner, { { scene_pin, {
		{ node, {}, { maximum, 0, 0 }, "Parent" }, { child, node, {}, "Child" },
	}, {} } } };
	History history{ Draft(scene) };
	const Key key{ owner, {}, child };
	const AuthoredFields source{ key, Component::transform, 2, { { Field::local, true, Vec3{ maximum, 0, 0 } } } };
	const auto schemas = translation_schemas();
	const Snapshot original{ { 1, 0, { maximum, 0, 0 } }, { 2, 1, {} } };

	const auto migrated = migrate_fields(source, schemas);
	if (!check(std::holds_alternative<AuthoredFields>(migrated) && history.current().activation_snapshot() == original,
				"finite authored local and original hierarchy are independently valid")) {
		return false;
	}
	const auto rejected = apply_document_migration(history, 1, 2, source, schemas);
	return check(rejected.status == Status::CommitRejected && !rejected.failure && history.revision() == 1 &&
						history.undo_count() == 0 && history.redo_count() == 0 && history.current().revision() == 1 &&
						history.current().id(key) == StableId{ 2 } && !history.current().explicit_value(translation(key)) &&
						history.current().conflicts().empty() && history.current().activation_snapshot() == original,
			"a finite local that overflows its composed world translation leaves the Draft and cursor unchanged");
}

} // namespace egp::native_world_test::document_migration_cases

inline bool run_document_migration_cases() {
	using namespace egp::native_world_test::document_migration_cases;
	return check_transaction() && check_commit_rejection() && check_storage_limits();
}
