#include "glaze_json.h"
#include "variant_glaze.h"

#include <glaze/json/jmespath.hpp>
#include <glaze/json/json_ptr.hpp>
#include <glaze/json/patch.hpp>
#include <godot_cpp/variant/char_string.hpp>

namespace godot {
namespace {

std::string_view view(const CharString &value) {
	return { value.get_data(), static_cast<size_t>(value.length()) };
}

Variant as_variant(const glz::generic_u64 &value, String &error) {
	Variant result;
	return gde::generic_to_variant(value, result, error) ? result : Variant();
}

} // namespace

Variant GlazeJSON::select_pointer(const String &json, const String &pointer) {
	last_error = String();
	const CharString utf8 = json.utf8();
	const CharString path = pointer.utf8();
	glz::generic_u64 validated;
	if (!gde::read_json(view(utf8), validated, last_error)) {
		return {};
	}
	const auto selected = glz::get_view_json(view(path), view(utf8));
	if (!selected) {
		last_error = String::utf8(glz::format_error(selected.error()).c_str());
		return {};
	}
	return parse_bytes({ selected->data(), selected->size() });
}

Variant GlazeJSON::select_jmespath(const String &json, const String &expression) {
	last_error = String();
	const CharString utf8 = json.utf8();
	const CharString path = expression.utf8();
	glz::generic_u64 validated;
	if (!gde::read_json(view(utf8), validated, last_error)) {
		return {};
	}
	glz::generic_u64 selected;
	const auto error = glz::read_jmespath(glz::jmespath_expression(view(path)), selected, view(utf8));
	if (error) {
		last_error = String::utf8(glz::format_error(error).c_str());
		return {};
	}
	return as_variant(selected, last_error);
}

Variant GlazeJSON::apply_patch(const String &json, const String &patch) {
	last_error = String();
	const CharString base = json.utf8();
	const CharString changes = patch.utf8();
	glz::generic_u64 validated;
	if (!gde::read_json(view(base), validated, last_error) ||
			!gde::read_json(view(changes), validated, last_error)) {
		return {};
	}
	const auto result = glz::patch_json<glz::generic_u64>(view(base), view(changes));
	if (!result) {
		last_error = String::utf8(glz::format_error(result.error()).c_str());
		return {};
	}
	return parse_bytes(*result);
}

Variant GlazeJSON::apply_merge_patch(const String &json, const String &patch) {
	last_error = String();
	const CharString base = json.utf8();
	const CharString changes = patch.utf8();
	glz::generic_u64 result;
	glz::generic_u64 instructions;
	if (!gde::read_json(view(base), result, last_error) ||
			!gde::read_json(view(changes), instructions, last_error)) {
		return {};
	}
	const auto error = glz::merge_patch(result, instructions);
	if (error) {
		last_error = String::utf8(glz::format_error(error).c_str());
		return {};
	}
	return as_variant(result, last_error);
}

} // namespace godot
