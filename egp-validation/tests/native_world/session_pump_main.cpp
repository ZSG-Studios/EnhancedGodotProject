#include "session_pump_cases.h"
#include "session_pump_failure_cases.h"
#include "session_host_cases.h"
#include "session_host_60_cases.h"
#include "session_batch_cases.h"
#include "session_host_terminal_cases.h"
#include "session_host_batch_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		(passed ? std::cout : std::cerr) << "native_world_session_pump: " << name << ": "
				<< (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cerr << "native_world_session_pump: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool session_pump_passed = run_suite("session_pump", ::run_session_pump_cases);
	const bool session_pump_failure_passed = run_suite("session_pump_failure", ::run_session_pump_failure_cases);
	const bool session_host_passed = run_suite("session_host", ::run_session_host_cases);
	const bool session_host_60_passed = run_suite("session_host_60", ::run_session_host_60_cases);
	const bool session_batch_passed = run_suite("session_batch", ::run_session_batch_cases);
	const bool session_host_terminal_passed = run_suite("session_host_terminal", ::run_session_host_terminal_cases);
	const bool session_host_batch_passed = run_suite("session_host_batch", ::run_session_host_batch_cases);
	return session_pump_passed && session_pump_failure_passed && session_host_passed && session_host_60_passed && session_batch_passed && session_host_terminal_passed && session_host_batch_passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
