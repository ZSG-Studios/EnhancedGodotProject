#include "variant_glaze.h"

#include <glaze/json.hpp>
#include <limits>
#include <godot_cpp/variant/array.hpp>
#include <godot_cpp/variant/char_string.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/string.hpp>

namespace gde {

using godot::Array;
using godot::Dictionary;
using godot::CharString;
using godot::String;
using godot::Variant;

namespace {

constexpr size_t MAX_VARIANT_DEPTH = 128;
bool convert_variant(const Variant &value, glz::generic_u64 &out, String &err, size_t depth);

std::string to_std(const String &s) {
	const CharString utf8 = s.utf8();
	return std::string(utf8.get_data(), utf8.length());
}

bool to_godot(const std::string &text, String &out, String &err) {
	if (text.find('\0') != std::string::npos) {
		err = "A decoded string contains an embedded NUL, which Godot cannot preserve through UTF-8 conversion.";
		return false;
	}
	if (!glz::validate_utf8(text.data(), text.size())) {
		err = "A decoded string contains malformed UTF-8.";
		return false;
	}
	if (text.compare(0, 3, "\xEF\xBB\xBF") == 0) {
		// A decoded U+FEFF is data, not the UTF-8 transport BOM Godot strips.
		const std::string prefixed = " " + text;
		out = String::utf8(prefixed.data(), static_cast<int>(prefixed.size())).substr(1);
	} else {
		out = String::utf8(text.data(), static_cast<int>(text.size()));
	}
	return true;
}

bool dictionary_to_generic(const Dictionary &dict, glz::generic_u64 &out, String &err, size_t depth) {
	out = glz::generic_u64::object_t{};
	const Array keys = dict.keys();
	for (int i = 0; i < keys.size(); i++) {
		glz::generic_u64 child;
		if (!convert_variant(dict[keys[i]], child, err, depth + 1)) {
			return false;
		}
		out[to_std(keys[i].stringify())] = std::move(child);
	}
	return true;
}

bool array_to_generic(const Array &array, glz::generic_u64 &out, String &err, size_t depth) {
	out = glz::generic_u64::array_t{};
	auto &items = out.get_array();
	items.reserve(array.size());
	for (int i = 0; i < array.size(); i++) {
		glz::generic_u64 child;
		if (!convert_variant(array[i], child, err, depth + 1)) {
			return false;
		}
		items.push_back(std::move(child));
	}
	return true;
}

bool convert_variant(const Variant &value, glz::generic_u64 &out, String &err, size_t depth) {
	if (depth > MAX_VARIANT_DEPTH) {
		err = "Variant nesting exceeds the maximum depth of 128.";
		return false;
	}
	switch (value.get_type()) {
		case Variant::NIL:
			out = glz::generic_u64{};
			return true;
		case Variant::BOOL:
			out = static_cast<bool>(value);
			return true;
		case Variant::INT: {
			const int64_t i = value;
			if (i >= 0) {
				out = static_cast<uint64_t>(i);
			} else {
				out = i;
			}
			return true;
		}
		case Variant::FLOAT:
			out = static_cast<double>(value);
			return true;
		case Variant::STRING:
		case Variant::STRING_NAME:
		case Variant::NODE_PATH:
			out = to_std(String(value));
			return true;
		case Variant::DICTIONARY:
			return dictionary_to_generic(static_cast<Dictionary>(value), out, err, depth);
		case Variant::ARRAY:
			return array_to_generic(static_cast<Array>(value), out, err, depth);
		case Variant::VECTOR2: {
			const godot::Vector2 v = value;
			return array_to_generic(Array::make(v.x, v.y), out, err, depth);
		}
		case Variant::VECTOR2I: {
			const godot::Vector2i v = value;
			return array_to_generic(Array::make(v.x, v.y), out, err, depth);
		}
		case Variant::VECTOR3: {
			const godot::Vector3 v = value;
			return array_to_generic(Array::make(v.x, v.y, v.z), out, err, depth);
		}
		case Variant::VECTOR3I: {
			const godot::Vector3i v = value;
			return array_to_generic(Array::make(v.x, v.y, v.z), out, err, depth);
		}
		case Variant::VECTOR4: {
			const godot::Vector4 v = value;
			return array_to_generic(Array::make(v.x, v.y, v.z, v.w), out, err, depth);
		}
		case Variant::VECTOR4I: {
			const godot::Vector4i v = value;
			return array_to_generic(Array::make(v.x, v.y, v.z, v.w), out, err, depth);
		}
		case Variant::RECT2: {
			const godot::Rect2 r = value;
			return array_to_generic(Array::make(r.position.x, r.position.y, r.size.x, r.size.y), out, err, depth);
		}
		case Variant::RECT2I: {
			const godot::Rect2i r = value;
			return array_to_generic(Array::make(r.position.x, r.position.y, r.size.x, r.size.y), out, err, depth);
		}
		case Variant::COLOR:
			// Retain the established text representation, including within packed color arrays.
			out = to_std(value.stringify());
			return true;
		case Variant::PACKED_BYTE_ARRAY:
		case Variant::PACKED_INT32_ARRAY:
		case Variant::PACKED_INT64_ARRAY:
		case Variant::PACKED_FLOAT32_ARRAY:
		case Variant::PACKED_FLOAT64_ARRAY:
		case Variant::PACKED_VECTOR2_ARRAY:
		case Variant::PACKED_VECTOR3_ARRAY:
		case Variant::PACKED_VECTOR4_ARRAY:
		case Variant::PACKED_COLOR_ARRAY:
		case Variant::PACKED_STRING_ARRAY:
			return array_to_generic(Array(value), out, err, depth);
		default:
			err = String("Unsupported Godot Variant type: ") + Variant::get_type_name(value.get_type()) + ".";
			return false;
	}
}

} // namespace

bool variant_to_generic(const Variant &value, glz::generic_u64 &out, String &err) {
	return convert_variant(value, out, err, 0);
}

bool generic_to_variant(const glz::generic_u64 &value, Variant &out, String &err) {
	if (value.is_null()) {
		out = Variant();
	} else if (const bool *b = value.get_if<bool>()) {
		out = *b;
	} else if (const uint64_t *u = value.get_if<uint64_t>()) {
		if (*u > static_cast<uint64_t>(std::numeric_limits<int64_t>::max())) {
			err = "An unsigned integer exceeds Godot's signed 64-bit Variant range.";
			return false;
		}
		out = static_cast<int64_t>(*u);
	} else if (const int64_t *i = value.get_if<int64_t>()) {
		out = *i;
	} else if (const double *d = value.get_if<double>()) {
		out = *d;
	} else if (const std::string *s = value.get_if<std::string>()) {
		String decoded;
		if (!to_godot(*s, decoded, err)) {
			return false;
		}
		out = decoded;
	} else if (value.is_array()) {
		Array array;
		for (const auto &item : value.get_array()) {
			Variant child;
			if (!generic_to_variant(item, child, err)) {
				return false;
			}
			array.push_back(child);
		}
		out = array;
	} else {
		Dictionary dict;
		for (const auto &[key, item] : value.get_object()) {
			String decoded_key;
			Variant child;
			if (!to_godot(key, decoded_key, err) || !generic_to_variant(item, child, err)) {
				return false;
			}
			dict[decoded_key] = child;
		}
		out = dict;
	}
	return true;
}

String write_json(const glz::generic_u64 &value, bool prettify, String &err) {
	std::string buffer;
	glz::error_ctx ec;
	if (prettify) {
		constexpr glz::opts options{ .prettify = true };
		ec = glz::write<options>(value, buffer);
	} else {
		ec = glz::write_json(value, buffer);
	}
	if (ec) {
		err = String::utf8(glz::format_error(ec, buffer).c_str());
		return String();
	}
	return String::utf8(buffer.c_str(), static_cast<int>(buffer.size()));
}

bool read_json(std::string_view json, glz::generic_u64 &out, String &err) {
	if (json.empty()) {
		err = "JSON input is empty.";
		return false;
	}
	struct StrictJsonOptions : glz::opts {
		bool validate_trailing_whitespace = true;
	};
	constexpr auto strict = [] {
		StrictJsonOptions options;
		options.null_terminated = false;
		return options;
	}();
	if (json.find('\0') != std::string_view::npos) {
		err = "JSON text contains a raw NUL byte.";
		return false;
	}
	const glz::error_ctx ec = glz::read<strict>(out, json);
	if (ec) {
		err = String::utf8(glz::format_error(ec, json).c_str());
		return false;
	}
	return true;
}

} // namespace gde
