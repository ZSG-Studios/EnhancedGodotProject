#pragma once

#include "documents.h"

#include <span>
#include <variant>

namespace egp::documents {

// Already separated, trusted authored payload. Never interpreted by migration.
struct OpaqueField {
	std::uint64_t type;
	std::vector<std::uint8_t> bytes;

	bool operator==(const OpaqueField &) const = default;
};

using FieldValue = std::variant<std::int32_t, double, Vec3, OpaqueField>;

struct AuthoredField {
	Field id;
	bool required;
	FieldValue value;

	bool operator==(const AuthoredField &) const = default;
};

struct AuthoredFields {
	Key key;
	Component component;
	std::uint32_t version;
	std::vector<AuthoredField> fields;
};

enum class FieldUnit { Unitless, Metres, Centimetres };
enum class FieldConversion { PreserveDefault, IntToDouble, CentimetresToMetres, MetresToCentimetres };

struct FieldSpec {
	Field id;
	std::string name;
	FieldValue default_value;
	FieldUnit unit;
	bool required;
};

struct FieldRule {
	Field id;
	FieldConversion conversion;
};

struct FieldSchema {
	Component component;
	std::uint32_t version;
	std::vector<FieldSpec> fields;
	std::vector<FieldRule> rules; // From the immediately preceding schema.
};

enum class MigrationError {
	InvalidSchema, UnsupportedVersion, DuplicateField, InvalidValue, UnknownRequired,
	MissingRequired, MissingRule, InvalidRule, ConversionOverflow, UnknownCollision
};

struct MigrationFailure {
	MigrationError error;
	Field field; // Zero for a record or version-chain error.
};

// A successful result owns its data and is ordered by stable field ID.
// The input record and schema chain are never mutated.
[[nodiscard]] std::variant<AuthoredFields, MigrationFailure> migrate_fields(
		const AuthoredFields &source, std::span<const FieldSchema> schemas);

} // namespace egp::documents
