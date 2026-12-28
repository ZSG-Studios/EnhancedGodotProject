/**************************************************************************/
/*  recording_3d_physics_server.h                                          */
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

#include "core/templates/rid_owner.h"
#include "servers/physics_3d/physics_server_3d_dummy.h"

#include <cfloat>

namespace TestPhysicsServer3D {

// A scene/API forwarding fixture, not a physics simulation backend. The production
// dummy deliberately discards parameters and cannot serve a storage round-trip.
class RecordingServer : public PhysicsServer3DDummy {

	struct Joint {
		real_t params[3][PS3DE::G6DOF_JOINT_MAX] = {};
		uint32_t writes[3][PS3DE::G6DOF_JOINT_MAX] = {};
		bool configured = false;

		Joint() {
			for (int axis = 0; axis < 3; axis++) {
				params[axis][PS3DE::G6DOF_JOINT_LINEAR_DRIVE_FORCE_LIMIT] = FLT_MAX;
				params[axis][PS3DE::G6DOF_JOINT_ANGULAR_DRIVE_TORQUE_LIMIT] = FLT_MAX;
			}
		}
	};

	RID_Owner<uint8_t> bodies;
	mutable RID_Owner<Joint> joints;
	inline static RecordingServer *recording_singleton = nullptr;

public:
	static RecordingServer *get_recording_singleton() { return recording_singleton; }

	RID body_create() override { return bodies.make_rid(uint8_t(0)); }
	RID joint_create() override { return joints.make_rid(); }

	void joint_clear(RID p_joint) override {
		Joint *joint = joints.get_or_null(p_joint);
		ERR_FAIL_NULL(joint);
		*joint = Joint();
	}

	void joint_make_generic_6dof(RID p_joint, RID p_body_a, const Transform3D &p_local_a, RID p_body_b, const Transform3D &p_local_b) override {
		ERR_FAIL_COND(!bodies.owns(p_body_a));
		ERR_FAIL_COND(p_body_b.is_valid() && !bodies.owns(p_body_b));
		ERR_FAIL_COND(p_body_a == p_body_b);
		Joint *joint = joints.get_or_null(p_joint);
		ERR_FAIL_NULL(joint);
		*joint = Joint();
		joint->configured = true;
	}

	PS3DE::JointType joint_get_type(RID p_joint) const override {
		const Joint *joint = joints.get_or_null(p_joint);
		ERR_FAIL_NULL_V(joint, PS3DE::JOINT_TYPE_PIN);
		return joint->configured ? PS3DE::JOINT_TYPE_6DOF : PS3DE::JOINT_TYPE_PIN;
	}

	void generic_6dof_joint_set_param(RID p_joint, Vector3::Axis p_axis, PS3DE::G6DOFJointAxisParam p_param, real_t p_value) override {
		ERR_FAIL_INDEX(p_axis, 3);
		ERR_FAIL_INDEX(p_param, PS3DE::G6DOF_JOINT_MAX);
		Joint *joint = joints.get_or_null(p_joint);
		ERR_FAIL_NULL(joint);
		ERR_FAIL_COND(!joint->configured);
		joint->params[p_axis][p_param] = p_value;
		joint->writes[p_axis][p_param]++;
	}

	real_t generic_6dof_joint_get_param(RID p_joint, Vector3::Axis p_axis, PS3DE::G6DOFJointAxisParam p_param) const override {
		ERR_FAIL_INDEX_V(p_axis, 3, 0);
		ERR_FAIL_INDEX_V(p_param, PS3DE::G6DOF_JOINT_MAX, 0);
		const Joint *joint = joints.get_or_null(p_joint);
		ERR_FAIL_NULL_V(joint, 0);
		ERR_FAIL_COND_V(!joint->configured, 0);
		return joint->params[p_axis][p_param];
	}

	uint32_t get_param_write_count(RID p_joint, Vector3::Axis p_axis, PS3DE::G6DOFJointAxisParam p_param) const {
		ERR_FAIL_INDEX_V(p_axis, 3, 0);
		ERR_FAIL_INDEX_V(p_param, PS3DE::G6DOF_JOINT_MAX, 0);
		const Joint *joint = joints.get_or_null(p_joint);
		ERR_FAIL_NULL_V(joint, 0);
		return joint->writes[p_axis][p_param];
	}

	uint32_t get_body_count() const { return bodies.get_rid_count(); }
	uint32_t get_joint_count() const { return joints.get_rid_count(); }

	void free_rid(RID p_rid) override {
		if (joints.owns(p_rid)) {
			joints.free(p_rid);
		} else if (bodies.owns(p_rid)) {
			bodies.free(p_rid);
		}
	}

	RecordingServer() { recording_singleton = this; }
	~RecordingServer() override { recording_singleton = nullptr; }
};

} // namespace TestPhysicsServer3D
