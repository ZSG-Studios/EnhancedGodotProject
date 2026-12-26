#include "document_migration.h"

namespace egp::documents {

struct DocumentMigrationAccess {
	static bool commit(History &history, std::uint64_t revision, StableId id, const AuthoredFields &group) {
		return history.commit_fields(revision, id, group);
	}
};

DocumentMigrationResult apply_document_migration(History &history, std::uint64_t expected_revision,
		StableId expected_id, const AuthoredFields &source, std::span<const FieldSchema> schemas) {
	using Status = DocumentMigrationStatus;
	if (history.revision() != expected_revision) {
		return { Status::StaleRevision, {} };
	}
	const Draft &draft = history.current();
	if (!expected_id || draft.id(source.key) != expected_id) {
		return { Status::IdentityMismatch, {} };
	}
	if (!draft.conflicts().empty()) {
		return { Status::Conflict, {} };
	}

	// Bound retained values before migration copies the input. Draft also
	// checks the combined charge across every group before publishing.
	const auto limit = history.retained_field_limit();
	if (source.fields.size() > limit / sizeof(AuthoredField)) {
		return { Status::CommitRejected, {} };
	}
	std::size_t remaining = limit - source.fields.size() * sizeof(AuthoredField);
	for (const auto &field : source.fields) {
		if (const auto *opaque = std::get_if<OpaqueField>(&field.value)) {
			if (opaque->bytes.size() > remaining) {
				return { Status::CommitRejected, {} };
			}
			remaining -= opaque->bytes.size();
		}
	}
	auto migrated = migrate_fields(source, schemas);
	if (const auto *failure = std::get_if<MigrationFailure>(&migrated)) {
		return { Status::MigrationFailed, *failure };
	}
	auto &group = std::get<AuthoredFields>(migrated);
	const auto &specs = schemas.back().fields;
	if (group.component != Component::transform || specs.size() != 1 ||
			specs.front().id != Field::local || specs.front().unit != FieldUnit::Metres ||
			group.fields.empty() || group.fields.front().id != Field::local) {
		return { Status::UnsupportedGroup, {} };
	}
	const auto *local = std::get_if<Vec3>(&group.fields.front().value);
	if (!local) {
		return { Status::UnsupportedGroup, {} };
	}

	const auto existing = draft.authored_fields(group.key);
	if (existing) {
		if (existing->version > group.version) {
			return { Status::UnsupportedGroup, {} };
		}
		// Migration has no converter for unknown fields. Preserve their type,
		// required flag and payload, even when the incoming ID still matches.
		auto incoming = group.fields.begin() + 1;
		for (auto it = existing->fields.begin() + 1; it != existing->fields.end(); ++it) {
			while (incoming != group.fields.end() && incoming->id < it->id) {
				++incoming;
			}
			if (incoming == group.fields.end() || *incoming != *it) {
				return { Status::UnsupportedGroup, {} };
			}
		}
		if (existing->version == group.version && existing->fields == group.fields) {
			return { Status::Unchanged, {} };
		}
	}
	const bool committed = DocumentMigrationAccess::commit(history, expected_revision, expected_id, group);
	return { committed ? Status::Applied : Status::CommitRejected, {} };
}

} // namespace egp::documents
