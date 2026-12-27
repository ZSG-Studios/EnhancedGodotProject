#pragma once
// Pure ordinary value conformance ONLY. Literal expected records are not guest
// output. No main/registration/runtime; link scalar_transaction.cpp explicitly.
#include "core/egp_guest/scalar_transaction.h"
#include <array>
#include <cstddef>
#include <cstdint>

namespace egp::guest::scalar::test {
namespace ordinary_cases_detail {
inline Record record(const std::array<std::uint32_t, 12> &words) noexcept {
    Record result{};
    for (std::size_t i = 0; i < words.size(); ++i)
        for (unsigned b = 0; b < 4; ++b)
            result[4 * i + b] = static_cast<std::uint8_t>(words[i] >> (8 * b));
    return result;
}
inline bool same(const Snapshot &a, const Snapshot &b) noexcept {
    return a.owner == b.owner && a.generation == b.generation &&
        a.sequence == b.sequence && a.grants == b.grants && a.steps == b.steps &&
        a.hits == b.hits && a.committed_movement == b.committed_movement;
}
inline bool refused(const Snapshot &current, const Prepared &prepared,
        const Record &expected_bytes, Status reason) noexcept {
    const Snapshot before = current;
    const Record original_request = prepared.request(), original_bytes = expected_bytes;
    const auto result = ::egp::guest::scalar::stage(current, prepared, expected_bytes);
    return result.status == reason && same(result.before, Snapshot{}) &&
        same(result.after, Snapshot{}) && same(current, before) &&
        prepared.request() == original_request && expected_bytes == original_bytes;
}
} // namespace ordinary_cases_detail

inline bool scalar_ordinary_cases() noexcept {
    using namespace ordinary_cases_detail;
    // N2-exchange normative pair: owner7/G3/Q10/S4/H1, grants5/requested7.
    // Position750 is denied and MUST be masked0; no new fixture semantics.
    const Snapshot initial{7, 3, 10, 5, 4, 1, 0};
    const Intent intent{7, 750, -1, 1};
    const auto prepared = ::egp::guest::scalar::prepare(initial, intent);
    if (prepared.status != Status::prepared) return false;
    const auto request = record({48, 2, 7, 3, 11, 5, 0,
        static_cast<std::uint32_t>(-1), 1, 4, 1, 0});
    const auto expected_reply = record({48, 2, 7, 3, 11, 5,
        static_cast<std::uint32_t>(-1), 0, 5, 2, 1, 0});
    if (prepared.transaction.request() != request) return false;
    const Snapshot expected_after{7, 3, 11, 5, 5, 2, -1};
    const auto first = ::egp::guest::scalar::stage(initial, prepared.transaction, expected_reply);
    if (first.status != Status::staged || !same(first.before, initial) ||
        !same(first.after, expected_after)) return false;
    if (!same(initial, Snapshot{7, 3, 10, 5, 4, 1, 0}) ||
        prepared.transaction.request() != request) return false;

    // Repeating the PURE call against unchanged state returns the same proposal.
    // There is no replay cache/commit in this API, so duplicate must NOT be
    // falsely claimed refused or applied twice. Caller state remains unchanged.
    const auto duplicate = ::egp::guest::scalar::stage(initial, prepared.transaction, expected_reply);
    if (duplicate.status != Status::staged || !same(duplicate.before, first.before) ||
        !same(duplicate.after, first.after) || !same(initial, first.before)) return false;
    // Supplying the proposed after-value as current makes the OLD request stale;
    // this is a local value input, not actual ledger publication or authority.
    if (!refused(expected_after, prepared.transaction, expected_reply,
            Status::stale_snapshot)) return false;

    // Each of twelve exact ordinary reply words is an independent comparison.
    for (std::size_t word = 0; word < 12; ++word) {
        Record changed = expected_reply;
        changed[4 * word] ^= 1;
        if (!refused(initial, prepared.transaction, changed, Status::reply_mismatch)) return false;
    }
    for (unsigned field = 0; field < 7; ++field) {
        Snapshot stale = initial;
        switch (field) {
            case 0: ++stale.owner; break;
            case 1: ++stale.generation; break;
            case 2: ++stale.sequence; break;
            case 3: stale.grants = 7; break;
            case 4: ++stale.steps; break;
            case 5: ++stale.hits; break;
            case 6: stale.committed_movement = 1; break;
        }
        if (!refused(stale, prepared.transaction, expected_reply, Status::stale_snapshot)) return false;
    }
    if (!refused(initial, Prepared{}, expected_reply, Status::invalid_preparation)) return false;
    return same(initial, Snapshot{7, 3, 10, 5, 4, 1, 0}) &&
        prepared.transaction.request() == request &&
        expected_reply == record({48, 2, 7, 3, 11, 5,
            static_cast<std::uint32_t>(-1), 0, 5, 2, 1, 0}) &&
        intent.requested == 7 && intent.x_mm == 750 && intent.dx == -1 && intent.touch_begin == 1;
}
} // namespace egp::guest::scalar::test
