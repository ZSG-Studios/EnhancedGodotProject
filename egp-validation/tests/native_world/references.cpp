#include "authoring_reference_cases.h"
#include "authoring_selection_cases.h"
#include "authoring_availability_cases.h"
#include "prefab_reselection_cases.h"
#include "authoring_ancestry_cases.h"
#include "authoring_publication_cases.h"
#include "resume_publication_cases.h"
#include "edited_resume_cases.h"
#include "replacement_sibling_cases.h"
#include "persistent_transfer_cases.h"
#include "player_travel_cases.h"
#include "transition_owner_cases.h"
#include "player_binding_cases.h"
#include "player_return_cases.h"
#include "player_chain_cases.h"
#include "player_action_cases.h"
#include "cell_link_authoring_cases.h"
#include "cell_link_value_cases.h"
#include "cell_link_barrier_cases.h"
#include "cell_link_recovery_cases.h"
#include "cell_link_cycle_cases.h"
#include "cell_timer_contrast_cases.h"
#include "timed_level_cases.h"
#include "timed_level_rejection_cases.h"
#include "character_role_edit_cases.h"
#include "character_trip_cases.h"
#include "character_trip_rejection_cases.h"
#include "character_trip_history_cases.h"
#include "character_arrival_cases.h"
#include "character_arrival_horizon_cases.h"
#include "character_arrival_marker_cases.h"
#include "character_arrival_marker_refusal_cases.h"

#include <cstdlib>
#include <exception>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_references: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_references: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

bool run_link_authoring() {
	bool passed = true;
	std::exception_ptr first_exception;
	bool (*const cases[])() = {
		::run_cell_link_authoring_cases,
		::run_cell_link_value_cases,
		::run_cell_link_barrier_cases,
		::run_cell_link_recovery_cases,
		::run_cell_link_cycle_cases,
		::run_cell_timer_contrast_cases,
		::run_timed_level_cases,
		::run_timed_level_rejection_cases,
		::run_character_trip_cases,
		::run_character_trip_rejection_cases,
		::run_character_trip_history_cases,
		::run_character_arrival_cases,
		::run_character_arrival_horizon_cases,
		::run_character_arrival_marker_cases,
		::run_character_arrival_marker_refusal_cases,
	};
	for (auto run_case : cases) {
		try {
			if (!run_case()) {
				passed = false;
			}
		} catch (...) {
			if (!first_exception) {
				first_exception = std::current_exception();
			}
		}
	}
	if (first_exception) {
		std::rethrow_exception(first_exception);
	}
	return passed;
}

} // namespace

int main() {
	const bool reference_passed = run_suite("authoring_reference", ::run_authoring_reference_cases);
	const bool selection_passed = run_suite("authoring_selection", ::run_authoring_selection_cases);
	const bool availability_passed = run_suite("authoring_availability", ::run_authoring_availability_cases);
	const bool reselection_passed = run_suite("prefab_reselection", ::run_prefab_reselection_cases);
	const bool ancestry_passed = run_suite("authoring_ancestry", ::run_authoring_ancestry_cases);
	const bool publication_passed = run_suite("authoring_publication", ::run_authoring_publication_cases);
	const bool resume_publication_passed = run_suite("resume_publication", ::run_resume_publication_cases);
	const bool edited_resume_passed = run_suite("edited_resume", ::run_edited_resume_cases);
	const bool replacement_sibling_passed = run_suite("replacement_sibling", ::run_replacement_sibling_cases);
	const bool persistent_transfer_passed = run_suite("persistent_transfer", ::run_persistent_transfer_cases);
	const bool player_travel_passed = run_suite("player_travel", ::run_player_travel_cases);
	const bool transition_owner_passed = run_suite("transition_owner", ::run_transition_owner_cases);
	const bool player_binding_passed = run_suite("player_binding", ::run_player_binding_cases);
	const bool player_return_passed = run_suite("player_return", ::run_player_return_cases);
	const bool player_chain_passed = run_suite("player_chain", ::run_player_chain_cases);
	const bool player_action_passed = run_suite("player_action", ::run_player_action_cases);
	const bool cell_link_authoring_passed = run_suite("cell_link_authoring", run_link_authoring);
	const bool character_role_edit_passed = run_suite("character_role_edit", ::run_character_role_edit_cases);

	return reference_passed && selection_passed && availability_passed && reselection_passed
			&& ancestry_passed && publication_passed && resume_publication_passed && edited_resume_passed
			&& replacement_sibling_passed && persistent_transfer_passed
			&& player_travel_passed && transition_owner_passed && player_binding_passed
			&& player_return_passed && player_chain_passed && player_action_passed
			&& cell_link_authoring_passed && character_role_edit_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
