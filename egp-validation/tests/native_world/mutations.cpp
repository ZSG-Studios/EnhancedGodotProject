#include "structural_cases.h"
#include "timer_cases.h"
#include "character_timer_cases.h"
#include "change_stream_cases.h"
#include "scene_operation_cases.h"
#include "scene_role_deletion_cases.h"

#include <cstdlib>
#include <exception>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_mutations: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_mutations: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

bool run_timer_group() {
	bool passed = true;
	std::exception_ptr first_exception;
	bool (*const cases[])() = {
		::run_timer_cases,
		::run_character_timer_cases,
	};
	for (auto run_case : cases) {
		try {
			if (!run_case()) {
				passed = false;
			}
		} catch (...) {
			if (!first_exception) {
				first_exception = std::current_exception();
			}
		}
	}
	if (first_exception) {
		std::rethrow_exception(first_exception);
	}
	return passed;
}

} // namespace

int main() {
	const bool structural_passed = run_suite("structural", ::run_structural_cases);
	const bool timer_passed = run_suite("timer", run_timer_group);
	const bool change_stream_passed = run_suite("change_stream", ::run_change_stream_cases);
	const bool scene_operation_passed = run_suite("scene_operation", ::run_scene_operation_cases);
	const bool scene_role_deletion_passed = run_suite("scene_role_deletion", ::run_scene_role_deletion_cases);

	return structural_passed && timer_passed && change_stream_passed && scene_operation_passed && scene_role_deletion_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
