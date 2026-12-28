#pragma once
#include "lifecycle.h"
#include <opus.h>
#include <array>
#include <memory>

namespace egp {
// Private isolated codec utility trial, not product/device/stream registration.
// Single coordinator. Construct before Lifecycle; MUST outlive its callbacks.
class UtilityVoice final {
public:
    struct Counts {
        unsigned initialize = 0, started = 0, shutdown = 0;
        unsigned encoder_acquired = 0, decoder_acquired = 0;
        unsigned encoder_released = 0, decoder_released = 0;
        unsigned release_count = 0;
        std::array<unsigned, 2> release_order{}; // decoder2 then encoder1
    };
    struct Observation {
        int encoder_error = OPUS_OK, decoder_error = OPUS_OK;
        opus_int32 encoded_bytes = 0;
        int decoded_samples = 0;
        bool attempted = false;
    };
    UtilityVoice() noexcept;
    ~UtilityVoice();
    UtilityVoice(const UtilityVoice &) = delete;
    UtilityVoice &operator=(const UtilityVoice &) = delete;
    UtilityVoice(UtilityVoice &&) = delete;
    UtilityVoice &operator=(UtilityVoice &&) = delete;
    Lifecycle::Service registration();
    bool trial() noexcept; // one synthetic frame, no input/buffer parameters
    const Counts &counts() const noexcept { return counts_; }
    const Observation &observation() const noexcept { return observation_; }
    bool empty() const noexcept { return !encoder_ && !decoder_; }
private:
    struct EncoderDrop { Counts *counts; void operator()(OpusEncoder *) const noexcept; };
    struct DecoderDrop { Counts *counts; void operator()(OpusDecoder *) const noexcept; };
    Counts counts_{}; // outlives deleters
    Observation observation_{};
    std::unique_ptr<OpusEncoder, EncoderDrop> encoder_;
    std::unique_ptr<OpusDecoder, DecoderDrop> decoder_;
    bool initialized_ = false, live_ = false;
    std::array<opus_int16, 480> input_{}, output_{};
    std::array<unsigned char, 4000> packet_{};
    bool initialize() noexcept;
    void shutdown() noexcept;
    void release() noexcept;
};
} // namespace egp
