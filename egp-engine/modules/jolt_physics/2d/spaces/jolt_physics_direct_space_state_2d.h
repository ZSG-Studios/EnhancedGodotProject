/**************************************************************************/
/*  jolt_physics_direct_space_state_2d.h                                  */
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

#include "core/variant/typed_array.h"
#include "servers/physics_2d/physics_server_2d.h"
#include "servers/physics_2d/queries/physics_shape_query_parameters_2d.h"

class JoltBody2D;
class JoltSpace2D;

// PhysicsDirectSpaceState2D for Jolt Physics 2D. Contract: WP1 owns this header. WP5 owns
// jolt_physics_direct_space_state_2d.cpp (queries and body motion), and may add private helpers here.
// All values are in Godot units (pixels).
class JoltPhysicsDirectSpaceState2D final : public PhysicsDirectSpaceState2D {
	GDCLASS(JoltPhysicsDirectSpaceState2D, PhysicsDirectSpaceState2D)

	JoltSpace2D *space = nullptr;

	static void _bind_methods();

public:
	JoltPhysicsDirectSpaceState2D() = default;

	explicit JoltPhysicsDirectSpaceState2D(JoltSpace2D *p_space);

	virtual bool intersect_ray(const PS2DT::RayParameters &p_parameters, PS2DT::RayResult &r_result) override;
	virtual int intersect_point(const PS2DT::PointParameters &p_parameters, PS2DT::ShapeResult *r_results, int p_result_max) override;
	virtual int intersect_shape(const PS2DT::ShapeParameters &p_parameters, PS2DT::ShapeResult *r_results, int p_result_max) override;
	virtual bool cast_motion(const PS2DT::ShapeParameters &p_parameters, real_t &r_closest_safe, real_t &r_closest_unsafe) override;
	virtual bool collide_shape(const PS2DT::ShapeParameters &p_parameters, Vector2 *r_results, int p_result_max, int &r_result_count) override;
	virtual bool rest_info(const PS2DT::ShapeParameters &p_parameters, PS2DT::ShapeRestInfo *r_info) override;

	// PhysicsServer2D::body_test_motion, for CharacterBody2D (WP5, PLAN-B 5.6).
	bool body_test_motion(const JoltBody2D &p_body, const PS2DT::MotionParameters &p_parameters, PS2DT::MotionResult *r_result) const;

	// EGP shape casts kept from the Box2D server (PLAN-B 6.9). Defined in egp/jolt_shape_cast_2d.cpp (WP6).
	Dictionary cast_shape(const Ref<PhysicsShapeQueryParameters2D> &p_parameters);
	TypedArray<Dictionary> cast_shape_all(const Ref<PhysicsShapeQueryParameters2D> &p_parameters, int p_max_results = 32);

	JoltSpace2D &get_space() const { return *space; }
};
