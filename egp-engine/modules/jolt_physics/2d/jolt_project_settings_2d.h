/**************************************************************************/
/*  jolt_project_settings_2d.h                                            */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#pragma once

// Project settings of the Jolt-backed PhysicsServer2D, under `physics/jolt_physics_2d/`.
// Lengths are in metres unless the name says otherwise; the server converts pixels with `pixels_per_meter`.
// This header must not include Jolt: engine tests include it to check the unit conversions. The temporary allocator is
// shared with the 3D server and sized by `physics/jolt_physics_3d/limits/temporary_memory_buffer_size`.
class JoltProjectSettings2D {
public:
	inline static float pixels_per_meter = 100.0f;
	inline static float shape_half_depth = 1.0f;

	inline static int simulation_position_steps = 2;
	inline static bool use_enhanced_internal_edge_removal_for_bodies = true;
	inline static bool generate_all_kinematic_contacts = false;
	inline static float ccd_movement_threshold = 0.75f;
	inline static float ccd_max_penetration = 0.25f;
	inline static bool body_pair_contact_cache_enabled = true;
	inline static float body_pair_cache_distance_sq = 0.000001f;
	inline static float body_pair_cache_angle_cos_div2 = 0.99984769515639123915701155881391f;

	inline static bool use_enhanced_internal_edge_removal_for_motion_queries = true;
	inline static int motion_query_recovery_iterations = 4;
	inline static float motion_query_recovery_amount = 0.4f;

	inline static float active_edge_threshold_cos = 0.64278760968653932632264340990726f;

	enum MixingRule : int {
		MIXING_RULE_GODOT,
		MIXING_RULE_ALTERNATIVE,
	};

	// Friction: GODOT = abs(min(a, b)), ALTERNATIVE = sqrt(a * b). Restitution: GODOT = clamp(a + b, 0, 1), ALTERNATIVE = max(a, b).
	inline static MixingRule friction_mixing_rule = MIXING_RULE_GODOT;
	inline static MixingRule restitution_mixing_rule = MIXING_RULE_GODOT;

	inline static int joint_world_node = 0;

	inline static float world_boundary_shape_size = 2000.0f;
	inline static int max_bodies = 10240;
	inline static int max_body_pairs = 65536;
	inline static int max_contact_constraints = 20480;

	static void register_settings();
	static void read_settings();

	// Moves a pixels-per-metre value from the former Box2D server once; called by register_settings().
	static void migrate_box2d_settings();

	// Drops the settings that Godot's own physics/2d settings replaced, warning in the editor; called by register_settings().
	static void remove_replaced_settings();
};
