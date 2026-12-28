/**************************************************************************/
/*  jolt_object_2d.cpp                                                    */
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

#include "jolt_object_2d.h"

#include "../jolt_physics_server_2d.h"
#include "../spaces/jolt_space_2d.h"
#include "jolt_area_2d.h"
#include "jolt_body_2d.h"

void JoltObject2D::_remove_from_space() {
	if (!in_space()) {
		return;
	}

	space->remove_object(jolt_body->GetID());
	jolt_body = nullptr;
}

void JoltObject2D::_reset_space() {
	ERR_FAIL_NULL(space);

	_space_changing();
	_remove_from_space();
	_add_to_space();
	_space_changed();
}

void JoltObject2D::_update_object_layer() {
	if (!in_space()) {
		return;
	}

	space->get_body_iface().SetObjectLayer(jolt_body->GetID(), _get_object_layer());
	_pair_filter_changed();
}

void JoltObject2D::_pair_filter_changed(bool p_wake) {
	if (!in_space() || restoring_shape) {
		return;
	}

	// A cached pair, even one with no contacts, is reused while both bodies stay within Jolt's cache tolerances, so the
	// pair would keep its old decision. Sleeping bodies are not tested at all, so this object and everything in its bounds
	// is woken. This departs from Godot (X103/X104): GodotCollisionObject2D wakes only the bodies in the changed object's
	// constraint list, so a pair the new layers allow stays asleep, even with a body inside a static floor. The pair recheck
	// would then find the overlap and leave it unresolved. See modules/mono/COMPAT_OVERLOADS.md.
	as_shaped()->invalidate_contact_cache();
	if (p_wake) {
		space->get_body_iface().ActivateBodiesInAABox(jolt_body->GetWorldSpaceBounds(), JPH::BroadPhaseLayerFilter(), JPH::ObjectLayerFilter());
	}
}

void JoltObject2D::_collision_layer_changed() {
	_update_object_layer();
}

void JoltObject2D::_collision_mask_changed() {
	_update_object_layer();
}

JoltObject2D::JoltObject2D(ObjectType p_object_type) :
		object_type(p_object_type) {
}

JoltObject2D::~JoltObject2D() = default;

// Bodies and areas both derive from JoltShapedObject2D, so the downcasts are static.
JoltShapedObject2D *JoltObject2D::as_shaped() {
	return object_type != OBJECT_TYPE_INVALID ? static_cast<JoltShapedObject2D *>(this) : nullptr;
}

const JoltShapedObject2D *JoltObject2D::as_shaped() const {
	return object_type != OBJECT_TYPE_INVALID ? static_cast<const JoltShapedObject2D *>(this) : nullptr;
}

JoltBody2D *JoltObject2D::as_body() {
	return is_body() ? static_cast<JoltBody2D *>(this) : nullptr;
}

const JoltBody2D *JoltObject2D::as_body() const {
	return is_body() ? static_cast<const JoltBody2D *>(this) : nullptr;
}

JoltArea2D *JoltObject2D::as_area() {
	return is_area() ? static_cast<JoltArea2D *>(this) : nullptr;
}

const JoltArea2D *JoltObject2D::as_area() const {
	return is_area() ? static_cast<const JoltArea2D *>(this) : nullptr;
}

void JoltObject2D::set_space(JoltSpace2D *p_space) {
	if (space == p_space) {
		return;
	}

	_space_changing();

	if (space != nullptr) {
		_remove_from_space();
	}

	space = p_space;

	if (space != nullptr) {
		_add_to_space();
	}

	_space_changed();
}

void JoltObject2D::set_collision_layer(uint32_t p_layer) {
	if (p_layer != collision_layer) {
		collision_layer = p_layer;
		_collision_layer_changed();
	}

	// GodotCollisionObject2D::set_collision_layer stores the layer and calls _shape_changed every time, even for the
	// same value.
	_collision_filter_set();
}

void JoltObject2D::set_collision_mask(uint32_t p_mask) {
	if (p_mask != collision_mask) {
		collision_mask = p_mask;
		_collision_mask_changed();
	}

	_collision_filter_set();
}

bool JoltObject2D::can_collide_with(const JoltObject2D &p_other) const {
	return (collision_mask & p_other.get_collision_layer()) != 0;
}

bool JoltObject2D::can_interact_with(const JoltObject2D &p_other) const {
	if (const JoltBody2D *other_body = p_other.as_body()) {
		return can_interact_with(*other_body);
	} else if (const JoltArea2D *other_area = p_other.as_area()) {
		return can_interact_with(*other_area);
	} else {
		ERR_FAIL_V_MSG(false, vformat("Unhandled object type: '%d'. This should not happen. Please report this.", static_cast<int>(p_other.get_type())));
	}
}

String JoltObject2D::to_string() const {
	static const String fallback_name = "<unknown>";

	if (server == nullptr || server->is_on_separate_thread()) {
		return fallback_name; // Calling `Object::to_string` is not thread-safe.
	}

	Object *instance = get_instance_id().is_valid() ? ObjectDB::get_instance(get_instance_id()) : nullptr;
	return instance != nullptr ? instance->to_string() : fallback_name;
}
