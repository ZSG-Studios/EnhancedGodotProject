#pragma once

#include "core/egp_world/terrain_service.h"
#include "core/egp_world/utility_selection.h"

#include <utility>
#include <vector>

namespace egp::native_world_test::terrain_service_refusal_cases {

inline bool exercise() {
	using State = Lifecycle::State;
	terrain::TerrainService owner;
	terrain::Generator sampler;
	unsigned provider_starts = 0, provider_stops = 0;
	unsigned sampler_starts = 0, sampler_stops = 0;
	bool refused = false, released = false;
	const auto hidden = [&] {
		return !sampler && !owner.sample(terrain::Tile::Left) && !owner.sample(terrain::Tile::Right);
	};

	auto provider = owner.registration();
	provider.initialize = [&, start = std::move(provider.initialize)] {
		++provider_starts;
		return start();
	};
	provider.shutdown = [&, stop = std::move(provider.shutdown)] {
		++provider_stops;
		const bool unwinding = refused && hidden();
		stop();
		released = unwinding && hidden();
	};
	Lifecycle::Service dependent{ "grid_sampler", { "egp_terrain" },
		owner.dependent_initializer([&](const terrain::Generator &node) {
			++sampler_starts;
			if (provider_starts != 1 || provider_stops || !node || !node.unique() || !hidden()) {
				return false;
			}
			// Refuse before publishing. A failed initializer receives no shutdown.
			{
				terrain::Generator staged = node;
				if (staged.use_count() != 2 || node.use_count() != 2 || !hidden()) {
					return false;
				}
			}
			refused = node.unique() && hidden();
			return false;
		}), [&] { ++sampler_stops; } };

	const UtilitySelection selected{ UtilityPresence::Unresolved, UtilityPresence::Required, UtilityPresence::Unresolved };
	std::vector<Lifecycle::Service> rows;
	rows.push_back(std::move(dependent));
	const auto missing = check_utilities(selected, rows);
	if (missing.terrain != UtilityStatus::Missing || missing.matches_selected()) {
		return false;
	}
	rows.push_back(std::move(provider));
	const auto present = check_utilities(selected, rows);
	if (present.terrain != UtilityStatus::Present || !present.matches_selected() ||
			provider_starts || provider_stops || sampler_starts || sampler_stops || !hidden()) {
		return false;
	}

	const auto rolled_back = [&] {
		return refused && released && provider_starts == 1 && provider_stops == 1 &&
				sampler_starts == 1 && sampler_stops == 0 && hidden();
	};
	{
		Lifecycle graph(std::move(rows));
		if (graph.state() != State::Ready || owner.start(graph) || graph.state() != State::Failed || !rolled_back()) {
			return false;
		}
		graph.stop();
		graph.stop();
		if (owner.start(graph) || graph.start() || graph.state() != State::Failed || !rolled_back()) {
			return false;
		}
	}
	return rolled_back();
}

} // namespace egp::native_world_test::terrain_service_refusal_cases

inline bool run_terrain_service_refusal_cases() {
	return egp::native_world_test::terrain_service_refusal_cases::exercise();
}
