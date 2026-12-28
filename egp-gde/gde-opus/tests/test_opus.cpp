#include <opus.h>

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {

constexpr int SAMPLE_RATE = 48000;
constexpr int FRAME_SIZE = 480; // 10 ms at 48 kHz
constexpr int NUM_FRAMES = 6;
constexpr int MAX_PACKET_BYTES = 4000;
constexpr double PI = 3.14159265358979323846;
constexpr double TONE_HZ = 440.0;

#define REQUIRE(cond, msg)                                                      \
	do {                                                                        \
		if (!(cond)) {                                                          \
			std::fprintf(stderr, "FAIL (%s:%d): %s\n", __FILE__, __LINE__, msg); \
			return 1;                                                           \
		}                                                                       \
	} while (0)

int test_float_roundtrip(int channels) {
	int err = OPUS_OK;
	OpusEncoder *enc = opus_encoder_create(SAMPLE_RATE, channels, OPUS_APPLICATION_VOIP, &err);
	REQUIRE(err == OPUS_OK && enc != nullptr, "opus_encoder_create failed");

	err = opus_encoder_ctl(enc, OPUS_SET_BITRATE(64000));
	REQUIRE(err == OPUS_OK, "OPUS_SET_BITRATE failed");
	opus_int32 got_bitrate = 0;
	err = opus_encoder_ctl(enc, OPUS_GET_BITRATE(&got_bitrate));
	REQUIRE(err == OPUS_OK && got_bitrate == 64000, "OPUS_GET_BITRATE mismatch");

	err = opus_encoder_ctl(enc, OPUS_SET_INBAND_FEC(1));
	REQUIRE(err == OPUS_OK, "OPUS_SET_INBAND_FEC failed");
	err = opus_encoder_ctl(enc, OPUS_SET_PACKET_LOSS_PERC(15));
	REQUIRE(err == OPUS_OK, "OPUS_SET_PACKET_LOSS_PERC failed");
	err = opus_encoder_ctl(enc, OPUS_SET_SIGNAL(OPUS_SIGNAL_VOICE));
	REQUIRE(err == OPUS_OK, "OPUS_SET_SIGNAL failed");

	OpusDecoder *dec = opus_decoder_create(SAMPLE_RATE, channels, &err);
	REQUIRE(err == OPUS_OK && dec != nullptr, "opus_decoder_create failed");

	std::vector<float> pcm_in(static_cast<size_t>(FRAME_SIZE) * channels);
	std::vector<float> pcm_out(static_cast<size_t>(FRAME_SIZE) * channels);
	unsigned char packet[MAX_PACKET_BYTES];

	std::vector<std::vector<unsigned char>> packets;

	for (int f = 0; f < NUM_FRAMES; ++f) {
		for (int i = 0; i < FRAME_SIZE; ++i) {
			const double t = static_cast<double>(f * FRAME_SIZE + i) / static_cast<double>(SAMPLE_RATE);
			const float sample = static_cast<float>(0.5 * std::sin(2.0 * PI * TONE_HZ * t));
			for (int c = 0; c < channels; ++c) {
				pcm_in[static_cast<size_t>(i) * channels + c] = sample;
			}
		}

		const opus_int32 nb_bytes = opus_encode_float(enc, pcm_in.data(), FRAME_SIZE, packet, MAX_PACKET_BYTES);
		REQUIRE(nb_bytes > 0, "opus_encode_float returned <= 0");

		const int pkt_samples = opus_packet_get_nb_samples(packet, nb_bytes, SAMPLE_RATE);
		REQUIRE(pkt_samples == FRAME_SIZE, "opus_packet_get_nb_samples != 480");

		const int pkt_channels = opus_packet_get_nb_channels(packet);
		REQUIRE(pkt_channels == channels, "opus_packet_get_nb_channels mismatch");

		const int pkt_bw = opus_packet_get_bandwidth(packet);
		REQUIRE(pkt_bw >= OPUS_BANDWIDTH_NARROWBAND && pkt_bw <= OPUS_BANDWIDTH_FULLBAND,
				"opus_packet_get_bandwidth out of range");

		const int dec_nb_samples = opus_decoder_get_nb_samples(dec, packet, nb_bytes);
		REQUIRE(dec_nb_samples == FRAME_SIZE, "opus_decoder_get_nb_samples != 480");

		const int decoded = opus_decode_float(dec, packet, nb_bytes, pcm_out.data(), dec_nb_samples, 0);
		REQUIRE(decoded == FRAME_SIZE, "opus_decode_float returned unexpected sample count");
		REQUIRE(static_cast<int>(pcm_out.size()) == FRAME_SIZE * channels, "decoded buffer length mismatch");

		float max_abs = 0.0f;
		for (float s : pcm_out) {
			REQUIRE(std::isfinite(s), "decoded float sample is not finite");
			const float a = std::fabs(s);
			if (a > max_abs) {
				max_abs = a;
			}
		}
		REQUIRE(max_abs > 0.01f, "decoded float frame is silent (max |sample| <= 0.01)");

		opus_int32 last_dur = 0;
		err = opus_decoder_ctl(dec, OPUS_GET_LAST_PACKET_DURATION(&last_dur));
		REQUIRE(err == OPUS_OK && last_dur == FRAME_SIZE, "OPUS_GET_LAST_PACKET_DURATION != 480");

		packets.emplace_back(packet, packet + nb_bytes);
	}

	// PLC: decode_lost(480) with NULL payload.
	std::vector<float> plc_out(static_cast<size_t>(FRAME_SIZE) * channels);
	const int plc_decoded = opus_decode_float(dec, nullptr, 0, plc_out.data(), FRAME_SIZE, 0);
	REQUIRE(plc_decoded == FRAME_SIZE, "PLC decode_lost(480) returned != 480");
	for (float s : plc_out) {
		REQUIRE(std::isfinite(s), "PLC sample is not finite");
	}

	// In-band FEC decode using the last packet.
	std::vector<float> fec_out(static_cast<size_t>(FRAME_SIZE) * channels);
	const auto &last_pkt = packets.back();
	const int fec_decoded = opus_decode_float(
			dec, last_pkt.data(), static_cast<opus_int32>(last_pkt.size()), fec_out.data(), FRAME_SIZE, 1);
	REQUIRE(fec_decoded == FRAME_SIZE, "FEC decode_fec(480) returned != 480");
	for (float s : fec_out) {
		REQUIRE(std::isfinite(s), "FEC sample is not finite");
	}

	opus_decoder_destroy(dec);
	opus_encoder_destroy(enc);

	std::printf("PASS float roundtrip (%d ch): %d frames x %d samples, PLC=480, FEC=480\n",
			channels, NUM_FRAMES, FRAME_SIZE);
	return 0;
}

int test_int16_roundtrip(int channels) {
	int err = OPUS_OK;
	OpusEncoder *enc = opus_encoder_create(SAMPLE_RATE, channels, OPUS_APPLICATION_VOIP, &err);
	REQUIRE(err == OPUS_OK && enc != nullptr, "opus_encoder_create (int16) failed");

	OpusDecoder *dec = opus_decoder_create(SAMPLE_RATE, channels, &err);
	REQUIRE(err == OPUS_OK && dec != nullptr, "opus_decoder_create (int16) failed");

	std::vector<opus_int16> pcm_in(static_cast<size_t>(FRAME_SIZE) * channels);
	std::vector<opus_int16> pcm_out(static_cast<size_t>(FRAME_SIZE) * channels);
	unsigned char packet[MAX_PACKET_BYTES];

	for (int f = 0; f < NUM_FRAMES; ++f) {
		for (int i = 0; i < FRAME_SIZE; ++i) {
			const double t = static_cast<double>(f * FRAME_SIZE + i) / static_cast<double>(SAMPLE_RATE);
			const double val = 0.5 * std::sin(2.0 * PI * TONE_HZ * t);
			const auto sample = static_cast<opus_int16>(std::lround(val * 32767.0));
			for (int c = 0; c < channels; ++c) {
				pcm_in[static_cast<size_t>(i) * channels + c] = sample;
			}
		}

		const opus_int32 nb_bytes = opus_encode(enc, pcm_in.data(), FRAME_SIZE, packet, MAX_PACKET_BYTES);
		REQUIRE(nb_bytes > 0, "opus_encode (int16) returned <= 0");

		const int pkt_samples = opus_packet_get_nb_samples(packet, nb_bytes, SAMPLE_RATE);
		REQUIRE(pkt_samples == FRAME_SIZE, "int16 packet_samples != 480");

		const int decoded = opus_decode(dec, packet, nb_bytes, pcm_out.data(), FRAME_SIZE, 0);
		REQUIRE(decoded == FRAME_SIZE, "opus_decode (int16) returned != 480");
		REQUIRE(static_cast<int>(pcm_out.size()) == FRAME_SIZE * channels, "int16 decoded buffer length mismatch");

		float max_abs = 0.0f;
		for (opus_int16 s : pcm_out) {
			const float norm = std::fabs(static_cast<float>(s) / 32768.0f);
			if (norm > max_abs) {
				max_abs = norm;
			}
		}
		REQUIRE(max_abs > 0.01f, "decoded int16 frame is silent (max |sample| <= 0.01)");
	}

	opus_decoder_destroy(dec);
	opus_encoder_destroy(enc);

	std::printf("PASS int16 roundtrip (%d ch): %d frames x %d samples\n", channels, NUM_FRAMES, FRAME_SIZE);
	return 0;
}

} // namespace

int main() {
	const char *ok_str = opus_strerror(OPUS_OK);
	REQUIRE(ok_str != nullptr && std::strlen(ok_str) > 0, "opus_strerror(0) is empty");
	std::printf("Opus version: %s | opus_strerror(0): \"%s\"\n", opus_get_version_string(), ok_str);

	if (test_float_roundtrip(1) != 0) {
		return 1;
	}
	if (test_float_roundtrip(2) != 0) {
		return 1;
	}
	if (test_int16_roundtrip(1) != 0) {
		return 1;
	}
	if (test_int16_roundtrip(2) != 0) {
		return 1;
	}

	std::printf("ALL OPUS TESTS PASSED\n");
	return 0;
}
