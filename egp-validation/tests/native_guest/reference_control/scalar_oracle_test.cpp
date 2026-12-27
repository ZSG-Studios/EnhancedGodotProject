// Ordinary local model tests; not an original fixture or a Wasm/worker test.
#include "scalar_oracle.h"
#include <cstdio>
using namespace egp::reference_control;
int main() {
    unsigned checks = 0, failures = 0;
    auto check = [&](bool ok, const char *name) {
        ++checks;
        if (!ok) { ++failures; std::printf("FAIL %s\n", name); }
    };
    const State initial{7, 3, 10, movement | contact, 4, 1};
    const Intent intent{all, 750, -1, 1};
    const auto p = prepare(initial, intent);
    const Wire request{48,0,0,0, 2,0,0,0, 7,0,0,0, 3,0,0,0, 11,0,0,0, 5,0,0,0,
        0,0,0,0, 255,255,255,255, 1,0,0,0, 4,0,0,0, 1,0,0,0, 0,0,0,0};
    const Wire reply{48,0,0,0, 2,0,0,0, 7,0,0,0, 3,0,0,0, 11,0,0,0, 5,0,0,0,
        255,255,255,255, 0,0,0,0, 5,0,0,0, 2,0,0,0, 1,0,0,0, 0,0,0,0};
    check(p.outcome == Outcome::accepted, "golden allowed");
    check(p.request == request && p.expected_reply == reply, "literal golden bytes");
    check(encode(decode(request)) == request, "little endian roundtrip");
    State a = initial;
    State peer{8, 4, 0, all, 0, 0};
    const State peer_before = peer;
    auto bad = reply; bad[28] = 1;
    check(accept(a, intent, request, bad) == Outcome::reply_mismatch, "position denied");
    check(equal(a, initial) && equal(peer, peer_before), "rejection preserves owners");
    check(accept(a, intent, request, reply) == Outcome::accepted, "unchanged valid retry");
    check(a.sequence == 11 && a.steps == 5 && a.hits == 2 && a.committed_movement == -1, "one commit");
    const State committed = a;
    check(accept(a, intent, request, reply) == Outcome::request_mismatch, "replay rejected");
    check(equal(a, committed), "replay unchanged");
    const Intent peer_input{all, 0, 1, 0};
    const auto pp = prepare(peer, peer_input);
    check(accept(peer, peer_input, pp.request, pp.expected_reply) == Outcome::accepted, "peer progresses");
    check(equal(a, committed), "peer has no shared mutation");
    a = initial; ++a.generation; const State fresh = a;
    check(accept(a, intent, request, reply) == Outcome::stale_generation && equal(a, fresh), "stale generation");
    a = initial; a.grants = movement; const State revoked = a;
    check(accept(a, intent, request, reply) == Outcome::request_mismatch && equal(a, revoked), "current grants rechecked");
    for (std::size_t word = 0; word < 12; ++word) {
        auto changed = reply; changed[word * 4] ^= 1;
        a = initial;
        check(accept(a, intent, request, changed) == Outcome::reply_mismatch && equal(a, initial), "reply field rejection");
    }
    for (std::size_t word = 0; word < 12; ++word) {
        auto changed = request; changed[word * 4] ^= 1;
        a = initial;
        const auto outcome = accept(a, intent, changed, reply);
        check(outcome != Outcome::accepted && equal(a, initial), "request field rejection");
    }
    a = committed;
    const Intent continued{all, 750, -1, 0}; // host already supplies begin-touch only
    const auto next = prepare(a, continued);
    // Derived from the documented counter/contact rules, not a recovered vector.
    const Wire continued_reply{48,0,0,0, 2,0,0,0, 7,0,0,0, 3,0,0,0, 12,0,0,0, 5,0,0,0,
        255,255,255,255, 0,0,0,0, 6,0,0,0, 2,0,0,0, 0,0,0,0, 0,0,0,0};
    check(next.expected_reply == continued_reply, "literal continued transition");
    check(accept(a, continued, next.request, next.expected_reply) == Outcome::accepted &&
        a.hits == committed.hits, "no repeated begin-touch supplied");
    const auto max = std::numeric_limits<std::uint32_t>::max();
    a = initial; a.steps = max;
    check(prepare(a, intent).outcome == Outcome::counter_limit, "step overflow");
    a = initial; a.sequence = max;
    check(prepare(a, intent).outcome == Outcome::counter_limit, "sequence overflow");
    check(prepare(initial, {8, 0, 0, 0}).outcome == Outcome::unknown_rights, "unknown rights");
    check(prepare(initial, {all, 9001, 2, 0}).outcome == Outcome::invalid_input, "granted input bound");
    a = initial; a.grants = 0;
    auto zero = prepare(a, {all, 9001, 2, 99});
    check(zero.outcome == Outcome::accepted && decode(zero.request)[5] == 0, "mask before bounds; zero rights valid");
    // Zero rights are explicitly valid; masked values and event are all zero.
    const Wire zero_reply{48,0,0,0, 2,0,0,0, 7,0,0,0, 3,0,0,0, 11,0,0,0, 0,0,0,0,
        0,0,0,0, 0,0,0,0, 5,0,0,0, 1,0,0,0, 0,0,0,0, 0,0,0,0};
    check(zero.expected_reply == zero_reply, "literal zero-rights reply");
    check(accept(a, {all, 9001, 2, 99}, zero.request, zero_reply) == Outcome::accepted &&
        a.hits == initial.hits && a.committed_movement == 0, "zero-rights commit");
    a = initial; a.hits = a.steps + 1;
    check(prepare(a, intent).outcome == Outcome::invalid_state, "invalid state counters");
    std::printf("%s checks=%u failures=%u\n", control_id, checks, failures);
    return failures ? 1 : 0;
}
