#include "scheduler_parity_cases.h"

#include <cstdlib>
#include <iostream>

int main() {
	try {
		const bool passed = ::run_scheduler_parity_cases();
		std::cout << "native_world_parity: scheduler_parity: " << (passed ? "PASS" : "FAIL") << '\n';
		return passed ? EXIT_SUCCESS : EXIT_FAILURE;
	} catch (...) {
		std::cout << "native_world_parity: scheduler_parity: FAIL (unexpected exception)\n";
		return EXIT_FAILURE;
	}
}
