/**************************************************************************/
/*  jolt_rollback_2d.cpp                                                  */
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

#include "jolt_rollback_2d.h"

#include "../objects/jolt_body_2d.h"
#include "../objects/jolt_shaped_object_2d.h"
#include "../shapes/jolt_shape_2d.h"
#include "../shapes/jolt_shape_instance_2d.h"
#include "../spaces/jolt_contact_listener_2d.h"
#include "../spaces/jolt_space_2d.h"

#include "core/crypto/crypto_core.h"
#include "core/templates/local_vector.h"

#include <Jolt/Physics/Collision/Shape/OffsetCenterOfMassShape.h>
#include <Jolt/Physics/Constraints/TwoBodyConstraint.h>
#include <Jolt/Physics/StateRecorderImpl.h>

#include <string>
#include <type_traits>

namespace {

constexpr uint8_t SNAPSHOT_MAGIC[8] = { 'E', 'G', 'P', 'J', '2', 'D', '1', '\0' };
// Bump whenever the bytes any part writes change: the snapshot, or the `save_rollback_state` of JoltBody2D,
// JoltArea2D or JoltContactListener2D.
// 2: the contact listener section (367c3b9b0); bodies before areas (0daf85b5a); the area record (8b8fa232); the body
//    record (79d436b5a), then without its area list (efe7b17ca), with a flags byte (37fe91c70) and the transform scale
//    (502517e6a).
// 3: each area overlap with its arrival number, in first-enter order, the pending added and removed lists and a
//    queued byte; the contact listener's last arrival number (21955d6da).
// 4: the body record with the full 2x2 linear part instead of the scale, and its still time (9e1c242bb).
// 5: the Godot broad phase section after the contact listener (cd6660063); the pin and groove constraints' own
//    solver state in Jolt's section (042c23afb); the body record's sleep velocities (7235cb8e5).
// 6: the area record ends with the area's 2x2 linear part, its scale and skew (03d708bf4).
// 7: the body and area records each end with a pending drop of the object's cached Jolt pairs, which Jolt's own state
//    does not record (EGP-Review r75).
// 8: the body and area records each end with whether the shape is a mutable compound waiting for its optimization; the
//    topology stamp no longer tells a mutable compound from a static one (EGP-Review r78).
// 9: the body and area records each end with whether the shapes changed since the last step (EGP-Review r79).
// 10: each broad phase tree node stores its child node ids in 32 bits, not 16 (BVH TNode::children, adc878858).
// 11: the shapes' broad-phase rects also lead the adapter section, so they are back before any shape is rebuilt.
// 12: the body record ends with the centre of mass its shape was built around and its inverse inertia.
constexpr uint32_t SNAPSHOT_FORMAT_VERSION = 12;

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

	void add_vector2(const Vector2 &p_value) {
		add(p_value.x);
		add(p_value.y);
	}

	uint64_t finish() {
		unsigned char hash[32] = {};
		context.finish(hash);
		return sha256_prefix(hash);
	}
};

// The space's bodies as Jolt saves them (those in the broad phase), in body ID order.
LocalVector<JPH::BodyID> get_saved_bodies(const JoltSpace2D &p_space) {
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

void add_shapes_to_stamp(Hasher &p_hasher, const JoltShapedObject2D &p_shaped) {
	// The kind of Jolt shape decides how sub-shape IDs in Jolt's contact cache are read. Whether a compound is mutable
	// (until the next step optimizes it) or static is not part of the stamp: each object's record saves it, and a restore
	// rebuilds the snapshot's kind (JoltShapedObject2D::_restore_shape). The wrapper for a moved centre of mass is.
	const auto add_kind = [&p_hasher](const JPH::Shape *p_shape) {
		const JPH::EShapeSubType sub_type = p_shape->GetSubType() == JPH::EShapeSubType::MutableCompound ? JPH::EShapeSubType::StaticCompound : p_shape->GetSubType();
		p_hasher.add(static_cast<uint8_t>(sub_type));
	};

	const JPH::Shape *jolt_shape = p_shaped.get_jolt_shape();
	p_hasher.add(jolt_shape != nullptr);
	if (jolt_shape != nullptr) {
		add_kind(jolt_shape);
		if (jolt_shape->GetSubType() == JPH::EShapeSubType::OffsetCenterOfMass) {
			add_kind(static_cast<const JPH::OffsetCenterOfMassShape *>(jolt_shape)->GetInnerShape());
		}
	}

	const int shape_count = p_shaped.get_shape_count();
	p_hasher.add(shape_count);

	for (int i = 0; i < shape_count; i++) {
		const JoltShapeInstance2D *instance = p_shaped.get_shape_instance(i);
		const JoltShape2D *shape = instance->get_shape();

		p_hasher.add(shape->get_rid().get_id());
		p_hasher.add(static_cast<int32_t>(shape->get_type()));
		p_hasher.add(shape->get_data().hash());
		const Transform2D transform = instance->get_transform_scaled();
		p_hasher.add_vector2(transform.columns[0]);
		p_hasher.add_vector2(transform.columns[1]);
		p_hasher.add_vector2(transform.columns[2]);
		p_hasher.add(instance->is_disabled());
		p_hasher.add(instance->is_one_way());
		p_hasher.add(instance->get_one_way_margin());
		p_hasher.add_vector2(instance->get_one_way_direction());
	}
}

uint64_t compute_topology_stamp(const JoltSpace2D &p_space, const LocalVector<JPH::BodyID> &p_bodies) {
	Hasher hasher;

	hasher.add(p_space.get_rid().get_id());
	hasher.add(p_bodies.size());

	for (const JPH::BodyID &id : p_bodies) {
		hasher.add(id.GetIndexAndSequenceNumber());

		const JoltObject2D *object = p_space.try_get_object(id);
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

		if (const JoltBody2D *body = object->as_body()) {
			hasher.add(static_cast<int32_t>(body->get_mode()));
		}

		if (const JoltShapedObject2D *shaped = object->as_shaped()) {
			add_shapes_to_stamp(hasher, *shaped);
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
void save_state(JoltSpace2D &p_space, SavedState &r_state) {
	r_state.bodies = get_saved_bodies(p_space);

	JPH::StateRecorderImpl jolt_recorder;
	p_space.get_physics_system().SaveState(jolt_recorder, JPH::EStateRecorderState::All);
	r_state.jolt = jolt_recorder.GetData();

	// Each object's state is preceded by its body ID, so a restore can check it is reading the right object. Bodies
	// come before areas, a fixed order the restore reads back in the same way.
	JPH::StateRecorderImpl adapter_recorder;

	p_space.save_godot_shape_rects(adapter_recorder);

	for (const bool areas : { false, true }) {
		for (const JPH::BodyID &id : r_state.bodies) {
			const JoltObject2D *object = p_space.try_get_object(id);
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

	// The model of Godot's broad phase (sleep islands, collision pairs), after the objects: its restore looks up their
	// shapes.
	p_space.save_godot_broad_phase_state(adapter_recorder);

	r_state.adapter = adapter_recorder.GetData();
}

// Writes saved state back into the space: Jolt's part first, then the objects (bodies before areas, in the order
// `save_state` wrote them), the contact listener and the Godot broad phase. Returns false if a part refuses it; the
// space may then be partly written, so the caller puts the state it had back.
bool apply_state(JoltSpace2D &p_space, const LocalVector<JPH::BodyID> &p_bodies, const void *p_jolt, uint64_t p_jolt_size, const void *p_adapter, uint64_t p_adapter_size) {
	p_space.take_restore_rebuilt_shape();

	JPH::StateRecorderImpl jolt_recorder;
	jolt_recorder.WriteBytes(p_jolt, p_jolt_size);
	jolt_recorder.Rewind();

	ERR_FAIL_COND_V_MSG(!p_space.get_physics_system().RestoreState(jolt_recorder) || jolt_recorder.IsFailed(), false, "Jolt Physics refused the 2D snapshot.");

	JPH::StateRecorderImpl adapter_recorder;
	adapter_recorder.WriteBytes(p_adapter, p_adapter_size);
	adapter_recorder.Rewind();

	ERR_FAIL_COND_V_MSG(!p_space.restore_godot_shape_rects(adapter_recorder), false, "Failed to restore the Jolt Physics 2D shape rects.");

	for (const bool areas : { false, true }) {
		for (const JPH::BodyID &id : p_bodies) {
			JoltObject2D *object = p_space.try_get_object(id);
			if ((object != nullptr && object->is_area()) != areas) {
				continue;
			}

			JPH::BodyID saved_id;
			adapter_recorder.Read(saved_id);
			ERR_FAIL_COND_V_MSG(adapter_recorder.IsFailed() || saved_id != id, false, "Damaged Jolt Physics 2D snapshot: its object state is out of order.");

			if (object != nullptr) {
				ERR_FAIL_COND_V_MSG(!object->restore_rollback_state(adapter_recorder), false, vformat("Failed to restore the Jolt Physics 2D state of %s.", object->to_string()));
			}
		}
	}

	ERR_FAIL_COND_V_MSG(!p_space.get_contact_listener()->restore_rollback_state(adapter_recorder) || adapter_recorder.IsFailed(), false, "Failed to restore the Jolt Physics 2D contact listener state.");
	ERR_FAIL_COND_V_MSG(!p_space.restore_godot_broad_phase_state(adapter_recorder) || adapter_recorder.IsFailed(), false, "Failed to restore the Jolt Physics 2D broad phase state.");

	// Jolt's state was restored for the shapes the objects had. An object whose saved scale, skew or compound kind
	// differed has rebuilt its shape since, which moved its stored position and reset its motion; Jolt's state, read
	// again for the rebuilt shapes, puts back the snapshot's exact bodies, contacts and constraints.
	if (p_space.take_restore_rebuilt_shape()) {
		JPH::StateRecorderImpl rebuilt_recorder;
		rebuilt_recorder.WriteBytes(p_jolt, p_jolt_size);
		rebuilt_recorder.Rewind();
		ERR_FAIL_COND_V_MSG(!p_space.get_physics_system().RestoreState(rebuilt_recorder) || rebuilt_recorder.IsFailed(), false, "Jolt Physics refused the 2D snapshot after its shapes were rebuilt.");
	}

	// Jolt's SaveState does not record its contact-cache flags: they may hold changes made since the snapshot, and the
	// shape rebuilds above set them too. Clear them all; the restored objects hold the snapshot's pending requests, which
	// the next step applies (JoltShapedObject2D::invalidate_contact_cache).
	p_space.get_physics_system().ValidateContactCacheForAllBodies();

	return true;
}

} // namespace

PackedByteArray JoltRollback2D::snapshot(JoltSpace2D &p_space) {
	ERR_FAIL_COND_V_MSG(p_space.is_stepping(), PackedByteArray(), "A Jolt Physics 2D snapshot cannot be taken while the space is stepping.");

	p_space.flush_pending_objects();

	SavedState state;
	save_state(p_space, state);

	const uint64_t jolt_size = state.jolt.size();
	const uint64_t adapter_size = state.adapter.size();
	ERR_FAIL_COND_V_MSG(jolt_size > SNAPSHOT_MAX_SECTION_SIZE || adapter_size > SNAPSHOT_MAX_SECTION_SIZE, PackedByteArray(), "The Jolt Physics 2D space is too large to snapshot.");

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

bool JoltRollback2D::restore(JoltSpace2D &p_space, const PackedByteArray &p_bytes) {
	ERR_FAIL_COND_V_MSG(p_space.is_stepping(), false, "A Jolt Physics 2D snapshot cannot be restored while the space is stepping.");

	const int64_t size = p_bytes.size();
	ERR_FAIL_COND_V_MSG(size < SNAPSHOT_HEADER_SIZE + SNAPSHOT_CHECKSUM_SIZE, false, "Not a Jolt Physics 2D snapshot: it is too short.");

	const uint8_t *data = p_bytes.ptr();
	ERR_FAIL_COND_V_MSG(memcmp(data, SNAPSHOT_MAGIC, sizeof(SNAPSHOT_MAGIC)) != 0, false, "Not a Jolt Physics 2D snapshot.");

	const uint32_t version = read_value<uint32_t>(data + 8);
	ERR_FAIL_COND_V_MSG(version != SNAPSHOT_FORMAT_VERSION, false, vformat("Unsupported Jolt Physics 2D snapshot format version %d.", version));

	const uint64_t stamp = read_value<uint64_t>(data + 16);
	const uint64_t jolt_size = read_value<uint64_t>(data + 24);
	const uint64_t adapter_size = read_value<uint64_t>(data + 32);
	const uint64_t payload_size = static_cast<uint64_t>(size - SNAPSHOT_HEADER_SIZE - SNAPSHOT_CHECKSUM_SIZE);
	ERR_FAIL_COND_V_MSG(jolt_size > payload_size || adapter_size != payload_size - jolt_size, false, "Damaged Jolt Physics 2D snapshot: its section sizes do not match its length.");

	const int64_t checksum_at = size - SNAPSHOT_CHECKSUM_SIZE;
	ERR_FAIL_COND_V_MSG(read_value<uint64_t>(data + checksum_at) != sha256_u64(data, static_cast<size_t>(checksum_at)), false, "Damaged Jolt Physics 2D snapshot: its checksum does not match.");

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

	ERR_FAIL_COND_V_MSG(!apply_state(p_space, current.bodies, current.jolt.data(), current.jolt.size(), current.adapter.data(), current.adapter.size()), false, "Could not put the Jolt Physics 2D space back after a refused restore.");
	return false;
}

uint64_t JoltRollback2D::state_hash(JoltSpace2D &p_space) {
	ERR_FAIL_COND_V_MSG(p_space.is_stepping(), 0, "The Jolt Physics 2D state hash cannot be taken while the space is stepping.");

	p_space.flush_pending_objects();

	SavedState state;
	save_state(p_space, state);

	Hasher hasher;
	hasher.add_bytes(state.jolt.data(), state.jolt.size());
	hasher.add_bytes(state.adapter.data(), state.adapter.size());
	return hasher.finish();
}
