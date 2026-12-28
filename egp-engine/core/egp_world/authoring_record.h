#pragma once

#include "authoring_image.h"

#include <cstdint>
#include <optional>
#include <type_traits>
#include <variant>
#include <vector>

namespace egp::documents {

// Exactly one named payload is present. Its name carries the field kind even
// when an integer and a real have identical printed values.
struct FieldRecord {
	Field id;
	bool required;
	std::optional<std::int32_t> integer;
	std::optional<double> real;
	std::optional<Vec3> vector;
	std::optional<OpaqueField> opaque;
};

struct RetainedRecord {
	StableId owner;
	std::uint32_t version;
	bool local_required;
	std::vector<FieldRecord> optional;
};

// IDs in Scene, Key and Target are unsigned values, including unnamed enum
// values. Sequence order is significant. An absent override is inherited.
struct AuthoringRecord {
	std::uint32_t version;
	Scene scene;
	std::uint64_t revision;
	StableId high_water;
	std::vector<ImageBinding> bindings;
	std::vector<ImageOverride> overrides;
	std::vector<RetainedRecord> retained;
};

// Project a trusted image from encode_authoring. Keep the authored definition,
// node and placement order distinct from the canonical binding and field order.
[[nodiscard]] inline AuthoringRecord make_authoring_record(const AuthoringImage &image) {
	AuthoringRecord record{ image.version, image.scene, image.revision, image.high_water,
		image.bindings, image.overrides, {} };
	record.retained.reserve(image.retained.size());
	for (const auto &group : image.retained) {
		auto &out = record.retained.emplace_back(RetainedRecord{ group.owner, group.version, group.local_required, {} });
		out.optional.reserve(group.optional.size());
		for (const auto &field : group.optional) {
			auto &row = out.optional.emplace_back();
			row.id = field.id;
			row.required = field.required;
			std::visit([&row](const auto &value) {
				using Value = std::decay_t<decltype(value)>;
				if constexpr (std::is_same_v<Value, std::int32_t>) {
					row.integer = value;
				} else if constexpr (std::is_same_v<Value, double>) {
					row.real = value;
				} else if constexpr (std::is_same_v<Value, Vec3>) {
					row.vector = value;
				} else {
					static_assert(std::is_same_v<Value, OpaqueField>);
					row.opaque = value;
				}
			}, field.value);
		}
	}
	return record;
}

// Reverse only the record representation. decode_authoring still owns
// binding, ordering, conflict and retained-budget checks.
[[nodiscard]] inline std::optional<AuthoringImage> make_authoring_image(const AuthoringRecord &record) {
	if (!valid_authoring_envelope(record.version, record.scene)) {
		return std::nullopt;
	}
	for (const auto &group : record.retained) {
		for (const auto &row : group.optional) {
			const int count = row.integer.has_value() + row.real.has_value() +
					row.vector.has_value() + row.opaque.has_value();
			if (count != 1) {
				return std::nullopt;
			}
		}
	}

	AuthoringImage image;
	image.version = record.version;
	image.scene = record.scene;
	image.revision = record.revision;
	image.high_water = record.high_water;
	image.bindings = record.bindings;
	image.overrides = record.overrides;
	image.retained.reserve(record.retained.size());
	for (const auto &group : record.retained) {
		auto &out = image.retained.emplace_back(ImageRetained{ group.owner, group.version, group.local_required, {} });
		out.optional.reserve(group.optional.size());
		for (const auto &row : group.optional) {
			if (row.integer) {
				out.optional.push_back({ row.id, row.required, *row.integer });
			} else if (row.real) {
				out.optional.push_back({ row.id, row.required, *row.real });
			} else if (row.vector) {
				out.optional.push_back({ row.id, row.required, *row.vector });
			} else {
				out.optional.push_back({ row.id, row.required, *row.opaque });
			}
		}
	}
	return image;
}

} // namespace egp::documents
