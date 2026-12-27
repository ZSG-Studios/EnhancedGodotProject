#include "editor_session_cases.h"
#include "manipulation_cases.h"
#include "viewport_controller_cases.h"
#include "frame_delivery_cases.h"
#include "multi_edit_cases.h"
#include "scene_role_play_cases.h"
#include "editor_cook_cases.h"
#include "cook_cache_cases.h"
#include "cook_cache_prefab_cases.h"
#include "cook_cache_order_cases.h"
#include "scene_export_entry_cases.h"
#include "export_launch_cases.h"
#include "authored_player_cases.h"
#include "play_restart_cases.h"

#include <cstdlib>
#include <iostream>

namespace {

bool run_suite(const char *name, bool (*run_cases)()) {
	try {
		const bool passed = run_cases();
		(passed ? std::cout : std::cerr) << "native_world_editor_input: " << name << ": " << (passed ? "PASS" : "FAIL") << '\n';
		return passed;
	} catch (...) {
		std::cerr << "native_world_editor_input: " << name << ": FAIL (unexpected exception)\n";
		return false;
	}
}

bool run_editor_cook_group() {
	const bool uncached = ::run_editor_cook_cases();
	const bool setup = ::run_cook_cache_prefab_setup();
	const bool cache = ::run_cook_cache_cases();
	const bool prefab = ::run_cook_cache_prefab_cases();
	const bool order = ::run_cook_cache_order_cases();
	return uncached && setup && cache && prefab && order;
}

} // namespace

int main() {
	const bool editor_session_passed = run_suite("editor_session", ::run_editor_session_cases);
	const bool manipulation_passed = run_suite("manipulation", ::run_manipulation_cases);
	const bool viewport_controller_passed = run_suite("viewport_controller", ::run_viewport_controller_cases);
	const bool frame_delivery_passed = run_suite("frame_delivery", ::run_frame_delivery_cases);
	const bool multi_edit_passed = run_suite("multi_edit", ::run_multi_edit_cases);
	const bool scene_role_play_passed = run_suite("scene_role_play", ::run_scene_role_play_cases);
	const bool editor_cook_passed = run_suite("editor_cook", run_editor_cook_group);
	const bool export_entry_passed = run_suite("export_entry", ::run_scene_export_entry_cases);
	const bool export_launch_passed = run_suite("export_launch", ::run_export_launch_cases);
	const bool authored_player_passed = run_suite("authored_player", ::run_authored_player_cases);
	const bool play_restart_passed = run_suite("play_restart", ::run_play_restart_cases);

	return editor_session_passed && manipulation_passed && viewport_controller_passed &&
			frame_delivery_passed && multi_edit_passed && scene_role_play_passed && editor_cook_passed &&
			export_entry_passed && export_launch_passed && authored_player_passed && play_restart_passed
			? EXIT_SUCCESS
			: EXIT_FAILURE;
}
