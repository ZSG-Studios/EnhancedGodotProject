#pragma once
#ifndef EGP_PRIVATE_GUEST_WORKER
#error "WorkerRequestOwner is private inactive worker source only"
#endif
#include "worker_session.h"
#include <array>
#include <cstdint>

namespace egp::guest {
// Trusted caller prerequisites: actual admitted private-process supervision,
// module bytes/digest, budgets, namespace nonreuse and lifetime custody. No
// authority/policy is implemented. All ordinary methods AND destruction must
// be serialized/nonreentrant. cancel alone may overlap; callers MUST guarantee
// object lifetime and drain cancel callers before destruction (outside this API).
class WorkerRequestOwner final {
public:
    using Record = WorkerSession::Record;
    enum class Life { fresh, starting, ready, calling, retiring, closed };
    enum class Outcome { unavailable, ready, candidate, rejected, invalid, cancelled, exceptional };
    enum class Code { settled, duplicate, changed_request, unknown, invalid_state,
        cancelled, capacity, exhausted };
    enum class CallObservation { no_session_call, returned_result, call_exception };
    enum class Attempted { no, yes, unknown };
    struct Terminal {
        std::uint64_t operation = 0;
        Record request{};
        Outcome outcome = Outcome::unavailable;
        // Independent of cancellation outcome. Absent diagnostic is NOT proof
        // that no member call occurred; use transport_attempt() for accounting.
        CallObservation call = CallObservation::no_session_call;
        bool result_observed = false;
        WorkerSession::Result diagnostic{}; // actual raw result, NON-DELIVERABLE
        Record candidate{}; // only actual transport-ok + winning candidate latch
        Attempted transport_attempt() const noexcept {
            if (call == CallObservation::no_session_call) return Attempted::no;
            if (call == CallObservation::returned_result)
                return diagnostic.transport_attempted ? Attempted::yes : Attempted::no;
            return Attempted::unknown; // exception: no Result, no guessed work
        }
    };
    struct Reply { Code code = Code::invalid_state; Terminal terminal{}; };
    static constexpr std::size_t capacity = 8;
    WorkerRequestOwner(std::uint32_t owner, std::uint32_t generation,
            std::chrono::milliseconds cadence);
    ~WorkerRequestOwner() = default; // member stop; same serialized lifetime owner
    WorkerRequestOwner(const WorkerRequestOwner &) = delete;
    WorkerRequestOwner &operator=(const WorkerRequestOwner &) = delete;
    WorkerRequestOwner(WorkerRequestOwner &&) = delete;
    WorkerRequestOwner &operator=(WorkerRequestOwner &&) = delete;
    // Bytes already admitted and immutable through synchronous start. No loader.
    Terminal initialize(const std::uint8_t *bytes, std::size_t size);
    // Zero allocates new ID. Nonzero is LOOKUP ONLY, including when closed.
    Reply attempt(std::uint64_t operation, const Record &request);
    Reply lookup(std::uint64_t operation, const Record &request) const noexcept;
    Terminal initialization() const noexcept { return init_; }
    Life life() const noexcept { return life_; }
    void cancel() noexcept;
    void retire(); // stop only on owner, after synchronous call has ended
private:
    enum class Decision { idle, pending, decided, cancelled };
    WorkerSession session_; // ONE stable real adapter owner, no replacement
    std::atomic<bool> cancelled_{false};
    std::atomic<Decision> decision_{Decision::idle};
    Life life_ = Life::fresh;
    bool initialized_ = false;
    Terminal init_{};
    std::uint64_t serial_ = 0;
    std::size_t used_ = 0;
    std::array<Terminal, capacity> terminals_{}; // no reset, eviction or callbacks
    bool begin() noexcept;
    Outcome decide(Outcome proposed) noexcept;
    Terminal settle(std::uint64_t, const Record &, bool,
            const WorkerSession::Result &, Outcome) noexcept;
    static Outcome classify(WorkerSession::Code) noexcept;
};
} // namespace egp::guest
