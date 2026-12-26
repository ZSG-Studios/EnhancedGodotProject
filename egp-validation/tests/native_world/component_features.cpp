#include "sparse_tag_cases.h"
#include "timeline_cases.h"
#include "component_buffer_cases.h"
#include "field_migration_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_component_features: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_component_features: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool sparse_tag_passed = run_suite("sparse_tag", ::run_sparse_tag_cases);
	const bool timeline_passed = run_suite("timeline", ::run_timeline_cases);
	const bool component_buffer_passed = run_suite("component_buffer", ::run_component_buffer_cases);
	const bool field_migration_passed = run_suite("field_migration", ::run_field_migration_cases);

	return sparse_tag_passed && timeline_passed && component_buffer_passed && field_migration_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
