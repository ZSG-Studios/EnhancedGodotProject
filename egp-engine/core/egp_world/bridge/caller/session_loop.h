#pragma once

#include "session_bridge.h"

#include <cstdint>
#include <memory>
#include <utility>

namespace egp::bridge {

// C++17 coordinator thread only. Allocate the facade here on the caller
// side and let the C++23 selector start it by reference before attachment.
// No other caller may drive it once attached.
class SessionLoop final {
public:
	SessionLoop() noexcept = default;
	~SessionLoop() noexcept { stop(); }
	SessionLoop(const SessionLoop &) = delete;
	SessionLoop &operator=(const SessionLoop &) = delete;

	// Transfer only after begin_us confirms a live launch with no prior origin.
	// Refusal leaves the caller's owner intact. A stopped loop cannot rebind.
	[[nodiscard]] Status attach(std::unique_ptr<SessionBridge> &started, std::uint64_t origin_us) noexcept {
		if (closed || owner || !started) {
			return Status::Refused;
		}
		const auto status = started->begin_us(origin_us);
		if (status == Status::Ok) {
			owner = std::move(started);
		}
		return status;
	}

	// Exactly one call from the normal outer pass after events, even if no
	// draw is planned. Equal raw microseconds may drain existing tick debt.
	[[nodiscard]] Status outer_update_us(std::uint64_t raw) noexcept {
		if (!owner) {
			return Status::Closed;
		}
		if (updating) {
			return Status::Refused;
		}
		updating = true;
		const auto status = owner->outer_update_us(raw);
		updating = false;
		if (status == Status::Failed || status == Status::Closed) {
			stop();
		}
		return status;
	}

	[[nodiscard]] Status pause_solo_us(std::uint64_t raw) noexcept {
		return owner ? owner->pause_solo_us(raw) : Status::Closed;
	}

	[[nodiscard]] Status resume_solo_us(std::uint64_t raw) noexcept {
		return owner ? owner->resume_solo_us(raw) : Status::Closed;
	}

	[[nodiscard]] Status observe(Info &out) const noexcept {
		if (!owner) {
			out = {};
			return Status::Closed;
		}
		return owner->observe(out);
	}

	// Use the publication key from observe, never the live update ordinal.
	// Copy into disjoint caller-owned staging arrays. Publish only on Ok.
	// The bridge retains the immutable sample and checks both capacities.
	[[nodiscard]] Status redraw(Key key, RecordRow *rows, std::uint64_t row_capacity,
			EventRow *events, std::uint64_t event_capacity) const noexcept {
		return owner ? owner->copy_latest(key, rows, row_capacity, events, event_capacity) : Status::Closed;
	}

	// Stop and destroy between calls only. The facade destructor stops its host.
	void stop() noexcept {
		if (updating || closed) {
			return;
		}
		closed = true;
		owner.reset();
	}

private:
	std::unique_ptr<SessionBridge> owner;
	bool updating = false;
	bool closed = false;
};

} // namespace egp::bridge
