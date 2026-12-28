#pragma once

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/string.hpp>

namespace godot {

class OpusCodec : public RefCounted {
	GDCLASS(OpusCodec, RefCounted);

protected:
	static void _bind_methods();

public:
	static int packet_samples(const PackedByteArray &p_packet, int p_sample_rate);
	static int packet_bandwidth(const PackedByteArray &p_packet);
	static int packet_channels(const PackedByteArray &p_packet);
	static String error_string(int p_error);
};

} // namespace godot
