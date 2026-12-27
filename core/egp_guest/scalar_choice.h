#pragma once
#include "scalar_transaction.h"
#include <cstddef>

namespace egp::guest::scalar::choice {
// Trusted caller selects a separately admitted recovered-fixture meaning.
// This enum is NOT a permit, authority provider, wire bit or default API mode.
// Actual operation admission, current binding/read-set/deadline/cancellation
// revalidation and any future publication remain outside this pure function.
enum class Selection { unavailable, fixture_movement_choice };
enum class Code { not_selected, invalid_choice, scalar_refused, staged };
struct Result {
    Code code = Code::not_selected;
    scalar::Status validation = scalar::Status::invalid_preparation;
    scalar::Staged value{}; // no output value on any error; never published
};
namespace detail {
inline std::uint32_t word(const Record &r, std::size_t offset) noexcept {
    return std::uint32_t(r[offset]) | (std::uint32_t(r[offset + 1]) << 8) |
            (std::uint32_t(r[offset + 2]) << 16) | (std::uint32_t(r[offset + 3]) << 24);
}
inline std::int64_t signed_lane(std::uint32_t value) noexcept {
    return value < 0x80000000u ? std::int64_t(value) :
            std::int64_t(value) - (std::int64_t(1) << 32);
}
} // namespace detail

// Use the ORIGINAL scalar::prepare result and unchanged current host snapshot.
// Ordinary scalar::stage stays strict echo. Only this explicitly selected path
// permits a different chosen reply lane, and only within its existing mask.
// Repeat calls are pure: no replay acceptance, ledger or World effect follows.
inline Result stage(Selection selection, const Snapshot &current,
        const Prepared &original, const Record &actual_reply) noexcept {
    Result out;
    if (selection != Selection::fixture_movement_choice) return out;
    const auto chosen = detail::signed_lane(detail::word(actual_reply, 24));
    if (chosen < -1 || chosen > 1) {
        out.code = Code::invalid_choice;
        return out;
    }
    const auto &request = original.request();
    if ((detail::word(request, 20) & movement) == 0 && chosen != 0) {
        out.code = Code::invalid_choice;
        return out;
    }
    // Validate all other eleven actual reply words through the ORIGINAL echo
    // validator. Restore dx ONLY in a local reply copy, never in request/input.
    Record echo = actual_reply;
    for (std::size_t b = 0; b < 4; ++b) echo[24 + b] = request[28 + b];
    const auto checked = scalar::stage(current, original, echo);
    if (checked.status != scalar::Status::staged) {
        out.code = Code::scalar_refused;
        out.validation = checked.status;
        return out;
    }
    // Staging is complete before any success output. Narrowing is defined by
    // the checked [-1,1] domain, not an out-of-range unsigned-to-signed cast.
    out.value = checked;
    out.value.after.committed_movement = static_cast<std::int32_t>(chosen);
    out.validation = scalar::Status::staged;
    out.code = Code::staged;
    return out;
}
} // namespace egp::guest::scalar::choice
