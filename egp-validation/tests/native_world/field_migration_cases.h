#pragma once

#include "core/egp_world/field_migration.h"

#include <cstdint>
#include <iostream>
#include <limits>
#include <span>
#include <variant>
#include <vector>

namespace egp::native_world_test::field_migration_cases {

using namespace documents;

inline constexpr auto component = Component::transform;
inline constexpr auto position = Field::local;
inline constexpr Field count{ 2 };
inline constexpr Field range{ 3 };
inline constexpr Field extension{ 90 };
inline constexpr Field unknown_number{ 91 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world field migration: " << description << '\n';
	}
	return condition;
}

inline bool same_identity(const AuthoredFields &actual, const AuthoredFields &expected) {
	return actual.component == expected.component && !(actual.key < expected.key) &&
			!(expected.key < actual.key);
}

inline bool same_record(const AuthoredFields &actual, const AuthoredFields &expected) {
	return same_identity(actual, expected) && actual.version == expected.version && actual.fields == expected.fields;
}

inline std::vector<FieldSchema> schemas() {
	return {
		{ component, 1, {
			{ position, "position", Vec3{}, FieldUnit::Centimetres, true },
			{ count, "count", std::int32_t{ 3 }, FieldUnit::Unitless, false },
			{ range, "range", 0.0, FieldUnit::Metres, false },
		}, {} },
		{ component, 2, {
			{ position, "local", Vec3{}, FieldUnit::Metres, true },
			{ count, "count", 4.0, FieldUnit::Unitless, false },
			{ range, "range", 0.0, FieldUnit::Metres, false },
		}, { { position, FieldConversion::CentimetresToMetres }, { count, FieldConversion::IntToDouble } } },
		{ component, 3, {
			{ position, "translation", Vec3{}, FieldUnit::Metres, true },
			{ count, "count", 6.0, FieldUnit::Unitless, false },
			{ range, "range", 0.0, FieldUnit::Centimetres, false },
		}, { { count, FieldConversion::PreserveDefault }, { range, FieldConversion::MetresToCentimetres } } },
	};
}

inline AuthoredFields source_record() {
	return { { Instance{ 5 }, { Placement{ 10 }, Placement{ 30 } }, Object{ 1 } }, component, 1, {
		{ extension, false, OpaqueField{ 77, { 0, 255, 0, 128 } } },
		{ unknown_number, false, std::int32_t{ -9 } },
		{ position, true, Vec3{ 250, 0, -100 } },
		{ range, false, 2.0 },
	} };
}

inline bool check_migration() {
	const auto chain = schemas();
	const AuthoredFields original = source_record();
	AuthoredFields source = original;
	const std::vector<AuthoredField> expected{
		{ position, true, Vec3{ 2.5, 0, -1 } },
		{ count, false, 3.0 },
		{ range, false, 200.0 },
		{ extension, false, OpaqueField{ 77, { 0, 255, 0, 128 } } },
		{ unknown_number, false, std::int32_t{ -9 } },
	};

	const auto result = migrate_fields(source, chain);
	const auto *migrated = std::get_if<AuthoredFields>(&result);
	if (!check(migrated && same_identity(*migrated, original) && migrated->version == 3 &&
					migrated->fields == expected && same_record(source, original),
				"renames keep the stable field ID; declared conversions preserve value and unknown optionals")) {
		return false;
	}

	// The v1 count is absent. Also exercise conversion of an authored integer.
	source.fields.push_back({ count, false, std::int32_t{ 12 } });
	const auto authored_result = migrate_fields(source, chain);
	const auto *authored = std::get_if<AuthoredFields>(&authored_result);
	auto expected_authored = expected;
	expected_authored[1].value = 12.0;
	if (!check(authored && same_identity(*authored, original) && authored->version == 3 &&
					authored->fields == expected_authored,
				"explicit int-to-double conversion applies to a present value as well as an old default")) {
		return false;
	}

	// Changing the original bytes must not affect the owned migrated record.
	std::get<OpaqueField>(source.fields[0].value).bytes[0] = 12;
	const auto repeated = migrate_fields(*migrated, chain);
	const auto *current = std::get_if<AuthoredFields>(&repeated);
	return check(migrated->fields == expected && current && same_record(*current, *migrated),
			"the opaque payload is independently owned and migrating the latest version does not scale again");
}

inline bool rejects_unchanged(const AuthoredFields &input, std::span<const FieldSchema> chain,
		MigrationError error, Field field, const char *description) {
	const AuthoredFields before = input;
	const auto result = migrate_fields(input, chain);
	const auto *failure = std::get_if<MigrationFailure>(&result);
	return check(failure && failure->error == error && failure->field == field && same_record(input, before), description);
}

inline bool check_rejections() {
	const auto chain = schemas();
	const auto source = source_record();

	auto required = source;
	required.fields[0].required = true;
	auto missing_rule = chain;
	missing_rule[1].rules.erase(missing_rule[1].rules.begin());
	auto invalid_rule = chain;
	invalid_rule[1].rules[0].conversion = FieldConversion::IntToDouble;
	auto duplicate = source;
	duplicate.fields.push_back(source.fields[0]);
	if (!rejects_unchanged(required, chain, MigrationError::UnknownRequired, extension,
				"unknown required fields yield a failure before a publishable record is returned") ||
			!rejects_unchanged(source, missing_rule, MigrationError::MissingRule, position,
					"schema changes need an explicit conversion") ||
			!rejects_unchanged(source, invalid_rule, MigrationError::InvalidRule, position,
					"a declared conversion with the wrong types or units is rejected") ||
			!rejects_unchanged(duplicate, chain, MigrationError::DuplicateField, extension,
					"duplicate stable field IDs are rejected without modifying the old record")) {
		return false;
	}

	auto large = source;
	large.fields.back().value = std::numeric_limits<double>::max();
	const auto prefix = migrate_fields(large, std::span<const FieldSchema>{ chain }.first(2));
	const auto *intermediate = std::get_if<AuthoredFields>(&prefix);
	return check(intermediate && intermediate->version == 2 &&
						intermediate->fields[0] == AuthoredField{ position, true, Vec3{ 2.5, 0, -1 } },
				   "the earlier conversion can succeed before the later overflow") &&
			rejects_unchanged(large, chain, MigrationError::ConversionOverflow, range,
					"a late conversion failure returns only the error and preserves the entire old record");
}

} // namespace egp::native_world_test::field_migration_cases

inline bool run_field_migration_cases() {
	using namespace egp::native_world_test::field_migration_cases;
	return check_migration() && check_rejections();
}
