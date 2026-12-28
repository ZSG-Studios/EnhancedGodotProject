#include "field_migration.h"

#include <bit>
#include <utility>

namespace egp::documents {
namespace {

using Specs = std::map<Field, const FieldSpec *>;
using Rules = std::map<Field, FieldConversion>;
using Values = std::map<Field, AuthoredField>;
using Error = MigrationError;
using Failure = MigrationFailure;

bool finite_number(double number) {
	constexpr auto exponent = UINT64_C(0x7ff0000000000000);
	return (std::bit_cast<std::uint64_t>(number) & exponent) != exponent;
}

bool valid_value(const FieldValue &value) {
	if (const auto *number = std::get_if<double>(&value)) {
		return finite_number(*number);
	}
	if (const auto *v = std::get_if<Vec3>(&value)) {
		return finite_number(v->x) && finite_number(v->y) && finite_number(v->z);
	}
	return !value.valueless_by_exception();
}

std::optional<Failure> index_schema(const FieldSchema &schema, Specs &specs, Rules &rules) {
	for (const auto &spec : schema.fields) {
		if (spec.id == Field{} || spec.name.empty() || !valid_value(spec.default_value) ||
				std::holds_alternative<OpaqueField>(spec.default_value) ||
				(spec.unit != FieldUnit::Unitless && spec.unit != FieldUnit::Metres && spec.unit != FieldUnit::Centimetres)) {
			return Failure{ Error::InvalidSchema, spec.id };
		}
		if (!specs.emplace(spec.id, &spec).second) {
			return Failure{ Error::DuplicateField, spec.id };
		}
	}
	for (const auto &rule : schema.rules) {
		if (!specs.contains(rule.id) || !rules.emplace(rule.id, rule.conversion).second) {
			return Failure{ Error::InvalidRule, rule.id };
		}
	}
	return {};
}

bool compatible(const FieldSpec &from, const FieldSpec &to, FieldConversion conversion) {
	const bool same_type = from.default_value.index() == to.default_value.index();
	switch (conversion) {
		case FieldConversion::PreserveDefault:
			return same_type && from.unit == to.unit;
		case FieldConversion::IntToDouble:
			return from.unit == to.unit && std::holds_alternative<std::int32_t>(from.default_value) &&
					std::holds_alternative<double>(to.default_value);
		case FieldConversion::CentimetresToMetres:
		case FieldConversion::MetresToCentimetres:
			if (!same_type || std::holds_alternative<std::int32_t>(from.default_value)) {
				return false;
			}
			return conversion == FieldConversion::CentimetresToMetres ?
					from.unit == FieldUnit::Centimetres && to.unit == FieldUnit::Metres :
					from.unit == FieldUnit::Metres && to.unit == FieldUnit::Centimetres;
	}
	return false;
}

FieldValue convert(const FieldValue &value, FieldConversion conversion) {
	if (conversion == FieldConversion::PreserveDefault) {
		return value;
	}
	if (conversion == FieldConversion::IntToDouble) {
		return static_cast<double>(std::get<std::int32_t>(value));
	}
	const auto scale = [conversion](double x) {
		return conversion == FieldConversion::CentimetresToMetres ? x / 100.0 : x * 100.0;
	};
	if (const auto *number = std::get_if<double>(&value)) {
		return scale(*number);
	}
	const auto &v = std::get<Vec3>(value);
	return Vec3{ scale(v.x), scale(v.y), scale(v.z) };
}

std::optional<Failure> read_source(const AuthoredFields &source, const Specs &specs, Values &values) {
	for (const auto &field : source.fields) {
		if (field.id == Field{} || !valid_value(field.value)) {
			return Failure{ Error::InvalidValue, field.id };
		}
		if (!values.emplace(field.id, field).second) {
			return Failure{ Error::DuplicateField, field.id };
		}
		const auto spec = specs.find(field.id);
		if (spec == specs.end()) {
			if (field.required) {
				return Failure{ Error::UnknownRequired, field.id };
			}
		} else if (field.required != spec->second->required ||
				field.value.index() != spec->second->default_value.index()) {
			return Failure{ Error::InvalidValue, field.id };
		}
	}
	for (const auto &[id, spec] : specs) {
		if (spec->required && !values.contains(id)) {
			return Failure{ Error::MissingRequired, id };
		}
	}
	return {};
}

// Check every declared edge, including when the record is already current.
// Only apply edges after the source version has been reached.
std::optional<Failure> transition(const Specs &before, const Specs &after, const Rules &rules, Values *values) {
	for (const auto &[id, spec] : after) {
		if (!before.contains(id)) {
			if (rules.contains(id) || spec->required) {
				return Failure{ Error::InvalidSchema, id };
			}
			if (values && values->contains(id)) {
				return Failure{ Error::UnknownCollision, id };
			}
		}
	}
	for (const auto &[id, from] : before) {
		const auto found = after.find(id);
		if (found == after.end() || from->required != found->second->required) {
			return Failure{ Error::InvalidSchema, id };
		}
		const auto &to = *found->second;
		const auto rule = rules.find(id);
		if (rule == rules.end()) {
			if (from->unit != to.unit || from->default_value != to.default_value) {
				return Failure{ Error::MissingRule, id };
			}
			continue;
		}
		if (!compatible(*from, to, rule->second)) {
			return Failure{ Error::InvalidRule, id };
		}
		if (!values) {
			continue;
		}
		auto item = values->find(id);
		const bool absent = item == values->end();
		auto converted = convert(absent ? from->default_value : item->second.value, rule->second);
		if (!valid_value(converted)) {
			return Failure{ Error::ConversionOverflow, id };
		}
		if (!absent) {
			item->second.value = std::move(converted);
		} else if (converted != to.default_value) {
			// Preserve the old effective default only when omission would change it.
			values->emplace(id, AuthoredField{ id, false, std::move(converted) });
		}
	}
	return {};
}

} // namespace

std::variant<AuthoredFields, MigrationFailure> migrate_fields(
		const AuthoredFields &source, std::span<const FieldSchema> schemas) {
	if (schemas.empty() || source.version == 0 || source.version < schemas.front().version ||
			source.version > schemas.back().version) {
		return Failure{ Error::UnsupportedVersion, {} };
	}
	if (source.component == Component{} || source.key.scene == Instance{} || source.key.object == Object{}) {
		return Failure{ Error::InvalidValue, {} };
	}
	for (Placement placement : source.key.path) {
		if (placement == Placement{}) {
			return Failure{ Error::InvalidValue, {} };
		}
	}

	Values values;
	Specs previous;
	std::uint32_t version = 0;
	for (const auto &schema : schemas) {
		if (schema.component != source.component || !schema.version ||
				(version && schema.version != version + 1) || (!version && !schema.rules.empty())) {
			return Failure{ Error::InvalidSchema, {} };
		}
		Specs specs;
		Rules rules;
		if (auto failure = index_schema(schema, specs, rules)) {
			return *failure;
		}
		if (version) {
			if (auto failure = transition(previous, specs, rules, version >= source.version ? &values : nullptr)) {
				return *failure;
			}
		}
		if (schema.version == source.version) {
			if (auto failure = read_source(source, specs, values)) {
				return *failure;
			}
		}
		previous = std::move(specs);
		version = schema.version;
	}

	AuthoredFields result{ source.key, source.component, version, {} };
	result.fields.reserve(values.size());
	for (auto &entry : values) {
		result.fields.push_back(std::move(entry.second));
	}
	return result;
}

} // namespace egp::documents
