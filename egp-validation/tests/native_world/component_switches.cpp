#include "switch_publication_cases.h"
#include "switch_store_cases.h"
#include "switch_frame_cases.h"
#include "switch_stream_cases.h"
#include "character_replacement_cases.h"
#include "character_replacement_rejection_cases.h"
#include "character_replacement_slots_cases.h"

#include <cstdlib>
#include <exception>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_component_switches: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_component_switches: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

bool run_switch_store_group() {
	bool passed = true;
	std::exception_ptr first_exception;
	bool (*const cases[])() = {
		::run_switch_store_cases,
		::run_character_replacement_cases,
		::run_character_replacement_rejection_cases,
		::run_character_replacement_slots_cases,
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
	const bool switch_publication_passed = run_suite("switch_publication", ::run_switch_publication_cases);
	const bool switch_store_passed = run_suite("switch_store", run_switch_store_group);
	const bool switch_frame_passed = run_suite("switch_frame", ::run_switch_frame_cases);
	const bool switch_stream_passed = run_suite("switch_stream", ::run_switch_stream_cases);

	return switch_publication_passed && switch_store_passed && switch_frame_passed && switch_stream_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
