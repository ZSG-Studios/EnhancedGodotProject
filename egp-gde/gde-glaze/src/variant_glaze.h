#pragma once

#include <string>
#include <string_view>

#include <glaze/json/generic.hpp>
#include <godot_cpp/variant/variant.hpp>

namespace gde {

// Variant <-> glz::generic_u64 bridges and JSON I/O, kept free of Godot's ClassDB so tests can link them.
// generic_u64 keeps the full 64-bit integer range, which Variant::INT needs.

// Fills `out` from `value`. Unsupported Variant types are written as their stringify() text.
// Returns false with `err` set when a conversion is impossible.
bool variant_to_generic(const godot::Variant &value, glz::generic_u64 &out, godot::String &err);

// Fills `out` from `value`: objects become Dictionaries, arrays become Arrays, numbers become INT or FLOAT.
bool generic_to_variant(const glz::generic_u64 &value, godot::Variant &out, godot::String &err);

godot::String write_json(const glz::generic_u64 &value, bool prettify, godot::String &err);
bool read_json(std::string_view json, glz::generic_u64 &out, godot::String &err);

} // namespace gde
