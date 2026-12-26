#include "authoring_json_writer.h"

#include "authoring_record.h"

#include <glaze/json/write.hpp>

#include <cmath>

// Pin version-1 member names and order independently of compiler reflection.
// Unregistered scoped IDs use Glaze's unsigned underlying-number writer.
template <>
struct glz::meta<egp::Vec3> {
	using T = egp::Vec3;
	static constexpr auto value = glz::object(
			"x", &T::x,
			"y", &T::y,
			"z", &T::z);
};

template <>
struct glz::meta<egp::documents::Pin> {
	using T = egp::documents::Pin;
	static constexpr auto value = glz::object(
			"doc", &T::doc,
			"revision", &T::revision);
};

template <>
struct glz::meta<egp::documents::Node> {
	using T = egp::documents::Node;
	static constexpr auto value = glz::object(
			"id", &T::id,
			"parent", &T::parent,
			"local", &T::local,
			"label", &T::label);
};

template <>
struct glz::meta<egp::documents::Place> {
	using T = egp::documents::Place;
	static constexpr auto value = glz::object(
			"id", &T::id,
			"source", &T::source,
			"parent", &T::parent,
			"cell", &T::cell);
};

template <>
struct glz::meta<egp::documents::Definition> {
	using T = egp::documents::Definition;
	static constexpr auto value = glz::object(
			"pin", &T::pin,
			"nodes", &T::nodes,
			"placements", &T::placements);
};

template <>
struct glz::meta<egp::documents::Scene> {
	using T = egp::documents::Scene;
	static constexpr auto value = glz::object(
			"entry", &T::entry,
			"instance", &T::instance,
			"definitions", &T::definitions);
};

template <>
struct glz::meta<egp::documents::Key> {
	using T = egp::documents::Key;
	static constexpr auto value = glz::object(
			"scene", &T::scene,
			"path", &T::path,
			"object", &T::object);
};

template <>
struct glz::meta<egp::documents::Target> {
	using T = egp::documents::Target;
	static constexpr auto value = glz::object(
			"key", &T::key,
			"component", &T::component,
			"field", &T::field,
			"element", &T::element);
};

template <>
struct glz::meta<egp::documents::ImageBinding> {
	using T = egp::documents::ImageBinding;
	static constexpr auto value = glz::object(
			"key", &T::key,
			"id", &T::id);
};

template <>
struct glz::meta<egp::documents::ImageOverride> {
	using T = egp::documents::ImageOverride;
	static constexpr auto value = glz::object(
			"target", &T::target,
			"value", &T::value);
};

template <>
struct glz::meta<egp::documents::OpaqueField> {
	using T = egp::documents::OpaqueField;
	static constexpr auto value = glz::object(
			"type", &T::type,
			"bytes", &T::bytes);
};

template <>
struct glz::meta<egp::documents::FieldRecord> {
	using T = egp::documents::FieldRecord;
	static constexpr auto value = glz::object(
			"id", &T::id,
			"required", &T::required,
			"integer", &T::integer,
			"real", &T::real,
			"vector", &T::vector,
			"opaque", &T::opaque);
};

template <>
struct glz::meta<egp::documents::RetainedRecord> {
	using T = egp::documents::RetainedRecord;
	static constexpr auto value = glz::object(
			"owner", &T::owner,
			"version", &T::version,
			"local_required", &T::local_required,
			"optional", &T::optional);
};

template <>
struct glz::meta<egp::documents::AuthoringRecord> {
	using T = egp::documents::AuthoringRecord;
	static constexpr auto value = glz::object(
			"version", &T::version,
			"scene", &T::scene,
			"revision", &T::revision,
			"high_water", &T::high_water,
			"bindings", &T::bindings,
			"overrides", &T::overrides,
			"retained", &T::retained);
};

namespace egp::data {
namespace {

struct AuthoringJsonOptions : glz::opts {
	bool escape_control_characters = true;
};

bool finite_vector(const Vec3 &v) {
	return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}

// JSON has no nonfinite number. Reject it before it can become a null
// payload and lose the distinction between an absent field and a value.
bool representable(const documents::AuthoringRecord &record) {
	for (const auto &definition : record.scene.definitions) {
		for (const auto &node : definition.nodes) {
			if (!finite_vector(node.local) || !glz::validate_utf8(node.label.data(), node.label.size())) {
				return false;
			}
		}
	}
	for (const auto &entry : record.overrides) {
		if (!finite_vector(entry.value)) {
			return false;
		}
	}
	for (const auto &group : record.retained) {
		for (const auto &field : group.optional) {
			if ((field.real && !std::isfinite(*field.real)) || (field.vector && !finite_vector(*field.vector))) {
				return false;
			}
		}
	}
	return true;
}

} // namespace

std::optional<std::string> write_authoring_json(const documents::AuthoringImage &image) {
	if (image.version != 1) {
		return std::nullopt;
	}
	const auto record = documents::make_authoring_record(image);
	if (!representable(record)) {
		return std::nullopt;
	}

	std::string json;
	if (glz::write<AuthoringJsonOptions{}>(record, json)) {
		return std::nullopt;
	}
	return json;
}

} // namespace egp::data
