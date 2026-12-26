#include "component_store.h"

#include <bit>
#include <limits>

namespace egp {
namespace {

// Match checkpoint admission even under finite-math compiler assumptions.
constexpr bool finite_coordinate(double value) {
	static_assert(sizeof(double) == sizeof(std::uint64_t) && std::numeric_limits<double>::is_iec559);
	constexpr std::uint64_t exponent = UINT64_C(0x7ff0000000000000);
	return (std::bit_cast<std::uint64_t>(value) & exponent) != exponent;
}

constexpr bool finite_vector(const Vec3 &value) {
	return finite_coordinate(value.x) && finite_coordinate(value.y) && finite_coordinate(value.z);
}

static_assert(finite_vector({ std::numeric_limits<double>::max(), -1.0, 0.0 }));
static_assert(!finite_vector({ std::numeric_limits<double>::quiet_NaN(), 0.0, 0.0 }));
static_assert(!finite_vector({ 0.0, std::numeric_limits<double>::infinity(), 0.0 }));
static_assert(!finite_vector({ 0.0, 0.0, -std::numeric_limits<double>::infinity() }));

} // namespace

ComponentStore::ComponentStore(World &source, TypeRegistry &types) :
		world(source), registry(types) {}

bool ComponentStore::accepts(TypeId type, const ComponentValue &value) const {
	if (!registry.frozen() || type == parent_type_id || type == local_position_type_id) {
		return false;
	}
	const TypeDescriptor *descriptor = registry.find(type);
	if (!descriptor) {
		return false;
	}
	if (const auto *vector = std::get_if<Vec3>(&value)) {
		return descriptor->kind == ValueKind::Vec3 && finite_vector(*vector);
	}
	return descriptor->kind == ValueKind::StableId && std::holds_alternative<StableId>(value);
}

bool ComponentStore::insert(Handle owner, TypeId type, ComponentValue value) {
	if (!accepts(type, value)) {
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
