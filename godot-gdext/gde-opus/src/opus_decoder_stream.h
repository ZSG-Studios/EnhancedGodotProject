#pragma once

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/packed_float32_array.hpp>

#include <opus.h>

namespace godot {

class OpusDecoderStream : public RefCounted {
	GDCLASS(OpusDecoderStream, RefCounted);

private:
	OpusDecoder *decoder = nullptr;
	int sample_rate = 0;
	int channels = 0;

	void _destroy_decoder();

protected:
	static void _bind_methods();

public:
	OpusDecoderStream() = default;
	~OpusDecoderStream() override;

	Error setup(int p_sample_rate, int p_channels);

	PackedFloat32Array decode_float(const PackedByteArray &p_packet);
	PackedFloat32Array decode_fec(const PackedByteArray &p_packet, int p_frame_size);
	PackedFloat32Array decode_lost(int p_frame_size);

	int get_last_packet_duration() const;
	int get_sample_rate() const;
	int get_channels() const;
	void _set_read_only(int p_value) {}
};

} // namespace godot
