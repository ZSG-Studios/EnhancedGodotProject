#include "read_frame.h"

#include "checkpoint.h"
#include "system_graph.h"
#include "world_runtime.h"

#include <algorithm>
#include <set>
#include <utility>

namespace egp {

ReadFrame::Ptr ReadFrame::capture(CheckpointScene &scene, const TypeRegistry &registry,
		const FixedStep &clock, const std::vector<TypeId> &reads) {
	if (&registry != &scene.types()) {
		return nullptr;
	}
	return collect(scene.world(), scene.components(), scene.types(), clock, reads);
}

ReadFrame::Ptr ReadFrame::capture(const WorldRuntime &runtime, const std::vector<TypeId> &reads) {
	if (!runtime.running()) {
		return nullptr;
	}
	return collect(*runtime.world(), *runtime.components(), *runtime.registry(), *runtime.clock(), reads);
}

ReadFrame::Ptr ReadFrame::collect(const World &world, const ComponentStore &store, const TypeRegistry &registry,
		const FixedStep &clock, const std::vector<TypeId> &reads) {
	if (!world.epoch() || !registry.frozen() || !clock.valid() || clock.begun() != clock.completed() ||
			reads.empty() || reads.size() > registry.size()) {
		return nullptr;
	}
	std::shared_ptr<ReadFrame> frame(new ReadFrame(clock.completed(), world.epoch()));
	for (TypeId type : reads) {
		const TypeDescriptor *schema = registry.find(type);
		if (!schema || !frame->columns.emplace(type, Column{ *schema, {} }).second) {
			return nullptr;
		}
	}

	// Only materialize structural records when a built-in column is requested.
	Snapshot records;
	if (frame->descriptor(parent_type_id) || frame->descriptor(local_position_type_id)) {
		records = world.snapshot();
	}
	for (auto &[type, column] : frame->columns) {
		const bool built_in = type == parent_type_id || type == local_position_type_id;
		if (built_in) {
			column.rows.reserve(records.size());
			for (const Record &record : records) {
				const ComponentValue value = type == parent_type_id ? ComponentValue{ record.parent } : ComponentValue{ record.local };
				column.rows.push_back({ record.id, world.find(record.id), value });
			}
		} else {
			// Even an empty column must exist with this kind in the store's schema.
			const ComponentValue sample = column.type.kind == ValueKind::Vec3 ?
					ComponentValue{ Vec3{} } : ComponentValue{ StableId{} };
			if (!store.accepts(type, sample)) {
				return nullptr;
			}
			column.rows = store.snapshot(type);
		}
		StableId previous = 0;
		for (const ComponentRow &row : column.rows) {
			const auto kind = std::holds_alternative<Vec3>(row.value) ? ValueKind::Vec3 : ValueKind::StableId;
			if (row.id <= previous || world.id(row.owner) != row.id || kind != column.type.kind) {
				return nullptr;
			}
			previous = row.id;
		}
		if (!built_in) {
			// Validate the complete snapshot before projecting enabled rows.
			// Keep the declaration even when every row is disabled.
			std::erase_if(column.rows, [](const ComponentRow &row) { return !row.activation.enabled(); });
		}
	}
	return frame;
}

const TypeDescriptor *ReadFrame::descriptor(TypeId type) const {
	const auto it = columns.find(type);
	return it == columns.end() ? nullptr : &it->second.type;
}

const ComponentValue *ReadFrame::find(ReadOwner owner, TypeId type) const {
	const auto column = columns.find(type);
	if (column == columns.end() || owner.handle.epoch != generation) {
		return nullptr;
	}
	const auto &rows = column->second.rows;
	const auto it = std::lower_bound(rows.begin(), rows.end(), owner.id,
			[](const ComponentRow &row, StableId id) { return row.id < id; });
	return it != rows.end() && it->id == owner.id && it->owner == owner.handle ? &it->value : nullptr;
}

std::optional<std::vector<ReadOwner>> ReadFrame::query(const std::vector<TypeId> &required) const {
	if (required.empty() || required.size() > columns.size()) {
		return std::nullopt;
	}
	std::set<TypeId> unique;
	const Column *smallest = nullptr;
	for (TypeId type : required) {
		const auto it = columns.find(type);
		if (it == columns.end() || !unique.insert(type).second) {
			return std::nullopt;
		}
		if (!smallest || it->second.rows.size() < smallest->rows.size()) {
			smallest = &it->second;
		}
	}
	std::vector<ReadOwner> matches;
	for (const ComponentRow &row : smallest->rows) {
		ReadOwner owner{ row.id, row.owner };
		if (std::all_of(required.begin(), required.end(), [&](TypeId type) { return find(owner, type) != nullptr; })) {
			matches.push_back(owner);
		}
	}
	return matches;
}

bool run_read_stage(CheckpointScene &scene, const TypeRegistry &registry, const FixedStep &clock,
		Scheduler &scheduler, Phase phase, std::vector<ReadSystem> systems) {
	if (&registry != &scene.types() || systems.empty() || systems.size() > SystemGraph::max_systems) {
		return false;
	}
	std::vector<SystemDeclaration> declarations;
	declarations.reserve(systems.size());
	for (auto &system : systems) {
		auto frame = ReadFrame::capture(scene, scene.types(), clock, system.reads);
		if (!frame || !system.produce) {
			return false;
		}
		// Never expose the scheduler's unrestricted structural snapshot.
		auto job = [frame = std::move(frame), produce = std::move(system.produce)](const Snapshot &) {
			return produce(*frame);
		};
		declarations.push_back({ { phase, system.producer, std::move(job) },
				std::move(system.reads), std::move(system.writes), {} });
	}
	SystemGraph graph(scene.types(), std::move(declarations));
	return graph.status() == GraphStatus::Ready && graph.stages().size() == 1 && graph.run(scene.world(), scheduler);
}

} // namespace egp
