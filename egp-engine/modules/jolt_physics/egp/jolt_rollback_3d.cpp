/**************************************************************************/
/*  jolt_rollback_3d.cpp                                                  */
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

#include "jolt_rollback_3d.h"

#include "../objects/jolt_body_3d.h"
#include "../objects/jolt_shaped_object_3d.h"
#include "../shapes/jolt_shape_3d.h"
#include "../spaces/jolt_contact_listener_3d.h"
#include "../spaces/jolt_space_3d.h"

#include "core/crypto/crypto_core.h"
#include "core/templates/local_vector.h"

#include <Jolt/Physics/Constraints/TwoBodyConstraint.h>
#include <Jolt/Physics/SoftBody/SoftBodyMotionProperties.h>
#include <Jolt/Physics/StateRecorderImpl.h>

#include <string>
#include <type_traits>

namespace {

constexpr uint8_t SNAPSHOT_MAGIC[8] = { 'E', 'G', 'P', 'J', '3', 'D', '1', '\0' };
constexpr uint32_t SNAPSHOT_FORMAT_VERSION = 1;

// Magic, version, reserved, stamp, Jolt size, adapter size.
constexpr int64_t SNAPSHOT_HEADER_SIZE = 8 + 4 + 4 + 8 + 8 + 8;
constexpr int64_t SNAPSHOT_CHECKSUM_SIZE = 8;

// Far beyond any real space, and small enough that the sizes below can be added without overflow.
constexpr uint64_t SNAPSHOT_MAX_SECTION_SIZE = uint64_t(1) << 40;

// EGP builds only for little-endian x86-64, so values are copied in the machine's byte order.
template <typename T>
void write_value(uint8_t *p_at, const T &p_value) {
	static_assert(std::is_trivially_copyable_v<T>);
	memcpy(p_at, &p_value, sizeof(T));
}

template <typename T>
T read_value(const uint8_t *p_at) {
	static_assert(std::is_trivially_copyable_v<T>);
	T value;
	memcpy(&value, p_at, sizeof(T));
	return value;
}

uint64_t sha256_prefix(const unsigned char p_hash[32]) {
	return read_value<uint64_t>(p_hash);
}

uint64_t sha256_u64(const uint8_t *p_data, size_t p_size) {
	unsigned char hash[32] = {};
	CryptoCore::sha256(p_data, p_size, hash);
	return sha256_prefix(hash);
}

class Hasher {
	CryptoCore::SHA256Context context;

public:
	Hasher() { context.start(); }

	void add_bytes(const void *p_data, size_t p_size) {
		context.update(static_cast<const uint8_t *>(p_data), p_size);
	}

	template <typename T>
	void add(const T &p_value) {
		static_assert(std::is_trivially_copyable_v<T>);
		add_bytes(&p_value, sizeof(T));
	}

	void add_vector3(const Vector3 &p_value) {
		add(p_value.x);
		add(p_value.y);
		add(p_value.z);
	}

	void add_transform(const Transform3D &p_value) {
		add_vector3(p_value.basis.rows[0]);
		add_vector3(p_value.basis.rows[1]);
		add_vector3(p_value.basis.rows[2]);
		add_vector3(p_value.origin);
	}

	uint64_t finish() {
		unsigned char hash[32] = {};
		context.finish(hash);
		return sha256_prefix(hash);
	}
};

// The space's bodies as Jolt saves them (those in the broad phase, soft bodies included), in body ID order.
LocalVector<JPH::BodyID> get_saved_bodies(const JoltSpace3D &p_space) {
	JPH::BodyIDVector all_ids;
	p_space.get_physics_system().GetBodies(all_ids);

	const JPH::BodyLockInterface &lock_iface = p_space.get_lock_iface();

	LocalVector<JPH::BodyID> ids;
	ids.reserve(static_cast<uint32_t>(all_ids.size()));

	for (const JPH::BodyID &id : all_ids) {
		const JPH::Body *jolt_body = lock_iface.TryGetBody(id);
		if (jolt_body != nullptr && jolt_body->IsInBroadPhase()) {
			ids.push_back(id);
		}
	}

	ids.sort();
	return ids;
}

void add_shapes_to_stamp(Hasher &p_hasher, const JoltShapedObject3D &p_shaped) {
	// The kind of Jolt shape decides how sub-shape IDs in Jolt's contact cache are read. A body with several shapes
	// gets a mutable compound until the next step optimizes it into a static one, so a snapshot taken before that
	// step does not restore after it.
	const JPH::Shape *jolt_shape = p_shaped.get_jolt_shape();
	p_hasher.add(jolt_shape != nullptr);
	if (jolt_shape != nullptr) {
		p_hasher.add(static_cast<uint8_t>(jolt_shape->GetSubType()));
	}

	p_hasher.add_vector3(p_shaped.get_scale());

	const int shape_count = p_shaped.get_shape_count();
	p_hasher.add(shape_count);

	for (int i = 0; i < shape_count; i++) {
		const JoltShape3D *shape = p_shaped.get_shape(i);

		p_hasher.add(shape->get_rid().get_id());
		p_hasher.add(static_cast<int32_t>(shape->get_type()));
		p_hasher.add(shape->get_data().hash());
		p_hasher.add_transform(p_shaped.get_shape_transform_scaled(i));
		p_hasher.add(p_shaped.is_shape_disabled(i));
	}
}

uint64_t compute_topology_stamp(const JoltSpace3D &p_space, const LocalVector<JPH::BodyID> &p_bodies) {
	Hasher hasher;

	hasher.add(p_space.get_rid().get_id());
	hasher.add(p_bodies.size());

	for (const JPH::BodyID &id : p_bodies) {
		hasher.add(id.GetIndexAndSequenceNumber());

		const JoltObject3D *object = p_space.try_get_object(id);
		hasher.add(object != nullptr);
		if (object == nullptr) {
			continue;
		}

		const JPH::Body *jolt_body = object->get_jolt_body();

		hasher.add(object->get_rid().get_id());
		hasher.add(static_cast<uint8_t>(object->get_type()));
		hasher.add(object->get_collision_layer());
		hasher.add(object->get_collision_mask());
		hasher.add(static_cast<uint8_t>(jolt_body->GetMotionType()));
		hasher.add(jolt_body->GetObjectLayer());
		hasher.add(jolt_body->IsSensor());

		if (const JoltBody3D *body = object->as_body()) {
			hasher.add(static_cast<int32_t>(body->get_mode()));
		}

		if (const JoltShapedObject3D *shaped = object->as_shaped()) {
			add_shapes_to_stamp(hasher, *shaped);
		}

		// Jolt saves a soft body vertex by vertex: the same count is needed to read it back.
		if (jolt_body->IsSoftBody()) {
			const JPH::SoftBodyMotionProperties *motion_properties = static_cast<const JPH::SoftBodyMotionProperties *>(jolt_body->GetMotionPropertiesUnchecked());
			hasher.add(static_cast<uint64_t>(motion_properties->GetVertices().size()));
			hasher.add(static_cast<uint64_t>(motion_properties->GetFaces().size()));
		}
	}

	// Jolt saves and restores constraints in this order and refuses a different count.
	const JPH::Constraints constraints = p_space.get_physics_system().GetConstraints();
	hasher.add(static_cast<uint64_t>(constraints.size()));

	for (const JPH::Ref<JPH::Constraint> &constraint : constraints) {
		hasher.add(reinterpret_cast<uintptr_t>(constraint.GetPtr()));
		hasher.add(static_cast<uint8_t>(constraint->GetSubType()));
		hasher.add(constraint->GetEnabled());

		if (constraint->GetType() == JPH::EConstraintType::TwoBodyConstraint) {
			const JPH::TwoBodyConstraint *two_body = static_cast<const JPH::TwoBodyConstraint *>(constraint.GetPtr());
			hasher.add(two_body->GetBody1()->GetID().GetIndexAndSequenceNumber());
			hasher.add(two_body->GetBody2()->GetID().GetIndexAndSequenceNumber());
		}
	}

	return hasher.finish();
}

struct SavedState {
	LocalVector<JPH::BodyID> bodies;
	std::string jolt;
	std::string adapter;
};

// Saves everything a restore needs. The caller has flushed the space's pending objects.
void save_state(JoltSpace3D &p_space, SavedState &r_state) {
	r_state.bodies = get_saved_bodies(p_space);

	JPH::StateRecorderImpl jolt_recorder;
	p_space.get_physics_system().SaveState(jolt_recorder, JPH::EStateRecorderState::All);
	r_state.jolt = jolt_recorder.GetData();

	// Each object's state is preceded by its body ID, so a restore can check it is reading the right object. Bodies
	// come before areas: an area's restore may change the bodies it overlaps.
	JPH::StateRecorderImpl adapter_recorder;

	for (const bool areas : { false, true }) {
		for (const JPH::BodyID &id : r_state.bodies) {
			const JoltObject3D *object = p_space.try_get_object(id);
			if ((object != nullptr && object->is_area()) != areas) {
				continue;
			}

			adapter_recorder.Write(id);

			if (object != nullptr) {
				object->save_rollback_state(adapter_recorder);
			}
		}
	}

	p_space.get_contact_listener()->save_rollback_state(adapter_recorder);

	r_state.adapter = adapter_recorder.GetData();
}

// Writes saved state back into the space: Jolt's part first, then the objects (bodies before areas, in the order
// `save_state` wrote them) and the contact listener. Returns false if a part refuses it; the space may then be partly
// written, so the caller puts the state it had back.
bool apply_state(JoltSpace3D &p_space, const LocalVector<JPH::BodyID> &p_bodies, const void *p_jolt, uint64_t p_jolt_size, const void *p_adapter, uint64_t p_adapter_size) {
	JPH::StateRecorderImpl jolt_recorder;
	jolt_recorder.WriteBytes(p_jolt, p_jolt_size);
	jolt_recorder.Rewind();

	ERR_FAIL_COND_V_MSG(!p_space.get_physics_system().RestoreState(jolt_recorder) || jolt_recorder.IsFailed(), false, "Jolt Physics refused the 3D snapshot.");

	JPH::StateRecorderImpl adapter_recorder;
	adapter_recorder.WriteBytes(p_adapter, p_adapter_size);
	adapter_recorder.Rewind();

	for (const bool areas : { false, true }) {
		for (const JPH::BodyID &id : p_bodies) {
			JoltObject3D *object = p_space.try_get_object(id);
			if ((object != nullptr && object->is_area()) != areas) {
				continue;
			}

			JPH::BodyID saved_id;
			adapter_recorder.Read(saved_id);
			ERR_FAIL_COND_V_MSG(adapter_recorder.IsFailed() || saved_id != id, false, "Damaged Jolt Physics 3D snapshot: its object state is out of order.");

			if (object != nullptr) {
				ERR_FAIL_COND_V_MSG(!object->restore_rollback_state(adapter_recorder), false, vformat("Failed to restore the Jolt Physics 3D state of %s.", object->to_string()));
			}
		}
	}

	ERR_FAIL_COND_V_MSG(!p_space.get_contact_listener()->restore_rollback_state(adapter_recorder) || adapter_recorder.IsFailed(), false, "Failed to restore the Jolt Physics 3D contact listener state.");

	return true;
}

} // namespace

PackedByteArray JoltRollback3D::snapshot(JoltSpace3D &p_space) {
	ERR_FAIL_COND_V_MSG(p_space.is_stepping(), PackedByteArray(), "A Jolt Physics 3D snapshot cannot be taken while the space is stepping.");

	p_space.flush_pending_objects();

	SavedState state;
	save_state(p_space, state);

	const uint64_t jolt_size = state.jolt.size();
	const uint64_t adapter_size = state.adapter.size();
	ERR_FAIL_COND_V_MSG(jolt_size > SNAPSHOT_MAX_SECTION_SIZE || adapter_size > SNAPSHOT_MAX_SECTION_SIZE, PackedByteArray(), "The Jolt Physics 3D space is too large to snapshot.");

	PackedByteArray bytes;
	bytes.resize(SNAPSHOT_HEADER_SIZE + static_cast<int64_t>(jolt_size + adapter_size) + SNAPSHOT_CHECKSUM_SIZE);
	uint8_t *data = bytes.ptrw();

	memcpy(data, SNAPSHOT_MAGIC, sizeof(SNAPSHOT_MAGIC));
	write_value(data + 8, SNAPSHOT_FORMAT_VERSION);
	write_value(data + 12, uint32_t(0));
	write_value(data + 16, compute_topology_stamp(p_space, state.bodies));
	write_value(data + 24, jolt_size);
	write_value(data + 32, adapter_size);
	memcpy(data + SNAPSHOT_HEADER_SIZE, state.jolt.data(), state.jolt.size());
	memcpy(data + SNAPSHOT_HEADER_SIZE + jolt_size, state.adapter.data(), state.adapter.size());

	const int64_t checksum_at = bytes.size() - SNAPSHOT_CHECKSUM_SIZE;
	write_value(data + checksum_at, sha256_u64(data, static_cast<size_t>(checksum_at)));

	return bytes;
}

bool JoltRollback3D::restore(JoltSpace3D &p_space, const PackedByteArray &p_bytes) {
	ERR_FAIL_COND_V_MSG(p_space.is_stepping(), false, "A Jolt Physics 3D snapshot cannot be restored while the space is stepping.");

	const int64_t size = p_bytes.size();
	ERR_FAIL_COND_V_MSG(size < SNAPSHOT_HEADER_SIZE + SNAPSHOT_CHECKSUM_SIZE, false, "Not a Jolt Physics 3D snapshot: it is too short.");

	const uint8_t *data = p_bytes.ptr();
	ERR_FAIL_COND_V_MSG(memcmp(data, SNAPSHOT_MAGIC, sizeof(SNAPSHOT_MAGIC)) != 0, false, "Not a Jolt Physics 3D snapshot.");

	const uint32_t version = read_value<uint32_t>(data + 8);
	ERR_FAIL_COND_V_MSG(version != SNAPSHOT_FORMAT_VERSION, false, vformat("Unsupported Jolt Physics 3D snapshot format version %d.", version));

	const uint64_t stamp = read_value<uint64_t>(data + 16);
	const uint64_t jolt_size = read_value<uint64_t>(data + 24);
	const uint64_t adapter_size = read_value<uint64_t>(data + 32);
	const uint64_t payload_size = static_cast<uint64_t>(size - SNAPSHOT_HEADER_SIZE - SNAPSHOT_CHECKSUM_SIZE);
	ERR_FAIL_COND_V_MSG(jolt_size > payload_size || adapter_size != payload_size - jolt_size, false, "Damaged Jolt Physics 3D snapshot: its section sizes do not match its length.");

	const int64_t checksum_at = size - SNAPSHOT_CHECKSUM_SIZE;
	ERR_FAIL_COND_V_MSG(read_value<uint64_t>(data + checksum_at) != sha256_u64(data, static_cast<size_t>(checksum_at)), false, "Damaged Jolt Physics 3D snapshot: its checksum does not match.");

	p_space.flush_pending_objects();

	const LocalVector<JPH::BodyID> bodies = get_saved_bodies(p_space);

	// A snapshot of another space or of an older topology is refused quietly: rollback code may try it on purpose.
	if (stamp != compute_topology_stamp(p_space, bodies)) {
		return false;
	}

	// Jolt's RestoreState writes the space before the object state is read, so the current state is kept and put back
	// if any part refuses the snapshot, so a refused restore keeps the state the space had (objects that were waiting to
	// join it, added above, stay added).
	SavedState current;
	save_state(p_space, current);

	if (apply_state(p_space, bodies, data + SNAPSHOT_HEADER_SIZE, jolt_size, data + SNAPSHOT_HEADER_SIZE + jolt_size, adapter_size)) {
		return true;
	}

	ERR_FAIL_COND_V_MSG(!apply_state(p_space, current.bodies, current.jolt.data(), current.jolt.size(), current.adapter.data(), current.adapter.size()), false, "Could not put the Jolt Physics 3D space back after a refused restore.");
	return false;
}

uint64_t JoltRollback3D::state_hash(JoltSpace3D &p_space) {
	ERR_FAIL_COND_V_MSG(p_space.is_stepping(), 0, "The Jolt Physics 3D state hash cannot be taken while the space is stepping.");

	p_space.flush_pending_objects();

	SavedState state;
	save_state(p_space, state);

	Hasher hasher;
	hasher.add_bytes(state.jolt.data(), state.jolt.size());
	hasher.add_bytes(state.adapter.data(), state.adapter.size());
	return hasher.finish();
}
