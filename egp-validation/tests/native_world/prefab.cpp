#include "prefab_edit_cases.h"
#include "prefab_definition_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_prefab: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_prefab: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool edit_passed = run_suite("prefab_edit", ::run_prefab_edit_cases);
	const bool definition_passed = run_suite("prefab_definition", ::run_prefab_definition_cases);

	return edit_passed && definition_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
