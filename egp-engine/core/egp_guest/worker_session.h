#pragma once
#ifndef EGP_PRIVATE_GUEST_WORKER
#error "WorkerSession belongs only to the separately admitted private guest worker"
#endif
#include "wasmtime_scalar.h"
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>

namespace egp::guest {
// Internal lifetime owner, NOT a launcher, permission check or supervisor.
// Before construction/use, a real external supervisor must enforce isolation,
// compilation/process memory and wall deadlines, bounded queues and terminal reap.
// Module bytes are already digest-admitted; broker owns grants/state/commit.
// Ordinary methods/destruction must not race object lifetime. cancel() alone may
// overlap a live ordinary call, while the caller guarantees this object exists.
class WorkerSession final {
public:
    using Record = WasmtimeScalar::Record;
    enum class State { fresh, starting, ready, calling, stopping, closed };
    enum class Code { ok, rejected, cancelled, invalid_state, invalid_input,
        transport_failed, ticker_failed };
    struct Result {
        Code code = Code::invalid_state;
        WasmtimeScalar::Status transport = WasmtimeScalar::Status::unavailable;
        bool transport_attempted = false;
        Record reply{};
    };
    // Immutable routing identity. Cadence must be admitted independently of fuel:
    // epoch counts do not specify elapsed time. No default supervision claim.
    WorkerSession(std::uint32_t owner, std::uint32_t generation,
            std::chrono::milliseconds epoch_period);
    ~WorkerSession();
    WorkerSession(const WorkerSession &) = delete;
    WorkerSession &operator=(const WorkerSession &) = delete;
    WorkerSession(WorkerSession &&) = delete;
    WorkerSession &operator=(WorkerSession &&) = delete;
    Result start(const std::uint8_t *bytes, std::size_t size);
    Result exchange(const Record &request);
    // Sticky cancellation; never closes/deletes adapter from the cancelling thread.
    // Epoch/fuel may interrupt a call. External watchdog bounds compile/hangs.
    void cancel() noexcept;
    void stop();
    State state() const;
private:
    const std::uint32_t owner_, generation_;
    const std::chrono::milliseconds epoch_period_;
    mutable std::mutex lifecycle_;
    State state_ = State::fresh;
    std::atomic<bool> cancelled_{false}, ticker_stop_{true}, ticker_failed_{false};
    std::mutex tick_mutex_;
    std::condition_variable tick_wake_;
    std::thread ticker_;
    WasmtimeScalar scalar_;
    void tick_loop() noexcept;
    void join_ticker();
    void retire(); // lifecycle_ held; joins before adapter close/destruction
};
} // namespace egp::guest
