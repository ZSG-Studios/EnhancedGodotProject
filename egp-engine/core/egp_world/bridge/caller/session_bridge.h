#pragma once

#include <cstdint>

namespace egp::bridge {

enum class Status : std::uint32_t {
	Ok, NoSelection, Refused, ConsumedFailure, Closed, Failed, NoSample, Stale, Range, Capacity
};

struct Key {
	std::uint64_t epoch, update_id, completed;
};

struct Outcome {
	std::uint64_t scheduled, completed, outstanding, remainder, state_hash;
};

struct Info {
	std::uint64_t last_update, record_count, event_count;
	Outcome live, published;
	Key key;
};

struct RecordRow {
	std::uint64_t id, parent;
	double x, y, z; // Local translation in metres.
};

struct EventRow {
	std::uint64_t id, parent;
	std::uint32_t kind; // Created 1, Reparented 2, Destroyed 3, Restored 4.
};

// Private first-party only. Single coordinator, one launch attempt.
// Stop or destroy between calls. No platform clock or renderer access.
class SessionBridge {
public:
	SessionBridge() noexcept = default;
	~SessionBridge() noexcept;
	SessionBridge(const SessionBridge &) = delete;
	SessionBridge &operator=(const SessionBridge &) = delete;

	// Without an explicit C++23 selection this consumes the attempt with NoSelection.
	[[nodiscard]] Status start_selected() noexcept;
	[[nodiscard]] Status start_structural_demo() noexcept;
	[[nodiscard]] Status begin_us(std::uint64_t raw) noexcept;
	[[nodiscard]] Status outer_update_us(std::uint64_t raw) noexcept;
	[[nodiscard]] Status pause_solo_us(std::uint64_t raw) noexcept;
	[[nodiscard]] Status resume_solo_us(std::uint64_t raw) noexcept;

	// NoSample still supplies live counters. Redraws never call outer_update_us.
	[[nodiscard]] Status observe(Info &out) const noexcept;
	// Disjoint caller-owned arrays, capacities in elements. Failure writes neither.
	[[nodiscard]] Status copy_latest(Key expected, RecordRow *rows, std::uint64_t row_capacity,
			EventRow *events, std::uint64_t event_capacity) const noexcept;
	void stop() noexcept;

private:
	friend class SelectionLaunch;
	struct Impl;
	Impl *impl = nullptr;
	bool attempted = false;
	bool busy = false;
	template <typename Operation>
	Status dispatch(Operation operation) noexcept;
};

} // namespace egp::bridge
