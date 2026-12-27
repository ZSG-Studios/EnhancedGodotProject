#pragma once

#include "lifecycle.h"

#include <span>
#include <string_view>

namespace egp {

// Supplied independently of the actual built-in registrations. Each owner
// has one slot, so it cannot be both required and excluded.
enum class UtilityPresence { Unresolved, Required, Excluded };

struct UtilitySelection {
	UtilityPresence data = UtilityPresence::Unresolved;
	UtilityPresence terrain = UtilityPresence::Unresolved;
	UtilityPresence voice = UtilityPresence::Unresolved;
};

enum class UtilityStatus { Unresolved, Present, Excluded, Missing, Unexpected, Duplicate, Invalid };

struct UtilityCheck {
	UtilityStatus data;
	UtilityStatus terrain;
	UtilityStatus voice;

	// Unresolved owners carry no presence requirement. This only checks the
	// selected constraints, never readiness of the complete service graph.
	[[nodiscard]] bool matches_selected() const {
		const auto matches = [](UtilityStatus status) {
			return status == UtilityStatus::Present || status == UtilityStatus::Excluded ||
					status == UtilityStatus::Unresolved;
		};
		return matches(data) && matches(terrain) && matches(voice);
	}
};

// Inspect names and callback presence without copying or invoking providers.
// Lifecycle still owns dependency validation, startup and reverse shutdown.
[[nodiscard]] inline UtilityCheck check_utilities(const UtilitySelection &selection,
		std::span<const Lifecycle::Service> services) {
	const auto check = [&](std::string_view name, UtilityPresence expected) {
		const Lifecycle::Service *found = nullptr;
		for (const auto &service : services) {
			if (service.name == name) {
				if (found) {
					return UtilityStatus::Duplicate;
				}
				found = &service;
			}
		}
		if (found && (!found->initialize || !found->shutdown)) {
			return UtilityStatus::Invalid;
		}
		switch (expected) {
			case UtilityPresence::Required:
				return found ? UtilityStatus::Present : UtilityStatus::Missing;
			case UtilityPresence::Excluded:
				return found ? UtilityStatus::Unexpected : UtilityStatus::Excluded;
			case UtilityPresence::Unresolved:
				return UtilityStatus::Unresolved;
		}
		return UtilityStatus::Invalid;
	};
	return { check("egp_data", selection.data), check("egp_terrain", selection.terrain),
		check("egp_voice", selection.voice) };
}

} // namespace egp
