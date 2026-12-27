#pragma once

#include "component_store.h"
#include "fixed_step.h"
#include "lifecycle.h"
#include "runtime_tag_policy.h"
#include "system_graph.h"
#include "tag_snapshot.h"
#include "world.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp {

class PhysicsParticipant;
class RuntimeTimers;
class Standalone;

// Borrowed for one advance on the coordinator. Copy any needed values now.
// No reentry or retained references. Refusal closes the runtime after commit.
class CompletedTickSink {
public:
	virtual ~CompletedTickSink() = default;
	virtual bool observe(const World &world, const FixedStep &clock, FixedStep::Count tick) = 0;
};

// Bound to the runtime's World and clock before the first advance. Called
// once per open tick on the coordinator. False terminates the session.
class BehaviorBatch {
public:
	virtual ~BehaviorBatch() = default;
	virtual bool tick() = 0;
};

// Optional coordinator participant. Bind once to the final providers, then
// observe each acknowledged tick before the next one begins. No reentry.
// Failure closes the runtime and cannot undo the completed tick.
class RuntimeCompletion {
public:
	virtual ~RuntimeCompletion() = default;
	virtual bool bind(const World &, const FixedStep &) = 0;
	virtual bool completed(const World &, const FixedStep &, FixedStep::Count tick) = 0;
};

struct RuntimeComponent {
	StableId owner;
	TypeId type;
	ComponentValue value;
	ComponentSwitch activation{};
};

struct RuntimeConfig {
	std::size_t workers = 1;
	FixedStep::Count duration = 1, max_ticks_per_batch = 1;
	Snapshot scene;
	std::vector<TypeDescriptor> types; // Additional to the built-in schema.
	std::vector<RuntimeComponent> components;
	std::vector<SystemDeclaration> systems;
	std::optional<RuntimeTags> tags{}; // Disengaged for scenes without a tag policy.
};

// One coordinator, one startup attempt. Jobs may use only the supplied
// snapshot, never this runtime. Captured dependencies must outlive shutdown.
class WorldRuntime {
public:
	WorldRuntime();
	~WorldRuntime();
	WorldRuntime(const WorldRuntime &) = delete;
	WorldRuntime &operator=(const WorldRuntime &) = delete;

	// Authored launchers forward RuntimeConfig after substituting their own
	// scene rows. Only a direct caller can select a generator for its rows.
	[[nodiscard]] bool start(RuntimeConfig config);
	[[nodiscard]] bool start_bound(RuntimeConfig config, terrain::GeneratorBinding binding);
	// Transfers ownership even on refusal. Attach once after start and before
	// the first advance. Failed binding or commit closes the runtime.
	[[nodiscard]] bool attach_physics(std::unique_ptr<PhysicsParticipant> participant);
	// Invalid elapsed-time accounting rejects the call without dispatch.
	// A failed dispatch closes the scene because earlier commands can have committed.
	[[nodiscard]] bool advance(FixedStep::Count elapsed);
	// Observe each acknowledged tick after optional completion, before the next tick.
	[[nodiscard]] bool advance_observed(FixedStep::Count elapsed, CompletedTickSink &sink);
	void stop() noexcept;
	bool running() const { return services.state() == Lifecycle::State::Running; }

	// Borrow only between calls. Restore can change epoch during any tick.
	const World *world() const { return running() ? scene.get() : nullptr; }
	const ComponentStore *components() const { return running() ? store.get() : nullptr; }
	const TagState *tag_state() const { return running() ? tags.get() : nullptr; }
	const TypeRegistry *registry() const { return running() ? schema.get() : nullptr; }
	const FixedStep *clock() const { return running() ? timer.get() : nullptr; }

private:
	friend class Standalone;
	friend class RuntimeTimers;
	[[nodiscard]] bool advance_impl(FixedStep::Count elapsed, CompletedTickSink *sink);
	[[nodiscard]] bool attach_behavior(std::unique_ptr<BehaviorBatch> batch);

	struct Startup {
		RuntimeConfig config;
		std::optional<terrain::GeneratorBinding> binding;
	};
	[[nodiscard]] bool start_impl(Startup startup);

	bool initialize_schema();
	bool initialize_world();
	bool initialize_components();
	bool initialize_tags();
	bool initialize_graph();
	bool initialize_clock();
	bool initialize_scheduler();

	std::optional<Startup> pending;
	std::unique_ptr<TypeRegistry> schema;
	std::unique_ptr<World> scene;
	std::unique_ptr<ComponentStore> store;
	std::unique_ptr<TagState> tags;
	std::unique_ptr<SystemGraph> graph;
	std::unique_ptr<FixedStep> timer;
	enum class DispatchState { Ready, Callback, StopRequested, Started };
	DispatchState dispatch = DispatchState::Ready;
	std::unique_ptr<RuntimeCompletion> completion;
	std::unique_ptr<PhysicsParticipant> physics;
	std::unique_ptr<BehaviorBatch> behavior;
	std::unique_ptr<Scheduler> pool;
	// Destroy first so shutdown callbacks can still access every provider.
	Lifecycle services;
};

} // namespace egp
