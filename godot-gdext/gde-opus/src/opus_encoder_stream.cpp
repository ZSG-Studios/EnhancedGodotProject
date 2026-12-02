#include "opus_encoder_stream.h"

#include <godot_cpp/core/error_macros.hpp>
#include <godot_cpp/variant/string.hpp>

#include <cstring>

using namespace godot;

namespace {

// Official opus.h recommendation for maximum encoded packet buffer size.
constexpr opus_int32 MAX_OPUS_PACKET_BYTES = 4000;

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

bool is_valid_opus_frame_size(int p_sample_rate, int p_frame_size) {
	if (p_sample_rate <= 0 || p_frame_size <= 0) {
		return false;
	}
	const int64_t scaled = static_cast<int64_t>(p_frame_size) * 400;
	const int64_t sr = static_cast<int64_t>(p_sample_rate);
	// Permitted durations: 2.5, 5, 10, 20, 40, 60, 80, 100, 120 ms.
	return scaled == sr ||
			scaled == sr * 2 ||
			scaled == sr * 4 ||
			scaled == sr * 8 ||
			scaled == sr * 16 ||
			scaled == sr * 24 ||
			scaled == sr * 32 ||
			scaled == sr * 40 ||
			scaled == sr * 48;
}

} // namespace

OpusEncoderStream::~OpusEncoderStream() {
	_destroy_encoder();
}

void OpusEncoderStream::_destroy_encoder() {
	if (encoder != nullptr) {
		opus_encoder_destroy(encoder);
		encoder = nullptr;
	}
	sample_rate = 0;
	channels = 0;
	frame_size = 0;
}

void OpusEncoderStream::_bind_methods() {
	ClassDB::bind_method(D_METHOD("setup", "sample_rate", "channels", "application", "frame_size"), &OpusEncoderStream::setup);
	ClassDB::bind_method(D_METHOD("set_bitrate", "bitrate"), &OpusEncoderStream::set_bitrate);
	ClassDB::bind_method(D_METHOD("get_bitrate"), &OpusEncoderStream::get_bitrate);
	ClassDB::bind_method(D_METHOD("set_bandwidth", "bandwidth"), &OpusEncoderStream::set_bandwidth);
	ClassDB::bind_method(D_METHOD("set_complexity", "complexity"), &OpusEncoderStream::set_complexity);
	ClassDB::bind_method(D_METHOD("set_vbr", "enabled"), &OpusEncoderStream::set_vbr);
	ClassDB::bind_method(D_METHOD("set_inband_fec", "enabled"), &OpusEncoderStream::set_inband_fec);
	ClassDB::bind_method(D_METHOD("set_packet_loss_percent", "percent"), &OpusEncoderStream::set_packet_loss_percent);
	ClassDB::bind_method(D_METHOD("set_signal", "signal"), &OpusEncoderStream::set_signal);
	ClassDB::bind_method(D_METHOD("get_signal"), &OpusEncoderStream::get_signal);
	ClassDB::bind_method(D_METHOD("get_bandwidth"), &OpusEncoderStream::get_bandwidth);
	ClassDB::bind_method(D_METHOD("get_complexity"), &OpusEncoderStream::get_complexity);
	ClassDB::bind_method(D_METHOD("get_vbr"), &OpusEncoderStream::get_vbr);
	ClassDB::bind_method(D_METHOD("get_inband_fec"), &OpusEncoderStream::get_inband_fec);
	ClassDB::bind_method(D_METHOD("get_packet_loss_percent"), &OpusEncoderStream::get_packet_loss_percent);
	ClassDB::bind_method(D_METHOD("get_sample_rate"), &OpusEncoderStream::get_sample_rate);
	ClassDB::bind_method(D_METHOD("get_channels"), &OpusEncoderStream::get_channels);
	ClassDB::bind_method(D_METHOD("get_frame_size"), &OpusEncoderStream::get_frame_size);

	// Properties need a setter; the read-only ones all point at this no-op
	ClassDB::bind_method(D_METHOD("_set_read_only", "value"), &OpusEncoderStream::_set_read_only);

	ADD_PROPERTY(PropertyInfo(Variant::INT, "sample_rate", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_sample_rate");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "channels", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_channels");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "frame_size", PROPERTY_HINT_NONE, "", PROPERTY_USAGE_READ_ONLY), "_set_read_only", "get_frame_size");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "bitrate", PROPERTY_HINT_RANGE, "500,512000,1,suffix:bps"), "set_bitrate", "get_bitrate");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "bandwidth", PROPERTY_HINT_ENUM, "Auto:-1000,Narrowband:1101,Mediumband:1102,Wideband:1103,Superwideband:1104,Fullband:1105"), "set_bandwidth", "get_bandwidth");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "complexity", PROPERTY_HINT_RANGE, "0,10,1"), "set_complexity", "get_complexity");
	ADD_PROPERTY(PropertyInfo(Variant::BOOL, "vbr"), "set_vbr", "get_vbr");
	ADD_PROPERTY(PropertyInfo(Variant::BOOL, "inband_fec"), "set_inband_fec", "get_inband_fec");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "packet_loss_percent", PROPERTY_HINT_RANGE, "0,100,1,suffix:%"), "set_packet_loss_percent", "get_packet_loss_percent");
	ADD_PROPERTY(PropertyInfo(Variant::INT, "signal", PROPERTY_HINT_ENUM, "Auto:-1000,Voice:3001,Music:3002"), "set_signal", "get_signal");
	ClassDB::bind_method(D_METHOD("encode_float", "pcm_interleaved"), &OpusEncoderStream::encode_float);

	BIND_ENUM_CONSTANT(VOIP);
	BIND_ENUM_CONSTANT(AUDIO);
	BIND_ENUM_CONSTANT(RESTRICTED_LOWDELAY);

	BIND_ENUM_CONSTANT(BANDWIDTH_AUTO);
	BIND_ENUM_CONSTANT(BANDWIDTH_NARROWBAND);
	BIND_ENUM_CONSTANT(BANDWIDTH_MEDIUMBAND);
	BIND_ENUM_CONSTANT(BANDWIDTH_WIDEBAND);
	BIND_ENUM_CONSTANT(BANDWIDTH_SUPERWIDEBAND);
	BIND_ENUM_CONSTANT(BANDWIDTH_FULLBAND);

	BIND_ENUM_CONSTANT(SIGNAL_AUTO);
	BIND_ENUM_CONSTANT(SIGNAL_VOICE);
	BIND_ENUM_CONSTANT(SIGNAL_MUSIC);
}

Error OpusEncoderStream::setup(int p_sample_rate, int p_channels, Application p_application, int p_frame_size) {
	_destroy_encoder();

	if (!is_valid_opus_frame_size(p_sample_rate, p_frame_size)) {
		ERR_PRINT("OpusEncoderStream::setup: invalid frame_size for sample_rate.");
		return ERR_INVALID_PARAMETER;
	}

	int err = OPUS_OK;
	OpusEncoder *enc = opus_encoder_create(static_cast<opus_int32>(p_sample_rate), p_channels, p_application, &err);
	if (err != OPUS_OK || enc == nullptr) {
		if (enc != nullptr) {
			opus_encoder_destroy(enc);
		}
		ERR_PRINT(String("OpusEncoderStream::setup failed: ") + String::utf8(opus_strerror(err)));
		return opus_error_to_godot(err);
	}

	encoder = enc;
	sample_rate = p_sample_rate;
	channels = p_channels;
	frame_size = p_frame_size;
	return OK;
}

void OpusEncoderStream::set_bitrate(int p_bitrate) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_BITRATE(static_cast<opus_int32>(p_bitrate)));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_BITRATE failed: ") + String::utf8(opus_strerror(err)));
}

int OpusEncoderStream::get_bitrate() const {
	ERR_FAIL_NULL_V_MSG(encoder, 0, "OpusEncoderStream is not set up.");
	opus_int32 bitrate = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_BITRATE(&bitrate));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, 0, String("OPUS_GET_BITRATE failed: ") + String::utf8(opus_strerror(err)));
	return static_cast<int>(bitrate);
}

void OpusEncoderStream::set_bandwidth(Bandwidth p_bandwidth) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_BANDWIDTH(static_cast<opus_int32>(p_bandwidth)));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_BANDWIDTH failed: ") + String::utf8(opus_strerror(err)));
}

void OpusEncoderStream::set_complexity(int p_complexity) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_COMPLEXITY(static_cast<opus_int32>(p_complexity)));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_COMPLEXITY failed: ") + String::utf8(opus_strerror(err)));
}

void OpusEncoderStream::set_vbr(bool p_enabled) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_VBR(p_enabled ? 1 : 0));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_VBR failed: ") + String::utf8(opus_strerror(err)));
}

void OpusEncoderStream::set_inband_fec(bool p_enabled) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_INBAND_FEC(p_enabled ? 1 : 0));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_INBAND_FEC failed: ") + String::utf8(opus_strerror(err)));
}

void OpusEncoderStream::set_packet_loss_percent(int p_percent) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_PACKET_LOSS_PERC(static_cast<opus_int32>(p_percent)));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_PACKET_LOSS_PERC failed: ") + String::utf8(opus_strerror(err)));
}

void OpusEncoderStream::set_signal(Signal p_signal) {
	ERR_FAIL_NULL_MSG(encoder, "OpusEncoderStream is not set up.");
	const int err = opus_encoder_ctl(encoder, OPUS_SET_SIGNAL(static_cast<opus_int32>(p_signal)));
	ERR_FAIL_COND_MSG(err != OPUS_OK, String("OPUS_SET_SIGNAL failed: ") + String::utf8(opus_strerror(err)));
}

int OpusEncoderStream::get_sample_rate() const {
	return sample_rate;
}

int OpusEncoderStream::get_channels() const {
	return channels;
}

int OpusEncoderStream::get_frame_size() const {
	return frame_size;
}

OpusEncoderStream::Bandwidth OpusEncoderStream::get_bandwidth() const {
	ERR_FAIL_NULL_V_MSG(encoder, OpusEncoderStream::Bandwidth::BANDWIDTH_AUTO, "OpusEncoderStream is not set up.");
	opus_int32 value = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_BANDWIDTH(&value));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, OpusEncoderStream::Bandwidth::BANDWIDTH_AUTO, String("OPUS_GET_BANDWIDTH failed: ") + String::utf8(opus_strerror(err)));
	return static_cast<OpusEncoderStream::Bandwidth>(value);
}

int OpusEncoderStream::get_complexity() const {
	ERR_FAIL_NULL_V_MSG(encoder, 0, "OpusEncoderStream is not set up.");
	opus_int32 value = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_COMPLEXITY(&value));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, 0, String("OPUS_GET_COMPLEXITY failed: ") + String::utf8(opus_strerror(err)));
	return static_cast<int>(value);
}

bool OpusEncoderStream::get_vbr() const {
	ERR_FAIL_NULL_V_MSG(encoder, false, "OpusEncoderStream is not set up.");
	opus_int32 value = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_VBR(&value));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, false, String("OPUS_GET_VBR failed: ") + String::utf8(opus_strerror(err)));
	return value != 0;
}

bool OpusEncoderStream::get_inband_fec() const {
	ERR_FAIL_NULL_V_MSG(encoder, false, "OpusEncoderStream is not set up.");
	opus_int32 value = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_INBAND_FEC(&value));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, false, String("OPUS_GET_INBAND_FEC failed: ") + String::utf8(opus_strerror(err)));
	return value != 0;
}

int OpusEncoderStream::get_packet_loss_percent() const {
	ERR_FAIL_NULL_V_MSG(encoder, 0, "OpusEncoderStream is not set up.");
	opus_int32 value = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_PACKET_LOSS_PERC(&value));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, 0, String("OPUS_GET_PACKET_LOSS_PERC failed: ") + String::utf8(opus_strerror(err)));
	return static_cast<int>(value);
}

OpusEncoderStream::Signal OpusEncoderStream::get_signal() const {
	ERR_FAIL_NULL_V_MSG(encoder, OpusEncoderStream::Signal::SIGNAL_AUTO, "OpusEncoderStream is not set up.");
	opus_int32 value = 0;
	const int err = opus_encoder_ctl(encoder, OPUS_GET_SIGNAL(&value));
	ERR_FAIL_COND_V_MSG(err != OPUS_OK, OpusEncoderStream::Signal::SIGNAL_AUTO, String("OPUS_GET_SIGNAL failed: ") + String::utf8(opus_strerror(err)));
	return static_cast<OpusEncoderStream::Signal>(value);
}

PackedByteArray OpusEncoderStream::encode_float(const PackedFloat32Array &p_pcm_interleaved) {
	ERR_FAIL_NULL_V_MSG(encoder, PackedByteArray(), "OpusEncoderStream is not set up.");

	const int64_t expected_samples = static_cast<int64_t>(frame_size) * static_cast<int64_t>(channels);
	ERR_FAIL_COND_V_MSG(p_pcm_interleaved.size() != expected_samples, PackedByteArray(),
			"OpusEncoderStream::encode_float: input length must equal frame_size * channels.");

	unsigned char packet_buf[MAX_OPUS_PACKET_BYTES];
	const opus_int32 nb_bytes = opus_encode_float(encoder, p_pcm_interleaved.ptr(), frame_size, packet_buf, MAX_OPUS_PACKET_BYTES);
	ERR_FAIL_COND_V_MSG(nb_bytes < 0, PackedByteArray(), String("opus_encode_float failed: ") + String::utf8(opus_strerror(nb_bytes)));

	PackedByteArray out;
	out.resize(nb_bytes);
	if (nb_bytes > 0) {
		std::memcpy(out.ptrw(), packet_buf, static_cast<size_t>(nb_bytes));
	}
	return out;
}
