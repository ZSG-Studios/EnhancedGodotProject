#include "opus_codec.h"

#include <opus.h>

using namespace godot;

void OpusCodec::_bind_methods() {
	ClassDB::bind_static_method("OpusCodec", D_METHOD("packet_samples", "packet", "sample_rate"), &OpusCodec::packet_samples);
	ClassDB::bind_static_method("OpusCodec", D_METHOD("packet_bandwidth", "packet"), &OpusCodec::packet_bandwidth);
	ClassDB::bind_static_method("OpusCodec", D_METHOD("packet_channels", "packet"), &OpusCodec::packet_channels);
	ClassDB::bind_static_method("OpusCodec", D_METHOD("error_string", "error"), &OpusCodec::error_string);
}

int OpusCodec::packet_samples(const PackedByteArray &p_packet, int p_sample_rate) {
	if (p_packet.is_empty() || p_sample_rate <= 0) {
		return 0;
	}
	const int samples = opus_packet_get_nb_samples(
			p_packet.ptr(),
			static_cast<opus_int32>(p_packet.size()),
			static_cast<opus_int32>(p_sample_rate));
	return samples < 0 ? 0 : samples;
}

int OpusCodec::packet_bandwidth(const PackedByteArray &p_packet) {
	if (p_packet.is_empty()) {
		return OPUS_INVALID_PACKET;
	}
	return opus_packet_get_bandwidth(p_packet.ptr());
}

int OpusCodec::packet_channels(const PackedByteArray &p_packet) {
	if (p_packet.is_empty()) {
		return OPUS_INVALID_PACKET;
	}
	return opus_packet_get_nb_channels(p_packet.ptr());
}

String OpusCodec::error_string(int p_error) {
	const char *str = opus_strerror(p_error);
	return str != nullptr ? String::utf8(str) : String();
}
