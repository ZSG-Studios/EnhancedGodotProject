#include "authoring_discard_cases.h"
#include "authoring_discard_rejection_cases.h"
#include "authoring_discard_panel_cases.h"
#include "authoring_budget_cases.h"
#include "scene_role_history_cases.h"
#include "scene_role_migration_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_authoring_discard: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_authoring_discard: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool authoring_discard_passed = run_suite("authoring_discard", ::run_authoring_discard_cases);
	const bool authoring_discard_rejection_passed = run_suite("authoring_discard_rejection", ::run_authoring_discard_rejection_cases);
	const bool authoring_discard_panel_passed = run_suite("authoring_discard_panel", ::run_authoring_discard_panel_cases);
	const bool authoring_budget_passed = run_suite("authoring_budget", ::run_authoring_budget_cases);
	const bool scene_role_history_passed = run_suite("scene_role_history", ::run_scene_role_history_cases);
	const bool scene_role_migration_passed = run_suite("scene_role_migration", ::run_scene_role_migration_cases);

	return authoring_discard_passed && authoring_discard_rejection_passed &&
			authoring_discard_panel_passed && authoring_budget_passed && scene_role_history_passed &&
			scene_role_migration_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
