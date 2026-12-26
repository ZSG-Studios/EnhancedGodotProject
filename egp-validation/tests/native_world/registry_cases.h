#pragma once

#include "core/egp_world/type_registry.h"

#include <algorithm>
#include <array>
#include <iostream>
#include <span>
#include <string>
#include <type_traits>
#include <utility>

namespace egp::native_world_test {

inline bool registry_check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world registry: " << description << '\n';
	}
	return condition;
}

inline bool check_registry_capacity() {
	using Result = RegistrationResult;

	TypeRegistry registry;
	for (std::size_t index = 2; index < TypeRegistry::max_types; ++index) {
		const TypeDescriptor descriptor{ index + 100, "test.capacity." + std::to_string(index), 1, ValueKind::Vec3 };
		if (!registry_check(registry.register_type(descriptor) == Result::Added, "add every descriptor up to the capacity limit")) {
			return false;
		}
	}

	const TypeDescriptor overflow{ 1000, "test.capacity.overflow", 1, ValueKind::Vec3 };
	return registry_check(registry.size() == TypeRegistry::max_types, "capacity includes the two built-ins") &&
			registry_check(registry.register_type(overflow) == Result::Full, "reject one descriptor beyond capacity") &&
			registry_check(registry.register_type({ 1, "egp.parent", 1, ValueKind::StableId }) == Result::Duplicate,
					"at capacity, an exact repeat still reports Duplicate") &&
			registry_check(registry.find(overflow.id) == nullptr && registry.find(overflow.name) == nullptr &&
							registry.size() == TypeRegistry::max_types && registry.freeze() &&
							registry.view().size() == TypeRegistry::max_types &&
							registry.view().back().id == TypeRegistry::max_types + 99,
					"overflow preserves the entries and allows the full registry to freeze");
}

} // namespace egp::native_world_test

inline bool run_registry_cases() {
	using namespace egp;
	using egp::native_world_test::registry_check;
	using Result = RegistrationResult;

	static_assert(std::is_same_v<decltype(std::declval<const TypeRegistry &>().view()), std::span<const TypeDescriptor>>);
	static_assert(TypeRegistry::max_types == 256);

	const TypeDescriptor parent{ 1, "egp.parent", 1, ValueKind::StableId };
	const TypeDescriptor local_position{ 2, "egp.local_position", 1, ValueKind::Vec3 };
	const TypeDescriptor low{ 42, "test.position", 1, ValueKind::Vec3 };
	const TypeDescriptor high{ 90, "test.reference", 2, ValueKind::StableId };
	const TypeDescriptor late{ 100, "test.late", 1, ValueKind::Vec3 };
	const std::array expected{ parent, local_position, low, high };

	TypeRegistry registry;
	TypeRegistry reversed;
	if (!registry_check(!registry.frozen() && registry.view().empty() && registry.size() == 2,
				"a new registry has two built-ins and no published view") ||
			!registry_check(registry.register_type(low) == Result::Added && registry.register_type(high) == Result::Added &&
							reversed.register_type(high) == Result::Added && reversed.register_type(low) == Result::Added,
					"register the same descriptors in opposite orders")) {
		return false;
	}

	if (!registry_check(registry.register_type(low) == Result::Duplicate, "exact repeat reports Duplicate") ||
			!registry_check(registry.register_type({ low.id, low.name, 2, low.kind }) == Result::IncompatibleSchema,
					"version change conflicts with the registered schema") ||
			!registry_check(registry.register_type({ low.id, low.name, low.version, ValueKind::StableId }) == Result::IncompatibleSchema,
					"value kind change conflicts with the registered schema") ||
			!registry_check(registry.register_type({ low.id, late.name, low.version, low.kind }) == Result::IdConflict,
					"same ID with another name reports IdConflict") ||
			!registry_check(registry.register_type({ late.id, low.name, low.version, low.kind }) == Result::NameConflict,
					"same name with another ID reports NameConflict") ||
			!registry_check(registry.register_type({ 0, late.name, 1, late.kind }) == Result::Invalid &&
							registry.register_type({ late.id, "", 1, late.kind }) == Result::Invalid &&
							registry.register_type({ late.id, late.name, 0, late.kind }) == Result::Invalid &&
							registry.register_type({ late.id, late.name, 1, static_cast<ValueKind>(2) }) == Result::Invalid,
					"reject reserved IDs, empty names, zero versions and unsupported kinds") ||
			!registry_check(registry.size() == expected.size() && registry.view().empty() &&
							registry.find(late.id) == nullptr && registry.find(late.name) == nullptr,
					"rejected descriptors do not appear in the mutable registry") ||
			!registry_check(registry.freeze() && reversed.freeze() && registry.frozen() && reversed.frozen(),
					"first freeze publishes both registries")) {
		return false;
	}

	const auto view = registry.view();
	if (!registry_check(std::ranges::equal(view, expected) && std::ranges::equal(view, reversed.view()),
				"frozen views contain the expected descriptors in ascending ID order regardless of insertion order")) {
		return false;
	}
	for (const TypeDescriptor &descriptor : view) {
		if (!registry_check(registry.find(descriptor.id) == &descriptor && registry.find(descriptor.name) == &descriptor,
					"ID and name lookup resolve to the same frozen descriptor")) {
			return false;
		}
	}

	return registry_check(!registry.freeze(), "repeated freeze reports no change") &&
			registry_check(registry.register_type(late) == Result::Frozen && registry.register_type(low) == Result::Frozen,
					"freeze rejects new registrations and exact repeats") &&
			registry_check(registry.size() == expected.size() && registry.view().data() == view.data() &&
							std::ranges::equal(registry.view(), expected) &&
							registry.find(late.id) == nullptr && registry.find(late.name) == nullptr &&
							registry.find("EGP.parent") == nullptr,
					"frozen view retains its address and contents, and name lookup is case-sensitive") &&
			egp::native_world_test::check_registry_capacity();
}
