#include "inspector_cases.h"
#include "cell_cases.h"
#include "play_cases.h"
#include "history_cases.h"
#include "document_cases.h"

#include <iostream>

namespace {

struct Suite {
	const char *name;
	bool (*run)();
};

constexpr Suite suites[] = {
	{ "inspector", ::run_inspector_cases },
	{ "cell", ::run_cell_cases },
	{ "play", ::run_play_cases },
	{ "history", ::run_history_cases },
	{ "document", ::run_document_cases },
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
		std::cout << "native_world_authoring: " << suite.name << ": " << result << '\n';
		all_passed = all_passed && passed;
	}
	return all_passed ? 0 : 1;
}
