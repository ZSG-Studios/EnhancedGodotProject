#include "runtime_timers.h"

#include "standalone.h"

namespace egp {
namespace {

bool clean(const FixedStep &clock) {
	return clock.valid() && !clock.paused() && clock.begun() == clock.completed() &&
			!clock.outstanding() && !clock.remainder();
}

} // namespace

struct RuntimeTimers::Batch {
	FixedStep::Count tick;
	std::vector<TimerEvent> events;
};

bool RuntimeTimers::valid_capacity(std::size_t capacity) {
	return capacity && capacity <= std::vector<TimerQueue::Entry>{}.max_size() &&
			capacity <= std::vector<PendingTimer>{}.max_size() && capacity <= std::vector<Batch>{}.max_size() &&
			capacity <= std::vector<TimerEvent>{}.max_size() && capacity <= std::vector<TimerDelivery>{}.max_size();
}

struct RuntimeTimers::State {
	std::optional<std::size_t> limit;
	std::size_t unread = 0;
	const RuntimeCompletion *slot = nullptr;
	const World *world = nullptr;
	const FixedStep *clock = nullptr;
	FixedStep::Count last = 0;
	std::unique_ptr<TimerQueue> queue;
	std::shared_ptr<std::vector<Batch>> due = std::make_shared<std::vector<Batch>>();

	bool at_barrier() const {
		return queue && clock->begun() == last && clock->completed() == last;
	}

	bool can_capture(const RuntimeCompletion *owner, const World *scene, const FixedStep *timer) const {
		return slot == owner && world == scene && clock == timer && at_barrier() && clean(*clock) && due->empty();
	}
};

class RuntimeTimers::Completion final : public RuntimeCompletion {
public:
	std::shared_ptr<State> state = std::make_shared<State>();

	Completion() = default;
	explicit Completion(const TimerSnapshot &saved) : initial(saved) {}

	bool bind(const World &world, const FixedStep &clock) override {
		if (state->queue || !world.epoch() || !clean(clock)) {
			return false;
		}
		if (initial) {
			if (initial->tick != clock.completed() || initial->duration != clock.duration()) {
				return false;
			}
			state->queue = TimerQueue::restore(world, clock, *initial);
			if (!state->queue || state->queue->capture() != initial) {
				return false;
			}
			initial.reset();
		} else {
			state->queue = std::make_unique<TimerQueue>(world, clock);
		}
		state->slot = this;
		state->world = &world;
		state->clock = &clock;
		state->last = clock.completed();
		return true;
	}

	bool completed(const World &world, const FixedStep &clock, FixedStep::Count tick) override {
		if (state->world != &world || state->clock != &clock || !tick || tick - 1 != state->last ||
				clock.begun() != tick || clock.completed() != tick) {
			return false;
		}
		// Reserve the output node before polling consumes the queue. Moving
		// the returned vector cannot allocate or overwrite an earlier tick.
		auto &due = *state->due;
		// At full unread capacity no timer is pending. Still poll so the
		// queue advances its tick, without reserving an impossible extra batch.
		const auto ceiling = state->limit.value_or(due.max_size());
		if (!state->limit || state->queue->pending_count()) {
			if (due.size() >= ceiling) {
				return false;
			}
			if (due.size() == due.capacity()) {
				const auto growth = due.size() / 2 + 1;
				due.reserve(growth > ceiling - due.size() ? ceiling : due.size() + growth);
			}
		}
		auto events = state->queue->poll();
		if (!events) {
			return false;
		}
		if (!events->empty()) {
			// Each event consumes a previously reserved pending credit.
			if (state->limit) {
				state->unread += events->size();
			}
			due.push_back({ tick, std::move(*events) });
		}
		state->last = tick;
		return true;
	}

private:
	std::optional<TimerSnapshot> initial;
};

RuntimeTimers::RuntimeTimers(const Completion &owner) :
		view(owner.state), deliveries(owner.state->due) {}

std::optional<RuntimeTimers> RuntimeTimers::attach(Standalone &session) {
	return attach_impl(session, std::nullopt);
}

std::optional<RuntimeTimers> RuntimeTimers::attach_bounded(Standalone &session, std::size_t capacity) {
	return attach_impl(session, capacity);
}

std::optional<RuntimeTimers> RuntimeTimers::attach_impl(Standalone &session, std::optional<std::size_t> capacity) {
	auto &runtime = session.runtime;
	if (!runtime.running() || runtime.dispatch != WorldRuntime::DispatchState::Ready || runtime.completion) {
		return std::nullopt;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (capacity && !valid_capacity(*capacity)) {
			return std::nullopt;
		}
		auto owner = std::make_unique<Completion>();
		owner->state->limit = capacity;
		if (!owner->bind(*runtime.world(), *runtime.clock())) {
			return std::nullopt;
		}
		RuntimeTimers result(*owner);
		runtime.completion = std::move(owner);
		return result;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		return std::nullopt;
	}
#endif
}

std::optional<TimedReceiver> RuntimeTimers::restore(TypeRegistry &registry, const TimerCheckpoint &saved,
		std::unique_ptr<FixedStep> &clock, std::size_t workers, std::vector<TickSystem> systems,
		std::optional<TagPolicy> policy) {
	return restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), std::nullopt);
}

std::optional<TimedReceiver> RuntimeTimers::restore_bounded(TypeRegistry &registry, const TimerCheckpoint &saved,
		std::unique_ptr<FixedStep> &clock, std::size_t workers, std::vector<TickSystem> systems,
		std::size_t capacity, std::optional<TagPolicy> policy) {
	return restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), capacity);
}

std::optional<TimedReceiver> RuntimeTimers::restore_impl(TypeRegistry &registry, const TimerCheckpoint &saved,
		std::unique_ptr<FixedStep> &clock, std::size_t workers, std::vector<TickSystem> systems,
		std::optional<TagPolicy> policy, std::optional<std::size_t> capacity) {
	if (!clock || !clean(*clock) || saved.world().tick != saved.timers().tick ||
			clock->completed() != saved.world().tick || clock->duration() != saved.timers().duration) {
		return std::nullopt;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (capacity && (!valid_capacity(*capacity) || saved.timers().pending.size() > *capacity)) {
			return std::nullopt;
		}
		auto owner = std::make_unique<Completion>(saved.timers());
		owner->state->limit = capacity;
		RuntimeTimers result(*owner);
		auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
				std::move(systems), std::move(policy), std::move(owner));
		if (!runtime) {
			return std::nullopt;
		}
		return TimedReceiver{ std::move(runtime), std::move(result) };
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		return std::nullopt;
	}
#endif
}

TimerId RuntimeTimers::schedule(StableId owner, StableId target, std::uint32_t version,
		std::uint32_t cause, FixedStep::Count delay_ticks) const {
	const auto state = view.lock();
	if (!state || !state->at_barrier()) {
		return 0;
	}
	if (state->limit && (state->unread >= *state->limit ||
			state->queue->pending_count() >= *state->limit - state->unread)) {
		return 0;
	}
	return state->queue->schedule(owner, target, version, cause, delay_ticks);
}

bool RuntimeTimers::cancel(TimerId id) const {
	const auto state = view.lock();
	return state && state->at_barrier() && state->queue->cancel(id);
}

std::size_t RuntimeTimers::cancel_owner(StableId owner) const {
	const auto state = view.lock();
	return state && state->at_barrier() ? state->queue->cancel_owner(owner) : 0;
}

std::optional<std::vector<TimerDelivery>> RuntimeTimers::take_due() const {
	const auto state = view.lock();
	if (!deliveries || (state ? !state->at_barrier() : deliveries->empty())) {
		return std::nullopt;
	}
	std::vector<TimerDelivery> result;
	for (const auto &batch : *deliveries) {
		for (const auto &event : batch.events) {
			result.push_back({ batch.tick, event });
		}
	}
	deliveries->clear();
	if (state) {
		state->unread = 0;
	}
	return result;
}

std::optional<TimerCheckpoint> RuntimeTimers::capture(const Standalone &session) const {
	const auto state = view.lock();
	const auto &runtime = session.runtime;
	if (!state || !state->can_capture(runtime.completion.get(), runtime.world(), runtime.clock())) {
		return std::nullopt;
	}
	auto world = capture_runtime_checkpoint(runtime);
	auto timers = state->queue->capture();
	if (!world || !timers || world->tick != timers->tick) {
		return std::nullopt;
	}
	return TimerCheckpoint(std::move(*world), std::move(*timers));
}

std::optional<TimerCheckpoint> RuntimeTimers::capture(const RestoredRuntime &runtime) const {
	const auto state = view.lock();
	if (!state || !state->can_capture(runtime.completion.get(), runtime.world(), &runtime.clock())) {
		return std::nullopt;
	}
	auto world = runtime.capture();
	auto timers = state->queue->capture();
	if (!world || !timers || world->tick != timers->tick) {
		return std::nullopt;
	}
	return TimerCheckpoint(std::move(*world), std::move(*timers));
}

} // namespace egp
