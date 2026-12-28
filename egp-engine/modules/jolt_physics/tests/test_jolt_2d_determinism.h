/**************************************************************************/
/*  test_jolt_2d_determinism.h                                            */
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

#include "test_jolt_2d_helpers.h"

#include "core/string/print_string.h"
#include "core/variant/variant.h"

// T-DET harness (PLAN-B 9, D9): the same scene, stepped the same way, gives bit-identical body states run after run
// in one process. The scene has gravity, damping and real shapes: bodies fall, collide with the floor and each other,
// and come to rest. This test checks repeatability on one platform only. WP6 owns the cross-platform gate: the Windows
// hash printed below must equal the Linux one, which needs JPH_CROSS_PLATFORM_DETERMINISTIC (PLAN-C D1).
namespace TestJolt2DDeterminism {

using namespace TestJolt2D;

// Puts the scene's hash after p_steps steps in r_hash; false, with the failure reported, when there is no server, so no
// hash is made up for the gate to read.
inline bool run_determinism_scene(int p_steps, uint32_t &r_hash) {
	ServerScope scope;
	REQUIRE_OR_RETURN_VALUE(scope.server != nullptr, "The Jolt Physics 2D server is not registered.", false);
	const LocalVector<RID> bodies = build_determinism_scene(scope);

	scope.step(p_steps);

	r_hash = hash_body_states(scope, bodies);
	return true;
}

TEST_CASE("[Modules][JoltPhysics2D] T-DET1 The same scene gives the same state every run") {
	uint32_t first = 0;
	uint32_t second = 0;
	uint32_t third = 0;
	REQUIRE_OR_RETURN(run_determinism_scene(180, first), "The first run made no hash.");
	REQUIRE_OR_RETURN(run_determinism_scene(180, second), "The second run made no hash.");
	REQUIRE_OR_RETURN(run_determinism_scene(180, third), "The third run made no hash.");

	CHECK(first == second);
	CHECK(second == third);

	// The hash is printed so runs on Windows and Linux can be compared (the WP6 gate reads this line).
	print_line(vformat("EGP_JOLT2D_TDET_HASH steps=180 hash=%d", static_cast<int64_t>(first)));
}

TEST_CASE("[Modules][JoltPhysics2D] T-DET2 The scene moves, so the hash is not trivially constant") {
	uint32_t start = 0;
	uint32_t later = 0;
	REQUIRE_OR_RETURN(run_determinism_scene(0, start), "The run at step 0 made no hash.");
	REQUIRE_OR_RETURN(run_determinism_scene(30, later), "The run at step 30 made no hash.");

	CHECK(start != later);
}

} // namespace TestJolt2DDeterminism
