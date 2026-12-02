#include "variant_glaze.h"

#include <glaze/json.hpp>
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

std::string to_std(const String &s) {
	const CharString utf8 = s.utf8();
	return std::string(utf8.get_data(), utf8.length());
}

void dictionary_to_generic(const Dictionary &dict, glz::generic_u64 &out) {
	out = glz::generic_u64::object_t{};
	const Array keys = dict.keys();
	for (int i = 0; i < keys.size(); i++) {
		glz::generic_u64 child;
		String unused;
		variant_to_generic(dict[keys[i]], child, unused);
		out[to_std(keys[i].stringify())] = std::move(child);
	}
}

void array_to_generic(const Array &array, glz::generic_u64 &out) {
	out = glz::generic_u64::array_t{};
	auto &items = out.get_array();
	items.reserve(array.size());
	for (int i = 0; i < array.size(); i++) {
		glz::generic_u64 child;
		String unused;
		variant_to_generic(array[i], child, unused);
		items.push_back(std::move(child));
	}
}

} // namespace

bool variant_to_generic(const Variant &value, glz::generic_u64 &out, String &err) {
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
			dictionary_to_generic(static_cast<Dictionary>(value), out);
			return true;
		case Variant::ARRAY:
			array_to_generic(static_cast<Array>(value), out);
			return true;
		case Variant::VECTOR2:
		case Variant::VECTOR2I:
		case Variant::VECTOR3:
		case Variant::VECTOR3I:
		case Variant::VECTOR4:
		case Variant::VECTOR4I:
		case Variant::RECT2:
		case Variant::RECT2I:
			// Vectors and rects become float arrays, the same shape Godot's own JSON gives them
		case Variant::PACKED_FLOAT64_ARRAY:
		case Variant::PACKED_VECTOR2_ARRAY:
		case Variant::PACKED_VECTOR3_ARRAY:
		case Variant::PACKED_COLOR_ARRAY:
		case Variant::PACKED_STRING_ARRAY:
			// Array(Variant) turns vector, rect and packed types into a plain Array
			array_to_generic(Array(value), out);
			return true;
		default:
			break;
	}
	// Objects, callables, RIDs and anything else have no JSON shape; keep their text so data isn't lost.
	out = to_std(value.stringify());
	return true;
}

void generic_to_variant(const glz::generic_u64 &value, Variant &out) {
	if (value.is_null()) {
		out = Variant();
	} else if (const bool *b = value.get_if<bool>()) {
		out = *b;
	} else if (const uint64_t *u = value.get_if<uint64_t>()) {
		out = static_cast<int64_t>(*u);
	} else if (const int64_t *i = value.get_if<int64_t>()) {
		out = *i;
	} else if (const double *d = value.get_if<double>()) {
		out = *d;
	} else if (const std::string *s = value.get_if<std::string>()) {
		out = String::utf8(s->c_str(), static_cast<int>(s->size()));
	} else if (value.is_array()) {
		Array array;
		for (const auto &item : value.get_array()) {
			Variant child;
			generic_to_variant(item, child);
			array.push_back(child);
		}
		out = array;
	} else {
		Dictionary dict;
		for (const auto &[key, item] : value.get_object()) {
			Variant child;
			generic_to_variant(item, child);
			dict[String::utf8(key.c_str(), static_cast<int>(key.size()))] = child;
		}
		out = dict;
	}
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
	const glz::error_ctx ec = glz::read_json(out, json);
	if (ec) {
		err = String::utf8(glz::format_error(ec, json).c_str());
		return false;
	}
	return true;
}

} // namespace gde
