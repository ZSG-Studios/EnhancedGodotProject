#pragma once
#include <array>
#include <cstdint>

namespace egp::guest::scalar {
// Pure internal reference transaction. No World, transport, permission provider,
// runtime, effect publication or coordinate conversion is implemented here.
using Record = std::array<std::uint8_t, 48>;
inline constexpr std::uint32_t movement = 1, position = 2, begin_touch = 4;
inline constexpr std::uint32_t known_rights = movement | position | begin_touch;
struct Snapshot {
    std::uint32_t owner = 0, generation = 0, sequence = 0, grants = 0;
    std::uint32_t steps = 0, hits = 0;
    std::int32_t committed_movement = 0; // lane value, NOT displacement/velocity
};
struct Intent {
    std::uint32_t requested = 0;
    std::int32_t x_mm = 0, dx = 0;
    std::uint32_t touch_begin = 0; // authoritative preclassified edge, not contact
};
enum class Status { prepared, staged, invalid_preparation, invalid_state,
    unknown_rights, counter_limit, invalid_input, stale_snapshot, reply_mismatch };
class Prepared;
struct Preparation;
struct Staged;
Preparation prepare(const Snapshot &, const Intent &) noexcept;
Staged stage(const Snapshot &, const Prepared &, const Record &) noexcept;
class Prepared final {
public:
    Prepared() noexcept = default;
    const Record &request() const noexcept { return request_; }
private:
    bool valid_ = false;
    Snapshot original_{};
    Intent intent_{};
    Record request_{};
    friend Preparation prepare(const Snapshot &, const Intent &) noexcept;
    friend Staged stage(const Snapshot &, const Prepared &, const Record &) noexcept;
};
struct Preparation {
    Status status = Status::invalid_preparation;
    Prepared transaction{};
};
struct Staged {
    Status status = Status::invalid_preparation;
    Snapshot before{}, after{};
};
// Caller supplies trusted snapshots/intent. Prepared is an immutable retained
// binding, not an authority token. stage NEVER mutates current or publishes.
// Broker must revalidate tick/identity/grants/cancellation/read set at its later
// exclusive commit boundary; no World mapping or automatic replay cache exists.
} // namespace egp::guest::scalar
