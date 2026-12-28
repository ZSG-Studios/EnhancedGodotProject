/**************************************************************************/
/*  jolt_motion_filter_2d.cpp                                             */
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

#include "jolt_motion_filter_2d.h"

#include "../../spaces/jolt_broad_phase_layer.h"
#include "../objects/jolt_body_2d.h"
#include "jolt_space_2d.h"

#include <Jolt/Physics/Body/Body.h>

JoltMotionFilter2D::JoltMotionFilter2D(const JoltBody2D &p_body, const HashSet<RID> &p_excluded_bodies, const HashSet<ObjectID> &p_excluded_objects) :
		body_self(p_body),
		space(*p_body.get_space()),
		excluded_bodies(p_excluded_bodies),
		excluded_objects(p_excluded_objects) {
}

bool JoltMotionFilter2D::ShouldCollide(JPH::BroadPhaseLayer p_broad_phase_layer) const {
	return p_broad_phase_layer == JoltBroadPhaseLayer::BODY_STATIC || p_broad_phase_layer == JoltBroadPhaseLayer::BODY_STATIC_BIG || p_broad_phase_layer == JoltBroadPhaseLayer::BODY_DYNAMIC;
}

bool JoltMotionFilter2D::ShouldCollide(JPH::ObjectLayer p_object_layer) const {
	JPH::BroadPhaseLayer object_broad_phase_layer = JoltBroadPhaseLayer::BODY_STATIC;
	uint32_t object_collision_layer = 0;
	uint32_t object_collision_mask = 0;

	space.map_from_object_layer(p_object_layer, object_broad_phase_layer, object_collision_layer, object_collision_mask);

	return (body_self.get_collision_mask() & object_collision_layer) != 0;
}

bool JoltMotionFilter2D::ShouldCollide(const JPH::BodyID &p_body_id) const {
	return p_body_id != body_self.get_jolt_id();
}

bool JoltMotionFilter2D::ShouldCollideLocked(const JPH::Body &p_body) const {
	const JoltObject2D *object = reinterpret_cast<const JoltObject2D *>(p_body.GetUserData());
	ERR_FAIL_NULL_V(object, false);

	const JoltBody2D *other = object->as_body();
	if (other == nullptr) {
		return false;
	}

	if (excluded_bodies.has(other->get_rid()) || excluded_objects.has(other->get_instance_id())) {
		return false;
	}

	return !body_self.has_collision_exception(other->get_rid()) && !other->has_collision_exception(body_self.get_rid());
}
