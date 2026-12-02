#include "opus_decoder_stream.h"

#include <godot_cpp/core/error_macros.hpp>
#include <godot_cpp/variant/string.hpp>

using namespace godot;

namespace {

Error opus_error_to_godot(int p_err) {
	switch (p_err) {
		case OPUS_OK:
			return OK;
		case OPUS_BAD_ARG:
			return ERR_INVALID_PARAMETER;
		case OPUS_ALLOC_FAIL:
			return ERR_OUT_OF_MEMORY;
		default:
			return FAILED;
	}
}

} // namespace

OpusDecoderStream::~OpusDecoderStream() {
	_destroy_decoder();
}

void OpusDecoderStream::_destroy_decoder() {
	if (decoder != nullptr) {
		opus_decoder_destroy(decoder);
		decoder = nullptr;
	}
	sample_rate = 0;
	channels = 0;
}

void OpusDecoderStream::_bind_methods() {
	ClassDB::bind_method(D_METHOD("setup", "sample_rate", "channels"), &OpusDecoderStream::setup);
	ClassDB::bind_method(D_METHOD("decode_float", "packet"), &OpusDecoderStream::decode_float);
	ClassDB::bind_method(D_METHOD("decode_fec", "packet", "frame_size"), &OpusDecoderStream::decode_fec);
	ClassDB::bind_method(D_METHOD("decode_lost", "frame_size"), &OpusDecoderStream::decode_lost);
	ClassDB::bind_method(D_METHOD("get_last_packet_duration"), &OpusDecoderStream::get_last_packet_duration);
	ClassDB::bind_method(D_METHOD("get_sample_rate"), &OpusDecoderStream::get_sample_rate);
	ClassDB::bind_method(D_METHOD("get_channels"), &OpusDecoderStream::get_channels);

	ClassDB::bind_method(D_METHOD("_set_read_only", "value"), &OpusDecoderStream::_set_read_only);
	ADD_PROPERTY(PropertyInfo(Variant::INT, "sample_rate", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_sample_rate");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "channels", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_channels");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "last_packet_duration", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_last_packet_duration");
}

Error OpusDecoderStream::setup(int p_sample_rate, int p_channels) {
	_destroy_decoder();

	int err = OPUS_OK;
	OpusDecoder *dec = opus_decoder_create(static_cast<opus_int32>(p_sample_rate), p_channels, &err);
	if (err != OPUS_OK || dec == nullptr) {
		if (dec != nullptr) {
			opus_decoder_destroy(dec);
		}
		ERR_PRINT(String("OpusDecoderStream::setup failed: ") + String::utf8(opus_strerror(err)));
		return opus_error_to_godot(err);
	}

	decoder = dec;
	sample_rate = p_sample_rate;
	channels = p_channels;
	return OK;
}

PackedFloat32Array OpusDecoderStream::decode_float(const PackedByteArray &p_packet) {
	ERR_FAIL_NULL_V_MSG(decoder, PackedFloat32Array(), "OpusDecoderStream is not set up.");
	ERR_FAIL_COND_V_MSG(p_packet.is_empty(), PackedFloat32Array(), "OpusDecoderStream::decode_float: packet is empty.");

	const int nb_samples = opus_decoder_get_nb_samples(decoder, p_packet.ptr(), static_cast<opus_int32>(p_packet.size()));
	ERR_FAIL_COND_V_MSG(nb_samples <= 0, PackedFloat32Array(),
			String("opus_decoder_get_nb_samples failed: ") + String::utf8(opus_strerror(nb_samples)));

	PackedFloat32Array out;
	out.resize(static_cast<int64_t>(nb_samples) * static_cast<int64_t>(channels));

	const int decoded = opus_decode_float(decoder, p_packet.ptr(), static_cast<opus_int32>(p_packet.size()), out.ptrw(), nb_samples, 0);
	ERR_FAIL_COND_V_MSG(decoded < 0, PackedFloat32Array(),
			String("opus_decode_float failed: ") + String::utf8(opus_strerror(decoded)));

	if (decoded != nb_samples) {
		out.resize(static_cast<int64_t>(decoded) * static_cast<int64_t>(channels));
	}
	return out;
}

PackedFloat32Array OpusDecoderStream::decode_fec(const PackedByteArray &p_packet, int p_frame_size) {
	ERR_FAIL_NULL_V_MSG(decoder, PackedFloat32Array(), "OpusDecoderStream is not set up.");
	ERR_FAIL_COND_V_MSG(p_packet.is_empty(), PackedFloat32Array(), "OpusDecoderStream::decode_fec: packet is empty.");
	ERR_FAIL_COND_V_MSG(p_frame_size <= 0, PackedFloat32Array(), "OpusDecoderStream::decode_fec: frame_size must be positive.");

	PackedFloat32Array out;
	out.resize(static_cast<int64_t>(p_frame_size) * static_cast<int64_t>(channels));

	const int decoded = opus_decode_float(decoder, p_packet.ptr(), static_cast<opus_int32>(p_packet.size()), out.ptrw(), p_frame_size, 1);
	ERR_FAIL_COND_V_MSG(decoded < 0, PackedFloat32Array(),
			String("opus_decode_float (FEC) failed: ") + String::utf8(opus_strerror(decoded)));

	if (decoded != p_frame_size) {
		out.resize(static_cast<int64_t>(decoded) * static_cast<int64_t>(channels));
	}
	return out;
}

PackedFloat32Array OpusDecoderStream::decode_lost(int p_frame_size) {
	ERR_FAIL_NULL_V_MSG(decoder, PackedFloat32Array(), "OpusDecoderStream is not set up.");
	ERR_FAIL_COND_V_MSG(p_frame_size <= 0, PackedFloat32Array(), "OpusDecoderStream::decode_lost: frame_size must be positive.");

	PackedFloat32Array out;
	out.resize(static_cast<int64_t>(p_frame_size) * static_cast<int64_t>(channels));

	const int decoded = opus_decode_float(decoder, nullptr, 0, out.ptrw(), p_frame_size, 0);
	ERR_FAIL_COND_V_MSG(decoded < 0, PackedFloat32Array(),
			String("opus_decode_float (PLC) failed: ") + String::utf8(opus_strerror(decoded)));

	if (decoded != p_frame_size) {
		out.resize(static_cast<int64_t>(decoded) * static_cast<int64_t>(channels));
	}
	return out;
}

int OpusDecoderStream::get_last_packet_duration() const {
	ERR_FAIL_NULL_V_MSG(decoder, 0, "OpusDecoderStream is not set up.");
	opus_int32 duration = 0;
	const int err = opus_decoder_ctl(decoder, OPUS_GET_LAST_PACKET_DURATION(&duration));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, 0, String("OPUS_GET_LAST_PACKET_DURATION failed: ") + String::utf8(opus_strerror(err)));
	return static_cast<int>(duration);
}

int OpusDecoderStream::get_sample_rate() const {
	return sample_rate;
}

int OpusDecoderStream::get_channels() const {
	return channels;
}
