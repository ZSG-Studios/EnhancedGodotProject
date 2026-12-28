/**************************************************************************/
/*  jolt_physics_server_2d.cpp                                            */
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

#include "jolt_physics_server_2d.h"

#include "../spaces/jolt_job_system.h"
#include "../spaces/jolt_temp_allocator.h"
#include "egp/jolt_rollback_2d.h"
#include "joints/jolt_damped_spring_joint_2d.h"
#include "joints/jolt_groove_joint_2d.h"
#include "joints/jolt_joint_2d.h"
#include "joints/jolt_pin_joint_2d.h"
#include "objects/jolt_area_2d.h"
#include "objects/jolt_body_2d.h"
#include "objects/jolt_physics_direct_body_state_2d.h"
#include "shapes/jolt_shape_2d.h"
#include "shapes/jolt_shape_collide_2d.h"
#include "spaces/jolt_physics_direct_space_state_2d.h"
#include "spaces/jolt_space_2d.h"

#include "core/config/engine.h"
#include "core/object/class_db.h"
#include "core/os/thread.h"

namespace {

const char *const ENGINE_SINGLETON_NAME = "JoltPhysicsServer2D";

} // namespace

JoltPhysicsServer2D::JoltPhysicsServer2D(bool p_on_separate_thread) :
		on_separate_thread(p_on_separate_thread) {
	live_servers.push_back(this);
	singleton = this;

	// Scripts reach the EGP extras through this name: the "PhysicsServer2D" singleton is a PhysicsServer2DWrapMT. Only
	// the first server registers it (tests create more). It is marked user-created so it stays out of the class
	// reference and the C# glue, like a script singleton.
	if (!Engine::get_singleton()->has_singleton(ENGINE_SINGLETON_NAME)) {
		Engine::Singleton engine_singleton(ENGINE_SINGLETON_NAME, this);
		engine_singleton.user_created = true;
		Engine::get_singleton()->add_singleton(engine_singleton);
	}
}

JoltPhysicsServer2D::~JoltPhysicsServer2D() {
	Engine *engine = Engine::get_singleton();
	const bool was_engine_singleton = engine->has_singleton(ENGINE_SINGLETON_NAME) && engine->get_singleton_object(ENGINE_SINGLETON_NAME) == this;
	if (was_engine_singleton) {
		engine->remove_singleton(ENGINE_SINGLETON_NAME);
	}

	live_servers.erase(this);
	singleton = live_servers.is_empty() ? nullptr : live_servers[live_servers.size() - 1];

	// The script singleton follows the oldest live server, the one the engine made first; it moves to the next oldest
	// only when that one is destroyed while others live.
	if (was_engine_singleton && !live_servers.is_empty()) {
		Engine::Singleton engine_singleton(ENGINE_SINGLETON_NAME, live_servers[0]);
		engine_singleton.user_created = true;
		engine->add_singleton(engine_singleton);
	}
}

RID JoltPhysicsServer2D::_shape_create(PS2DE::ShapeType p_type) {
	JoltShape2D *shape = JoltShape2D::create(p_type);
	ERR_FAIL_NULL_V(shape, RID());

	const RID rid = shape_owner.make_rid(shape);
	shape->set_rid(rid);
	return rid;
}

RID JoltPhysicsServer2D::world_boundary_shape_create() {
	return _shape_create(PS2DE::SHAPE_WORLD_BOUNDARY);
}

RID JoltPhysicsServer2D::separation_ray_shape_create() {
	return _shape_create(PS2DE::SHAPE_SEPARATION_RAY);
}

RID JoltPhysicsServer2D::segment_shape_create() {
	return _shape_create(PS2DE::SHAPE_SEGMENT);
}

RID JoltPhysicsServer2D::circle_shape_create() {
	return _shape_create(PS2DE::SHAPE_CIRCLE);
}

RID JoltPhysicsServer2D::rectangle_shape_create() {
	return _shape_create(PS2DE::SHAPE_RECTANGLE);
}

RID JoltPhysicsServer2D::capsule_shape_create() {
	return _shape_create(PS2DE::SHAPE_CAPSULE);
}

RID JoltPhysicsServer2D::convex_polygon_shape_create() {
	return _shape_create(PS2DE::SHAPE_CONVEX_POLYGON);
}

RID JoltPhysicsServer2D::concave_polygon_shape_create() {
	return _shape_create(PS2DE::SHAPE_CONCAVE_POLYGON);
}

void JoltPhysicsServer2D::shape_set_data(RID p_shape, const Variant &p_data) {
	JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);

	shape->set_data(p_data);
}

void JoltPhysicsServer2D::shape_set_custom_solver_bias(RID p_shape, real_t p_bias) {
	JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);

	shape->set_custom_solver_bias(p_bias);
}

PS2DE::ShapeType JoltPhysicsServer2D::shape_get_type(RID p_shape) const {
	const JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, PS2DE::SHAPE_CUSTOM);

	return shape->get_type();
}

Variant JoltPhysicsServer2D::shape_get_data(RID p_shape) const {
	const JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, Variant());

	return shape->get_data();
}

real_t JoltPhysicsServer2D::shape_get_custom_solver_bias(RID p_shape) const {
	const JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, real_t(0.0));

	return shape->get_custom_solver_bias();
}

bool JoltPhysicsServer2D::shape_collide(RID p_shape_A, const Transform2D &p_xform_A, const Vector2 &p_motion_A, RID p_shape_B, const Transform2D &p_xform_B, const Vector2 &p_motion_B, Vector2 *r_results, int p_result_max, int &r_result_count) {
	r_result_count = 0;

	const JoltShape2D *shape_a = shape_owner.get_or_null(p_shape_A);
	ERR_FAIL_NULL_V(shape_a, false);

	const JoltShape2D *shape_b = shape_owner.get_or_null(p_shape_B);
	ERR_FAIL_NULL_V(shape_b, false);

	return JoltShapeCollide2D::collide(*shape_a, p_xform_A, p_motion_A, *shape_b, p_xform_B, p_motion_B, r_results, p_result_max, r_result_count);
}

RID JoltPhysicsServer2D::space_create() {
	JoltSpace2D *space = memnew(JoltSpace2D(this, job_system, temp_allocator));
	const RID rid = space_owner.make_rid(space);
	space->set_rid(rid);

	const RID default_area_rid = area_create();
	JoltArea2D *default_area = area_owner.get_or_null(default_area_rid);
	ERR_FAIL_NULL_V(default_area, RID());
	space->set_default_area(default_area);
	default_area->set_space(space);

	return rid;
}

void JoltPhysicsServer2D::space_set_active(RID p_space, bool p_active) {
	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);

	space->set_active(p_active);

	if (p_active) {
		if (active_spaces.find(space) < 0) {
			active_spaces.push_back(space);
		}
	} else {
		active_spaces.erase(space);
	}
}

bool JoltPhysicsServer2D::space_is_active(RID p_space) const {
	const JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, false);

	return space->is_active();
}

void JoltPhysicsServer2D::space_set_param(RID p_space, PS2DE::SpaceParameter p_param, real_t p_value) {
	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);

	space->set_param(p_param, p_value);
}

real_t JoltPhysicsServer2D::space_get_param(RID p_space, PS2DE::SpaceParameter p_param) const {
	const JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, real_t(0.0));

	return space->get_param(p_param);
}

PhysicsDirectSpaceState2D *JoltPhysicsServer2D::space_get_direct_state(RID p_space) {
	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, nullptr);
	ERR_FAIL_COND_V_MSG((on_separate_thread && !doing_sync) || space->is_stepping(), nullptr, "Space state is inaccessible right now, wait for iteration or physics process notification.");

	return space->get_direct_state();
}

void JoltPhysicsServer2D::space_set_debug_contacts(RID p_space, int p_max_contacts) {
	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL(space);

	space->set_max_debug_contacts(p_max_contacts);
}

Vector<Vector2> JoltPhysicsServer2D::space_get_contacts(RID p_space) const {
	const JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, Vector<Vector2>());

	return space->get_debug_contacts();
}

int JoltPhysicsServer2D::space_get_contact_count(RID p_space) const {
	const JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, 0);

	return space->get_debug_contact_count();
}

RID JoltPhysicsServer2D::area_create() {
	JoltArea2D *area = memnew(JoltArea2D);
	area->set_server(this);
	const RID rid = area_owner.make_rid(area);
	area->set_rid(rid);
	return rid;
}

void JoltPhysicsServer2D::area_set_space(RID p_area, RID p_space) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	JoltSpace2D *space = nullptr;

	if (p_space.is_valid()) {
		space = space_owner.get_or_null(p_space);
		ERR_FAIL_NULL(space);
	}

	area->set_space(space);
}

RID JoltPhysicsServer2D::area_get_space(RID p_area) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, RID());

	const JoltSpace2D *space = area->get_space();
	return space != nullptr ? space->get_rid() : RID();
}

void JoltPhysicsServer2D::area_add_shape(RID p_area, RID p_shape, const Transform2D &p_transform, bool p_disabled) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);

	area->add_shape(shape, p_transform, p_disabled);
}

void JoltPhysicsServer2D::area_set_shape(RID p_area, int p_shape_idx, RID p_shape) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);

	area->set_shape(p_shape_idx, shape);
}

void JoltPhysicsServer2D::area_set_shape_transform(RID p_area, int p_shape_idx, const Transform2D &p_transform) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_shape_transform(p_shape_idx, p_transform);
}

int JoltPhysicsServer2D::area_get_shape_count(RID p_area) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);

	return area->get_shape_count();
}

RID JoltPhysicsServer2D::area_get_shape(RID p_area, int p_shape_idx) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, RID());

	const JoltShape2D *shape = area->get_shape(p_shape_idx);
	ERR_FAIL_NULL_V(shape, RID());

	return shape->get_rid();
}

Transform2D JoltPhysicsServer2D::area_get_shape_transform(RID p_area, int p_shape_idx) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, Transform2D());

	return area->get_shape_transform_scaled(p_shape_idx);
}

void JoltPhysicsServer2D::area_remove_shape(RID p_area, int p_shape_idx) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->remove_shape(p_shape_idx);
}

void JoltPhysicsServer2D::area_clear_shapes(RID p_area) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->clear_shapes();
}

void JoltPhysicsServer2D::area_set_shape_disabled(RID p_area, int p_shape_idx, bool p_disabled) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_shape_disabled(p_shape_idx, p_disabled);
}

void JoltPhysicsServer2D::area_attach_object_instance_id(RID p_area, ObjectID p_id) {
	RID area_rid = p_area;

	if (space_owner.owns(area_rid)) {
		const JoltSpace2D *space = space_owner.get_or_null(area_rid);
		area_rid = space->get_default_area()->get_rid();
	}

	JoltArea2D *area = area_owner.get_or_null(area_rid);
	ERR_FAIL_NULL(area);

	area->set_instance_id(p_id);
}

ObjectID JoltPhysicsServer2D::area_get_object_instance_id(RID p_area) const {
	RID area_rid = p_area;

	if (space_owner.owns(area_rid)) {
		const JoltSpace2D *space = space_owner.get_or_null(area_rid);
		area_rid = space->get_default_area()->get_rid();
	}

	const JoltArea2D *area = area_owner.get_or_null(area_rid);
	ERR_FAIL_NULL_V(area, ObjectID());

	return area->get_instance_id();
}

void JoltPhysicsServer2D::area_attach_canvas_instance_id(RID p_area, ObjectID p_id) {
	RID area_rid = p_area;

	if (space_owner.owns(area_rid)) {
		const JoltSpace2D *space = space_owner.get_or_null(area_rid);
		area_rid = space->get_default_area()->get_rid();
	}

	JoltArea2D *area = area_owner.get_or_null(area_rid);
	ERR_FAIL_NULL(area);

	area->set_canvas_instance_id(p_id);
}

ObjectID JoltPhysicsServer2D::area_get_canvas_instance_id(RID p_area) const {
	RID area_rid = p_area;

	if (space_owner.owns(area_rid)) {
		const JoltSpace2D *space = space_owner.get_or_null(area_rid);
		area_rid = space->get_default_area()->get_rid();
	}

	const JoltArea2D *area = area_owner.get_or_null(area_rid);
	ERR_FAIL_NULL_V(area, ObjectID());

	return area->get_canvas_instance_id();
}

void JoltPhysicsServer2D::area_set_param(RID p_area, PS2DE::AreaParameter p_param, const Variant &p_value) {
	RID area_rid = p_area;

	// A space RID addresses the space's default area (World2D sets the default gravity this way).
	if (space_owner.owns(area_rid)) {
		JoltSpace2D *space = space_owner.get_or_null(area_rid);
		area_rid = space->get_default_area()->get_rid();
		space->increment_default_area_changed_count();
	}

	JoltArea2D *area = area_owner.get_or_null(area_rid);
	ERR_FAIL_NULL(area);

	area->set_param(p_param, p_value);
}

void JoltPhysicsServer2D::area_set_transform(RID p_area, const Transform2D &p_transform) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_transform(p_transform);
}

Variant JoltPhysicsServer2D::area_get_param(RID p_area, PS2DE::AreaParameter p_param) const {
	RID area_rid = p_area;

	if (space_owner.owns(area_rid)) {
		const JoltSpace2D *space = space_owner.get_or_null(area_rid);
		area_rid = space->get_default_area()->get_rid();
	}

	const JoltArea2D *area = area_owner.get_or_null(area_rid);
	ERR_FAIL_NULL_V(area, Variant());

	return area->get_param(p_param);
}

Transform2D JoltPhysicsServer2D::area_get_transform(RID p_area) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, Transform2D());

	return area->get_transform_scaled();
}

void JoltPhysicsServer2D::area_set_collision_layer(RID p_area, uint32_t p_layer) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_collision_layer(p_layer);
}

uint32_t JoltPhysicsServer2D::area_get_collision_layer(RID p_area) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);

	return area->get_collision_layer();
}

void JoltPhysicsServer2D::area_set_collision_mask(RID p_area, uint32_t p_mask) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_collision_mask(p_mask);
}

uint32_t JoltPhysicsServer2D::area_get_collision_mask(RID p_area) const {
	const JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL_V(area, 0);

	return area->get_collision_mask();
}

void JoltPhysicsServer2D::area_set_monitorable(RID p_area, bool p_monitorable) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_monitorable(p_monitorable);
}

void JoltPhysicsServer2D::area_set_pickable(RID p_area, bool p_pickable) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_pickable(p_pickable);
}

void JoltPhysicsServer2D::area_set_monitor_callback(RID p_area, const Callable &p_callback) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_body_monitor_callback(p_callback);
}

void JoltPhysicsServer2D::area_set_area_monitor_callback(RID p_area, const Callable &p_callback) {
	JoltArea2D *area = area_owner.get_or_null(p_area);
	ERR_FAIL_NULL(area);

	area->set_area_monitor_callback(p_callback);
}

RID JoltPhysicsServer2D::body_create() {
	JoltBody2D *body = memnew(JoltBody2D);
	body->set_server(this);
	const RID rid = body_owner.make_rid(body);
	body->set_rid(rid);
	return rid;
}

void JoltPhysicsServer2D::body_set_space(RID p_body, RID p_space) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	JoltSpace2D *space = nullptr;

	if (p_space.is_valid()) {
		space = space_owner.get_or_null(p_space);
		ERR_FAIL_NULL(space);
	}

	body->set_space(space);
}

RID JoltPhysicsServer2D::body_get_space(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, RID());

	const JoltSpace2D *space = body->get_space();
	return space != nullptr ? space->get_rid() : RID();
}

void JoltPhysicsServer2D::body_set_mode(RID p_body, PS2DE::BodyMode p_mode) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_mode(p_mode);
}

PS2DE::BodyMode JoltPhysicsServer2D::body_get_mode(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, PS2DE::BODY_MODE_STATIC);

	return body->get_mode();
}

void JoltPhysicsServer2D::body_add_shape(RID p_body, RID p_shape, const Transform2D &p_transform, bool p_disabled) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);

	body->add_shape(shape, p_transform, p_disabled);
}

void JoltPhysicsServer2D::body_set_shape(RID p_body, int p_shape_idx, RID p_shape) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL(shape);

	body->set_shape(p_shape_idx, shape);
}

void JoltPhysicsServer2D::body_set_shape_transform(RID p_body, int p_shape_idx, const Transform2D &p_transform) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_shape_transform(p_shape_idx, p_transform);
}

int JoltPhysicsServer2D::body_get_shape_count(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);

	return body->get_shape_count();
}

RID JoltPhysicsServer2D::body_get_shape(RID p_body, int p_shape_idx) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, RID());

	const JoltShape2D *shape = body->get_shape(p_shape_idx);
	ERR_FAIL_NULL_V(shape, RID());

	return shape->get_rid();
}

Transform2D JoltPhysicsServer2D::body_get_shape_transform(RID p_body, int p_shape_idx) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Transform2D());

	return body->get_shape_transform_scaled(p_shape_idx);
}

void JoltPhysicsServer2D::body_set_shape_disabled(RID p_body, int p_shape_idx, bool p_disabled) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_shape_disabled(p_shape_idx, p_disabled);
}

void JoltPhysicsServer2D::body_set_shape_as_one_way_collision(RID p_body, int p_shape_idx, bool p_enabled, real_t p_margin, const Vector2 &p_direction) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_shape_one_way(p_shape_idx, p_enabled, p_margin, p_direction);
}

void JoltPhysicsServer2D::body_remove_shape(RID p_body, int p_shape_idx) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->remove_shape(p_shape_idx);
}

void JoltPhysicsServer2D::body_clear_shapes(RID p_body) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->clear_shapes();
}

void JoltPhysicsServer2D::body_attach_object_instance_id(RID p_body, ObjectID p_id) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_instance_id(p_id);
}

ObjectID JoltPhysicsServer2D::body_get_object_instance_id(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, ObjectID());

	return body->get_instance_id();
}

void JoltPhysicsServer2D::body_attach_canvas_instance_id(RID p_body, ObjectID p_id) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_canvas_instance_id(p_id);
}

ObjectID JoltPhysicsServer2D::body_get_canvas_instance_id(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, ObjectID());

	return body->get_canvas_instance_id();
}

void JoltPhysicsServer2D::body_set_continuous_collision_detection_mode(RID p_body, PS2DE::CCDMode p_mode) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_ccd_mode(p_mode);
}

PS2DE::CCDMode JoltPhysicsServer2D::body_get_continuous_collision_detection_mode(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, PS2DE::CCD_MODE_DISABLED);

	return body->get_ccd_mode();
}

void JoltPhysicsServer2D::body_set_collision_layer(RID p_body, uint32_t p_layer) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_collision_layer(p_layer);
}

uint32_t JoltPhysicsServer2D::body_get_collision_layer(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);

	return body->get_collision_layer();
}

void JoltPhysicsServer2D::body_set_collision_mask(RID p_body, uint32_t p_mask) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_collision_mask(p_mask);
}

uint32_t JoltPhysicsServer2D::body_get_collision_mask(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);

	return body->get_collision_mask();
}

void JoltPhysicsServer2D::body_set_collision_priority(RID p_body, real_t p_priority) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_collision_priority(p_priority);
}

real_t JoltPhysicsServer2D::body_get_collision_priority(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, real_t(0.0));

	return body->get_collision_priority();
}

void JoltPhysicsServer2D::body_set_param(RID p_body, PS2DE::BodyParameter p_param, const Variant &p_value) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_param(p_param, p_value);
}

Variant JoltPhysicsServer2D::body_get_param(RID p_body, PS2DE::BodyParameter p_param) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Variant());

	return body->get_param(p_param);
}

void JoltPhysicsServer2D::body_reset_mass_properties(RID p_body) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->reset_mass_properties();
}

void JoltPhysicsServer2D::body_set_state(RID p_body, PS2DE::BodyState p_state, const Variant &p_value) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_state(p_state, p_value);
}

Variant JoltPhysicsServer2D::body_get_state(RID p_body, PS2DE::BodyState p_state) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Variant());

	return body->get_state(p_state);
}

void JoltPhysicsServer2D::body_apply_central_impulse(RID p_body, const Vector2 &p_impulse) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->apply_central_impulse(p_impulse);
}

void JoltPhysicsServer2D::body_apply_torque_impulse(RID p_body, real_t p_torque) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	_flush_godot_shape_updates();

	body->apply_torque_impulse(p_torque);
}

void JoltPhysicsServer2D::body_apply_impulse(RID p_body, const Vector2 &p_impulse, const Vector2 &p_position) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	_flush_godot_shape_updates();

	body->apply_impulse(p_impulse, p_position);
}

void JoltPhysicsServer2D::body_apply_central_force(RID p_body, const Vector2 &p_force) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->apply_central_force(p_force);
}

void JoltPhysicsServer2D::body_apply_force(RID p_body, const Vector2 &p_force, const Vector2 &p_position) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->apply_force(p_force, p_position);
}

void JoltPhysicsServer2D::body_apply_torque(RID p_body, real_t p_torque) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->apply_torque(p_torque);
}

void JoltPhysicsServer2D::body_add_constant_central_force(RID p_body, const Vector2 &p_force) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->add_constant_central_force(p_force);
}

void JoltPhysicsServer2D::body_add_constant_force(RID p_body, const Vector2 &p_force, const Vector2 &p_position) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->add_constant_force(p_force, p_position);
}

void JoltPhysicsServer2D::body_add_constant_torque(RID p_body, real_t p_torque) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->add_constant_torque(p_torque);
}

void JoltPhysicsServer2D::body_set_constant_force(RID p_body, const Vector2 &p_force) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_constant_force(p_force);
}

Vector2 JoltPhysicsServer2D::body_get_constant_force(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, Vector2());

	return body->get_constant_force();
}

void JoltPhysicsServer2D::body_set_constant_torque(RID p_body, real_t p_torque) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_constant_torque(p_torque);
}

real_t JoltPhysicsServer2D::body_get_constant_torque(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, real_t(0.0));

	return body->get_constant_torque();
}

void JoltPhysicsServer2D::body_set_axis_velocity(RID p_body, const Vector2 &p_axis_velocity) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	_flush_godot_shape_updates();

	body->set_axis_velocity(p_axis_velocity);
}

void JoltPhysicsServer2D::body_add_collision_exception(RID p_body, RID p_excepted_body) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->add_collision_exception(p_excepted_body);
	_exception_added(p_body, p_excepted_body);
}

void JoltPhysicsServer2D::body_remove_collision_exception(RID p_body, RID p_excepted_body) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->remove_collision_exception(p_excepted_body);
	_exception_removed(p_body, p_excepted_body);
}

void JoltPhysicsServer2D::body_get_collision_exceptions(RID p_body, List<RID> *p_exceptions) {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);
	ERR_FAIL_NULL(p_exceptions);

	for (const RID &exception : body->get_collision_exceptions()) {
		p_exceptions->push_back(exception);
	}
}

void JoltPhysicsServer2D::body_set_max_contacts_reported(RID p_body, int p_contacts) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_max_contacts_reported(p_contacts);
}

int JoltPhysicsServer2D::body_get_max_contacts_reported(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, 0);

	return body->get_max_contacts_reported();
}

void JoltPhysicsServer2D::body_set_contacts_reported_depth_threshold(RID p_body, real_t p_threshold) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_contacts_reported_depth_threshold(p_threshold);
}

real_t JoltPhysicsServer2D::body_get_contacts_reported_depth_threshold(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, real_t(0.0));

	return body->get_contacts_reported_depth_threshold();
}

void JoltPhysicsServer2D::body_set_omit_force_integration(RID p_body, bool p_omit) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_custom_integrator(p_omit);
}

bool JoltPhysicsServer2D::body_is_omitting_force_integration(RID p_body) const {
	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);

	return body->has_custom_integrator();
}

void JoltPhysicsServer2D::body_set_state_sync_callback(RID p_body, const Callable &p_callable) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_state_sync_callback(p_callable);
}

void JoltPhysicsServer2D::body_set_force_integration_callback(RID p_body, const Callable &p_callable, const Variant &p_udata) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_custom_integration_callback(p_callable, p_udata);
}

bool JoltPhysicsServer2D::body_collide_shape(RID p_body, int p_body_shape, RID p_shape, const Transform2D &p_shape_xform, const Vector2 &p_motion, Vector2 *r_results, int p_result_max, int &r_result_count) {
	r_result_count = 0;

	const JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);
	ERR_FAIL_INDEX_V(p_body_shape, body->get_shape_count(), false);

	const JoltShape2D *shape = shape_owner.get_or_null(p_shape);
	ERR_FAIL_NULL_V(shape, false);

	const JoltShape2D *body_shape = body->get_shape(p_body_shape);
	ERR_FAIL_NULL_V(body_shape, false);

	const Transform2D body_shape_xform = body->get_transform_scaled() * body->get_shape_transform_scaled(p_body_shape);

	return JoltShapeCollide2D::collide(*body_shape, body_shape_xform, Vector2(), *shape, p_shape_xform, p_motion, r_results, p_result_max, r_result_count);
}

void JoltPhysicsServer2D::body_set_pickable(RID p_body, bool p_pickable) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL(body);

	body->set_pickable(p_pickable);
}

PhysicsDirectBodyState2D *JoltPhysicsServer2D::body_get_direct_state(RID p_body) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, nullptr);

	_flush_godot_shape_updates();

	if (!body->in_space()) {
		return nullptr;
	}

	ERR_FAIL_COND_V_MSG((on_separate_thread && !doing_sync) || body->get_space()->is_stepping(), nullptr, "Body state is inaccessible right now, wait for iteration or physics process notification.");

	return body->get_direct_state();
}

bool JoltPhysicsServer2D::body_test_motion(RID p_body, const PS2DT::MotionParameters &p_parameters, PS2DT::MotionResult *r_result) {
	JoltBody2D *body = body_owner.get_or_null(p_body);
	ERR_FAIL_NULL_V(body, false);

	_flush_godot_shape_updates();

	JoltSpace2D *space = body->get_space();
	ERR_FAIL_NULL_V(space, false);

	return space->get_direct_state()->body_test_motion(*body, p_parameters, r_result);
}

RID JoltPhysicsServer2D::joint_create() {
	JoltJoint2D *joint = memnew(JoltJoint2D);
	const RID rid = joint_owner.make_rid(joint);
	joint->set_rid(rid);
	return rid;
}

void JoltPhysicsServer2D::joint_clear(RID p_joint) {
	JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);

	if (joint->get_type() != PS2DE::JOINT_TYPE_MAX) {
		JoltJoint2D *empty_joint = memnew(JoltJoint2D);
		empty_joint->set_rid(joint->get_rid());

		// As in Godot, a cleared joint keeps its settings, so the joint it is made into next starts from them.
		empty_joint->set_collision_disabled(joint->is_collision_disabled());
		for (const PS2DE::JointParam param : { PS2DE::JOINT_PARAM_BIAS, PS2DE::JOINT_PARAM_MAX_BIAS, PS2DE::JOINT_PARAM_MAX_FORCE }) {
			empty_joint->set_param(param, joint->get_param(param));
		}

		memdelete(joint);
		joint = nullptr;

		joint_owner.replace(p_joint, empty_joint);
	}
}

void JoltPhysicsServer2D::joint_set_param(RID p_joint, PS2DE::JointParam p_param, real_t p_value) {
	JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);

	joint->set_param(p_param, p_value);
}

real_t JoltPhysicsServer2D::joint_get_param(RID p_joint, PS2DE::JointParam p_param) const {
	const JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, real_t(0.0));

	return joint->get_param(p_param);
}

void JoltPhysicsServer2D::joint_disable_collisions_between_bodies(RID p_joint, const bool p_disable) {
	JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);

	joint->set_collision_disabled(p_disable);

	// As GodotPhysicsServer2D: each call, even one that repeats the setting, adds or removes the two bodies' mutual collision
	// exceptions through body_add/remove_collision_exception, which track them. A change wakes what it touches; a call
	// that changes nothing wakes nothing, a deliberate difference from Godot, whose calls always wake (see COMPAT).
	// This is the only place a joint changes them: making, re-making, clearing and freeing a joint leave them as they
	// are, so a joint's bodies collide until this is called (Joint2D calls it). A world joint has nothing to except.
	JoltBody2D *body_a = joint->get_body_a();
	JoltBody2D *body_b = joint->get_body_b();
	if (body_a == nullptr || body_b == nullptr) {
		return;
	}

	if (p_disable) {
		body_add_collision_exception(body_a->get_rid(), body_b->get_rid());
		body_add_collision_exception(body_b->get_rid(), body_a->get_rid());
	} else {
		body_remove_collision_exception(body_a->get_rid(), body_b->get_rid());
		body_remove_collision_exception(body_b->get_rid(), body_a->get_rid());
	}
}

bool JoltPhysicsServer2D::joint_is_disabled_collisions_between_bodies(RID p_joint) const {
	const JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, true); // GodotPhysicsServer2D's value, like the setting's default.

	return joint->is_collision_disabled();
}

void JoltPhysicsServer2D::joint_make_pin(RID p_joint, const Vector2 &p_anchor, RID p_body_a, RID p_body_b) {
	JoltJoint2D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	JoltBody2D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);

	JoltBody2D *body_b = body_owner.get_or_null(p_body_b);
	ERR_FAIL_COND(body_a == body_b);

	JoltJoint2D *new_joint = memnew(JoltPinJoint2D(*old_joint, body_a, body_b, p_anchor));

	memdelete(old_joint);
	old_joint = nullptr;

	joint_owner.replace(p_joint, new_joint);
}

void JoltPhysicsServer2D::joint_make_groove(RID p_joint, const Vector2 &p_a_groove1, const Vector2 &p_a_groove2, const Vector2 &p_b_anchor, RID p_body_a, RID p_body_b) {
	JoltJoint2D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	JoltBody2D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);

	JoltBody2D *body_b = body_owner.get_or_null(p_body_b);
	ERR_FAIL_NULL(body_b);
	ERR_FAIL_COND(body_a == body_b);

	JoltJoint2D *new_joint = memnew(JoltGrooveJoint2D(*old_joint, body_a, body_b, p_a_groove1, p_a_groove2, p_b_anchor));

	memdelete(old_joint);
	old_joint = nullptr;

	joint_owner.replace(p_joint, new_joint);
}

void JoltPhysicsServer2D::joint_make_damped_spring(RID p_joint, const Vector2 &p_anchor_a, const Vector2 &p_anchor_b, RID p_body_a, RID p_body_b) {
	JoltJoint2D *old_joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(old_joint);

	JoltBody2D *body_a = body_owner.get_or_null(p_body_a);
	ERR_FAIL_NULL(body_a);

	JoltBody2D *body_b = body_owner.get_or_null(p_body_b);
	ERR_FAIL_COND(body_a == body_b);

	JoltJoint2D *new_joint = memnew(JoltDampedSpringJoint2D(*old_joint, body_a, body_b, p_anchor_a, p_anchor_b));

	memdelete(old_joint);
	old_joint = nullptr;

	joint_owner.replace(p_joint, new_joint);
}

void JoltPhysicsServer2D::pin_joint_set_param(RID p_joint, PS2DE::PinJointParam p_param, real_t p_value) {
	JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != PS2DE::JOINT_TYPE_PIN);

	static_cast<JoltPinJoint2D *>(joint)->set_param(p_param, p_value);
}

real_t JoltPhysicsServer2D::pin_joint_get_param(RID p_joint, PS2DE::PinJointParam p_param) const {
	const JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, real_t(0.0));
	ERR_FAIL_COND_V(joint->get_type() != PS2DE::JOINT_TYPE_PIN, real_t(0.0));

	return static_cast<const JoltPinJoint2D *>(joint)->get_param(p_param);
}

void JoltPhysicsServer2D::pin_joint_set_flag(RID p_joint, PS2DE::PinJointFlag p_flag, bool p_enabled) {
	JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != PS2DE::JOINT_TYPE_PIN);

	static_cast<JoltPinJoint2D *>(joint)->set_flag(p_flag, p_enabled);
}

bool JoltPhysicsServer2D::pin_joint_get_flag(RID p_joint, PS2DE::PinJointFlag p_flag) const {
	const JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, false);
	ERR_FAIL_COND_V(joint->get_type() != PS2DE::JOINT_TYPE_PIN, false);

	return static_cast<const JoltPinJoint2D *>(joint)->get_flag(p_flag);
}

void JoltPhysicsServer2D::damped_spring_joint_set_param(RID p_joint, PS2DE::DampedSpringParam p_param, real_t p_value) {
	JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL(joint);
	ERR_FAIL_COND(joint->get_type() != PS2DE::JOINT_TYPE_DAMPED_SPRING);

	static_cast<JoltDampedSpringJoint2D *>(joint)->set_param(p_param, p_value);
}

real_t JoltPhysicsServer2D::damped_spring_joint_get_param(RID p_joint, PS2DE::DampedSpringParam p_param) const {
	const JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, real_t(0.0));
	ERR_FAIL_COND_V(joint->get_type() != PS2DE::JOINT_TYPE_DAMPED_SPRING, real_t(0.0));

	return static_cast<const JoltDampedSpringJoint2D *>(joint)->get_param(p_param);
}

PS2DE::JointType JoltPhysicsServer2D::joint_get_type(RID p_joint) const {
	const JoltJoint2D *joint = joint_owner.get_or_null(p_joint);
	ERR_FAIL_NULL_V(joint, PS2DE::JOINT_TYPE_MAX);

	return joint->get_type();
}

void JoltPhysicsServer2D::free_rid(RID p_rid) {
	// A free from another thread, from a callback or during a step waits for the next flush (PLAN-B 6.9).
	if (egp.should_defer_free(stepping || flushing_queries)) {
		egp.defer_free(p_rid);
		return;
	}

	_flush_godot_shape_updates();

	if (JoltShape2D *shape = shape_owner.get_or_null(p_rid)) {
		_free_shape(shape);
	} else if (JoltBody2D *body = body_owner.get_or_null(p_rid)) {
		_free_body(body);
	} else if (JoltJoint2D *joint = joint_owner.get_or_null(p_rid)) {
		_free_joint(joint);
	} else if (JoltArea2D *area = area_owner.get_or_null(p_rid)) {
		_free_area(area);
	} else if (JoltSpace2D *space = space_owner.get_or_null(p_rid)) {
		_free_space(space);
	} else {
		ERR_FAIL_MSG("Failed to free RID: The specified RID has no owner.");
	}
}

void JoltPhysicsServer2D::set_active(bool p_active) {
	active = p_active;
}

void JoltPhysicsServer2D::init() {
	egp.set_server_thread(Thread::get_caller_id());

	job_system = new JoltJobSystem();
	temp_allocator = new JoltTempAllocator();
}

void JoltPhysicsServer2D::finish() {
	_free_deferred_rids();

	if (temp_allocator != nullptr) {
		delete temp_allocator;
		temp_allocator = nullptr;
	}

	if (job_system != nullptr) {
		delete job_system;
		job_system = nullptr;
	}
}

void JoltPhysicsServer2D::_step_space(JoltSpace2D &p_space, float p_step) {
	egp.pre_step(p_space);

	stepping = true;
	job_system->pre_step();
	p_space.step(p_step);
	job_system->post_step();
	stepping = false;

	egp.post_step(p_space);
}

void JoltPhysicsServer2D::_free_deferred_rids() {
	for (const RID &rid : egp.take_deferred_frees()) {
		free_rid(rid);
	}
}

void JoltPhysicsServer2D::queue_godot_shape_update(SelfList<JoltShapedObject2D> *p_element) {
	if (!p_element->in_list()) {
		pending_godot_shape_updates.add(p_element);
	}
}

void JoltPhysicsServer2D::_flush_godot_shape_updates() {
	// GodotPhysicsServer2D::_update_shapes.
	while (pending_godot_shape_updates.first()) {
		JoltShapedObject2D *object = pending_godot_shape_updates.first()->self();
		pending_godot_shape_updates.remove(pending_godot_shape_updates.first());
		object->godot_shape_changed();
	}
}

void JoltPhysicsServer2D::step(real_t p_step) {
	if (!active) {
		return;
	}

	_flush_godot_shape_updates();

	for (JoltSpace2D *active_space : active_spaces) {
		_step_space(*active_space, static_cast<float>(p_step));
	}
}

void JoltPhysicsServer2D::sync() {
	doing_sync = true;
}

void JoltPhysicsServer2D::end_sync() {
	doing_sync = false;
}

void JoltPhysicsServer2D::flush_queries() {
	if (!active) {
		_free_deferred_rids();
		return;
	}

	flushing_queries = true;

	for (JoltSpace2D *space : active_spaces) {
		space->call_queries();
	}

	flushing_queries = false;

	// Every callback has returned, so the frees they asked for are safe now.
	_free_deferred_rids();

#ifdef DEBUG_ENABLED
	job_system->flush_timings("physics_2d");
#endif
}

bool JoltPhysicsServer2D::is_flushing_queries() const {
	return flushing_queries;
}

int JoltPhysicsServer2D::get_process_info(PS2DE::ProcessInfo p_info) {
	int total = 0;

	switch (p_info) {
		case PS2DE::INFO_ACTIVE_OBJECTS: {
			for (const JoltSpace2D *space : active_spaces) {
				total += space->get_active_body_count();
			}
		} break;
		case PS2DE::INFO_COLLISION_PAIRS: {
			for (const JoltSpace2D *space : active_spaces) {
				total += space->get_collision_pair_count();
			}
		} break;
		case PS2DE::INFO_ISLAND_COUNT: {
			// Jolt does not expose its island count; Box2D reported 0 as well.
		} break;
		default: {
			ERR_FAIL_V_MSG(0, vformat("Unhandled process info: '%d'. This should not happen. Please report this.", static_cast<int>(p_info)));
		}
	}

	return total;
}

void JoltPhysicsServer2D::_free_space(JoltSpace2D *p_space) {
	ERR_FAIL_NULL(p_space);

	_detach_space_objects(p_space);
	egp.forget_space(p_space->get_rid());
	_free_area(p_space->get_default_area());
	space_set_active(p_space->get_rid(), false);
	space_owner.free(p_space->get_rid());
	memdelete(p_space);
}

void JoltPhysicsServer2D::_free_area(JoltArea2D *p_area) {
	ERR_FAIL_NULL(p_area);

	p_area->set_space(nullptr);
	area_owner.free(p_area->get_rid());
	memdelete(p_area);
}

void JoltPhysicsServer2D::_free_body(JoltBody2D *p_body) {
	ERR_FAIL_NULL(p_body);

	_release_collision_exceptions(p_body->get_rid(), p_body->get_collision_exceptions());
	egp.forget_body(p_body->get_rid());
	p_body->set_space(nullptr);
	body_owner.free(p_body->get_rid());
	memdelete(p_body);
}

void JoltPhysicsServer2D::_free_shape(JoltShape2D *p_shape) {
	ERR_FAIL_NULL(p_shape);

	p_shape->remove_self();
	shape_owner.free(p_shape->get_rid());
	memdelete(p_shape);
}

void JoltPhysicsServer2D::_free_joint(JoltJoint2D *p_joint) {
	ERR_FAIL_NULL(p_joint);

	joint_owner.free(p_joint->get_rid());
	memdelete(p_joint);
}

void JoltPhysicsServer2D::_bind_methods() {
	ClassDB::bind_method(D_METHOD("space_snapshot", "space"), &JoltPhysicsServer2D::space_snapshot);
	ClassDB::bind_method(D_METHOD("space_restore", "space", "snapshot"), &JoltPhysicsServer2D::space_restore);
	ClassDB::bind_method(D_METHOD("space_step", "space", "step"), &JoltPhysicsServer2D::space_step);
	ClassDB::bind_method(D_METHOD("space_get_state_hash", "space"), &JoltPhysicsServer2D::space_get_state_hash);
	ClassDB::bind_method(D_METHOD("space_get_body_move_events", "space"), &JoltPhysicsServer2D::space_get_body_move_events);
	ClassDB::bind_method(D_METHOD("body_set_user_data", "body", "user_data"), &JoltPhysicsServer2D::body_set_user_data);
	ClassDB::bind_method(D_METHOD("body_get_user_data", "body"), &JoltPhysicsServer2D::body_get_user_data);
}

PackedByteArray JoltPhysicsServer2D::space_snapshot(RID p_space) {
	ERR_FAIL_COND_V_MSG(!egp.is_on_server_thread(), PackedByteArray(), "space_snapshot must be called on the physics server's thread.");

	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, PackedByteArray());

	return JoltRollback2D::snapshot(*space);
}

bool JoltPhysicsServer2D::space_restore(RID p_space, const PackedByteArray &p_bytes) {
	ERR_FAIL_COND_V_MSG(!egp.is_on_server_thread(), false, "space_restore must be called on the physics server's thread.");

	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, false);
	ERR_FAIL_COND_V_MSG(stepping || flushing_queries, false, "space_restore cannot run inside a step or a physics callback.");

	return JoltRollback2D::restore(*space, p_bytes);
}

bool JoltPhysicsServer2D::space_step(RID p_space, real_t p_step) {
	ERR_FAIL_COND_V_MSG(!egp.is_on_server_thread(), false, "space_step must be called on the physics server's thread.");

	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, false);
	ERR_FAIL_COND_V_MSG(!Math::is_finite(p_step) || p_step <= real_t(0.0), false, "The step of space_step must be a finite number greater than zero.");
	ERR_FAIL_COND_V_MSG(stepping || flushing_queries, false, "space_step cannot run inside a step or a physics callback.");

	// The same sequence as one physics frame for this space: the step, then its callbacks.
	_step_space(*space, static_cast<float>(p_step));

	flushing_queries = true;
	space->call_queries();
	flushing_queries = false;

	_free_deferred_rids();

	return true;
}

uint64_t JoltPhysicsServer2D::space_get_state_hash(RID p_space) {
	ERR_FAIL_COND_V_MSG(!egp.is_on_server_thread(), 0, "space_get_state_hash must be called on the physics server's thread.");

	JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, 0);

	return JoltRollback2D::state_hash(*space);
}

Array JoltPhysicsServer2D::space_get_body_move_events(RID p_space) const {
	ERR_FAIL_COND_V_MSG(!egp.is_on_server_thread(), Array(), "space_get_body_move_events must be called on the physics server's thread.");

	const JoltSpace2D *space = space_owner.get_or_null(p_space);
	ERR_FAIL_NULL_V(space, Array());

	return egp.get_body_move_events(*space);
}

void JoltPhysicsServer2D::body_set_user_data(RID p_body, const Variant &p_user_data) {
	ERR_FAIL_COND_MSG(!egp.is_on_server_thread(), "body_set_user_data must be called on the physics server's thread.");
	ERR_FAIL_COND(!body_owner.owns(p_body));

	egp.set_user_data(p_body, p_user_data);
}

Variant JoltPhysicsServer2D::body_get_user_data(RID p_body) const {
	ERR_FAIL_COND_V_MSG(!egp.is_on_server_thread(), Variant(), "body_get_user_data must be called on the physics server's thread.");
	ERR_FAIL_COND_V(!body_owner.owns(p_body), Variant());

	return egp.get_user_data(p_body);
}

void JoltPhysicsServer2D::_exception_added(const RID &p_owner, const RID &p_excepted) {
	LocalVector<RID> &owners = exception_owners[p_excepted];
	if (!owners.has(p_owner)) {
		owners.push_back(p_owner);
	}
}

void JoltPhysicsServer2D::_exception_removed(const RID &p_owner, const RID &p_excepted) {
	LocalVector<RID> *owners = exception_owners.getptr(p_excepted);
	if (owners == nullptr) {
		return;
	}

	owners->erase(p_owner);
	if (owners->is_empty()) {
		exception_owners.erase(p_excepted);
	}
}

void JoltPhysicsServer2D::_release_collision_exceptions(const RID &p_freed, const LocalVector<RID> &p_own_exceptions) {
	// The freed body's own exceptions no longer have an owner. Copied first: _exception_removed does not touch the body's
	// list, but the list goes with the body.
	const LocalVector<RID> own_exceptions(p_own_exceptions);
	for (const RID &excepted : own_exceptions) {
		_exception_removed(p_freed, excepted);
	}

	// No body keeps the freed RID as an exception.
	LocalVector<RID> *owners = exception_owners.getptr(p_freed);
	if (owners == nullptr) {
		return;
	}

	const LocalVector<RID> owners_to_update(*owners);
	exception_owners.erase(p_freed);

	for (const RID &owner : owners_to_update) {
		if (JoltBody2D *body = body_owner.get_or_null(owner)) {
			body->remove_collision_exception(p_freed);
		}
	}
}

void JoltPhysicsServer2D::_detach_space_objects(JoltSpace2D *p_space) {
	// Objects keep a pointer to their space, and joints reach the space through their bodies. Take every object out while
	// the space still exists: a body leaving it also removes its joints' constraints, so nothing points into the freed
	// space afterwards. The default area is freed with the space.
	for (const RID &rid : body_owner.get_owned_list()) {
		JoltBody2D *body = body_owner.get_or_null(rid);
		if (body != nullptr && body->get_space() == p_space) {
			body->set_space(nullptr);
		}
	}

	for (const RID &rid : area_owner.get_owned_list()) {
		JoltArea2D *area = area_owner.get_or_null(rid);
		if (area != nullptr && area != p_space->get_default_area() && area->get_space() == p_space) {
			area->set_space(nullptr);
		}
	}
}
