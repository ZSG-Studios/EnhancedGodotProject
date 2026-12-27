#include "dedicated_runtime_cases.h"
#include "dedicated_bootstrap_cases.h"
#include "dedicated_tag_success_cases.h"
#include "dedicated_physics_cases.h"
#include "hearing_cases.h"
#include "hearing_refusal_cases.h"

#include <cstdlib>
#include <iostream>

int main() {
	bool runtime_passed = false;
	try {
		if (!::run_dedicated_runtime_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: runtime: FAIL\n";
		} else {
			std::cout << "native_world_dedicated_lifecycle: runtime: PASS\n";
			runtime_passed = true;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: runtime: FAIL (unexpected exception)\n";
	}

	bool bootstrap_passed = false;
	try {
		if (!::run_dedicated_bootstrap_cases() || !::run_dedicated_tag_success_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: bootstrap: FAIL\n";
		} else {
			std::cout << "native_world_dedicated_lifecycle: bootstrap: PASS\n";
			bootstrap_passed = true;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: bootstrap: FAIL (unexpected exception)\n";
	}

	bool physics_passed = false;
	try {
		if (!::run_dedicated_physics_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: physics: FAIL\n";
		} else {
			std::cout << "native_world_dedicated_lifecycle: physics: PASS\n";
			physics_passed = true;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: physics: FAIL (unexpected exception)\n";
	}

	bool hearing_passed = false;
	try {
		if (!::run_hearing_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: hearing: FAIL\n";
		} else {
			std::cout << "native_world_dedicated_lifecycle: hearing: PASS\n";
			hearing_passed = true;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: hearing: FAIL (unexpected exception)\n";
	}

	bool hearing_refusal_passed = false;
	try {
		if (!::run_hearing_refusal_cases()) {
			std::cerr << "native_world_dedicated_lifecycle: hearing_refusal: FAIL\n";
		} else {
			std::cout << "native_world_dedicated_lifecycle: hearing_refusal: PASS\n";
			hearing_refusal_passed = true;
		}
	} catch (...) {
		std::cerr << "native_world_dedicated_lifecycle: hearing_refusal: FAIL (unexpected exception)\n";
	}

	return runtime_passed && bootstrap_passed && physics_passed && hearing_passed && hearing_refusal_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
