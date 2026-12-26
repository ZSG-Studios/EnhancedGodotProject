#include "dedicated_runtime_cases.h"
#include "dedicated_bootstrap_cases.h"
#include "dedicated_tag_success_cases.h"

#include <cstdlib>
#include <iostream>

int main() {
	try {
		if (!::run_dedicated_runtime_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: runtime: FAIL\n";
			return EXIT_FAILURE;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: runtime: FAIL (unexpected exception)\n";
		return EXIT_FAILURE;
	}

	std::cout << "native_world_dedicated_lifecycle: runtime: PASS\n";

	try {
		if (!::run_dedicated_bootstrap_cases() || !::run_dedicated_tag_success_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: bootstrap: FAIL\n";
			return EXIT_FAILURE;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: bootstrap: FAIL (unexpected exception)\n";
		return EXIT_FAILURE;
	}

	std::cout << "native_world_dedicated_lifecycle: bootstrap: PASS\n";
	return EXIT_SUCCESS;
}
