#pragma once

#include "core/egp_world/terrain_service.h"
#include "core/egp_world/utility_selection.h"

#include <string>
#include <vector>

namespace egp::native_world_test::terrain_service_selection_cases {

using Rows = std::vector<Lifecycle::Service>;
using Presence = UtilityPresence;
using Status = UtilityStatus;

inline bool metadata(const Rows &rows, Status required, Status excluded, Status unresolved) {
	const auto exact = [&](Presence presence, Status expected, bool matches) {
		const UtilitySelection selection{ Presence::Unresolved, presence, Presence::Unresolved };
		const auto result = check_utilities(selection, rows);
		return result.data == Status::Unresolved && result.terrain == expected &&
				result.voice == Status::Unresolved && result.matches_selected() == matches;
	};
	return exact(Presence::Required, required, required == Status::Present) &&
			exact(Presence::Excluded, excluded, excluded == Status::Excluded) &&
			exact(Presence::Unresolved, unresolved, unresolved == Status::Unresolved);
}

// Only the terrain subset, before adding any comparison service. Utility
// selection alone has no requirement for a grid_sampler consumer.
inline bool selected_rows(Presence presence, const Rows &rows) {
	if (rows.empty()) {
		return presence == Presence::Excluded || presence == Presence::Unresolved;
	}
	if (presence == Presence::Excluded || rows.size() != 2) {
		return false;
	}
	const bool provider_first = rows.front().name == "egp_terrain";
	const auto &provider = provider_first ? rows.front() : rows.back();
	const auto &dependent = provider_first ? rows.back() : rows.front();
	return provider.name == "egp_terrain" && provider.dependencies.empty() &&
			provider.initialize && provider.shutdown && dependent.name == "grid_sampler" &&
			dependent.dependencies == std::vector<std::string>{ "egp_terrain" } &&
			dependent.initialize && dependent.shutdown;
}

inline bool exercise() {
	terrain::TerrainService owner;
	terrain::Generator retained;
	bool invoked = false;
	const auto provider = owner.registration();
	const Lifecycle::Service dependent{ "grid_sampler", { "egp_terrain" },
		owner.dependent_initializer([&](const terrain::Generator &node) {
			invoked = true;
			if (!node || !node.unique()) {
				return false;
			}
			retained = node;
			return true;
		}), [&]() {
			invoked = true;
			retained.reset();
		} };

	const Rows selected{ dependent, provider };
	const Rows omitted;
	const Rows orphan{ dependent };
	const Rows provider_only{ provider };
	if (!metadata(selected, Status::Present, Status::Unexpected, Status::Unresolved) ||
			!metadata(omitted, Status::Missing, Status::Excluded, Status::Unresolved) ||
			!metadata(orphan, Status::Missing, Status::Excluded, Status::Unresolved) ||
			!metadata(provider_only, Status::Present, Status::Unexpected, Status::Unresolved) ||
			!selected_rows(Presence::Required, selected) || selected_rows(Presence::Required, provider_only) ||
			selected_rows(Presence::Required, omitted) || !selected_rows(Presence::Excluded, omitted) ||
			selected_rows(Presence::Excluded, selected) || selected_rows(Presence::Excluded, orphan) ||
			!selected_rows(Presence::Unresolved, selected) || !selected_rows(Presence::Unresolved, omitted)) {
		return false;
	}

	auto invalid = provider;
	invalid.initialize = {};
	if (!metadata({ dependent, invalid }, Status::Invalid, Status::Invalid, Status::Invalid)) {
		return false;
	}
	invalid = provider;
	invalid.shutdown = {};
	if (!metadata({ dependent, invalid }, Status::Invalid, Status::Invalid, Status::Invalid) ||
			!metadata({ dependent, provider, provider }, Status::Duplicate, Status::Duplicate, Status::Duplicate) ||
			!metadata({ dependent, invalid, provider }, Status::Duplicate, Status::Duplicate, Status::Duplicate)) {
		return false;
	}

	// Each malformed dependent leaves the utility provider itself present.
	const auto rejected_pair = [&](const Lifecycle::Service &row) {
		const Rows pair{ provider, row };
		return metadata(pair, Status::Present, Status::Unexpected, Status::Unresolved) &&
				!selected_rows(Presence::Required, pair);
	};
	auto broken = dependent;
	broken.name = "other";
	if (!rejected_pair(broken)) {
		return false;
	}
	broken = dependent;
	broken.dependencies.clear();
	if (!rejected_pair(broken)) {
		return false;
	}
	broken = dependent;
	broken.initialize = owner.dependent_initializer({});
	return !broken.initialize && rejected_pair(broken) && !invoked && !retained;
}

} // namespace egp::native_world_test::terrain_service_selection_cases

inline bool run_terrain_service_selection_cases() {
	return egp::native_world_test::terrain_service_selection_cases::exercise();
}
