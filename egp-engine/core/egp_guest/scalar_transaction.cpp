#include "scalar_transaction.h"
#include <cstddef>
#include <limits>

namespace egp::guest::scalar {
namespace {
using Words = std::array<std::uint32_t, 12>;
Record encode(const Words &words) noexcept {
    Record out{};
    for (std::size_t i = 0; i < words.size(); ++i)
        for (unsigned b = 0; b < 4; ++b)
            out[4 * i + b] = static_cast<std::uint8_t>(words[i] >> (8 * b));
    return out;
}
Words decode(const Record &record) noexcept {
    Words words{};
    for (std::size_t i = 0; i < words.size(); ++i)
        for (unsigned b = 0; b < 4; ++b)
            words[i] |= std::uint32_t(record[4 * i + b]) << (8 * b);
    return words;
}
std::int64_t signed_lane(std::uint32_t value) noexcept {
    // Mathematical two's-complement interpretation; no out-of-range int32 cast.
    return value < 0x80000000u ? std::int64_t(value) :
            std::int64_t(value) - (std::int64_t(1) << 32);
}
bool equal(const Snapshot &a, const Snapshot &b) noexcept {
    return a.owner == b.owner && a.generation == b.generation &&
            a.sequence == b.sequence && a.grants == b.grants &&
            a.steps == b.steps && a.hits == b.hits &&
            a.committed_movement == b.committed_movement;
}
}
Preparation prepare(const Snapshot &s, const Intent &intent) noexcept {
    Preparation out;
    if (!s.owner || !s.generation || s.hits > s.steps ||
            s.committed_movement < -1 || s.committed_movement > 1) {
        out.status = Status::invalid_state; return out;
    }
    if (((s.grants | intent.requested) & ~known_rights) != 0) {
        out.status = Status::unknown_rights; return out;
    }
    constexpr auto limit = std::numeric_limits<std::uint32_t>::max();
    if (s.sequence == limit || s.steps == limit) {
        out.status = Status::counter_limit; return out;
    }
    const auto rights = s.grants & intent.requested;
    // Mask BEFORE validating domains, including data the guest may not observe.
    const auto x = (rights & position) ? intent.x_mm : std::int32_t(0);
    const auto dx = (rights & movement) ? intent.dx : std::int32_t(0);
    const auto touch = (rights & begin_touch) ? intent.touch_begin : std::uint32_t(0);
    if (x < -9000 || x > 9000 || dx < -1 || dx > 1 || touch > 1) {
        out.status = Status::invalid_input; return out;
    }
    if (std::uint64_t(s.hits) + touch > limit) {
        out.status = Status::counter_limit; return out;
    }
    out.transaction.original_ = s;
    out.transaction.intent_ = intent;
    out.transaction.request_ = encode({48, 2, s.owner, s.generation,
            s.sequence + 1, rights, static_cast<std::uint32_t>(x),
            static_cast<std::uint32_t>(dx), touch, s.steps, s.hits, 0});
    out.transaction.valid_ = true;
    out.status = Status::prepared;
    return out;
}
Staged stage(const Snapshot &current, const Prepared &prepared,
        const Record &actual_reply) noexcept {
    Staged out;
    if (!prepared.valid_) return out;
    // Original host state remains authoritative. A change in ANY ledger/grant
    // field invalidates this attempt rather than silently preparing new rights.
    if (!equal(current, prepared.original_)) {
        out.status = Status::stale_snapshot; return out;
    }
    const auto checked = prepare(current, prepared.intent_);
    if (checked.status != Status::prepared) { out.status = checked.status; return out; }
    if (checked.transaction.request_ != prepared.request_) return out;
    const auto request = decode(prepared.request_);
    const auto reply = decode(actual_reply);
    const auto dx = signed_lane(reply[6]), observed_x = signed_lane(reply[7]);
    if (dx < -1 || dx > 1 || observed_x < -9000 || observed_x > 9000) {
        out.status = Status::reply_mismatch; return out;
    }
    const auto expected = encode({48, 2, current.owner, current.generation,
            current.sequence + 1, request[5], request[7], request[6],
            current.steps + 1, current.hits + request[8], request[8], 0});
    if (actual_reply != expected) { out.status = Status::reply_mismatch; return out; }
    out.before = current;
    out.after = current;
    ++out.after.sequence;
    ++out.after.steps;
    out.after.hits += request[8];
    out.after.committed_movement = static_cast<std::int32_t>(dx); // checked [-1,1]
    out.status = Status::staged;
    return out;
}
} // namespace egp::guest::scalar
