#pragma once
#include "scalar_transaction.h"
#include "../egp_world/world.h"
#include <array>
#include <cstdint>

namespace egp::guest::binding {
// Inactive trusted-value bookkeeping only. No authority, World resolution,
// publication, worker call, clock, callback custody or supervisor is supplied.
struct Domain { std::uint64_t value = 0; bool operator==(const Domain &) const = default; };
struct Operation { std::uint64_t value = 0; bool operator==(const Operation &) const = default; };
struct Generation { std::uint32_t value = 0; bool operator==(const Generation &) const = default; };
// Keep allocators with their admitted namespace for its entire lifetime. Never
// reconstruct/reset one to recycle IDs; an exhausted namespace stays exhausted.
class Ids final {
public:
    Ids() = default;
    Ids(const Ids &) = delete;
    Ids &operator=(const Ids &) = delete;
    Operation operation() noexcept;
    Generation generation() noexcept;
private:
    std::uint64_t operation_ = 0;
    std::uint32_t generation_ = 0;
};
using Digest = std::array<std::uint8_t, 32>;
struct Key {
    Domain domain{};
    std::uint32_t owner = 0;
    Generation worker{};
    bool operator==(const Key &) const = default;
};
struct Target {
    std::uint64_t world_lifetime = 0; // admitted identity, never pointer bits
    egp::StableId stable = 0;
    egp::Handle handle{}; // ALL epoch/slot/generation bits; slot0 may be valid
    bool operator==(const Target &) const = default;
};
struct Identity {
    Key key{};
    Target target{};
    Digest package{}, module{}, worker{}, schema{};
    bool operator==(const Identity &) const = default;
};
struct Context {
    Identity identity{};
    std::uint64_t authority = 0, tick = 0, phase = 0;
    std::uint64_t policy = 0, providers = 0, deadline = 0;
    Digest read_set{}; // consistency tag from trusted owner, NOT authentication
    bool operator==(const Context &) const = default;
};
enum class Life { invalid, live, retiring, retired };
enum class Outcome { pending, candidate, rejected, stale, cancelled, unavailable, expired };
enum class Code { admitted, pending_duplicate, terminal_duplicate, invalid,
    expired, stale, busy, capacity, exhausted, unknown, terminal, retiring };
struct Admission { Code code = Code::invalid; Operation operation{}; };
struct Evaluation {
    Code code = Code::invalid;
    scalar::Staged candidate{}; // never published; not a committed outcome
};
class Book final {
public:
    static constexpr std::size_t capacity = 8;
    explicit Book(const Identity &) noexcept;
    Book(const Book &) = delete;
    Book &operator=(const Book &) = delete;
    Life life() const noexcept { return life_; }
    // A duplicate uses its existing ID. Zero requests a fresh ID. No external
    // nonzero ID is admitted as new. Unknown/expired IDs cannot become requests.
    Admission admit(Operation, const Context &, const scalar::Snapshot &,
            const scalar::Intent &, std::uint64_t now) noexcept;
    Evaluation evaluate(Operation, const Context &, const scalar::Snapshot &,
            const scalar::Record &, std::uint64_t now) const noexcept;
    // Only failure settlement is exposed. Candidate acceptance is retained as
    // a proposal, not a ledger publication or proof of World effects.
    Code finish(Operation, Outcome) noexcept;
    // Explicit terminal expiry from trusted monotonic time, no clock access.
    // evaluate is read-only; its expired result must be settled via this call.
    // Existing terminal/cancellation/retirement wins. Serialized owner only.
    Code expire(Operation, std::uint64_t now) noexcept;
    Code retain_candidate(Operation, const Context &, const scalar::Snapshot &,
            const scalar::Record &, std::uint64_t now) noexcept;
    void cancel() noexcept; // bookkeeping signal only, no WorkerSession call
    void retire() noexcept; // no claim of drained callbacks or reaped process
private:
    struct Entry {
        Operation id{};
        Context context{};
        scalar::Snapshot snapshot{};
        scalar::Intent intent{};
        scalar::Prepared prepared{};
        Outcome outcome = Outcome::pending;
        scalar::Staged candidate{};
    };
    Identity identity_{};
    Life life_ = Life::invalid;
    bool cancelled_ = false;
    std::size_t used_ = 0;
    Ids ids_{};
    std::array<Entry, capacity> entries_{}; // no eviction, no dynamic allocation
    const Entry *find(Operation) const noexcept;
    bool pending() const noexcept;
};
} // namespace egp::guest::binding
