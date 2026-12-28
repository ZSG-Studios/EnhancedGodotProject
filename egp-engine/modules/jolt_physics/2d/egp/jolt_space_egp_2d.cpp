/**************************************************************************/
/*  jolt_space_egp_2d.cpp                                                 */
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

#include "jolt_space_egp_2d.h"

#include "../objects/jolt_body_2d.h"
#include "../spaces/jolt_space_2d.h"

#include "core/templates/hash_set.h"

void JoltSpaceEgp2D::set_user_data(const RID &p_body, const Variant &p_user_data) {
	if (p_user_data.get_type() == Variant::NIL) {
		user_data_by_body.erase(p_body);
	} else {
		user_data_by_body.insert(p_body, p_user_data);
	}
}

Variant JoltSpaceEgp2D::get_user_data(const RID &p_body) const {
	const Variant *user_data = user_data_by_body.getptr(p_body);
	return user_data != nullptr ? *user_data : Variant();
}

void JoltSpaceEgp2D::forget_body(const RID &p_body) {
	user_data_by_body.erase(p_body);
}

void JoltSpaceEgp2D::forget_space(const RID &p_space) {
	move_events_by_space.erase(p_space);
}

bool JoltSpaceEgp2D::is_on_server_thread() const {
	return server_thread_id == Thread::UNASSIGNED_ID || Thread::get_caller_id() == server_thread_id;
}

void JoltSpaceEgp2D::pre_step(JoltSpace2D &p_space) {
	// The step flushes pending objects first; do it here so that newly added bodies count as active before the step.
	p_space.flush_pending_objects();

	poses_before_step.clear();

	const JPH::PhysicsSystem &physics_system = p_space.get_physics_system();
	const JPH::BodyID *active_bodies = physics_system.GetActiveBodiesUnsafe(JPH::EBodyType::RigidBody);
	const JPH::uint32 active_body_count = physics_system.GetNumActiveBodies(JPH::EBodyType::RigidBody);

	poses_before_step.reserve(active_body_count);

	for (JPH::uint32 i = 0; i < active_body_count; i++) {
		const JoltObject2D *object = p_space.try_get_object(active_bodies[i]);
		if (object == nullptr || !object->is_body()) {
			continue;
		}

		BodyPose pose;
		pose.body_id = active_bodies[i].GetIndexAndSequenceNumber();
		pose.transform = object->as_body()->get_transform();
		poses_before_step.push_back(pose);
	}
}

void JoltSpaceEgp2D::post_step(JoltSpace2D &p_space) {
	LocalVector<JPH::BodyID> moved;
	HashSet<uint32_t> active_before;

	// Bodies that were active before the step moved if their transform changed.
	for (const BodyPose &pose : poses_before_step) {
		active_before.insert(pose.body_id);

		const JPH::BodyID id(pose.body_id);
		const JoltObject2D *object = p_space.try_get_object(id);
		if (object != nullptr && object->is_body() && object->as_body()->get_transform() != pose.transform) {
			moved.push_back(id);
		}
	}

	// Bodies woken during the step were integrated in it; they moved unless they are still at rest.
	const JPH::PhysicsSystem &physics_system = p_space.get_physics_system();
	const JPH::BodyID *active_bodies = physics_system.GetActiveBodiesUnsafe(JPH::EBodyType::RigidBody);
	const JPH::uint32 active_body_count = physics_system.GetNumActiveBodies(JPH::EBodyType::RigidBody);

	for (JPH::uint32 i = 0; i < active_body_count; i++) {
		const JPH::BodyID id = active_bodies[i];
		if (active_before.has(id.GetIndexAndSequenceNumber())) {
			continue;
		}

		const JoltObject2D *object = p_space.try_get_object(id);
		if (object == nullptr || !object->is_body()) {
			continue;
		}

		const JoltBody2D *body = object->as_body();
		if (body->get_linear_velocity() != Vector2() || body->get_angular_velocity() != real_t(0.0)) {
			moved.push_back(id);
		}
	}

	poses_before_step.clear();

	// Jolt's active list is not in a fixed order. BodyID order (index and sequence number, so not always creation order)
	// is the same on every run that makes and frees bodies in the same order (PLAN-B D9).
	moved.sort();

	// Two entries per body, in an Array indexed by int: more than INT32_MAX / 2 moved bodies cannot be listed.
	if (moved.size() > static_cast<uint32_t>(INT32_MAX / 2)) {
		move_events_by_space.erase(p_space.get_rid());
		ERR_FAIL_MSG("Too many bodies moved in one step to list their move events.");
	}
	Array events;
	events.resize(static_cast<int>(moved.size()) * 2);

	int index = 0;
	for (const JPH::BodyID &id : moved) {
		const JoltBody2D *body = p_space.try_get_body(id);
		events[index++] = get_user_data(body->get_rid());
		events[index++] = body->get_transform_scaled();
	}

	move_events_by_space.insert(p_space.get_rid(), events);
}

Array JoltSpaceEgp2D::get_body_move_events(const JoltSpace2D &p_space) const {
	const Array *events = move_events_by_space.getptr(p_space.get_rid());
	return events != nullptr ? events->duplicate() : Array();
}

bool JoltSpaceEgp2D::should_defer_free(bool p_server_busy) const {
	return p_server_busy || !is_on_server_thread();
}

void JoltSpaceEgp2D::defer_free(const RID &p_rid) {
	MutexLock lock(deferred_frees_mutex);
	deferred_frees.push_back(p_rid);
}

LocalVector<RID> JoltSpaceEgp2D::take_deferred_frees() {
	MutexLock lock(deferred_frees_mutex);
	LocalVector<RID> frees(std::move(deferred_frees));
	deferred_frees.clear();

	// Newest RID first, whatever order the threads asked in, so the result is the same on every run. Newest first frees
	// bodies before the shapes and spaces they use, as code that frees them directly does. A RID asked for twice is
	// freed once.
	frees.sort();
	LocalVector<RID> unique;
	unique.reserve(frees.size());
	for (uint32_t i = frees.size(); i > 0; i--) {
		const RID &rid = frees[i - 1];
		if (unique.is_empty() || unique[unique.size() - 1] != rid) {
			unique.push_back(rid);
		}
	}
	return unique;
}
