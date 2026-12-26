#pragma once

#include "scheduler.h"
#include "type_registry.h"

namespace egp {

struct SystemDeclaration {
	Job job;
	std::vector<TypeId> reads;
	std::vector<TypeId> writes;
	std::vector<std::uint64_t> after; // Producer IDs, unique across the graph.
};

enum class GraphStatus {
	Ready,
	RegistryNotFrozen,
	CapacityExceeded,
	InvalidJob,
	DuplicateProducer,
	InvalidAccess,
	InvalidDependency,
	Cycle,
	Conflict,
};

// Build once from a frozen schema. A stage is one scheduler barrier with a
// fresh World snapshot. Ordering between conflicting systems must be explicit
// within a phase, even if unrelated dependencies put them in different stages.
class SystemGraph {
public:
	static constexpr std::size_t max_systems = 4096;
	static constexpr std::size_t max_dependencies = 65536;

	SystemGraph(const TypeRegistry &registry, std::vector<SystemDeclaration> systems);
	GraphStatus status() const { return result; }
	const std::vector<std::vector<Job>> &stages() const { return schedule; }
	[[nodiscard]] bool run(World &world, Scheduler &scheduler) const;

private:
	GraphStatus build(const TypeRegistry &registry, std::vector<SystemDeclaration> &systems);

	GraphStatus result = GraphStatus::RegistryNotFrozen;
	std::vector<std::vector<Job>> schedule;
};

} // namespace egp
