#include "runtime_cases.h"
#include "history_cases.h"
#include "component_snapshot_cases.h"
#include "presentation_cases.h"
#include "live_participant_cases.h"
#include "terrain_identity_cases.h"
#include "terrain_checkpoint_cases.h"
#include "terrain_runtime_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_runtime: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_runtime: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool runtime_passed = run_suite("runtime", ::run_runtime_cases);
	const bool history_passed = run_suite("history", ::run_history_cases);
	const bool component_snapshot_passed = run_suite("component_snapshot", ::run_component_snapshot_cases);
	const bool presentation_passed = run_suite("presentation", ::run_presentation_cases);
	const bool live_participant_passed = run_suite("live_participant", ::run_live_participant_cases);
	const bool terrain_identity_passed = run_suite("terrain_identity", ::run_terrain_identity_cases);
	const bool terrain_checkpoint_passed = run_suite("terrain_checkpoint", ::run_terrain_checkpoint_cases);
	const bool terrain_runtime_passed = run_suite("terrain_runtime", ::run_terrain_runtime_cases);

	return runtime_passed && history_passed && component_snapshot_passed && presentation_passed && live_participant_passed
			&& terrain_identity_passed && terrain_checkpoint_passed && terrain_runtime_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
