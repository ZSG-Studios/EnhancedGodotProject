#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>

namespace egp::guest {
// Scalar transport only. Broker-owned grants/state validation remain outside.
class WasmtimeScalar final {
public:
    enum class Status { ok, invalid_input, unavailable, compile_failed,
        forbidden_import, invalid_export, instantiate_failed, trapped,
        call_failed, invalid_memory, rejected, invalid_reply_size };
    using Record = std::array<std::uint8_t, 48>;
    WasmtimeScalar() noexcept;
    ~WasmtimeScalar();
    WasmtimeScalar(const WasmtimeScalar &) = delete;
    WasmtimeScalar &operator=(const WasmtimeScalar &) = delete;
    WasmtimeScalar(WasmtimeScalar &&) = delete;
    WasmtimeScalar &operator=(WasmtimeScalar &&) = delete;
    // Input bytes must already be digest-admitted by the private worker owner.
    // Initial scope: import-free, wasm32, one-page C++ reference only.
    Status open(const std::uint8_t *bytes, std::size_t size);
    Status exchange(const Record &request, Record &reply);
    void close() noexcept;
    // Worker supervisor must supply epoch ticks AND an external wall watchdog.
    // No concurrent close/open/exchange. Ticks may overlap exchange only;
    // stop the ticker before open/destruction. Failed calls retire safely.
    void increment_epoch() noexcept;
private:
    struct Impl;
    Impl *impl_ = nullptr;
    std::mutex lifetime_;
};
} // namespace egp::guest
