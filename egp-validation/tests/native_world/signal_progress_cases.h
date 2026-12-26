#pragma once

#include "signal_start_cases.h"

#include <cstddef>
#include <utility>
#include <vector>

namespace egp::native_world_test::signal_progress_cases {

namespace scene = signal_scene_fixture;
namespace startup = signal_start_cases;

// Observe the native boundaries for pad-too-early and seed-view. No guest
// action is dispatched and no mission outcome is inferred from an idle World.
inline bool trace(std::size_t workers, bool catch_up) {
	const auto rows = scene::expected_rows();
	const auto product = startup::cook_signal(rows);
	std::vector<std::pair<Phase, bool>> phases;
	Standalone session;
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 1;

	// One observer per distinct graph stage. Record the phase and exact
	// snapshot match. Both captures outlive the scheduler and its final join.
	for (Phase phase : { Phase::Publish, Phase::Collect }) {
		config.systems.push_back({ { phase, phase == Phase::Publish ? 1u : 2u,
			[phase, &rows, &phases](const Snapshot &view) {
				phases.emplace_back(phase, view == rows);
				return Commands{};
			} }, {}, {}, {} });
	}
	if (!product || !session.start_cooked(*product, std::move(config))) {
		return false;
	}
	const auto handles = startup::live_handles(session, rows);
	const auto initial = session.outcome();
	if (!handles || !initial || !phases.empty()) {
		return false;
	}

	using Count = FixedStep::Count;
	auto matches = [&](Count scheduled, Count completed, Count remainder) {
		const auto outcome = session.outcome();
		const auto *world = session.world();
		if (!outcome || !world || session.cooked_scene() != product->get() ||
				outcome->scheduled != scheduled || outcome->completed != completed ||
				outcome->outstanding != scheduled - completed || outcome->remainder != remainder ||
				outcome->state_hash != initial->state_hash || world->snapshot() != rows ||
				phases.size() != 2 * completed) {
			return false;
		}
		for (std::size_t i = 0; i < phases.size(); i += 2) {
			if (phases[i] != std::pair{ Phase::Collect, true } ||
					phases[i + 1] != std::pair{ Phase::Publish, true }) {
				return false;
			}
		}
		for (std::size_t i = 0; i < rows.size(); ++i) {
			if (world->find(rows[i].id) != (*handles)[i] || !world->alive((*handles)[i])) {
				return false;
			}
		}
		const auto rover = world->world_position(world->find(scene::rover_id));
		const auto pad = world->world_position(world->find(scene::pad_id));
		const auto west = world->world_position(world->find(scene::relay_ids.front()));
		if (!rover || !west || rover != pad) {
			return false;
		}
		const double dx = west->x - rover->x;
		const double dz = west->z - rover->z;
		return dx * dx + dz * dz == 400.0;
	};

	if (!session.advance(4) || !matches(0, 0, 4) ||
			!session.advance(catch_up ? 16 : 6) || !matches(catch_up ? 2 : 1, 1, 0) ||
			!session.advance(catch_up ? 0 : 10) || !matches(2, 2, 0) ||
			!session.advance(0) || !matches(2, 2, 0)) {
		return false;
	}
	session.stop();
	session.stop();
	return !session.running() && !session.world() && !session.cooked_scene() &&
			!session.outcome() && !session.advance(10) && phases.size() == 4;
}

} // namespace egp::native_world_test::signal_progress_cases

inline bool run_signal_progress_cases() {
	using egp::native_world_test::signal_progress_cases::trace;
	return trace(1, false) && trace(1, true) && trace(2, false) && trace(2, true);
}
