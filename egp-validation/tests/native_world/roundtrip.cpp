#include "authoring_snapshot_cases.h"
#include "history_reopen_cases.h"
#include "physics_pose_cases.h"
#include "registry_identity_cases.h"
#include "authoring_image_cases.h"
#include "authoring_image_conflict_cases.h"

#include <iostream>

namespace {

struct Suite {
	const char *name;
	bool (*run)();
};

constexpr Suite suites[] = {
	{ "authoring_snapshot", ::run_authoring_snapshot_cases },
	{ "history_reopen", ::run_history_reopen_cases },
	{ "physics_pose", ::run_physics_pose_cases },
	{ "registry_identity", ::run_registry_identity_cases },
	{ "authoring_image", ::run_authoring_image_cases },
	{ "authoring_image_conflict", ::run_authoring_image_conflict_cases },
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
		std::cout << "native_world_roundtrip: " << suite.name << ": " << result << '\n';
		all_passed = all_passed && passed;
	}
	return all_passed ? 0 : 1;
}
