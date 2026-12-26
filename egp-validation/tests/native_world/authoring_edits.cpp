#include "history_branch_cases.h"
#include "prefab_inspector_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_authoring_edits: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_authoring_edits: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool history_branch_passed = run_suite("history_branch", ::run_history_branch_cases);
	const bool prefab_inspector_passed = run_suite("prefab_inspector", ::run_prefab_inspector_cases);

	return history_branch_passed && prefab_inspector_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
