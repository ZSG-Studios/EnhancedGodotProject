#include "type_registry.h"

#include <algorithm>
#include <set>
#include <utility>

namespace egp {

// Record::parent and Record::local, in stable ID order.
TypeRegistry::TypeRegistry() :
		types{
			{ parent_type_id, "egp.parent", 1, ValueKind::StableId },
			{ local_position_type_id, "egp.local_position", 1, ValueKind::Vec3 },
		} {
	static_assert(parent_type_id < local_position_type_id);
}

std::vector<TypeDescriptor>::const_iterator TypeRegistry::lower_bound(TypeId id) const {
	return std::lower_bound(types.begin(), types.end(), id, [](const TypeDescriptor &type, TypeId key) {
		return type.id < key;
	});
}

const TypeDescriptor *TypeRegistry::find(TypeId id) const {
	const auto it = lower_bound(id);
	return it != types.end() && it->id == id ? &*it : nullptr;
}

const TypeDescriptor *TypeRegistry::find(std::string_view name) const {
	for (const TypeDescriptor &type : types) {
		if (type.name == name) {
			return &type;
		}
	}
	return nullptr;
}

RegistrationResult TypeRegistry::register_type(TypeDescriptor type) {
	if (sealed) {
		return RegistrationResult::Frozen;
	}
	if (type.id == 0 || type.name.empty() || type.version == 0 ||
			(type.kind != ValueKind::StableId && type.kind != ValueKind::Vec3)) {
		return RegistrationResult::Invalid;
	}

	const auto it = lower_bound(type.id);
	if (it != types.end() && it->id == type.id) {
		if (it->name != type.name) {
			return RegistrationResult::IdConflict;
		}
		return *it == type ? RegistrationResult::Duplicate : RegistrationResult::IncompatibleSchema;
	}
	if (find(type.name)) {
		return RegistrationResult::NameConflict;
	}
	if (types.size() >= max_types) {
		return RegistrationResult::Full;
	}
	types.insert(it, std::move(type));
	return RegistrationResult::Added;
}

bool TypeRegistry::freeze() {
	if (sealed) {
		return false;
	}
	sealed = true;
	return true;
}

std::span<const TypeDescriptor> TypeRegistry::view() const {
	if (!sealed) {
		return {};
	}
	return types;
}

TypeRegistry::TagClaim TypeRegistry::claim_tags(const World &world, std::vector<TypeId> ids) const {
	// SparseTags supplies unique IDs in map order after checking the schema.
	std::lock_guard lock(tag_mutex);
	std::erase_if(declarations, [](const auto &entry) { return entry.expired(); });
	std::set<TypeId> used(ids.begin(), ids.end());
	for (const auto &entry : declarations) {
		if (const auto live = entry.lock()) {
			for (TypeId id : live->ids) {
				if (live->world == &world && std::binary_search(ids.begin(), ids.end(), id)) {
					return {};
				}
				used.insert(id);
			}
		}
	}
	if (used.size() > max_types - types.size()) {
		return {};
	}

	auto claim = std::make_shared<const TagDeclaration>(TagDeclaration{ &world, std::move(ids) });
	declarations.emplace_back(claim);
	return claim;
}

} // namespace egp
