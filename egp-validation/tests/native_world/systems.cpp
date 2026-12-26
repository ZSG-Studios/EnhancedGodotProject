#include "component_cases.h"
#include "delta_cases.h"
#include "document_cases.h"
#include "fixed_step_cases.h"
#include "system_cases.h"
#include "transform_cases.h"
#include "commit_cases.h"
#include "storage_cases.h"
#include "ordering_cases.h"

#include <iostream>

namespace {

struct Suite {
	const char *name;
	bool (*run)();
};

constexpr Suite suites[] = {
	{ "component", ::run_component_cases },
	{ "delta", ::run_delta_cases },
	{ "document", ::run_document_cases },
	{ "fixed_step", ::run_fixed_step_cases },
	{ "system", ::run_system_cases },
	{ "transform", ::run_transform_cases },
	{ "commit", ::run_commit_cases },
	{ "storage", ::run_storage_cases },
	{ "ordering", ::run_ordering_cases },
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
		std::cout << "native_world_systems: " << suite.name << ": " << result << '\n';
		all_passed = all_passed && passed;
	}
	return all_passed ? 0 : 1;
}
