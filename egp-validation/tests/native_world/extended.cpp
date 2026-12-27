#include "registry_cases.h"
#include "query_cases.h"
#include "lifecycle_cases.h"
#include "oracle_cases.h"
#include "utility_selection_cases.h"

#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_extended: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_extended: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool registry_passed = run_suite("registry", ::run_registry_cases);
	const bool query_passed = run_suite("query", ::run_query_cases);
	const bool lifecycle_passed = run_suite("lifecycle", ::run_lifecycle_cases);
	const bool oracle_passed = run_suite("oracle", ::run_oracle_cases);
	const bool utility_selection_passed = run_suite("utility_selection", ::run_utility_selection_cases);
	return registry_passed && query_passed && lifecycle_passed && oracle_passed && utility_selection_passed ? 0 : 1;
}
