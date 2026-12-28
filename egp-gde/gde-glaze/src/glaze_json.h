#pragma once

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <string_view>

namespace godot {

// Variant <-> JSON text through the Glaze library.
class GlazeJSON : public RefCounted {
	GDCLASS(GlazeJSON, RefCounted);
	String last_error;
	Variant parse_bytes(std::string_view json);

protected:
	static void _bind_methods();

public:
	// Serialises any Variant to JSON. Objects and other non-JSON types are written as their text form.
	String stringify(const Variant &value, bool prettify = false);

	// Parses JSON into Variant: objects become Dictionary, arrays Array, numbers INT or FLOAT.
	// Returns nil and sets last_error on invalid input.
	Variant parse(const String &json);
	Variant parse_utf8(const PackedByteArray &json);
	Variant select_pointer(const String &json, const String &pointer);
	Variant select_jmespath(const String &json, const String &expression);
	Variant apply_patch(const String &json, const String &patch);
	Variant apply_merge_patch(const String &json, const String &patch);
	PackedByteArray encode_jsonb(const Variant &value);
	Variant decode_jsonb(const PackedByteArray &bytes);

	// OK when the text is valid JSON, ERR_PARSE_ERROR otherwise (see last_error).
	Error validate(const String &json);

	// The last parse/write error, or an empty string.
	String get_last_error();
};

} // namespace godot
