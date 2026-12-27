#ifndef EGP_PRIVATE_GUEST_WORKER
#error "WorkerSession requires the private guest worker build"
#endif
#include "worker_session.h"

namespace egp::guest {
namespace {
std::uint32_t word(const WorkerSession::Record &r, std::size_t offset) noexcept {
    return std::uint32_t(r[offset]) | (std::uint32_t(r[offset + 1]) << 8) |
            (std::uint32_t(r[offset + 2]) << 16) | (std::uint32_t(r[offset + 3]) << 24);
}
}
WorkerSession::WorkerSession(std::uint32_t owner, std::uint32_t generation,
        std::chrono::milliseconds period) :
        owner_(owner), generation_(generation), epoch_period_(period) {}
WorkerSession::~WorkerSession() { stop(); }
WorkerSession::State WorkerSession::state() const {
    std::lock_guard<std::mutex> lock(lifecycle_);
    return state_;
}
void WorkerSession::cancel() noexcept { cancelled_.store(true); }
void WorkerSession::tick_loop() noexcept {
    try {
        std::unique_lock<std::mutex> lock(tick_mutex_);
        while (!tick_wake_.wait_for(lock, epoch_period_, [this] { return ticker_stop_.load(); })) {
            lock.unlock();
            scalar_.increment_epoch();
            lock.lock();
        }
    } catch (...) {
        // Never let a ticker exception escape its thread. Missing ticks are not
        // claimed as cancellation: the real external watchdog must bound it.
        ticker_failed_.store(true);
    }
}
void WorkerSession::join_ticker() {
    {
        std::lock_guard<std::mutex> lock(tick_mutex_);
        ticker_stop_.store(true);
    }
    tick_wake_.notify_all();
    if (ticker_.joinable()) ticker_.join();
}
void WorkerSession::retire() {
    state_ = State::stopping;
    join_ticker();
    scalar_.close();
    state_ = State::closed;
}
WorkerSession::Result WorkerSession::start(const std::uint8_t *bytes, std::size_t size) {
    std::lock_guard<std::mutex> lock(lifecycle_);
    Result out;
    if (state_ != State::fresh) return out;
    if (cancelled_.load()) { out.code = Code::cancelled; retire(); return out; }
    if (!owner_ || !generation_ || epoch_period_.count() <= 0 || !bytes || !size ||
            size > 16u * 1024u * 1024u) {
        out.code = Code::invalid_input; retire(); return out;
    }
    state_ = State::starting;
    // No ticker during open: compiler/start-function wall/memory supervision is
    // EXTERNAL. open() must never race ticks or caller-driven close().
    try {
        out.transport_attempted = true;
        out.transport = scalar_.open(bytes, size);
        if (cancelled_.load()) { out.code = Code::cancelled; retire(); }
        else if (out.transport != WasmtimeScalar::Status::ok) {
            out.code = Code::transport_failed; retire();
        } else { out.code = Code::ok; state_ = State::ready; }
    } catch (...) { retire(); throw; }
    return out;
}
WorkerSession::Result WorkerSession::exchange(const Record &request) {
    std::lock_guard<std::mutex> lock(lifecycle_);
    Result out;
    if (state_ != State::ready) return out;
    if (cancelled_.load()) { out.code = Code::cancelled; retire(); return out; }
    // Session routing only. Full semantic/grant/sequence validation and commit
    // remain broker-owned, including revalidation after this method returns.
    if (word(request, 0) != 48 || word(request, 4) != 2 ||
            word(request, 8) != owner_ || word(request, 12) != generation_) {
        out.code = Code::invalid_input; return out;
    }
    state_ = State::calling;
    try {
        ticker_failed_.store(false); ticker_stop_.store(false);
        ticker_ = std::thread(&WorkerSession::tick_loop, this);
        out.transport_attempted = true;
        out.transport = scalar_.exchange(request, out.reply);
        join_ticker();
        if (cancelled_.load()) { out.code = Code::cancelled; out.reply.fill(0); retire(); }
        else if (ticker_failed_.load()) { out.code = Code::ticker_failed; out.reply.fill(0); retire(); }
        else if (out.transport == WasmtimeScalar::Status::ok) {
            out.code = Code::ok; state_ = State::ready;
        } else if (out.transport == WasmtimeScalar::Status::rejected) {
            out.code = Code::rejected; out.reply.fill(0); state_ = State::ready;
        } else { out.code = Code::transport_failed; out.reply.fill(0); retire(); }
    } catch (...) { retire(); throw; }
    return out;
}
void WorkerSession::stop() {
    cancel();
    std::lock_guard<std::mutex> lock(lifecycle_);
    retire();
}
} // namespace egp::guest
