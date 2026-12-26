#include "read_frame_cases.h"
#include "component_validation_cases.h"
#include "change_stream_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_observers: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_observers: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool read_frame_passed = run_suite("read_frame", ::run_read_frame_cases);
	const bool component_validation_passed = run_suite("component_validation", ::run_component_validation_cases);
	const bool change_stream_passed = run_suite("change_stream", ::run_change_stream_cases);

	return read_frame_passed && component_validation_passed && change_stream_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
