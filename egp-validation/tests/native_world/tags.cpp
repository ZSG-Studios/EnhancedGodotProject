#include "tag_snapshot_cases.h"
#include "tag_lifetime_cases.h"
#include "tag_checkpoint_cases.h"
#include "tag_delta_cases.h"

#include <iostream>

namespace {

struct Suite {
	const char *name;
	bool (*run)();
};

constexpr Suite suites[] = {
	{ "tag_snapshot", ::run_tag_snapshot_cases },
	{ "tag_lifetime", ::run_tag_lifetime_cases },
	{ "tag_checkpoint", ::run_tag_checkpoint_cases },
	{ "tag_delta", ::run_tag_delta_cases },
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
		std::cout << "native_world_tags: " << suite.name << ": " << result << '\n';
		all_passed = all_passed && passed;
	}
	return all_passed ? 0 : 1;
}
