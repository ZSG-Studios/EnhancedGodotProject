#include "runtime_timers.h"

#include "standalone.h"

#include <limits>
#include <type_traits>

namespace egp {
namespace {

using Count = FixedStep::Count;
constexpr Count maximum = (std::numeric_limits<Count>::max)();

bool reachable(Count remaining, Count duration, Count steps) {
	return remaining && 1 + (remaining - 1) / duration <= steps;
}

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
	std::optional<std::size_t> max_changes;
	std::size_t unread = 0;
	std::vector<StepChange> changes;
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

std::optional<RuntimeTimers> RuntimeTimers::attach_bounded_with_history(Standalone &session,
		std::size_t capacity, std::size_t max_changes) {
	return attach_impl(session, capacity, max_changes);
}

std::optional<RuntimeTimers> RuntimeTimers::attach_impl(Standalone &session, std::optional<std::size_t> capacity,
		std::optional<std::size_t> max_changes) {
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
		if (max_changes && *max_changes > std::vector<StepChange>{}.max_size()) {
			return std::nullopt;
		}
		auto owner = std::make_unique<Completion>();
		owner->state->limit = capacity;
		owner->state->max_changes = max_changes;
		if (!owner->bind(*runtime.world(), *runtime.clock())) {
			return std::nullopt;
		}
		RuntimeTimers result(*owner);
		runtime.completion = std::move(owner);
		runtime.timer->require_clean_terminal = true;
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

std::optional<TimedReceiver> RuntimeTimers::restore_bounded_with_history(TypeRegistry &registry,
		const TimerCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
		std::vector<TickSystem> systems, std::size_t capacity, std::size_t max_changes, std::optional<TagPolicy> policy) {
	return restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), capacity, max_changes);
}

std::optional<TimedReceiver> RuntimeTimers::restore_impl(TypeRegistry &registry, const TimerCheckpoint &saved,
		std::unique_ptr<FixedStep> &clock, std::size_t workers, std::vector<TickSystem> systems,
		std::optional<TagPolicy> policy, std::optional<std::size_t> capacity,
		std::optional<std::size_t> max_changes) {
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
		const auto &changes = saved.image->changes;
		if (max_changes && (*max_changes > changes.max_size() || changes.size() > *max_changes)) {
			return std::nullopt;
		}
		std::optional<Count> room;
		if (!changes.empty()) {
			const auto now = step_history_time(saved.timers(), changes);
			if (!now) {
				return std::nullopt;
			}
			room = maximum - *now;
			for (const auto &row : saved.timers().pending) {
				if (!reachable(row.remaining, clock->duration(), *room / clock->duration())) {
					return std::nullopt;
				}
			}
		}
		auto owner = std::make_unique<Completion>(saved.timers());
		owner->state->changes = changes;
		owner->state->limit = capacity;
		owner->state->max_changes = max_changes;
		RuntimeTimers result(*owner);
		auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
				std::move(systems), std::move(policy), std::move(owner));
		if (!runtime) {
			return std::nullopt;
		}
		// Only the successful owner transfer permits changing admission state.
		runtime->timer->elapsed_room = room;
		runtime->timer->require_clean_terminal = true;
		return TimedReceiver{ std::move(runtime), std::move(result) };
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		return std::nullopt;
	}
#endif
}

bool RuntimeTimers::change_step(Standalone &session, Count next) const {
	auto &runtime = session.runtime;
	using Dispatch = WorldRuntime::DispatchState;
	return runtime.running() && (runtime.dispatch == Dispatch::Ready || runtime.dispatch == Dispatch::Started) &&
			!runtime.physics && !runtime.behavior &&
			change_step_impl(runtime.completion.get(), runtime.world(), *runtime.timer, next);
}

bool RuntimeTimers::change_step(RestoredRuntime &runtime, Count next) const {
	using Dispatch = RestoredRuntime::DispatchState;
	return runtime.running() && (runtime.dispatch == Dispatch::Ready || runtime.dispatch == Dispatch::Started) &&
			!runtime.physics && !runtime.behavior &&
			change_step_impl(runtime.completion.get(), runtime.world(), *runtime.timer, next);
}

bool RuntimeTimers::change_step_impl(const RuntimeCompletion *slot, const World *world, FixedStep &clock, Count next) const {
	const auto state = view.lock();
	if (!state || !next || next == clock.duration() || !state->can_capture(slot, world, &clock)) {
		return false;
	}
	if (state->max_changes && state->changes.size() >= *state->max_changes) {
		return false;
	}
	const auto &queue = *state->queue;
	const Count tick = clock.completed();
	if (!queue.at_boundary() || queue.tick != tick || tick == maximum) {
		return false;
	}

	// At a clean boundary every admitted unit has been completed. Before
	// the first change all completed intervals had the original duration.
	if (!clock.elapsed_room && tick > maximum / clock.duration()) {
		return false;
	}
	const Count now = clock.elapsed_room ? maximum - *clock.elapsed_room : tick * clock.duration();
	const Count steps = (maximum - now) / next;
	if (!steps) {
		return false;
	}
	for (const auto &entry : queue.entries) {
		if (!queue.live(entry) || !reachable(entry.timer.remaining, next, steps) ||
				!reachable(entry.timer.remaining, next, maximum - tick)) {
			return false;
		}
	}

#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		state->changes.push_back({ tick, now, clock.duration(), next });
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		return false;
	}
#endif
	// No replacement or rebinding. Restored graph jobs retain this address.
	clock.elapsed_room = maximum - now;
	clock.step = next;
	return true;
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
	// Deadlines start at the completed tick, even when further elapsed
	// time has already been admitted as whole debt or a fraction.
	if (!state->changes.empty()) {
		const auto &anchor = state->changes.back();
		const Count horizon = (maximum - anchor.simulated) / anchor.after;
		const Count used = state->last - anchor.tick;
		if (used > horizon || delay_ticks > horizon - used) {
			return 0;
		}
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

SwitchResult RuntimeTimers::consume_switch(Standalone &session, const TimerSwitch &request) const {
	auto &runtime = session.runtime;
	if (!runtime.running() || runtime.dispatch != WorldRuntime::DispatchState::Started) {
		return SwitchResult::Rejected;
	}
	return consume_switch_impl(runtime.completion.get(), *runtime.world(), *runtime.clock(),
			*runtime.registry(), *runtime.store, request);
}

SwitchResult RuntimeTimers::consume_switch(RestoredRuntime &runtime, const TimerSwitch &request) const {
	if (!runtime.running() || runtime.dispatch != RestoredRuntime::DispatchState::Started) {
		return SwitchResult::Rejected;
	}
	return consume_switch_impl(runtime.completion.get(), runtime.scene.world(), runtime.clock(),
			runtime.scene.types(), runtime.scene.components(), request);
}

SwitchResult RuntimeTimers::consume_switch_impl(const RuntimeCompletion *slot, const World &world, const FixedStep &clock,
		const TypeRegistry &types, ComponentStore &store, const TimerSwitch &request) const {
	const auto state = view.lock();
	if (!state || !slot || state->slot != slot || state->world != &world || state->clock != &clock ||
			state->due != deliveries || !state->at_barrier() || !clean(clock) ||
			!state->queue->at_boundary() || state->queue->tick != state->last) {
		return SwitchResult::Rejected;
	}

	// Only bounded receivers account for unread events against capacity.
	if (state->due->size() != 1 || state->unread != (state->limit ? 1u : 0u)) {
		return SwitchResult::Rejected;
	}
	const auto &batch = state->due->front();
	if (!batch.tick || batch.tick != state->last || batch.tick != request.expected.tick ||
			batch.events.size() != 1 || batch.events.front() != request.expected.event) {
		return SwitchResult::Rejected;
	}
	const auto &event = batch.events.front();
	if (!world.alive(request.owner) || world.find(event.owner) != request.owner ||
			!world.alive(request.target) || world.find(event.target) != request.target) {
		return SwitchResult::Rejected;
	}

	const auto id = request.type.id;
	const auto *type = types.find(id);
	const ComponentValue value{ request.scalar };
	if (!types.frozen() || !type || *type != request.type || type->kind != ValueKind::StableId ||
			!store.accepts(id, value) || store.find(request.target, id) != value ||
			store.activation(request.target, id) != request.before) {
		return SwitchResult::Rejected;
	}

	// Acknowledge in place. Copying deliveries after the write could allocate.
	const auto result = store.set_enabled(request.target, id, request.enabled);
	if (result != SwitchResult::Rejected) {
		state->due->clear();
		state->unread = 0;
	}
	return result;
}

bool RuntimeTimers::claim_single(const RestoredRuntime &runtime, const TimerDelivery &expected,
		std::optional<TimerDelivery> &out) const noexcept {
	if (out || !runtime.running() || runtime.dispatch != RestoredRuntime::DispatchState::Started ||
			!runtime.timer || !runtime.completion) {
		return false;
	}
	const auto state = view.lock();
	const auto &clock = runtime.clock();
	if (!state || state->slot != runtime.completion.get() || state->world != runtime.world() ||
			state->clock != &clock || !deliveries || state->due != deliveries || state->limit != 1 ||
			!state->at_barrier() || !clean(clock) || !state->last || state->last > expected.tick) {
		return false;
	}
	const auto &queue = *state->queue;
	if (&queue.world != state->world || &queue.clock != &clock || !queue.at_boundary() || queue.tick != state->last) {
		return false;
	}

	// Silence is valid only while the same live timer is still due on the expected tick.
	if (state->last < expected.tick) {
		if (state->unread || !deliveries->empty() || queue.pending_count() != 1) {
			return false;
		}
		const auto &entry = queue.entries.front();
		const auto remaining = entry.timer.remaining;
		return queue.live(entry) && entry.timer.event == expected.event && remaining &&
				1 + (remaining - 1) / clock.duration() == expected.tick - state->last;
	}

	if (queue.pending_count() || state->unread != 1 || deliveries->size() != 1) {
		return false;
	}
	const auto &batch = deliveries->front();
	if (batch.tick != state->last || batch.events.size() != 1) {
		return false;
	}
	const TimerDelivery observed{ batch.tick, batch.events.front() };
	if (observed != expected) {
		return false;
	}
	// Publish the observed value before releasing the sole queue credit.
	static_assert(std::is_nothrow_copy_constructible_v<TimerDelivery>);
	out.emplace(observed);
	deliveries->clear();
	state->unread = 0;
	return true;
}

bool RuntimeTimers::can_continue(const RestoredRuntime &runtime) const noexcept {
	if (!runtime.running() || runtime.dispatch != RestoredRuntime::DispatchState::Started ||
			!runtime.timer || !runtime.completion) {
		return false;
	}
	const auto state = view.lock();
	const auto &clock = runtime.clock();
	if (!state || !deliveries || state->due != deliveries || state->unread ||
			!state->can_capture(runtime.completion.get(), runtime.world(), &clock)) {
		return false;
	}
	const auto &queue = *state->queue;
	if (&queue.world != state->world || &queue.clock != &clock || !queue.at_boundary() ||
			queue.tick != state->last || queue.pending_count()) {
		return false;
	}

	// Only rate-changing clocks have a separate elapsed-time horizon.
	return clock.completed() < maximum && (!clock.elapsed_room || *clock.elapsed_room >= clock.duration());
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
	return TimerCheckpoint(std::move(*world), std::move(*timers), state->changes);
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
	return TimerCheckpoint(std::move(*world), std::move(*timers), state->changes);
}

} // namespace egp
