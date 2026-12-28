/**************************************************************************/
/*  test_jolt_2d_helpers.h                                                */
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

#include "servers/physics_2d/physics_server_2d.h"
#include "servers/physics_2d/physics_server_2d_manager.h"
#include "tests/test_macros.h"

#include "core/templates/hashfuncs.h"
#include "core/templates/local_vector.h"

// Shared helpers of the Jolt Physics 2D tests (PLAN-B 9). Owned by WP1; the other packages' tests read them.
// Test headers are compiled into tests/test_main.cpp, which has no Jolt include paths: use only the PhysicsServer2D
// API and the Jolt-free headers of the 2D adapter here.
namespace TestJolt2D {

inline constexpr const char *SERVER_NAME = "Jolt Physics";
inline constexpr real_t STEP = real_t(1.0 / 60.0);

// Positions and lengths compare within 0.01 px unless a test says otherwise.
inline constexpr real_t PX_TOLERANCE = real_t(0.01);

inline bool is_near(real_t p_a, real_t p_b, real_t p_tolerance = PX_TOLERANCE) {
	return Math::abs(p_a - p_b) <= p_tolerance;
}

inline bool is_near(const Vector2 &p_a, const Vector2 &p_b, real_t p_tolerance = PX_TOLERANCE) {
	return is_near(p_a.x, p_b.x, p_tolerance) && is_near(p_a.y, p_b.y, p_tolerance);
}

// A fresh Jolt 2D server with one active space. Gravity and damping start at zero so that motion is exactly what a
// test sets; a test that wants Godot's defaults sets them through `set_default_area`.
class ServerScope {
public:
	PhysicsServer2D *server = nullptr;
	RID space;

	// Everything a test makes through the scope is freed with it, bodies before shapes, so nothing leaks.
	LocalVector<RID> bodies;
	LocalVector<RID> shapes;

	ServerScope() {
		server = PhysicsServer2DManager::get_singleton()->new_server(SERVER_NAME);
		REQUIRE_OR_RETURN(server != nullptr, "The Jolt Physics 2D server is not registered.");

		server->init();
		space = server->space_create();
		server->space_set_active(space, true);

		set_default_area(Vector2(0, 1), real_t(0.0), real_t(0.0), real_t(0.0));
	}

	~ServerScope() {
		if (server == nullptr) {
			return;
		}
		for (uint32_t i = bodies.size(); i > 0; i--) {
			server->free_rid(bodies[i - 1]);
		}
		for (uint32_t i = shapes.size(); i > 0; i--) {
			server->free_rid(shapes[i - 1]);
		}
		server->free_rid(space);
		server->finish();
		memdelete(server);
	}

	void set_default_area(const Vector2 &p_gravity_vector, real_t p_gravity, real_t p_linear_damp, real_t p_angular_damp) {
		server->area_set_param(space, PS2DE::AREA_PARAM_GRAVITY_VECTOR, p_gravity_vector);
		server->area_set_param(space, PS2DE::AREA_PARAM_GRAVITY, p_gravity);
		server->area_set_param(space, PS2DE::AREA_PARAM_LINEAR_DAMP, p_linear_damp);
		server->area_set_param(space, PS2DE::AREA_PARAM_ANGULAR_DAMP, p_angular_damp);
	}

	void step(int p_count = 1, real_t p_step = STEP) {
		for (int i = 0; i < p_count; i++) {
			server->step(p_step);
			server->flush_queries();
		}
	}

	RID add_body(PS2DE::BodyMode p_mode, const Transform2D &p_transform, RID p_shape = RID(), const Transform2D &p_shape_transform = Transform2D()) {
		const RID body = server->body_create();
		server->body_set_mode(body, p_mode);

		if (p_shape.is_valid()) {
			server->body_add_shape(body, p_shape, p_shape_transform);
		}

		server->body_set_state(body, PS2DE::BODY_STATE_TRANSFORM, p_transform);
		server->body_set_space(body, space);
		bodies.push_back(body);
		return body;
	}

	RID circle(real_t p_radius) {
		const RID shape = server->circle_shape_create();
		server->shape_set_data(shape, p_radius);
		shapes.push_back(shape);
		return shape;
	}

	RID rectangle(const Vector2 &p_half_extents) {
		const RID shape = server->rectangle_shape_create();
		server->shape_set_data(shape, p_half_extents);
		shapes.push_back(shape);
		return shape;
	}

	Transform2D get_transform(RID p_body) const {
		return server->body_get_state(p_body, PS2DE::BODY_STATE_TRANSFORM);
	}

	Vector2 get_linear_velocity(RID p_body) const {
		return server->body_get_state(p_body, PS2DE::BODY_STATE_LINEAR_VELOCITY);
	}

	real_t get_angular_velocity(RID p_body) const {
		return server->body_get_state(p_body, PS2DE::BODY_STATE_ANGULAR_VELOCITY);
	}
};

// T-DET harness. Hashes the exact bits of each body's transform and velocities, in the order given, so two runs that
// differ in any bit give different hashes.
inline uint32_t hash_body_states(const ServerScope &p_scope, const LocalVector<RID> &p_bodies) {
	uint32_t hash = HASH_MURMUR3_SEED;

	for (const RID &body : p_bodies) {
		const Transform2D transform = p_scope.get_transform(body);
		const Vector2 linear_velocity = p_scope.get_linear_velocity(body);
		const real_t angular_velocity = p_scope.get_angular_velocity(body);

		const real_t values[] = {
			transform.columns[0].x, transform.columns[0].y,
			transform.columns[1].x, transform.columns[1].y,
			transform.columns[2].x, transform.columns[2].y,
			linear_velocity.x, linear_velocity.y,
			angular_velocity
		};

		hash = hash_murmur3_buffer(values, static_cast<int64_t>(sizeof(values)), hash);
	}

	return hash;
}

// The T-DET scene: a static floor and a grid of circles and boxes thrown at it with fixed, varied velocities.
// Gravity (980 px/s² down) and damping (linear 0.1, angular 1.0) are Godot's 2D defaults, set explicitly because the
// test scope starts with none. Bodies are created and join the space in a fixed order (PLAN-B D9).
inline LocalVector<RID> build_determinism_scene(ServerScope &p_scope, int p_columns = 6, int p_rows = 5) {
	LocalVector<RID> bodies;

	p_scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.1), real_t(1.0));

	const RID floor_shape = p_scope.rectangle(Vector2(2000, 20));
	p_scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(0, 600)), floor_shape);

	const RID circle_shape = p_scope.circle(real_t(12.0));
	const RID box_shape = p_scope.rectangle(Vector2(10, 14));

	for (int row = 0; row < p_rows; row++) {
		for (int column = 0; column < p_columns; column++) {
			const int index = row * p_columns + column;
			const bool use_circle = (index % 2) == 0;
			const Vector2 position(real_t(-300 + column * 60 + (row % 2) * 17), real_t(100 + row * 50));
			const real_t rotation = real_t(index) * real_t(0.13);

			const RID body = p_scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(rotation, position), use_circle ? circle_shape : box_shape);
			p_scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(real_t((index * 37) % 200 - 100), real_t((index * 53) % 120 - 60)));
			p_scope.server->body_set_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t((index % 7) - 3) * real_t(0.5));
			bodies.push_back(body);
		}
	}

	return bodies;
}

} // namespace TestJolt2D
