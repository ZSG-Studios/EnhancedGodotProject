#pragma once
// Source-only until separately admitted native compilation. No caller/target.
#include "core/egp_world/utility_voice.h"

namespace egp::test {
inline bool utility_voice_cases() {
    UtilityVoice::Counts normal{};
    {
        UtilityVoice owner; // stable callbacks destroyed before owner
        if (!owner.empty() || owner.trial()) return false;
        {
            Lifecycle life({owner.registration()});
            if (!life.start() || life.state() != Lifecycle::State::Running) return false;
            if (!owner.trial()) return false;
            const auto &observed = owner.observation();
            if (!observed.attempted || observed.encoder_error != OPUS_OK ||
                observed.decoder_error != OPUS_OK || observed.encoded_bytes <= 0 ||
                observed.encoded_bytes > 4000 || observed.decoded_samples != 480) return false;
            if (owner.trial()) return false; // no repeat frame work
            life.stop();
            if (life.state() != Lifecycle::State::Stopped || !owner.empty() || owner.trial()) return false;
            normal = owner.counts();
            life.stop();
        }
        const auto &c = owner.counts();
        if (c.initialize != 1 || c.started != 1 || c.shutdown != 1 ||
            c.encoder_acquired != 1 || c.decoder_acquired != 1 ||
            c.encoder_released != 1 || c.decoder_released != 1 ||
            c.release_count != 2 || c.release_order != std::array<unsigned, 2>{2, 1} ||
            c.shutdown != normal.shutdown || c.release_count != normal.release_count) return false;
    }
    {
        UtilityVoice owner;
        unsigned failed_start = 0, failed_stop = 0;
        {
            Lifecycle life({owner.registration(), {"after_voice", {"egp_voice"},
                [&] { ++failed_start; return false; }, [&] { ++failed_stop; }}});
            if (life.start() || life.state() != Lifecycle::State::Failed) return false;
            if (failed_start != 1 || failed_stop != 0 || !owner.empty() || owner.trial()) return false;
            life.stop();
        }
        const auto &c = owner.counts();
        if (c.initialize != 1 || c.started != 1 || c.shutdown != 1 ||
            c.encoder_acquired != 1 || c.decoder_acquired != 1 ||
            c.encoder_released != 1 || c.decoder_released != 1 ||
            c.release_count != 2 || c.release_order != std::array<unsigned, 2>{2, 1} ||
            failed_start != 1 || failed_stop != 0 || owner.observation().attempted) return false;
    }
    return true;
}
} // namespace egp::test
