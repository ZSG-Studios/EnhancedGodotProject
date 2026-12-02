#pragma once

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/packed_float32_array.hpp>

#include <opus.h>

namespace godot {

class OpusEncoderStream : public RefCounted {
	GDCLASS(OpusEncoderStream, RefCounted);

public:
	enum Application {
		VOIP = OPUS_APPLICATION_VOIP,
		AUDIO = OPUS_APPLICATION_AUDIO,
		RESTRICTED_LOWDELAY = OPUS_APPLICATION_RESTRICTED_LOWDELAY,
	};

	enum Bandwidth {
		BANDWIDTH_AUTO = OPUS_AUTO,
		BANDWIDTH_NARROWBAND = OPUS_BANDWIDTH_NARROWBAND,
		BANDWIDTH_MEDIUMBAND = OPUS_BANDWIDTH_MEDIUMBAND,
		BANDWIDTH_WIDEBAND = OPUS_BANDWIDTH_WIDEBAND,
		BANDWIDTH_SUPERWIDEBAND = OPUS_BANDWIDTH_SUPERWIDEBAND,
		BANDWIDTH_FULLBAND = OPUS_BANDWIDTH_FULLBAND,
	};

	enum Signal {
		SIGNAL_AUTO = OPUS_AUTO,
		SIGNAL_VOICE = OPUS_SIGNAL_VOICE,
		SIGNAL_MUSIC = OPUS_SIGNAL_MUSIC,
	};

private:
	OpusEncoder *encoder = nullptr;
	int sample_rate = 0;
	int channels = 0;
	int frame_size = 0;

	void _destroy_encoder();

protected:
	static void _bind_methods();

public:
	OpusEncoderStream() = default;
	~OpusEncoderStream() override;

	Error setup(int p_sample_rate, int p_channels, Application p_application, int p_frame_size);

	int get_sample_rate() const;
	int get_channels() const;
	int get_frame_size() const;
	void _set_read_only(int p_value) {}

	void set_bitrate(int p_bitrate);
	int get_bitrate() const;
	void set_bandwidth(Bandwidth p_bandwidth);
	Bandwidth get_bandwidth() const;
	void set_complexity(int p_complexity);
	int get_complexity() const;
	void set_vbr(bool p_enabled);
	bool get_vbr() const;
	void set_inband_fec(bool p_enabled);
	bool get_inband_fec() const;
	void set_packet_loss_percent(int p_percent);
	int get_packet_loss_percent() const;
	void set_signal(Signal p_signal);
	Signal get_signal() const;

	PackedByteArray encode_float(const PackedFloat32Array &p_pcm_interleaved);
};

} // namespace godot

VARIANT_ENUM_CAST(godot::OpusEncoderStream::Application);
VARIANT_ENUM_CAST(godot::OpusEncoderStream::Bandwidth);
VARIANT_ENUM_CAST(godot::OpusEncoderStream::Signal);
