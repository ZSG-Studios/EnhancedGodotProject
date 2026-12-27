#include "runtime_tag_start_cases.h"
#include "runtime_tag_restore_cases.h"
#include "runtime_tag_capture_cases.h"
#include "runtime_tag_retirement_cases.h"
#include "restored_participant_cases.h"
#include "restored_sequence_cases.h"
#include "navigation_request_cases.h"
#include "sequence_epoch_cases.h"
#include "sequence_sibling_cases.h"
#include "sequence_reservations_cases.h"
#include "sequence_capture_cases.h"
#include "sequence_capture_refusal_cases.h"
#include "behavior_target_cases.h"
#include "sequence_sharing_cases.h"
#include "hearing_feed_cases.h"
#include "hearing_feed_owner_cases.h"
#include "restored_hearing_combined_cases.h"
#include "terrain_sequence_cases.h"
#include "terrain_sibling_cases.h"
#include "terrain_bound_sibling_cases.h"
#include "terrain_restored_cases.h"
#include "terrain_shared_sequence_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_runtime_tags: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_runtime_tags: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool runtime_tag_start_passed = run_suite("runtime_tag_start", ::run_runtime_tag_start_cases);
	const bool runtime_tag_restore_passed = run_suite("runtime_tag_restore", ::run_runtime_tag_restore_cases);
	const bool runtime_tag_capture_passed = run_suite("runtime_tag_capture", ::run_runtime_tag_capture_cases);
	const bool runtime_tag_retirement_passed = run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);
	const bool restored_participant_passed = run_suite("restored_participant", ::run_restored_participant_cases);
	const bool restored_sequence_passed = run_suite("restored_sequence", ::run_restored_sequence_cases);
	const bool navigation_request_passed = run_suite("navigation_request", ::run_navigation_request_cases);
	const bool sequence_epoch_passed = run_suite("sequence_epoch", ::run_sequence_epoch_cases);
	const bool sequence_sibling_passed = run_suite("sequence_sibling", ::run_sequence_sibling_cases);
	const bool sequence_reservations_passed = run_suite("sequence_reservations", ::run_sequence_reservations_cases);
	const bool sequence_capture_passed = run_suite("sequence_capture", ::run_sequence_capture_cases);
	const bool sequence_capture_refusal_passed = run_suite("sequence_capture_refusal", ::run_sequence_capture_refusal_cases);
	const bool behavior_target_passed = run_suite("behavior_target", ::run_behavior_target_cases);
	const bool sequence_sharing_passed = run_suite("sequence_sharing", ::run_sequence_sharing_cases);
	const bool hearing_feed_passed = run_suite("hearing_feed", ::run_hearing_feed_cases);
	const bool hearing_feed_owner_passed = run_suite("hearing_feed_owner", ::run_hearing_feed_owner_cases);
	const bool restored_hearing_combined_passed = run_suite("restored_hearing_combined", ::run_restored_hearing_combined_cases);
	const bool terrain_sequence_passed = run_suite("terrain_sequence", ::run_terrain_sequence_cases);
	const bool terrain_sibling_passed = run_suite("terrain_sibling", ::run_terrain_sibling_cases);
	const bool terrain_bound_sibling_passed = run_suite("terrain_bound_sibling", ::run_terrain_bound_sibling_cases);
	const bool terrain_restored_passed = run_suite("terrain_restored", ::run_terrain_restored_cases);
	const bool terrain_shared_sequence_passed = run_suite("terrain_shared_sequence", ::run_terrain_shared_sequence_cases);

	return runtime_tag_start_passed && runtime_tag_restore_passed && runtime_tag_capture_passed && runtime_tag_retirement_passed && restored_participant_passed
			&& restored_sequence_passed && navigation_request_passed && sequence_epoch_passed
			&& sequence_sibling_passed && sequence_reservations_passed
			&& sequence_capture_passed && sequence_capture_refusal_passed && behavior_target_passed
			&& sequence_sharing_passed
			&& hearing_feed_passed && hearing_feed_owner_passed && restored_hearing_combined_passed && terrain_sequence_passed
			&& terrain_sibling_passed && terrain_bound_sibling_passed && terrain_restored_passed
			&& terrain_shared_sequence_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
