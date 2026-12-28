#include "glaze_json.h"

#include <godot_cpp/core/error_macros.hpp>
#include <godot_cpp/variant/string.hpp>
#include <godot_cpp/variant/variant.hpp>

#include "variant_glaze.h"

#include <string_view>

using namespace godot;

void GlazeJSON::_bind_methods() {
	ClassDB::bind_method(D_METHOD("stringify", "value", "prettify"), &GlazeJSON::stringify, DEFVAL(false));
	ClassDB::bind_method(D_METHOD("parse", "json"), &GlazeJSON::parse);
	ClassDB::bind_method(D_METHOD("parse_utf8", "json"), &GlazeJSON::parse_utf8);
	ClassDB::bind_method(D_METHOD("select_pointer", "json", "pointer"), &GlazeJSON::select_pointer);
	ClassDB::bind_method(D_METHOD("select_jmespath", "json", "expression"), &GlazeJSON::select_jmespath);
	ClassDB::bind_method(D_METHOD("apply_patch", "json", "patch"), &GlazeJSON::apply_patch);
	ClassDB::bind_method(D_METHOD("apply_merge_patch", "json", "patch"), &GlazeJSON::apply_merge_patch);
	ClassDB::bind_method(D_METHOD("encode_jsonb", "value"), &GlazeJSON::encode_jsonb);
	ClassDB::bind_method(D_METHOD("decode_jsonb", "bytes"), &GlazeJSON::decode_jsonb);
	ClassDB::bind_method(D_METHOD("validate", "json"), &GlazeJSON::validate);
	ClassDB::bind_method(D_METHOD("get_last_error"), &GlazeJSON::get_last_error);
}

String GlazeJSON::stringify(const Variant &value, bool prettify) {
	last_error = String();
	glz::generic_u64 tree;
	if (!gde::variant_to_generic(value, tree, last_error)) {
		return String();
	}
	return gde::write_json(tree, prettify, last_error);
}

Variant GlazeJSON::parse(const String &json) {
	const CharString utf8 = json.utf8();
	return parse_bytes(std::string_view(utf8.get_data(), utf8.length()));
}

Variant GlazeJSON::parse_utf8(const PackedByteArray &json) {
	return parse_bytes(json.is_empty() ? std::string_view{} :
										  std::string_view(reinterpret_cast<const char *>(json.ptr()), json.size()));
}

Variant GlazeJSON::parse_bytes(std::string_view json) {
	last_error = String();
	glz::generic_u64 tree;
	if (!gde::read_json(json, tree, last_error)) {
		return Variant();
	}
	Variant out;
	return gde::generic_to_variant(tree, out, last_error) ? out : Variant();
}

Error GlazeJSON::validate(const String &json) {
	last_error = String();
	glz::generic_u64 tree;
	const CharString utf8 = json.utf8();
	return gde::read_json(std::string_view(utf8.get_data(), utf8.length()), tree, last_error) ?
			OK : ERR_PARSE_ERROR;
}

String GlazeJSON::get_last_error() {
	return last_error;
}
