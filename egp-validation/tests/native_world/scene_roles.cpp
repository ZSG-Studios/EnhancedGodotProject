#include "scene_role_cases.h"
#include "scene_role_membership_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		(passed ? std::cout : std::cerr) << "native_world_scene_roles: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cerr << "native_world_scene_roles: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool scene_role_passed = run_suite("scene_role", ::run_scene_role_cases);
	const bool scene_role_membership_passed = run_suite("scene_role_membership", ::run_scene_role_membership_cases);

	return scene_role_passed && scene_role_membership_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
