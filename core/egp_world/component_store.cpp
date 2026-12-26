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

// Match the full handle even if an unpruned row has the same stable ID.
auto live_entry(auto &entries, const World &world, Handle owner, TypeId type) {
	const StableId id = world.id(owner);
	if (!id) {
		return entries.end();
	}
	const auto it = entries.find({ type, id });
	return it != entries.end() && it->second.owner == owner ? it : entries.end();
}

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
	return insert(owner, type, std::move(value), ComponentSwitch{});
}

bool ComponentStore::insert(Handle owner, TypeId type, ComponentValue value, ComponentSwitch activation) {
	if (!accepts(type, value)) {
		return false;
	}

	const StableId id = world.id(owner);
	if (!id) {
		return false;
	}
	auto [it, added] = entries.try_emplace(std::make_pair(type, id), Entry{ owner, value, activation });
	if (!added) {
		if (it->second.owner == owner) {
			return false;
		}
		// Restore can recreate a stable ID under a fresh epoch before pruning.
		it->second = Entry{ owner, value, activation };
	}
	return true;
}

std::optional<ComponentValue> ComponentStore::find(Handle owner, TypeId type) const {
	const auto it = live_entry(entries, world, owner, type);
	if (it == entries.end()) {
		return std::nullopt;
	}
	return it->second.value;
}

std::optional<ComponentSwitch> ComponentStore::activation(Handle owner, TypeId type) const {
	const auto it = live_entry(entries, world, owner, type);
	if (it == entries.end()) {
		return std::nullopt;
	}
	return it->second.activation;
}

SwitchResult ComponentStore::set_enabled(Handle owner, TypeId type, bool enabled) {
	const auto it = live_entry(entries, world, owner, type);
	if (it == entries.end()) {
		return SwitchResult::Rejected;
	}
	return it->second.activation.set_enabled(enabled) ? SwitchResult::Changed : SwitchResult::Unchanged;
}

bool ComponentStore::remove(Handle owner, TypeId type) {
	const auto it = live_entry(entries, world, owner, type);
	if (it == entries.end()) {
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
			rows.push_back({ it->first.second, entry.owner, entry.value, entry.activation });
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
