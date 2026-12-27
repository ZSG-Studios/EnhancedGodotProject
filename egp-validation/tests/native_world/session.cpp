#include "standalone_cases.h"
#include "tick_cases.h"
#include "checkpoint_cases.h"
#include "frame_cases.h"
#include "play_cases.h"
#include "standalone_physics_cases.h"
#include "cooked_scene_cases.h"
#include "cooked_start_cases.h"
#include "cooked_generic_cases.h"
#include "prefab_play_cook_cases.h"
#include "signal_start_cases.h"
#include "behavior_player_cases.h"
#include "standalone_player_cases.h"
#include "signal_progress_cases.h"
#include "behavior_sequence_cases.h"
#include "sequence_resume_cases.h"
#include "standalone_sequence_cases.h"
#include "session_timers_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		std::cout << "native_world_session: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cout << "native_world_session: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

} // namespace

int main() {
	const bool standalone_passed = run_suite("standalone", ::run_standalone_cases);
	const bool tick_passed = run_suite("tick", ::run_tick_cases);
	const bool checkpoint_passed = run_suite("checkpoint", ::run_checkpoint_cases);
	const bool frame_passed = run_suite("frame", ::run_frame_cases);
	const bool play_passed = run_suite("play", ::run_play_cases);
	const bool standalone_physics_passed = run_suite("standalone_physics", ::run_standalone_physics_cases);
	const bool cooked_scene_passed = run_suite("cooked_scene", ::run_cooked_scene_cases);
	const bool cooked_start_passed = run_suite("cooked_start", ::run_cooked_start_cases);
	const bool cooked_generic_passed = run_suite("cooked_generic", ::run_cooked_generic_cases);
	const bool prefab_play_cook_passed = run_suite("prefab_play_cook", ::run_prefab_play_cook_cases);
	const bool signal_start_passed = run_suite("signal_start", ::run_signal_start_cases);
	const bool behavior_player_passed = run_suite("behavior_player", ::run_behavior_player_cases);
	const bool standalone_player_passed = run_suite("standalone_player", ::run_standalone_player_cases);
	const bool signal_progress_passed = run_suite("signal_progress", ::run_signal_progress_cases);
	const bool behavior_sequence_passed = run_suite("behavior_sequence", ::run_behavior_sequence_cases);
	const bool sequence_resume_passed = run_suite("sequence_resume", ::run_sequence_resume_cases);
	const bool standalone_sequence_passed = run_suite("standalone_sequence", ::run_standalone_sequence_cases);
	const bool session_timers_passed = run_suite("session_timers", ::run_session_timers_cases);

	return standalone_passed && tick_passed && checkpoint_passed && frame_passed && play_passed && standalone_physics_passed
			&& cooked_scene_passed && cooked_start_passed
			&& cooked_generic_passed && prefab_play_cook_passed && signal_start_passed
			&& behavior_player_passed && standalone_player_passed && signal_progress_passed
			&& behavior_sequence_passed && sequence_resume_passed && standalone_sequence_passed
			&& session_timers_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
