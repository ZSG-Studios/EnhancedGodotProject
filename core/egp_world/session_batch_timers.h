#pragma once

#include "runtime_timers.h"
#include "session_pump.h"

namespace egp {

// Optional timer link. Keep the session private and use aliases only between updates.
class SessionBatchTimers final {
public:
	[[nodiscard]] static std::optional<RuntimeTimers> attach_bounded(SessionPump &pump, std::size_t capacity) {
		if (!pump.running() || !pump.batch_limit || pump.last != 0) {
			return std::nullopt;
		}
		return RuntimeTimers::attach_bounded(pump.session, capacity);
	}
};

} // namespace egp
