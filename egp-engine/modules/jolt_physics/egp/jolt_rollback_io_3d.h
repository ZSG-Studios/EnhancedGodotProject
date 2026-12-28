/**************************************************************************/
/*  jolt_rollback_io_3d.h                                                 */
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

#include "../objects/jolt_area_3d.h"
#include "../spaces/jolt_space_3d.h"

#include "core/math/transform_3d.h"
#include "core/templates/local_vector.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Body/BodyID.h>
#include <Jolt/Physics/Collision/Shape/SubShapeID.h>
#include <Jolt/Physics/Collision/Shape/SubShapeIDPair.h>
#include <Jolt/Physics/StateRecorder.h>

// Helpers for the EGP rollback state of the 3D objects (PLAN-B 6.9, PLAN-C D4). Values are written field by field in a
// fixed order; other objects are referred to by their Jolt body ID only. Every read returns false on a failed or
// invalid read.
namespace JoltRollbackIO3D {

inline bool read_ok(const JPH::StateRecorder &p_recorder) {
	// StateRecorder inherits IsFailed from both StreamIn and StreamOut; a read checks the StreamIn side.
	return !static_cast<const JPH::StreamIn &>(p_recorder).IsFailed();
}

inline void write_vector3(JPH::StateRecorder &p_recorder, const Vector3 &p_value) {
	p_recorder.Write(p_value.x);
	p_recorder.Write(p_value.y);
	p_recorder.Write(p_value.z);
}

inline bool read_vector3(JPH::StateRecorder &p_recorder, Vector3 &r_value) {
	p_recorder.Read(r_value.x);
	p_recorder.Read(r_value.y);
	p_recorder.Read(r_value.z);
	return read_ok(p_recorder);
}

inline void write_transform(JPH::StateRecorder &p_recorder, const Transform3D &p_value) {
	write_vector3(p_recorder, p_value.basis.rows[0]);
	write_vector3(p_recorder, p_value.basis.rows[1]);
	write_vector3(p_recorder, p_value.basis.rows[2]);
	write_vector3(p_recorder, p_value.origin);
}

inline bool read_transform(JPH::StateRecorder &p_recorder, Transform3D &r_value) {
	return read_vector3(p_recorder, r_value.basis.rows[0]) && read_vector3(p_recorder, r_value.basis.rows[1]) && read_vector3(p_recorder, r_value.basis.rows[2]) && read_vector3(p_recorder, r_value.origin);
}

inline void write_body_id(JPH::StateRecorder &p_recorder, const JPH::BodyID &p_id) {
	p_recorder.Write(p_id.GetIndexAndSequenceNumber());
}

// Saved IDs are always valid body IDs; one with the broad-phase bit set is damaged data.
inline bool read_body_id(JPH::StateRecorder &p_recorder, JPH::BodyID &r_id) {
	JPH::uint32 value = JPH::BodyID::cInvalidBodyID;
	p_recorder.Read(value);
	if (!read_ok(p_recorder) || (value & JPH::BodyID::cBroadPhaseBit) != 0) {
		return false;
	}

	r_id = JPH::BodyID(value);
	return true;
}

inline void write_sub_shape_id(JPH::StateRecorder &p_recorder, const JPH::SubShapeID &p_id) {
	p_recorder.Write(p_id.GetValue());
}

inline bool read_sub_shape_id(JPH::StateRecorder &p_recorder, JPH::SubShapeID &r_id) {
	JPH::SubShapeID::Type value = 0;
	p_recorder.Read(value);
	if (!read_ok(p_recorder)) {
		return false;
	}

	r_id.SetValue(value);
	return true;
}

inline void write_shape_pair(JPH::StateRecorder &p_recorder, const JPH::SubShapeIDPair &p_pair) {
	write_body_id(p_recorder, p_pair.GetBody1ID());
	write_sub_shape_id(p_recorder, p_pair.GetSubShapeID1());
	write_body_id(p_recorder, p_pair.GetBody2ID());
	write_sub_shape_id(p_recorder, p_pair.GetSubShapeID2());
}

inline bool read_shape_pair(JPH::StateRecorder &p_recorder, JPH::SubShapeIDPair &r_pair) {
	JPH::BodyID body_id1;
	JPH::SubShapeID sub_shape_id1;
	JPH::BodyID body_id2;
	JPH::SubShapeID sub_shape_id2;

	if (!read_body_id(p_recorder, body_id1) || !read_sub_shape_id(p_recorder, sub_shape_id1) || !read_body_id(p_recorder, body_id2) || !read_sub_shape_id(p_recorder, sub_shape_id2)) {
		return false;
	}

	r_pair = JPH::SubShapeIDPair(body_id1, sub_shape_id1, body_id2, sub_shape_id2);
	return true;
}

// The areas a body or soft body is in, in the order it applies them.
inline void write_area_list(JPH::StateRecorder &p_recorder, const LocalVector<JoltArea3D *> &p_areas) {
	p_recorder.Write(p_areas.size());
	for (const JoltArea3D *area : p_areas) {
		write_body_id(p_recorder, area->get_jolt_id());
	}
}

inline bool read_area_list(JPH::StateRecorder &p_recorder, const JoltSpace3D &p_space, LocalVector<JoltArea3D *> &r_areas) {
	uint32_t count = 0;
	p_recorder.Read(count);
	if (!read_ok(p_recorder)) {
		return false;
	}

	r_areas.clear();

	for (uint32_t i = 0; i < count; i++) {
		JPH::BodyID id;
		if (!read_body_id(p_recorder, id)) {
			return false;
		}

		JoltArea3D *area = p_space.try_get_area(id);
		if (area == nullptr) {
			return false;
		}

		r_areas.push_back(area);
	}

	return true;
}

} // namespace JoltRollbackIO3D
