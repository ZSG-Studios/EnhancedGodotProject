/**************************************************************************/
/*  jolt_query_filter_2d.cpp                                              */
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

#include "jolt_query_filter_2d.h"

#include "../../spaces/jolt_broad_phase_layer.h"
#include "../objects/jolt_object_2d.h"
#include "jolt_space_2d.h"

#include "core/variant/variant.h"

#include <Jolt/Physics/Body/Body.h>

JoltQueryFilter2D::JoltQueryFilter2D(const JoltSpace2D &p_space, uint32_t p_collision_mask, bool p_collide_with_bodies, bool p_collide_with_areas, const HashSet<RID> &p_excluded) :
		space(p_space),
		excluded(p_excluded),
		collision_mask(p_collision_mask),
		collide_with_bodies(p_collide_with_bodies),
		collide_with_areas(p_collide_with_areas) {
}

void JoltQueryFilter2D::set_point_query(ObjectID p_canvas_instance_id, bool p_picking) {
	canvas_instance_id = p_canvas_instance_id;
	picking = p_picking;
	check_canvas_instance = true;
}

bool JoltQueryFilter2D::ShouldCollide(JPH::BroadPhaseLayer p_broad_phase_layer) const {
	if (p_broad_phase_layer == JoltBroadPhaseLayer::BODY_STATIC || p_broad_phase_layer == JoltBroadPhaseLayer::BODY_STATIC_BIG || p_broad_phase_layer == JoltBroadPhaseLayer::BODY_DYNAMIC) {
		return collide_with_bodies;
	}

	if (p_broad_phase_layer == JoltBroadPhaseLayer::AREA_DETECTABLE || p_broad_phase_layer == JoltBroadPhaseLayer::AREA_UNDETECTABLE) {
		return collide_with_areas;
	}

	ERR_FAIL_V_MSG(false, vformat("Unhandled broad phase layer: '%d'. This should not happen. Please report this.", static_cast<int>(static_cast<JPH::BroadPhaseLayer::Type>(p_broad_phase_layer))));
}

bool JoltQueryFilter2D::ShouldCollide(JPH::ObjectLayer p_object_layer) const {
	JPH::BroadPhaseLayer object_broad_phase_layer = JoltBroadPhaseLayer::BODY_STATIC;
	uint32_t object_collision_layer = 0;
	uint32_t object_collision_mask = 0;

	space.map_from_object_layer(p_object_layer, object_broad_phase_layer, object_collision_layer, object_collision_mask);

	return (collision_mask & object_collision_layer) != 0;
}

bool JoltQueryFilter2D::ShouldCollide(const JPH::BodyID &) const {
	return true;
}

bool JoltQueryFilter2D::ShouldCollideLocked(const JPH::Body &p_body) const {
	const JoltObject2D *object = reinterpret_cast<const JoltObject2D *>(p_body.GetUserData());
	ERR_FAIL_NULL_V(object, false);

	if (excluded.has(object->get_rid())) {
		return false;
	}

	if (check_canvas_instance) {
		if (object->get_canvas_instance_id() != canvas_instance_id) {
			return false;
		}

		if (picking && !object->is_pickable()) {
			return false;
		}
	}

	return true;
}
