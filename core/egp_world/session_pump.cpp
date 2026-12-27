#include "session_pump.h"

#include <utility>

namespace egp {

SessionPump::~SessionPump() {
	stop();
}

void SessionPump::close() noexcept {
	state = State::Closed;
	batch.reset();
	sample.reset();
	session.stop();
}

void SessionPump::stop() noexcept {
	if (state == State::Ready || state == State::Running) {
		close();
	}
}

template <typename Launch>
bool SessionPump::start_once(FixedStep::Count capacity, Launch launch, bool batched) {
	if (state != State::Ready) {
		return false;
	}
	state = State::Busy;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		const bool allowed = batched ? capacity > 0 && capacity <= SessionBatch{}.max_size() : capacity == 1;
		if (allowed && launch()) {
			batch_limit = batched ? capacity : 0;
			state = State::Running;
			return true;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Release any services acquired before startup failed.
	}
#endif
	close();
	return false;
}

bool SessionPump::start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	return start_once(config.max_ticks_per_batch, [&] { return session.start(draft, root, std::move(config)); });
}

bool SessionPump::start_cooked(const documents::CookedScene &product, RuntimeConfig config) {
	return start_once(config.max_ticks_per_batch, [&] { return session.start_cooked(product, std::move(config)); });
}

bool SessionPump::start_batch(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	return start_once(config.max_ticks_per_batch, [&] { return session.start(draft, root, std::move(config)); }, true);
}

bool SessionPump::start_cooked_batch(const documents::CookedScene &product, RuntimeConfig config) {
	return start_once(config.max_ticks_per_batch, [&] { return session.start_cooked(product, std::move(config)); }, true);
}

std::optional<StandaloneOutcome> SessionPump::outcome() const {
	return running() ? session.outcome() : std::nullopt;
}

bool SessionPump::pump(std::uint64_t update_id, FixedStep::Count elapsed) {
	if (state != State::Running || update_id <= last) {
		return false;
	}
	state = State::Busy;
	last = update_id;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (batch_limit) {
			return advance_batch(elapsed);
		}
		if (!session.advance(elapsed)) {
			if (session.running()) {
				// FixedStep refused elapsed before dispatch. The previous sample is valid.
				state = State::Running;
			} else {
				close();
			}
			return false;
		}

		const auto current = session.outcome();
		const auto *world = session.world();
		const auto previous = sample ? sample->outcome.completed : 0;
		if (!current || !world || current->completed < previous || current->completed - previous > 1) {
			close();
			return false;
		}
		if (current->completed != previous) {
			sample = std::make_shared<const SessionSample>(SessionSample{
				update_id, world->epoch(), *current, world->snapshot(), world->events() });
		}
		state = State::Running;
		return true;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// A tick may already have committed. Do not repeat it or expose a stale sample.
		close();
		return false;
	}
#endif
}

// Called only from pump's admitted, exception-guarded update.
bool SessionPump::advance_batch(FixedStep::Count elapsed) {
	struct Collector final : CompletedTickSink {
		const std::uint64_t id;
		const FixedStep::Count limit;
		FixedStep::Count previous;
		SessionBatch pending;

		Collector(std::uint64_t update, FixedStep::Count capacity, FixedStep::Count completed) :
				id(update), limit(capacity), previous(completed) {}

		bool observe(const World &world, const FixedStep &clock, FixedStep::Count tick) override {
			if (pending.size() >= limit || tick <= previous || tick - previous != 1 ||
					clock.begun() != tick || clock.completed() != tick) {
				return false;
			}
			const StandaloneOutcome result{ clock.scheduled(), tick, clock.outstanding(),
				clock.remainder(), world.state_hash() };
			pending.push_back(std::make_shared<const SessionSample>(SessionSample{
				id, world.epoch(), result, world.snapshot(), world.events() }));
			previous = tick;
			return true;
		}
	};

	Collector collector(last, batch_limit, sample ? sample->outcome.completed : 0);
	if (!session.advance_observed(elapsed, collector)) {
		if (session.running()) {
			state = State::Running;
		} else {
			close();
		}
		return false;
	}
	const auto current = session.outcome();
	if (!current || current->completed != collector.previous) {
		close();
		return false;
	}
	// Publish only after the entire call succeeds, never an incomplete prefix.
	batch = std::make_shared<const SessionBatch>(std::move(collector.pending));
	if (!batch->empty()) {
		sample = batch->back();
	}
	state = State::Running;
	return true;
}

} // namespace egp
