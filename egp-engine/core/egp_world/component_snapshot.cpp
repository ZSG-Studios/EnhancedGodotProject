#include "component_snapshot.h"

#include <set>
#include <utility>

namespace egp {

ComponentState::ComponentState(World &source, TypeRegistry &types) :
		world(source), registry(types), active(std::make_unique<ComponentStore>(source, types)) {}

std::optional<ComponentSnapshot> ComponentState::capture() const {
	if (!registry.frozen()) {
		return std::nullopt;
	}

	ComponentSnapshot result;
	for (const TypeDescriptor &type : registry.view()) {
		const auto rows = active->snapshot(type.id);
		if (rows.empty()) {
			continue;
		}
		ComponentColumn column{ type, {} };
		column.rows.reserve(rows.size());
		for (const ComponentRow &row : rows) {
			column.rows.push_back({ row.id, row.value, row.activation });
		}
		result.push_back(std::move(column));
	}
	return result;
}

bool ComponentState::restore(const ComponentSnapshot &snapshot) {
	if (!registry.frozen()) {
		return false;
	}

	auto staged = std::make_unique<ComponentStore>(world, registry);
	std::set<TypeId> seen;
	for (const ComponentColumn &column : snapshot) {
		const TypeId id = column.type.id;
		const TypeDescriptor *type = registry.find(id);
		if (!type || *type != column.type || column.rows.empty() || !seen.insert(id).second) {
			return false;
		}
		for (const ComponentRecord &row : column.rows) {
			// The store rejects missing handles, built-ins, wrong kinds and duplicates.
			if (!staged->insert(world.find(row.owner), id, row.value, row.activation)) {
				return false;
			}
		}
	}

	active.swap(staged);
	return true;
}

} // namespace egp
