// N2-scalar-suffixed-recovery-01: independent, non-qualifying paper-model oracle.
// No guest ABI exports, host calls, worker, pointers or engine state.
#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>

namespace egp::reference_control {
inline constexpr const char *control_id = "N2-scalar-suffixed-recovery-01";
using Wire = std::array<std::uint8_t, 48>;
using Words = std::array<std::uint32_t, 12>;
inline constexpr std::uint32_t movement = 1, position = 2, contact = 4, all = 7;

enum class Outcome { accepted, invalid_state, unknown_rights, counter_limit,
    invalid_input, stale_generation, request_mismatch, reply_mismatch };
struct State {
    std::uint32_t owner, generation, sequence, grants, steps, hits;
    std::int32_t committed_movement = 0;
};
struct Intent {
    std::uint32_t requested;
    std::int32_t x_mm, dx;
    std::uint32_t begin_touch;
};
struct Prepared {
    Outcome outcome;
    Wire request{}, expected_reply{};
};
inline Wire encode(const Words &words) {
    Wire bytes{};
    for (std::size_t i = 0; i < words.size(); ++i)
        for (unsigned j = 0; j < 4; ++j)
            bytes[4 * i + j] = static_cast<std::uint8_t>(words[i] >> (8 * j));
    return bytes;
}
inline Words decode(const Wire &bytes) {
    Words words{};
    for (std::size_t i = 0; i < words.size(); ++i)
        for (unsigned j = 0; j < 4; ++j)
            words[i] |= std::uint32_t(bytes[4 * i + j]) << (8 * j);
    return words;
}
// Signed lanes are encoded modulo 2^32 without native struct serialization.
inline Prepared prepare(const State &s, const Intent &input) {
    if (!s.owner || !s.generation || s.hits > s.steps)
        return {Outcome::invalid_state};
    if (((s.grants | input.requested) & ~all) != 0)
        return {Outcome::unknown_rights};
    const auto max = std::numeric_limits<std::uint32_t>::max();
    if (s.sequence == max || s.steps == max) return {Outcome::counter_limit};
    const auto rights = s.grants & input.requested;
    const std::int32_t x = (rights & position) ? input.x_mm : 0;
    const std::int32_t dx = (rights & movement) ? input.dx : 0;
    const std::uint32_t touch = (rights & contact) ? input.begin_touch : 0;
    if (x < -9000 || x > 9000 || dx < -1 || dx > 1 || touch > 1)
        return {Outcome::invalid_input};
    const auto x_word = static_cast<std::uint32_t>(x);
    const auto dx_word = static_cast<std::uint32_t>(dx);
    return {Outcome::accepted,
        encode({48, 2, s.owner, s.generation, s.sequence + 1, rights,
                x_word, dx_word, touch, s.steps, s.hits, 0}),
        encode({48, 2, s.owner, s.generation, s.sequence + 1, rights,
                dx_word, x_word, s.steps + 1, s.hits + touch, touch, 0})};
}
// original_input/request are the broker's retained host inputs, not guest claims.
// Exact wire comparison occurs before the single commit point.
inline Outcome accept(State &s, const Intent &original_input,
                      const Wire &original_request, const Wire &reply) {
    if (decode(original_request)[3] != s.generation) return Outcome::stale_generation;
    const auto prepared = prepare(s, original_input);
    if (prepared.outcome != Outcome::accepted) return prepared.outcome;
    if (original_request != prepared.request) return Outcome::request_mismatch;
    if (reply != prepared.expected_reply) return Outcome::reply_mismatch;
    const auto rights = s.grants & original_input.requested;
    ++s.sequence;
    ++s.steps;
    s.hits += (rights & contact) ? original_input.begin_touch : 0;
    s.committed_movement = (rights & movement) ? original_input.dx : 0;
    return Outcome::accepted;
}
inline bool equal(const State &a, const State &b) {
    return a.owner == b.owner && a.generation == b.generation &&
        a.sequence == b.sequence && a.grants == b.grants && a.steps == b.steps &&
        a.hits == b.hits && a.committed_movement == b.committed_movement;
}
} // namespace egp::reference_control
