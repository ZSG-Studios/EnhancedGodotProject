#include "runtime_restore.h"

#include <utility>

namespace egp {

std::unique_ptr<RestoredRuntime> RestoredRuntime::from_checkpoint(TypeRegistry &registry,
		const WorldCheckpoint &saved, FixedStep::Count duration, FixedStep::Count max_ticks_per_batch,
		std::size_t workers, std::vector<TickSystem> systems, std::optional<TagPolicy> policy) {
	auto clock = FixedStep::from_completed(duration, max_ticks_per_batch, saved.tick);
	return create(registry, saved, clock, workers, std::move(systems), std::move(policy));
}

std::unique_ptr<RestoredRuntime> RestoredRuntime::create(TypeRegistry &registry,
		const WorldCheckpoint &saved, std::unique_ptr<FixedStep> &clock,
		std::size_t workers, std::vector<TickSystem> systems, std::optional<TagPolicy> policy) {
	return create_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), nullptr);
}

std::unique_ptr<RestoredRuntime> RestoredRuntime::create_bound(TypeRegistry &registry,
		terrain::GeneratorBinding destination, const WorldCheckpoint &saved, std::unique_ptr<FixedStep> &clock,
		std::size_t workers, std::vector<TickSystem> systems, std::optional<TagPolicy> policy) {
	return create_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), nullptr, &destination);
}

std::unique_ptr<RestoredRuntime> RestoredRuntime::create_impl(TypeRegistry &registry,
		const WorldCheckpoint &saved, std::unique_ptr<FixedStep> &clock,
		std::size_t workers, std::vector<TickSystem> systems, std::optional<TagPolicy> policy,
		std::unique_ptr<RuntimeCompletion> participant, const terrain::GeneratorBinding *destination) {
	if (!registry.frozen() || !clock || !clock->valid() || clock->begun() != clock->completed() ||
			clock->completed() != saved.tick || !workers || systems.size() > SystemGraph::max_systems ||
			saved.tags.has_value() != policy.has_value()) {
		return nullptr;
	}

	if (saved.generator.has_value() != (destination != nullptr) ||
			(destination && *saved.generator != destination->identity())) {
		return nullptr;
	}

	std::unique_ptr<RestoredRuntime> runtime(
			destination ? new RestoredRuntime(registry, *destination) : new RestoredRuntime(registry));
	if (policy && !runtime->scene.configure_tags(policy->declarations, policy->capacity)) {
		return nullptr;
	}
	if (!runtime->scene.restore(saved, clock->completed())) {
		return nullptr;
	}

	// Keep the participant inside the private candidate even on a failed
	// bind. Its borrowed scene and the caller's clock both outlive cleanup.
	if (participant) {
		runtime->completion = std::move(participant);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		try {
#endif
			if (!runtime->completion->bind(runtime->scene.world(), *clock)) {
				return nullptr;
			}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		} catch (...) {
			return nullptr;
		}
#endif
	}

	std::vector<SystemDeclaration> declarations;
	declarations.reserve(systems.size());
	const FixedStep *source = clock.get();
	for (auto &system : systems) {
		if (!system.produce) {
			return nullptr;
		}
		// begin_tick precedes worker publication. No clock writes occur
		// until all stages have joined. Moving the owner keeps its address.
		auto produce = [source, callback = std::move(system.produce)](const Snapshot &view) {
			return callback(TickInput{ source->begun(), source->duration(), view });
		};
		declarations.push_back({
				{ system.phase, system.producer, std::move(produce) },
				std::move(system.reads),
				std::move(system.writes),
				std::move(system.after),
		});
	}
	runtime->graph = std::make_unique<SystemGraph>(registry, std::move(declarations));
	if (runtime->graph->status() != GraphStatus::Ready) {
		return nullptr;
	}
	runtime->pool = std::make_unique<Scheduler>(workers);
	if (runtime->pool->started() != workers || runtime->pool->joined() != 0) {
		return nullptr;
	}
	runtime->timer = std::move(clock);
	return runtime;
}

void RestoredRuntime::fail() {
	pool.reset();
	physics.reset();
	behavior.reset();
	completion.reset();
}

bool RestoredRuntime::attach_behavior(std::unique_ptr<BehaviorBatch> batch) {
	if (!batch || !running() || behavior || dispatch != DispatchState::Ready || timer->begun() != timer->completed()) {
		return false;
	}
	behavior = std::move(batch);
	return true;
}

bool RestoredRuntime::attach_physics(std::unique_ptr<PhysicsParticipant> participant) {
	if (!participant || !running() || physics || dispatch != DispatchState::Ready || timer->begun() != timer->completed()) {
		return false;
	}
	dispatch = DispatchState::Binding;
	physics = std::move(participant);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (physics->bind(scene.world(), *timer)) {
			dispatch = DispatchState::Ready;
			return true;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// A partially bound participant cannot be retried.
	}
#endif
	fail();
	return false;
}

std::optional<WorldCheckpoint> RestoredRuntime::capture() const {
	if (!running() || timer->begun() != timer->completed()) {
		return std::nullopt;
	}
	return scene.capture(timer->completed());
}

bool RestoredRuntime::advance(FixedStep::Count elapsed) {
	if (!running() || dispatch == DispatchState::Binding || dispatch == DispatchState::Completing) {
		return false;
	}
	dispatch = DispatchState::Started;
	if (!timer->advance(elapsed)) {
		return false;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		const auto epoch = completion ? scene.world().epoch() : 0;
		while (const auto tick = timer->begin_tick()) {
			if (!graph->run(scene.world(), *pool) || (completion && scene.world().epoch() != epoch)) {
				fail();
				return false;
			}
			scene.components().prune_stale();
			if (auto *tags = scene.tags()) {
				tags->prune_stale();
			}
			if (physics && !physics->commit(scene.world(), tick)) {
				fail();
				return false;
			}
			if (behavior && !behavior->tick()) {
				fail();
				return false;
			}
			if (!timer->complete_tick(tick)) {
				fail();
				return false;
			}
			if (completion) {
				dispatch = DispatchState::Completing;
				if (!completion->completed(scene.world(), *timer, tick)) {
					fail();
					return false;
				}
				dispatch = DispatchState::Started;
			}
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		fail();
		return false;
	}
#endif
	return true;
}

} // namespace egp
