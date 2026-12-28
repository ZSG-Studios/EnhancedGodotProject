/**************************************************************************/
/*  test_jolt_2d_units.h                                                  */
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

#include "../2d/jolt_project_settings_2d.h"
#include "../2d/misc/jolt_2d_units.h"
#include "test_jolt_2d_helpers.h"

#include "core/config/project_settings.h"

// T-U1 … T-U4 (PLAN-B 9): units, rotation sign, the empty space and the Box2D migration. Owned by WP1.
namespace TestJolt2DUnits {

using namespace TestJolt2D;

// Restores pixels-per-metre after a test changes it.
class PixelsPerMeterScope {
	float saved = JoltProjectSettings2D::pixels_per_meter;

public:
	explicit PixelsPerMeterScope(float p_pixels_per_meter) {
		JoltProjectSettings2D::pixels_per_meter = p_pixels_per_meter;
	}

	~PixelsPerMeterScope() {
		JoltProjectSettings2D::pixels_per_meter = saved;
	}
};

TEST_CASE("[Modules][JoltPhysics2D] T-U1 Unit conversions round-trip") {
	SUBCASE("Default of 100 pixels per metre") {
		const PixelsPerMeterScope ppm(100.0f);

		CHECK(JoltUnits2D::length_to_jolt(real_t(250.0)) == doctest::Approx(2.5f));
		CHECK(JoltUnits2D::length_to_godot(2.5f) == doctest::Approx(250.0));
		CHECK(JoltUnits2D::length_to_godot(JoltUnits2D::length_to_jolt(real_t(-1234.5))) == doctest::Approx(-1234.5));

		// Torque, angular impulse and inertia scale with k squared.
		CHECK(JoltUnits2D::area_to_jolt(real_t(10000.0)) == doctest::Approx(1.0f));
		CHECK(JoltUnits2D::area_to_godot(1.0f) == doctest::Approx(10000.0));

		// Margins never go below Jolt's 1e-4 m tolerance.
		CHECK(JoltUnits2D::margin_to_jolt(real_t(0.08)) == doctest::Approx(8.0e-4f));
		CHECK(JoltUnits2D::margin_to_jolt(real_t(0.001)) == doctest::Approx(1.0e-4f));
	}

	SUBCASE("A changed pixels-per-metre applies") {
		const PixelsPerMeterScope ppm(32.0f);

		CHECK(JoltUnits2D::length_to_jolt(real_t(64.0)) == doctest::Approx(2.0f));
		CHECK(JoltUnits2D::area_to_godot(1.0f) == doctest::Approx(1024.0));
	}

	SUBCASE("A body keeps its pixel position through the server") {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

		const Transform2D transform(real_t(0.0), Vector2(1234.5, -678.25));
		const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, transform);

		CHECK(is_near(scope.get_transform(body).get_origin(), transform.get_origin()));

		scope.step();

		CHECK(is_near(scope.get_transform(body).get_origin(), transform.get_origin()));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-U2 Rotation sign and velocity directions") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const real_t angle = real_t(0.5);
	const Vector2 origin(100, 200);
	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(angle, origin));

	SUBCASE("A set rotation reads back with the same sign and axes") {
		const Transform2D transform = scope.get_transform(body);

		CHECK(transform.get_rotation() == doctest::Approx(angle));
		CHECK(is_near(transform.columns[0], Vector2(Math::cos(angle), Math::sin(angle)), real_t(1.0e-5)));
		CHECK(is_near(transform.get_origin(), origin));
	}

	SUBCASE("A positive angular velocity increases the rotation, as in Godot (clockwise on screen, y down)") {
		scope.server->body_set_state(body, PS2DE::BODY_STATE_ANGULAR_VELOCITY, real_t(1.0));
		scope.server->body_set_state(body, PS2DE::BODY_STATE_LINEAR_VELOCITY, Vector2(60, -30));

		scope.step(60);

		const Transform2D transform = scope.get_transform(body);
		CHECK(transform.get_rotation() == doctest::Approx(angle + real_t(1.0)).epsilon(1.0e-3));
		CHECK(is_near(transform.get_origin(), origin + Vector2(60, -30), real_t(0.05)));
		CHECK(scope.get_angular_velocity(body) == doctest::Approx(1.0).epsilon(1.0e-4));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-U3 An empty space steps and its settings apply") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	SUBCASE("Stepping an empty space is quiet and counts nothing") {
		scope.step(10);

		CHECK(scope.server->get_process_info(PS2DE::INFO_ACTIVE_OBJECTS) == 0);
		CHECK(scope.server->get_process_info(PS2DE::INFO_COLLISION_PAIRS) == 0);
		CHECK(scope.server->space_get_contact_count(scope.space) == 0);
	}

	SUBCASE("Space parameters are kept and read back in pixels") {
		// contact_max_separation maps to no Jolt setting: without speculative contacts there are no separated contacts
		// for it to limit (COMPAT_OVERLOADS.md, "contact_max_separation has no effect"). It is stored and read back. 2.5
		// is not the default of 1.5, so the round trip shows.
		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_MAX_SEPARATION, real_t(2.5));
		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_MAX_SEPARATION) == doctest::Approx(2.5));

		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_MAX_ALLOWED_PENETRATION, real_t(0.3));
		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_MAX_ALLOWED_PENETRATION) == doctest::Approx(0.3));

		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_BODY_LINEAR_VELOCITY_SLEEP_THRESHOLD, real_t(2.0));
		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_LINEAR_VELOCITY_SLEEP_THRESHOLD) == doctest::Approx(2.0));

		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP, real_t(0.75));
		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_BODY_TIME_TO_SLEEP) == doctest::Approx(0.75));

		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_SOLVER_ITERATIONS, real_t(12.0));
		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_SOLVER_ITERATIONS) == doctest::Approx(12.0));

		scope.step();
	}

	SUBCASE("Parameters without a Jolt equivalent are kept and read back") {
		ERR_PRINT_OFF;
		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_RECYCLE_RADIUS, real_t(3.0));
		scope.server->space_set_param(scope.space, PS2DE::SPACE_PARAM_CONSTRAINT_DEFAULT_BIAS, real_t(0.4));
		ERR_PRINT_ON;

		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_CONTACT_RECYCLE_RADIUS) == doctest::Approx(3.0));
		CHECK(scope.server->space_get_param(scope.space, PS2DE::SPACE_PARAM_CONSTRAINT_DEFAULT_BIAS) == doctest::Approx(0.4));
	}

	SUBCASE("The space's default area takes World2D-style parameters") {
		scope.server->area_set_param(scope.space, PS2DE::AREA_PARAM_GRAVITY, real_t(980.0));
		scope.server->area_set_param(scope.space, PS2DE::AREA_PARAM_GRAVITY_VECTOR, Vector2(0, 1));

		CHECK(real_t(scope.server->area_get_param(scope.space, PS2DE::AREA_PARAM_GRAVITY)) == doctest::Approx(980.0));
		CHECK(Vector2(scope.server->area_get_param(scope.space, PS2DE::AREA_PARAM_GRAVITY_VECTOR)) == Vector2(0, 1));
	}
}

TEST_CASE("[Modules][JoltPhysics2D] T-U4 The Box2D pixels-per-metre value moves over once") {
	ProjectSettings *settings = ProjectSettings::get_singleton();
	const String jolt_key = "physics/jolt_physics_2d/units/pixels_per_meter";
	const String box2d_key = "physics/box_2d/pixels_per_meter";
	const Variant saved = settings->get_setting(jolt_key);
	const Variant initial = settings->property_get_revert(jolt_key);

	SUBCASE("A Jolt value left at its default takes the Box2D value") {
		settings->set_setting(jolt_key, initial);
		settings->set_setting(box2d_key, 50.0f);
		JoltProjectSettings2D::migrate_box2d_settings();
		CHECK(float(settings->get_setting(jolt_key)) == doctest::Approx(50.0f));
		CHECK_FALSE(settings->has_setting(box2d_key));
	}

	SUBCASE("A Jolt value the project chose is kept") {
		settings->set_setting(jolt_key, 70.0f);
		settings->set_setting(box2d_key, 50.0f);
		JoltProjectSettings2D::migrate_box2d_settings();
		CHECK(float(settings->get_setting(jolt_key)) == doctest::Approx(70.0f));
		CHECK_FALSE(settings->has_setting(box2d_key));
	}

	SUBCASE("A Box2D value that is not positive is dropped") {
		settings->set_setting(jolt_key, initial);
		settings->set_setting(box2d_key, 0.0f);
		JoltProjectSettings2D::migrate_box2d_settings();
		CHECK(settings->get_setting(jolt_key) == initial);
		CHECK_FALSE(settings->has_setting(box2d_key));
	}

	settings->set_setting(jolt_key, saved);
}

} // namespace TestJolt2DUnits
