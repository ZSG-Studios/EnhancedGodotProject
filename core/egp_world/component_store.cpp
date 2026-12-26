#include "component_store.h"

namespace egp {

ComponentStore::ComponentStore(World &source, TypeRegistry &types) :
		world(source), registry(types) {}

bool ComponentStore::insert(Handle owner, TypeId type, ComponentValue value) {
	if (!registry.frozen() || type == parent_type_id || type == local_position_type_id) {
		return false;
	}
	const TypeDescriptor *descriptor = registry.find(type);
	const ValueKind kind = std::holds_alternative<StableId>(value) ? ValueKind::StableId : ValueKind::Vec3;
	if (!descriptor || descriptor->kind != kind) {
		return false;
	}

	const StableId id = world.id(owner);
	if (!id) {
		return false;
	}
	auto [it, added] = entries.try_emplace(std::make_pair(type, id), Entry{ owner, value });
	if (!added) {
		if (it->second.owner == owner) {
			return false;
		}
		// Restore can recreate a stable ID under a fresh epoch before pruning.
		it->second = Entry{ owner, value };
	}
	return true;
}

std::optional<ComponentValue> ComponentStore::find(Handle owner, TypeId type) const {
	const StableId id = world.id(owner);
	if (!id) {
		return std::nullopt;
	}
	const auto it = entries.find({ type, id });
	if (it == entries.end() || it->second.owner != owner) {
		return std::nullopt;
	}
	return it->second.value;
}

bool ComponentStore::remove(Handle owner, TypeId type) {
	const StableId id = world.id(owner);
	if (!id) {
		return false;
	}
	const auto it = entries.find({ type, id });
	if (it == entries.end() || it->second.owner != owner) {
		return false;
	}
	entries.erase(it);
	return true;
}

std::vector<ComponentRow> ComponentStore::snapshot(TypeId type) const {
	std::vector<ComponentRow> rows;
	for (auto it = entries.lower_bound({ type, 0 }); it != entries.end() && it->first.first == type; ++it) {
		const Entry &entry = it->second;
		if (world.alive(entry.owner)) {
			rows.push_back({ it->first.second, entry.owner, entry.value });
		}
	}
	return rows;
}

std::size_t ComponentStore::prune_stale() {
	return std::erase_if(entries, [this](const auto &item) {
		return !world.alive(item.second.owner);
	});
}

} // namespace egp
