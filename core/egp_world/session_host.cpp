#include "session_host.h"

#include <limits>
#include <utility>

namespace egp {

bool SessionHost::start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config, FixedStep::Count baseline) {
	if (!session.start(draft, root, std::move(config))) {
		return false;
	}
	previous = baseline;
	return true;
}

bool SessionHost::start_cooked(const documents::CookedScene &product, RuntimeConfig config, FixedStep::Count baseline) {
	if (!session.start_cooked(product, std::move(config))) {
		return false;
	}
	previous = baseline;
	return true;
}

bool SessionHost::outer_update(FixedStep::Count now) {
	// SessionPump leaves Running before any launch, tick or stop callback.
	// Its admitted ordinal is the sole counter, recorded before dispatch.
	if (!session.running() || now < previous) {
		return false;
	}
	const auto last = session.last_update();
	if (last == (std::numeric_limits<std::uint64_t>::max)()) {
		return false;
	}
	const auto next = last + 1;
	const auto elapsed = now - previous;
	previous = now;
	return session.pump(next, elapsed);
}

bool SessionHost::start_cooked_batch(const documents::CookedScene &product, RuntimeConfig config, FixedStep::Count baseline) {
	if (!session.start_cooked_batch(product, std::move(config))) {
		return false;
	}
	previous = baseline;
	return true;
}

bool SessionHost::start_batch(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config, FixedStep::Count baseline) {
	if (!session.start_batch(draft, root, std::move(config))) {
		return false;
	}
	previous = baseline;
	return true;
}

} // namespace egp
