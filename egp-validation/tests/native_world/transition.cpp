#include "level_handoff_cases.h"
#include "clock_handoff_cases.h"
#include "shutdown_cases.h"
#include "reservation_cases.h"
#include "restored_transfer_cases.h"
#include "cell_recovery_cases.h"
#include "cell_move_cases.h"
#include "cell_resume_cases.h"
#include "cell_move_owner_cases.h"
#include "cell_save_proposal_cases.h"
#include "proposal_lifetime_cases.h"
#include "cell_move_successor_cases.h"
#include "successor_proposal_cases.h"
#include "cell_pose_cases.h"
#include "cell_pose_refusal_cases.h"
#include "cell_component_cases.h"
#include "cell_component_refusal_cases.h"
#include "cell_component_policy_cases.h"
#include "cell_component_survivor_cases.h"
#include "cell_tag_resume_cases.h"
#include "cell_tag_dormant_cases.h"
#include "cell_resume_continuity_cases.h"
#include "terrain_transition_cases.h"
#include "terrain_resume_cases.h"
#include "cell_move_value_cases.h"
#include "save_reconstruct_cases.h"
#include "save_reconstruct_negative_cases.h"
#include "save_duration_cases.h"

#include <exception>
#include <iostream>

namespace {

struct Suite {
	const char *name;
	bool (*run)();
};

bool run_dormant_recovery() {
	bool passed = true;
	std::exception_ptr first_exception;
	bool (*const cases[])() = {
		::run_cell_tag_dormant_cases,
		::run_cell_resume_continuity_cases,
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

constexpr Suite suites[] = {
	{ "level_handoff", ::run_level_handoff_cases },
	{ "clock_handoff", ::run_clock_handoff_cases },
	{ "shutdown", ::run_shutdown_cases },
	{ "reservation", ::run_reservation_cases },
	{ "restored_transfer", ::run_restored_transfer_cases },
	{ "cell_recovery", ::run_cell_recovery_cases },
	{ "cell_move", ::run_cell_move_cases },
	{ "cell_resume", ::run_cell_resume_cases },
	{ "cell_move_owner", ::run_cell_move_owner_cases },
	{ "cell_save_proposal", ::run_cell_save_proposal_cases },
	{ "proposal_lifetime", ::run_proposal_lifetime_cases },
	{ "cell_move_successor", ::run_cell_move_successor_cases },
	{ "successor_proposal", ::run_successor_proposal_cases },
	{ "cell_pose", ::run_cell_pose_cases },
	{ "cell_pose_refusal", ::run_cell_pose_refusal_cases },
	{ "cell_component", ::run_cell_component_cases },
	{ "cell_component_refusal", ::run_cell_component_refusal_cases },
	{ "cell_component_policy", ::run_cell_component_policy_cases },
	{ "cell_component_survivor", ::run_cell_component_survivor_cases },
	{ "cell_tag_resume", ::run_cell_tag_resume_cases },
	{ "cell_tag_dormant", run_dormant_recovery },
	{ "terrain_transition", ::run_terrain_transition_cases },
	{ "terrain_resume", ::run_terrain_resume_cases },
	{ "cell_move_value", ::run_cell_move_value_cases },
	{ "save_reconstruct", ::run_save_reconstruct_cases },
	{ "save_reconstruct_negative", ::run_save_reconstruct_negative_cases },
	{ "save_duration", ::run_save_duration_cases },
};

} // namespace

int main() {
	bool all_passed = true;
	for (const Suite &suite : suites) {
		bool passed = false;
		const char *result;
		try {
			passed = suite.run();
			result = passed ? "PASS" : "FAIL";
		} catch (...) {
			result = "FAIL (unexpected exception)";
		}
		std::cout << "native_world_transition: " << suite.name << ": " << result << '\n';
		all_passed = all_passed && passed;
	}
	return all_passed ? 0 : 1;
}
