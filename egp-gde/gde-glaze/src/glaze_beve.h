#pragma once

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>

namespace godot {

class GlazeBEVE : public RefCounted {
	GDCLASS(GlazeBEVE, RefCounted);
	String last_error;

protected:
	static void _bind_methods();

public:
	PackedByteArray encode(const Variant &value);
	Variant decode(const PackedByteArray &bytes);
	PackedByteArray encode_packed(const Variant &array);
	Variant decode_packed(const PackedByteArray &bytes, int variant_type);
	String get_last_error() const { return last_error; }
};

} // namespace godot
