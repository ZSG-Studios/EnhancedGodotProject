#pragma once

#include "document_history.h"
#include "field_migration.h"

namespace egp::documents {

enum class DocumentMigrationStatus {
	Applied,
	Unchanged,
	StaleRevision,
	IdentityMismatch,
	Conflict,
	MigrationFailed,
	UnsupportedGroup,
	CommitRejected
};

struct DocumentMigrationResult {
	DocumentMigrationStatus status;
	std::optional<MigrationFailure> failure;
};

// Apply one complete, representable group to a caller-selected History.
// Existing unknown fields must survive unchanged. A version-only migration
// keeps the distinction between an inherited local and an explicit override.
[[nodiscard]] DocumentMigrationResult apply_document_migration(History &history,
		std::uint64_t expected_revision, StableId expected_id, const AuthoredFields &source,
		std::span<const FieldSchema> schemas);

} // namespace egp::documents
