#pragma once
// Standalone trusted native cases. No main, registration, worker or guest run.
// A future isolated test caller must link scalar_transaction.cpp explicitly.
#include "core/egp_guest/scalar_choice.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <initializer_list>

namespace egp::guest::scalar::test {
namespace choice_cases_detail {
inline Record record(const std::array<std::uint32_t, 12> &words) noexcept {
    Record result{};
    for (std::size_t i = 0; i < words.size(); ++i)
        for (unsigned b = 0; b < 4; ++b)
            result[4 * i + b] = static_cast<std::uint8_t>(words[i] >> (8 * b));
    return result;
}
inline void lane(Record &r, std::int32_t value) noexcept {
    const auto word = static_cast<std::uint32_t>(value);
    for (unsigned b = 0; b < 4; ++b)
        r[24 + b] = static_cast<std::uint8_t>(word >> (8 * b));
}
inline bool same(const Snapshot &a, const Snapshot &b) noexcept {
    return a.owner == b.owner && a.generation == b.generation &&
        a.sequence == b.sequence && a.grants == b.grants && a.steps == b.steps &&
        a.hits == b.hits && a.committed_movement == b.committed_movement;
}
inline bool refused(choice::Selection selection, const Snapshot &current,
        const Prepared &prepared, const Record &reply, choice::Code expected) noexcept {
    const Snapshot before = current;
    const Record original_request = prepared.request(), original_reply = reply;
    const auto actual = choice::stage(selection, current, prepared, reply);
    return actual.code == expected && same(current, before) &&
        prepared.request() == original_request && reply == original_reply &&
        actual.value.status == Status::invalid_preparation &&
        same(actual.value.before, Snapshot{}) && same(actual.value.after, Snapshot{});
}
inline bool accepted(const Snapshot &current, const Prepared &prepared,
        const Record &reply, const Snapshot &expected) noexcept {
    const Snapshot before = current;
    const Record original_request = prepared.request(), original_reply = reply;
    const auto actual = choice::stage(choice::Selection::fixture_movement_choice,
        current, prepared, reply);
    return actual.code == choice::Code::staged && actual.validation == Status::staged &&
        actual.value.status == Status::staged && same(actual.value.before, before) &&
        same(actual.value.after, expected) && same(current, before) &&
        prepared.request() == original_request && reply == original_reply;
}
} // namespace choice_cases_detail

// Actual implementation calls on local typed constants only. Passing this function
// later would be a native scalar fixture result, never a guest/runtime/World proof.
inline bool scalar_choice_cases() noexcept {
    using namespace choice_cases_detail;
    constexpr auto selected = choice::Selection::fixture_movement_choice;
    const Snapshot initial{31, 1, 0, 7, 0, 0, 0};
    const Intent intent{7, -9000, -1, 0};
    const auto prepared = prepare(initial, intent);
    if (prepared.status != Status::prepared) return false;
    // Literal canonical wire expectations, not producer-generated replies.
    const auto request = record({48, 2, 31, 1, 1, 7,
        static_cast<std::uint32_t>(-9000), static_cast<std::uint32_t>(-1), 0, 0, 0, 0});
    const auto echo = record({48, 2, 31, 1, 1, 7,
        static_cast<std::uint32_t>(-1), static_cast<std::uint32_t>(-9000), 1, 0, 0, 0});
    if (prepared.transaction.request() != request) return false;
    Snapshot expected = initial;
    expected.sequence = 1; expected.steps = 1; expected.committed_movement = -1;
    const auto ordinary = ::egp::guest::scalar::stage(initial, prepared.transaction, echo);
    if (ordinary.status != Status::staged || !same(ordinary.before, initial) ||
        !same(ordinary.after, expected)) return false;
    for (const std::int32_t chosen : {-1, 0, 1}) {
        Record reply = echo;
        lane(reply, chosen);
        expected.committed_movement = chosen;
        if (!accepted(initial, prepared.transaction, reply, expected)) return false;
        const auto strict = ::egp::guest::scalar::stage(initial, prepared.transaction, reply);
        if (chosen == -1) {
            if (strict.status != Status::staged) return false;
        } else if (strict.status != Status::reply_mismatch ||
            !same(strict.before, Snapshot{}) || !same(strict.after, Snapshot{})) return false;
        if (!refused(choice::Selection::unavailable, initial, prepared.transaction,
                reply, choice::Code::not_selected)) return false;
    }
    // Every other ordinary reply word remains exact, including header/reserved.
    for (std::size_t word = 0; word < 12; ++word) {
        if (word == 6) continue;
        Record reply = echo;
        reply[4 * word] ^= 1;
        if (!refused(selected, initial, prepared.transaction, reply,
                choice::Code::scalar_refused)) return false;
    }
    for (const auto chosen : std::array<std::int32_t, 4>{
            std::numeric_limits<std::int32_t>::min(), -2, 2,
            std::numeric_limits<std::int32_t>::max()}) {
        Record reply = echo;
        lane(reply, chosen);
        if (!refused(selected, initial, prepared.transaction, reply,
                choice::Code::invalid_choice)) return false;
    }
    // Denied movement/position inputs stay masked; contact alone advances hits.
    const Snapshot denied{32, 1, 0, 4, 0, 0, 0};
    const Intent denied_intent{7, -83, 1, 1};
    const auto denied_prepared = prepare(denied, denied_intent);
    if (denied_prepared.status != Status::prepared || denied_prepared.transaction.request() !=
        record({48, 2, 32, 1, 1, 4, 0, 0, 1, 0, 0, 0})) return false;
    const auto denied_reply = record({48, 2, 32, 1, 1, 4, 0, 0, 1, 1, 1, 0});
    Snapshot denied_after = denied;
    denied_after.sequence = 1; denied_after.steps = 1; denied_after.hits = 1;
    if (!accepted(denied, denied_prepared.transaction, denied_reply, denied_after)) return false;
    for (const std::int32_t chosen : {-1, 1}) {
        Record reply = denied_reply;
        lane(reply, chosen);
        if (!refused(selected, denied, denied_prepared.transaction, reply,
                choice::Code::invalid_choice)) return false;
    }
    Snapshot zero = denied;
    zero.grants = 0;
    const auto zero_prepared = prepare(zero, denied_intent);
    if (zero_prepared.status != Status::prepared || zero_prepared.transaction.request() !=
        record({48, 2, 32, 1, 1, 0, 0, 0, 0, 0, 0, 0})) return false;
    Snapshot zero_after = zero;
    zero_after.sequence = 1; zero_after.steps = 1;
    if (!accepted(zero, zero_prepared.transaction,
        record({48, 2, 32, 1, 1, 0, 0, 0, 1, 0, 0, 0}), zero_after)) return false;
    // Stale host bindings cannot acquire choice semantics, even with valid lanes.
    for (unsigned field = 0; field < 7; ++field) {
        Snapshot stale = initial;
        switch (field) {
            case 0: ++stale.owner; break;
            case 1: ++stale.generation; break;
            case 2: ++stale.sequence; break;
            case 3: stale.grants = 5; break;
            case 4: ++stale.steps; break;
            case 5: ++stale.hits; break;
            case 6: stale.committed_movement = 1; break;
        }
        if (!refused(selected, stale, prepared.transaction, echo,
                choice::Code::scalar_refused)) return false;
    }
    Record idle = echo;
    lane(idle, 0);
    if (!refused(selected, initial, Prepared{}, idle, choice::Code::scalar_refused)) return false;
    // Preparation exhaustion is still the original scalar contract.
    Snapshot limit = initial;
    limit.sequence = std::numeric_limits<std::uint32_t>::max();
    if (prepare(limit, intent).status != Status::counter_limit) return false;
    limit = initial;
    limit.steps = std::numeric_limits<std::uint32_t>::max();
    if (prepare(limit, intent).status != Status::counter_limit) return false;
    return same(initial, Snapshot{31, 1, 0, 7, 0, 0, 0}) &&
        prepared.transaction.request() == request;
}
} // namespace egp::guest::scalar::test
