#include "survival_cases.h"
#include "level_cases.h"
#include "restore_clock_cases.h"
#include "core/egp_world/document_history.h"

// The hierarchy fixture constructs a document edit. The scheduler's Reparent
// command is also visible through the restore-clock fixture.
namespace egp::native_world_test::hierarchy_cases {
using documents::Reparent;
}

#include "hierarchy_cases.h"
#include "viewport_cases.h"

#include <iostream>

namespace {

struct Suite {
	const char *name;
	bool (*run)();
};

constexpr Suite suites[] = {
	{ "survival", ::run_survival_cases },
	{ "level", ::run_level_cases },
	{ "restore_clock", ::run_restore_clock_cases },
	{ "hierarchy", ::run_hierarchy_cases },
	{ "viewport", ::run_viewport_cases },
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
		std::cout << "native_world_continuity: " << suite.name << ": " << result << '\n';
		all_passed = all_passed && passed;
	}
	return all_passed ? 0 : 1;
}
