#pragma once

#include "standalone.h"

#include <cstdint>
#include <memory>
#include <optional>
#include <vector>

namespace egp {

// A retained completed tick. The journal is the complete World event history
// at this barrier. Repeated reads never consume events or advance the clock.
struct SessionSample {
	std::uint64_t update_id;
	std::uint64_t epoch;
	StandaloneOutcome outcome;
	Snapshot records;
	std::vector<Event> events;
};

using SessionBatch = std::vector<std::shared_ptr<const SessionSample>>;

// Single coordinator, one launch attempt. Stop and destroy between calls only.
// The host assigns one positive ordinal per update, independent of redraws.
class SessionPump {
public:
	SessionPump() = default;
	~SessionPump();
	SessionPump(const SessionPump &) = delete;
	SessionPump &operator=(const SessionPump &) = delete;

	// Sampling at batch end requires exactly one tick of capacity.
	[[nodiscard]] bool start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	[[nodiscard]] bool start_cooked(const documents::CookedScene &product, RuntimeConfig config);

	// Opt in before the first update. Capacity bounds samples per call, not bytes.
	[[nodiscard]] bool start_batch(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config);
	[[nodiscard]] bool start_cooked_batch(const documents::CookedScene &product, RuntimeConfig config);
	// Null before success or after close. An empty successful batch preserves latest().
	std::shared_ptr<const SessionBatch> latest_batch() const { return batch; }

	// Consume an admitted ordinal even if elapsed accounting rejects it.
	// A fresh zero-elapsed update may drain debt. Never retry an earlier ID.
	[[nodiscard]] bool pump(std::uint64_t update_id, FixedStep::Count elapsed);
	bool running() const { return state == State::Running; }
	std::uint64_t last_update() const { return last; }
	std::optional<StandaloneOutcome> outcome() const;
	// Empty until the first completion and after stop. A retained copy survives both
	// later updates and shutdown. Its counters describe the publication tick.
	std::shared_ptr<const SessionSample> latest() const { return sample; }
	void stop() noexcept;

private:
	friend class SessionBatchTimers;
	enum class State { Ready, Busy, Running, Closed };
	template <typename Launch>
	bool start_once(FixedStep::Count capacity, Launch launch, bool batched = false);
	bool advance_batch(FixedStep::Count elapsed);
	void close() noexcept;

	State state = State::Ready;
	std::uint64_t last = 0;
	std::shared_ptr<const SessionSample> sample;
	FixedStep::Count batch_limit = 0;
	std::shared_ptr<const SessionBatch> batch;
	Standalone session;
};

} // namespace egp
