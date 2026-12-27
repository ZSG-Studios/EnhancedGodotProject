#pragma once

#include "session_timer_cases.h"
#include "session_timer_rejection_cases.h"
#include "session_timer_lifetime_cases.h"
#include "session_timer_limit_cases.h"
#include "session_timer_rate_cases.h"
#include "session_timer_live_rate_cases.h"
#include "session_timer_tick_input_cases.h"
#include "session_timer_rate_limits_cases.h"
#include "session_timer_terminal_cases.h"
#include "session_timer_history_limit_cases.h"
#include "session_timer_switch_cases.h"
#include "session_timer_switch_rejection_cases.h"
#include "session_timer_switch_rate_cases.h"
#include "session_timer_switch_terminal_cases.h"
#include "character_receiver_cases.h"
#include "character_receiver_rejection_cases.h"
#include "character_receiver_cycle_cases.h"

#include <exception>

inline bool run_session_timers_cases() {
	// Finish every case before handing unexpected exceptions to Session.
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
	const bool rate = invoke(::run_session_timer_rate_cases);
	const bool live_rate = invoke(::run_session_timer_live_rate_cases);
	const bool tick_input = invoke(::run_session_timer_tick_input_cases);
	const bool rate_limits = invoke(::run_session_timer_rate_limits_cases);
	const bool terminal = invoke(::run_session_timer_terminal_cases);
	const bool history_limit = invoke(::run_session_timer_history_limit_cases);
	const bool switch_normal = invoke(::run_session_timer_switch_cases);
	const bool switch_rejection = invoke(::run_session_timer_switch_rejection_cases);
	const bool switch_rate = invoke(::run_session_timer_switch_rate_cases);
	const bool switch_terminal = invoke(::run_session_timer_switch_terminal_cases);
	const bool character_receiver = invoke(::run_character_receiver_cases);
	const bool character_rejection = invoke(::run_character_receiver_rejection_cases);
	const bool character_cycle = invoke(::run_character_receiver_cycle_cases);
	if (first) {
		std::rethrow_exception(first);
	}
	return normal && rejection && lifetime && limit && rate && live_rate && tick_input && rate_limits && terminal && history_limit &&
			switch_normal && switch_rejection && switch_rate && switch_terminal &&
			character_receiver && character_rejection && character_cycle;
}
