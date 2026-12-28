/**************************************************************************/
/*  jolt_space_egp_3d.h                                                   */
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

#include "core/math/transform_3d.h"
#include "core/os/mutex.h"
#include "core/os/thread.h"
#include "core/templates/hash_map.h"
#include "core/templates/local_vector.h"
#include "core/templates/rid.h"
#include "core/variant/array.h"
#include "core/variant/variant.h"

class JoltSpace3D;

// EGP server extras, the same as the 2D server's (PLAN-B 6.9, PLAN-C D4): per-body user data, per-space move events
// and the queue of frees requested from other threads or from callbacks. One instance per server. Owned by WP6.
// This header stays free of Jolt includes: the tests include the server header, which includes this one.
class JoltSpaceEgp3D {
	struct BodyPose {
		uint32_t body_id = 0; // JPH::BodyID::GetIndexAndSequenceNumber()
		Transform3D transform;
	};

	HashMap<RID, Variant> user_data_by_body;
	HashMap<RID, Array> move_events_by_space;

	// Poses of the bodies that were active when the current step started.
	LocalVector<BodyPose> poses_before_step;

	Mutex deferred_frees_mutex;
	LocalVector<RID> deferred_frees;

	Thread::ID server_thread_id = Thread::UNASSIGNED_ID;

public:
	JoltSpaceEgp3D() = default;
	JoltSpaceEgp3D(const JoltSpaceEgp3D &) = delete;
	JoltSpaceEgp3D &operator=(const JoltSpaceEgp3D &) = delete;

	void set_user_data(const RID &p_body, const Variant &p_user_data);
	Variant get_user_data(const RID &p_body) const;

	// Called when a body or a space is freed.
	void forget_body(const RID &p_body);
	void forget_space(const RID &p_space);

	// The thread the server runs on (the main thread, or the physics thread with run_on_separate_thread).
	void set_server_thread(Thread::ID p_thread_id) { server_thread_id = p_thread_id; }
	bool is_on_server_thread() const;

	// Around every step of a space, also `space_step`. They record which bodies moved.
	void pre_step(JoltSpace3D &p_space);
	void post_step(JoltSpace3D &p_space);

	// The bodies the last step of `p_space` moved, as the 2D server reports them: a flat array of pairs
	// [user_data, transform, user_data, transform, ...], in BodyID order. Static bodies and areas are left out.
	Array get_body_move_events(const JoltSpace3D &p_space) const;

	// True when a free must wait: it comes from another thread, or the server is stepping or running callbacks.
	bool should_defer_free(bool p_server_busy) const;
	void defer_free(const RID &p_rid);

	// The waiting frees, newest RID first and each once, and empties the queue.
	LocalVector<RID> take_deferred_frees();
};
