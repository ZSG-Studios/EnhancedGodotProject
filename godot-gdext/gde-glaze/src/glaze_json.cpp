#include "glaze_json.h"

#include <godot_cpp/core/error_macros.hpp>
#include <godot_cpp/variant/string.hpp>
#include <godot_cpp/variant/variant.hpp>

#include "variant_glaze.h"

#include <string>

using namespace godot;

void GlazeJSON::_bind_methods() {
	ClassDB::bind_method(D_METHOD("stringify", "value", "prettify"), &GlazeJSON::stringify, DEFVAL(false));
	ClassDB::bind_method(D_METHOD("parse", "json"), &GlazeJSON::parse);
	ClassDB::bind_method(D_METHOD("validate", "json"), &GlazeJSON::validate);
	ClassDB::bind_method(D_METHOD("get_last_error"), &GlazeJSON::get_last_error);
}

// A godot::String cannot be a static global: its constructor calls into the engine, which is not
// bound yet while the library is being loaded. Keep the text in a plain buffer instead.
static std::string _last_error;

static void _set_last_error(const String &p_err) {
	const CharString utf8 = p_err.utf8();
	_last_error.assign(utf8.get_data(), utf8.length());
}

String GlazeJSON::stringify(const Variant &value, bool prettify) {
	glz::generic_u64 tree;
	String err;
	if (!gde::variant_to_generic(value, tree, err)) {
		_set_last_error(err);
		return String();
	}
	const String json = gde::write_json(tree, prettify, err);
	if (err.length() > 0) {
		_set_last_error(err);
		return String();
	}
	return json;
}

Variant GlazeJSON::parse(const String &json) {
	glz::generic_u64 tree;
	String err;
	if (!gde::read_json(json.utf8().get_data(), tree, err)) {
		_set_last_error(err);
		return Variant();
	}
	Variant out;
	gde::generic_to_variant(tree, out);
	return out;
}

Error GlazeJSON::validate(const String &json) {
	glz::generic_u64 tree;
	String err;
	if (!gde::read_json(json.utf8().get_data(), tree, err)) {
		_set_last_error(err);
		return ERR_PARSE_ERROR;
	}
	return OK;
}

String GlazeJSON::get_last_error() {
	return String::utf8(_last_error.c_str());
}
