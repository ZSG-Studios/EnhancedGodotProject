#include "world_runtime.h"

#include "physics_participant.h"

#include <utility>

namespace egp {

WorldRuntime::WorldRuntime() :
		services({
				{ "schema", {}, [this] { return initialize_schema(); }, [this] { schema.reset(); } },
				{ "world", { "schema" }, [this] { return initialize_world(); }, [this] { scene.reset(); } },
				{ "components", { "world", "schema" }, [this] { return initialize_components(); }, [this] { store.reset(); } },
				{ "tags", { "components" }, [this] { return initialize_tags(); }, [this] { tags.reset(); } },
				{ "graph", { "tags", "schema" }, [this] { return initialize_graph(); }, [this] { graph.reset(); } },
				{ "clock", { "graph" }, [this] { return initialize_clock(); }, [this] { timer.reset(); } },
				{ "scheduler", { "clock" }, [this] { return initialize_scheduler(); }, [this] {
					pool.reset();
					physics.reset();
					behavior.reset();
					completion.reset();
				} },
		}) {}

WorldRuntime::~WorldRuntime() = default;

void WorldRuntime::stop() noexcept {
	// Never destroy a participant while its callback is on the stack.
	if (dispatch == DispatchState::Callback || dispatch == DispatchState::StopRequested) {
		dispatch = DispatchState::StopRequested;
		return;
	}
	services.stop();
}

bool WorldRuntime::start(RuntimeConfig config) {
	return start_impl({ std::move(config), std::nullopt });
}

bool WorldRuntime::start_bound(RuntimeConfig config, terrain::GeneratorBinding binding) {
	return start_impl({ std::move(config), std::move(binding) });
}

bool WorldRuntime::start_impl(Startup startup) {
	if (services.state() != Lifecycle::State::Ready) {
		return false;
	}
	pending.emplace(std::move(startup));
	const bool started = services.start();
	pending.reset();
	return started;
}

// Each initializer owns its candidate until validation succeeds. Lifecycle
// unwinds only previously published providers if an initializer fails.
bool WorldRuntime::initialize_schema() {
	auto candidate = std::make_unique<TypeRegistry>();
	for (auto &type : pending->config.types) {
		if (candidate->register_type(std::move(type)) != RegistrationResult::Added) {
			return false;
		}
	}
	if (!candidate->freeze()) {
		return false;
	}
	schema = std::move(candidate);
	return true;
}

bool WorldRuntime::initialize_world() {
	auto candidate = pending->binding ? std::make_unique<World>(*pending->binding) : std::make_unique<World>();
	if (!candidate->epoch() || !candidate->spawn_batch(pending->config.scene)) {
		return false;
	}
	scene = std::move(candidate);
	return true;
}

bool WorldRuntime::initialize_components() {
	auto candidate = std::make_unique<ComponentStore>(*scene, *schema);
	for (const auto &row : pending->config.components) {
		if (!candidate->insert(scene->find(row.owner), row.type, row.value, row.activation)) {
			return false;
		}
	}
	store = std::move(candidate);
	return true;
}

bool WorldRuntime::initialize_tags() {
	if (!pending->config.tags) {
		return true;
	}
	const auto &config = *pending->config.tags;
	if (config.seeds.size() > config.policy.capacity) {
		return false;
	}
	auto candidate = TagState::create(*scene, *schema, config.policy.declarations, config.policy.capacity);
	if (!candidate) {
		return false;
	}
	auto &members = candidate->store();
	for (const auto &seed : config.seeds) {
		const Handle owner = scene->find(seed.owner);
		// add() is idempotent for live operations, but each seed must be unique.
		if (members.contains(owner, seed.tag) || !members.add(owner, seed.tag)) {
			return false;
		}
	}
	tags = std::move(candidate);
	return true;
}

bool WorldRuntime::initialize_graph() {
	auto candidate = std::make_unique<SystemGraph>(*schema, std::move(pending->config.systems));
	if (candidate->status() != GraphStatus::Ready) {
		return false;
	}
	graph = std::move(candidate);
	return true;
}

bool WorldRuntime::initialize_clock() {
	auto candidate = std::make_unique<FixedStep>(pending->config.duration, pending->config.max_ticks_per_batch);
	if (!candidate->valid()) {
		return false;
	}
	timer = std::move(candidate);
	return true;
}

bool WorldRuntime::initialize_scheduler() {
	auto candidate = std::make_unique<Scheduler>(pending->config.workers);
	// A partial pool can have started workers but already be stopped.
	if (!pending->config.workers || candidate->started() != pending->config.workers || candidate->joined() != 0) {
		return false;
	}
	pool = std::move(candidate);
	return true;
}

bool WorldRuntime::attach_physics(std::unique_ptr<PhysicsParticipant> participant) {
	if (!participant || !running() || physics || dispatch != DispatchState::Ready || timer->begun() != timer->completed()) {
		return false;
	}
	physics = std::move(participant);
	dispatch = DispatchState::Callback;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (physics->bind(*scene, *timer) && dispatch != DispatchState::StopRequested) {
			dispatch = DispatchState::Ready;
			return true;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// A partially bound participant cannot be retried.
	}
#endif
	services.stop();
	return false;
}

bool WorldRuntime::attach_behavior(std::unique_ptr<BehaviorBatch> batch) {
	if (!batch || !running() || behavior || dispatch != DispatchState::Ready || timer->begun() != timer->completed()) {
		return false;
	}
	behavior = std::move(batch);
	return true;
}

bool WorldRuntime::advance(FixedStep::Count elapsed) {
	return advance_impl(elapsed, nullptr);
}

bool WorldRuntime::advance_observed(FixedStep::Count elapsed, CompletedTickSink &sink) {
	return advance_impl(elapsed, &sink);
}

bool WorldRuntime::advance_impl(FixedStep::Count elapsed, CompletedTickSink *sink) {
	if (!running() || (dispatch != DispatchState::Ready && dispatch != DispatchState::Started)) {
		return false;
	}
	dispatch = DispatchState::Started;
	if (!timer->advance(elapsed)) {
		return false;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		const auto epoch = completion ? scene->epoch() : 0;
		while (const auto tick = timer->begin_tick()) {
			if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) {
				stop();
				return false;
			}
			// A restored owner can have the same stable ID and a new epoch.
			store->prune_stale();
			if (tags) {
				tags->store().prune_stale();
			}
			if (physics) {
				dispatch = DispatchState::Callback;
				if (!physics->commit(*scene, tick) || dispatch == DispatchState::StopRequested) {
					services.stop();
					return false;
				}
				dispatch = DispatchState::Started;
			}
			if (behavior) {
				dispatch = DispatchState::Callback;
				if (!behavior->tick() || dispatch == DispatchState::StopRequested) {
					services.stop();
					return false;
				}
				dispatch = DispatchState::Started;
			}
			if (!timer->complete_tick(tick)) {
				stop();
				return false;
			}
			if (completion) {
				dispatch = DispatchState::Callback;
				if (!completion->completed(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
					services.stop();
					return false;
				}
				dispatch = DispatchState::Started;
			}
			if (sink) {
				dispatch = DispatchState::Callback;
				if (!sink->observe(*scene, *timer, tick) || dispatch == DispatchState::StopRequested) {
					services.stop();
					return false;
				}
				dispatch = DispatchState::Started;
			}
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		services.stop();
		return false;
	}
#endif
	return true;
}

} // namespace egp
