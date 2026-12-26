#include "runtime_tag_start_cases.h"
#include "runtime_tag_restore_cases.h"
#include "runtime_tag_capture_cases.h"
#include "runtime_tag_retirement_cases.h"
#include "restored_participant_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_runtime_tags: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_runtime_tags: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool runtime_tag_start_passed = run_suite("runtime_tag_start", ::run_runtime_tag_start_cases);
	const bool runtime_tag_restore_passed = run_suite("runtime_tag_restore", ::run_runtime_tag_restore_cases);
	const bool runtime_tag_capture_passed = run_suite("runtime_tag_capture", ::run_runtime_tag_capture_cases);
	const bool runtime_tag_retirement_passed = run_suite("runtime_tag_retirement", ::run_runtime_tag_retirement_cases);
	const bool restored_participant_passed = run_suite("restored_participant", ::run_restored_participant_cases);

	return runtime_tag_start_passed && runtime_tag_restore_passed && runtime_tag_capture_passed && runtime_tag_retirement_passed && restored_participant_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
