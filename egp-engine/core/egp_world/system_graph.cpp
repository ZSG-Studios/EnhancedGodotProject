#include "system_graph.h"

#include <algorithm>
#include <bitset>
#include <map>
#include <tuple>
#include <utility>

namespace egp {
namespace {

using Producers = std::bitset<SystemGraph::max_systems>;

struct Node {
	std::vector<std::size_t> successors;
	std::size_t pending = 0;
	Producers ancestors;
};

struct Access {
	Producers readers;
	Producers writers;
};

bool unique_ids(std::vector<std::uint64_t> &ids) {
	std::sort(ids.begin(), ids.end());
	return std::adjacent_find(ids.begin(), ids.end()) == ids.end();
}

} // namespace

SystemGraph::SystemGraph(const TypeRegistry &registry, std::vector<SystemDeclaration> systems) {
	result = build(registry, systems);
	if (result != GraphStatus::Ready) {
		schedule.clear();
	}
}

GraphStatus SystemGraph::build(const TypeRegistry &registry, std::vector<SystemDeclaration> &systems) {
	if (!registry.frozen()) {
		return GraphStatus::RegistryNotFrozen;
	}
	if (systems.size() > max_systems) {
		return GraphStatus::CapacityExceeded;
	}

	std::sort(systems.begin(), systems.end(), [](const SystemDeclaration &a, const SystemDeclaration &b) {
		return std::tie(a.job.phase, a.job.producer) < std::tie(b.job.phase, b.job.producer);
	});
	std::map<std::uint64_t, std::size_t> indices;
	std::size_t edges = 0;
	for (std::size_t i = 0; i < systems.size(); ++i) {
		auto &system = systems[i];
		const Job &job = system.job;
		if (!job.produce || job.phase < Phase::Collect || job.phase > Phase::Publish) {
			return GraphStatus::InvalidJob;
		}
		if (!indices.emplace(job.producer, i).second) {
			return GraphStatus::DuplicateProducer;
		}
		if (system.after.size() > max_dependencies - edges) {
			return GraphStatus::CapacityExceeded;
		}
		edges += system.after.size();
		if (!unique_ids(system.after)) {
			return GraphStatus::InvalidDependency;
		}
		if (system.reads.size() > registry.size() || system.writes.size() > registry.size() ||
				!unique_ids(system.reads) || !unique_ids(system.writes)) {
			return GraphStatus::InvalidAccess;
		}
		for (TypeId type : system.reads) {
			if (!registry.find(type) || std::binary_search(system.writes.begin(), system.writes.end(), type)) {
				return GraphStatus::InvalidAccess;
			}
		}
		for (TypeId type : system.writes) {
			if (!registry.find(type)) {
				return GraphStatus::InvalidAccess;
			}
		}
	}

	std::vector<Node> nodes(systems.size());
	for (std::size_t i = 0; i < systems.size(); ++i) {
		for (std::uint64_t producer : systems[i].after) {
			const auto found = indices.find(producer);
			if (found == indices.end()) {
				return GraphStatus::InvalidDependency;
			}
			const std::size_t previous = found->second;
			if (systems[previous].job.phase > systems[i].job.phase) {
				return GraphStatus::InvalidDependency;
			}
			// Phase barriers already order every earlier phase.
			if (systems[previous].job.phase == systems[i].job.phase) {
				nodes[previous].successors.push_back(i);
				++nodes[i].pending;
			}
		}
	}

	for (std::size_t first = 0; first < systems.size();) {
		const Phase phase = systems[first].job.phase;
		std::vector<std::size_t> ready;
		std::size_t end = first;
		while (end < systems.size() && systems[end].job.phase == phase) {
			if (nodes[end].pending == 0) {
				ready.push_back(end);
			}
			++end;
		}

		std::map<TypeId, Access> accesses;
		std::size_t processed = 0;
		while (!ready.empty()) {
			// Freeze the whole frontier before releasing any successors.
			std::sort(ready.begin(), ready.end());
			std::vector<std::size_t> next;
			auto &stage = schedule.emplace_back();
			stage.reserve(ready.size());
			for (std::size_t i : ready) {
				auto &system = systems[i];
				const Producers &ancestors = nodes[i].ancestors;
				// Earlier traversal alone does not imply a dependency. Every
				// previously seen conflicting producer must be an ancestor.
				for (TypeId type : system.reads) {
					Access &access = accesses[type];
					if ((access.writers & ~ancestors).any()) {
						return GraphStatus::Conflict;
					}
					access.readers.set(i);
				}
				for (TypeId type : system.writes) {
					Access &access = accesses[type];
					if (((access.readers | access.writers) & ~ancestors).any()) {
						return GraphStatus::Conflict;
					}
					access.writers.set(i);
				}
				stage.push_back(std::move(system.job));
				++processed;
				for (std::size_t successor : nodes[i].successors) {
					Node &target = nodes[successor];
					target.ancestors |= ancestors;
					target.ancestors.set(i);
					if (--target.pending == 0) {
						next.push_back(successor);
					}
				}
			}
			ready = std::move(next);
		}
		if (processed != end - first) {
			return GraphStatus::Cycle;
		}
		first = end;
	}
	return GraphStatus::Ready;
}

bool SystemGraph::run(World &world, Scheduler &scheduler) const {
	if (result != GraphStatus::Ready) {
		return false;
	}
	if (schedule.empty()) {
		return scheduler.run(world, {});
	}
	for (const auto &stage : schedule) {
		if (!scheduler.run(world, stage)) {
			return false;
		}
	}
	return true;
}

} // namespace egp
