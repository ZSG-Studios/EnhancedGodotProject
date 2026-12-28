#ifndef EGP_PRIVATE_GUEST_WORKER
#error "WorkerRequestOwner requires private worker admission"
#endif
#include "worker_request_owner.h"
#include <limits>

namespace egp::guest {
WorkerRequestOwner::WorkerRequestOwner(std::uint32_t owner, std::uint32_t generation,
        std::chrono::milliseconds cadence) : session_(owner, generation, cadence) {}
bool WorkerRequestOwner::begin() noexcept {
    // Sequentially consistent atomics: never reset a cancelled decision. Cancel
    // before pending publication is caught by the sticky recheck after CAS.
    if (cancelled_.load()) return false;
    auto prior = decision_.load();
    if (prior == Decision::pending || prior == Decision::cancelled) return false;
    if (!decision_.compare_exchange_strong(prior, Decision::pending)) return false;
    if (cancelled_.load()) {
        auto pending = Decision::pending;
        decision_.compare_exchange_strong(pending, Decision::cancelled);
    }
    return decision_.load() == Decision::pending;
}
WorkerRequestOwner::Outcome WorkerRequestOwner::decide(Outcome proposed) noexcept {
    if (cancelled_.load()) {
        auto pending = Decision::pending;
        decision_.compare_exchange_strong(pending, Decision::cancelled);
    }
    auto pending = Decision::pending;
    // This CAS vs cancel's CAS is the transport-terminal linearization point.
    if (decision_.compare_exchange_strong(pending, Decision::decided)) return proposed;
    return Outcome::cancelled;
}
WorkerRequestOwner::Outcome WorkerRequestOwner::classify(WorkerSession::Code code) noexcept {
    switch (code) {
        case WorkerSession::Code::ok: return Outcome::candidate;
        case WorkerSession::Code::rejected: return Outcome::rejected;
        case WorkerSession::Code::cancelled: return Outcome::cancelled;
        case WorkerSession::Code::invalid_input:
        case WorkerSession::Code::invalid_state: return Outcome::invalid;
        default: return Outcome::unavailable;
    }
}
WorkerRequestOwner::Terminal WorkerRequestOwner::settle(std::uint64_t id,
        const Record &request, bool observed, const WorkerSession::Result &raw,
        Outcome proposed) noexcept {
    Terminal out;
    out.operation = id;
    out.request = request;
    out.result_observed = observed;
    // settle is reached only after a member invocation returned or threw.
    // Early no-call terminals keep the default independent observation.
    out.call = observed ? CallObservation::returned_result : CallObservation::call_exception;
    if (observed) out.diagnostic = raw; // preserve actual bytes/status, no synthesis
    out.outcome = decide(proposed);
    if (observed && out.outcome == Outcome::candidate && raw.code == WorkerSession::Code::ok)
        out.candidate = raw.reply;
    return out;
}
WorkerRequestOwner::Terminal WorkerRequestOwner::initialize(const std::uint8_t *bytes,
        std::size_t size) {
    if (initialized_) return init_; // no second start, including after failure
    initialized_ = true;
    if (!begin()) { init_.outcome = Outcome::cancelled; retire(); return init_; }
    life_ = Life::starting;
    WorkerSession::Result raw;
    bool observed = false;
    Outcome outcome = Outcome::exceptional;
    try {
        raw = session_.start(bytes, size);
        observed = true;
        outcome = raw.code == WorkerSession::Code::ok ? Outcome::ready : classify(raw.code);
    } catch (...) { /* no Result: keep explicit exceptional/unknown-attempt state */ }
    init_ = settle(0, {}, observed, raw, outcome);
    if (init_.outcome == Outcome::ready) life_ = Life::ready;
    else retire();
    return init_;
}
WorkerRequestOwner::Reply WorkerRequestOwner::lookup(std::uint64_t id,
        const Record &request) const noexcept {
    if (!id) return {Code::unknown, {}};
    for (std::size_t n = 0; n < used_; ++n) {
        if (terminals_[n].operation != id) continue;
        if (terminals_[n].request != request) return {Code::changed_request, {}};
        return {Code::duplicate, terminals_[n]};
    }
    return {Code::unknown, {}};
}
WorkerRequestOwner::Reply WorkerRequestOwner::attempt(std::uint64_t id,
        const Record &input) {
    if (id) return lookup(id, input); // lookup never invokes session, even closed
    if (cancelled_.load()) return {Code::cancelled, {}};
    if (life_ != Life::ready) return {Code::invalid_state, {}};
    if (used_ == capacity) return {Code::capacity, {}};
    if (serial_ == std::numeric_limits<std::uint64_t>::max()) return {Code::exhausted, {}};
    // Reserve identity and terminal slot BEFORE any exchange, keeping copied input.
    id = ++serial_;
    const auto slot = used_++;
    const Record request = input;
    if (!begin()) {
        Terminal cancelled;
        cancelled.operation = id; cancelled.request = request;
        cancelled.outcome = Outcome::cancelled;
        terminals_[slot] = cancelled;
        retire();
        return {Code::settled, terminals_[slot]};
    }
    life_ = Life::calling;
    WorkerSession::Result raw;
    bool observed = false;
    Outcome outcome = Outcome::exceptional;
    try {
        raw = session_.exchange(request); // real instance, no oracle/fallback
        observed = true;
        outcome = classify(raw.code);
    } catch (...) { /* session already attempts retirement; no invented Result */ }
    terminals_[slot] = settle(id, request, observed, raw, outcome);
    // Only real resident session statuses permit subsequent ordinary calls.
    if (!cancelled_.load() && observed && (raw.code == WorkerSession::Code::ok ||
            raw.code == WorkerSession::Code::rejected || raw.code == WorkerSession::Code::invalid_input))
        life_ = Life::ready;
    else retire();
    return {Code::settled, terminals_[slot]};
}
void WorkerRequestOwner::cancel() noexcept {
    cancelled_.store(true);
    auto pending = Decision::pending;
    decision_.compare_exchange_strong(pending, Decision::cancelled);
    session_.cancel(); // never close/stop or touch ordinary state from cancel
}
void WorkerRequestOwner::retire() {
    if (life_ == Life::closed) return;
    life_ = Life::retiring;
    cancel();
    session_.stop(); // only after synchronous owner call; may throw, not fake reap
    life_ = Life::closed;
}
} // namespace egp::guest
