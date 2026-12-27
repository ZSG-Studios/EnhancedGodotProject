#pragma once

#include "session_timer_cases.h"
#include "session_timer_rejection_cases.h"
#include "session_timer_lifetime_cases.h"
#include "session_timer_limit_cases.h"

#include <exception>

inline bool run_session_timers_cases() {
	// Finish all four cases before handing unexpected exceptions to Session.
	std::exception_ptr first;
	const auto invoke = [&first](bool (*run)()) {
		try {
			return run();
		} catch (...) {
			if (!first) {
				first = std::current_exception();
			}
			return false;
		}
	};
	const bool normal = invoke(::run_session_timer_cases);
	const bool rejection = invoke(::run_session_timer_rejection_cases);
	const bool lifetime = invoke(::run_session_timer_lifetime_cases);
	const bool limit = invoke(::run_session_timer_limit_cases);
	if (first) {
		std::rethrow_exception(first);
	}
	return normal && rejection && lifetime && limit;
}
