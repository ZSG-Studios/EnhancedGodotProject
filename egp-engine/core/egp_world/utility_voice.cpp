#include "utility_voice.h"

namespace egp {
void UtilityVoice::EncoderDrop::operator()(OpusEncoder *p) const noexcept {
    if (!p) return;
    opus_encoder_destroy(p);
    ++counts->encoder_released;
    if (counts->release_count < counts->release_order.size())
        counts->release_order[counts->release_count++] = 1;
}
void UtilityVoice::DecoderDrop::operator()(OpusDecoder *p) const noexcept {
    if (!p) return;
    opus_decoder_destroy(p);
    ++counts->decoder_released;
    if (counts->release_count < counts->release_order.size())
        counts->release_order[counts->release_count++] = 2;
}
UtilityVoice::UtilityVoice() noexcept :
    encoder_(nullptr, EncoderDrop{&counts_}), decoder_(nullptr, DecoderDrop{&counts_}) {}
UtilityVoice::~UtilityVoice() { release(); }
Lifecycle::Service UtilityVoice::registration() {
    return {"egp_voice", {}, [this] { return initialize(); }, [this] { shutdown(); }};
}
void UtilityVoice::release() noexcept {
    decoder_.reset();
    encoder_.reset();
}
bool UtilityVoice::initialize() noexcept {
    ++counts_.initialize;
    if (initialized_) return false;
    initialized_ = true;
    encoder_.reset(opus_encoder_create(48000, 1, OPUS_APPLICATION_VOIP,
        &observation_.encoder_error));
    if (encoder_) ++counts_.encoder_acquired;
    if (!encoder_ || observation_.encoder_error != OPUS_OK) { release(); return false; }
    decoder_.reset(opus_decoder_create(48000, 1, &observation_.decoder_error));
    if (decoder_) ++counts_.decoder_acquired;
    if (!decoder_ || observation_.decoder_error != OPUS_OK) { release(); return false; }
    live_ = true;
    ++counts_.started;
    return true;
}
void UtilityVoice::shutdown() noexcept {
    if (!live_) return;
    live_ = false;
    ++counts_.shutdown;
    release();
}
bool UtilityVoice::trial() noexcept {
    if (!live_ || observation_.attempted) return false;
    observation_.attempted = true;
    // Bounded signed numeric fixture only; no recording, musical source or IO.
    for (int i = 0; i < 480; ++i)
        input_[static_cast<std::size_t>(i)] = static_cast<opus_int16>(((i % 17) - 8) * 256);
    observation_.encoded_bytes = opus_encode(encoder_.get(), input_.data(), 480,
        packet_.data(), static_cast<opus_int32>(packet_.size()));
    if (observation_.encoded_bytes <= 0 ||
        observation_.encoded_bytes > static_cast<opus_int32>(packet_.size())) return false;
    // Only this owner's encoder output, unchanged length/bytes. No public decode.
    observation_.decoded_samples = opus_decode(decoder_.get(), packet_.data(),
        observation_.encoded_bytes, output_.data(), 480, 0);
    return observation_.decoded_samples == 480;
}
} // namespace egp
