#pragma once

#include "core/egp_world/utility_selection.h"
#include "lifecycle_cases.h"

#include <utility>

namespace egp::native_world_test::utility_selection_cases {

using Presence = UtilityPresence;
using Status = UtilityStatus;

inline bool exact(UtilityCheck result, Status data, Status terrain, Status voice, bool matches) {
	return result.data == data && result.terrain == terrain && result.voice == voice &&
			result.matches_selected() == matches;
}

inline bool inspect_names() {
	// These are metadata probes only. Never start a renamed registration.
	lifecycle_cases::Services services;
	auto rows = services.registrations();
	const UtilitySelection selected{ Presence::Required, Presence::Excluded, Presence::Required };
	rows[0].name = "egp_data_extra";
	rows[1].dependencies = { "egp_data" };
	rows[2].name = "egp_voice";
	if (!exact(check_utilities(selected, rows), Status::Missing, Status::Excluded, Status::Present, false) ||
			!exact(check_utilities({}, rows), Status::Unresolved, Status::Unresolved, Status::Unresolved, true)) {
		return false;
	}
	rows[0].name = "egp_data";
	if (!exact(check_utilities(selected, rows), Status::Present, Status::Excluded, Status::Present, true)) {
		return false;
	}
	rows[1].name = "egp_terrain";
	const UtilitySelection alternate{ Presence::Excluded, Presence::Required, Presence::Excluded };
	if (!exact(check_utilities(selected, rows), Status::Present, Status::Unexpected, Status::Present, false) ||
			!exact(check_utilities(alternate, rows), Status::Unexpected, Status::Present, Status::Unexpected, false)) {
		return false;
	}
	rows[1].name = "egp_data";
	if (!exact(check_utilities(selected, rows), Status::Duplicate, Status::Excluded, Status::Present, false)) {
		return false;
	}
	rows[1].name = "egp_terrain";
	rows[1].initialize = {};
	if (!exact(check_utilities({}, rows), Status::Unresolved, Status::Invalid, Status::Unresolved, false)) {
		return false;
	}
	rows[2].shutdown = {};
	if (!exact(check_utilities({}, rows), Status::Unresolved, Status::Invalid, Status::Invalid, false)) {
		return false;
	}
	rows[1].name = "egp_data";
	return exact(check_utilities({}, rows), Status::Duplicate, Status::Unresolved, Status::Invalid, false) &&
			services.trace.empty() && !services.world && !services.scheduler && !services.snapshot;
}

inline bool unrelated_graph(bool fail) {
	lifecycle_cases::Services services;
	auto rows = services.registrations(fail);
	rows[2].dependencies.push_back("scheduler");
	const UtilitySelection excluded{ Presence::Excluded, Presence::Excluded, Presence::Excluded };
	if (!exact(check_utilities(excluded, rows), Status::Excluded, Status::Excluded, Status::Excluded, true) ||
			!services.trace.empty()) {
		return false;
	}
	using State = Lifecycle::State;
	using Trace = lifecycle_cases::Trace;
	const Trace started{ "+world", "+scheduler", "+baseline" };
	const Trace expected = fail ? Trace{ "+world", "+scheduler", "+baseline", "-scheduler", "-world" } :
								 Trace{ "+world", "+scheduler", "+baseline", "-baseline", "-scheduler", "-world" };
	const auto terminal = fail ? State::Failed : State::Stopped;
	{
		Lifecycle graph({ std::move(rows[2]), std::move(rows[1]), std::move(rows[0]) });
		if (graph.start() == fail) {
			return false;
		}
		if (fail) {
			if (graph.state() != State::Failed || services.trace != expected || !services.released()) {
				return false;
			}
		} else if (graph.state() != State::Running || services.trace != started || !services.world ||
				!services.snapshot || *services.snapshot != services.world->snapshot() || services.snapshot->size() != 2) {
			return false;
		}
		graph.stop();
		if (graph.state() != terminal || graph.start() || services.trace != expected || !services.released()) {
			return false;
		}
	}
	return services.trace == expected && services.released();
}

} // namespace egp::native_world_test::utility_selection_cases

inline bool run_utility_selection_cases() {
	namespace cases = egp::native_world_test::utility_selection_cases;
	const bool names = cases::inspect_names();
	const bool success = cases::unrelated_graph(false);
	const bool rollback = cases::unrelated_graph(true);
	return names && success && rollback;
}
