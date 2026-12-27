#if !defined(__cpp_exceptions) && !defined(_CPPUNWIND)
#error "Session observer checks require C++ exceptions"
#endif

#include "session_multitick_cases.h"
#include "session_observer_edge_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

enum class Result { Passed, Failed, Threw };

Result attempt(bool (*run)()) noexcept {
	try {
		return run() ? Result::Passed : Result::Failed;
	} catch (...) {
		return Result::Threw;
	}
}

void report(const char *name, Result result) {
	const bool passed = result == Result::Passed;
	(passed ? std::cout : std::cerr) << "native_world_session_observer: " << name << ": "
			<< (passed ? "PASS" : result == Result::Threw ? "FAIL (unexpected exception)" : "FAIL") << '\n';
}

} // namespace

int main() {
	const Result multitick = attempt(run_session_multitick_cases);
	const Result edges = attempt(run_session_observer_edge_cases);
	report("session_multitick", multitick);
	report("session_observer_edge", edges);
	return multitick == Result::Passed && edges == Result::Passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
