/**************************************************************************/
/*  jolt_shape_cast_3d.cpp                                                */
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

#include "../spaces/jolt_physics_direct_space_state_3d.h"

#include "core/object/class_db.h"
#include "core/object/object.h"
#include "core/templates/local_vector.h"
#include "core/variant/typed_array.h"
#include "servers/physics_3d/queries/physics_shape_query_parameters_3d.h"

// EGP shape casts, the same as the 2D server's (PLAN-B 6.9, PLAN-C D4). They are built on the public `cast_motion`,
// `intersect_shape` and `rest_info` queries: each cast finds the object the motion reaches first, and `cast_shape_all`
// repeats it with the objects already found excluded, so it reports each object once, at its first hit, in order of
// distance. Results use the 2D server's keys: point, destination, normal, shape, rid, collider_id and collider.

namespace {

// How many (object, shape) overlaps one intersect_shape call reports; it is called again until a call reports fewer.
constexpr int CAST_CANDIDATE_BATCH = 64;

// How far past where a cast stops the overlapping objects are looked for, in world units.
constexpr real_t CAST_PROBE_DISTANCE = real_t(0.001);

// Orders candidates by RID, so of equal stops the earliest-created object wins, whatever order the queries list them
// in. RIDs come from one counter shared by every RID owner: a restore keeps them, but an object freed and created
// again (a respawn while resimulating, or peers that create objects in another order) gets a newer RID and can win
// ties differently, and the order inverts if the counter wraps after about 2^31 RIDs.
struct CandidateRidLess {
	_FORCE_INLINE_ bool operator()(const PS3DT::ShapeResult &p_a, const PS3DT::ShapeResult &p_b) const { return p_a.rid < p_b.rid; }
};

// The nearest hit of `p_parameters`, or an empty dictionary.
Dictionary cast_nearest(JoltPhysicsDirectSpaceState3D &p_state, const PS3DT::ShapeParameters &p_parameters) {
	real_t closest_safe = real_t(1.0);
	real_t closest_unsafe = real_t(1.0);

	if (!p_state.cast_motion(p_parameters, closest_safe, closest_unsafe) || closest_unsafe >= real_t(1.0)) {
		return Dictionary();
	}

	// The objects the shape overlaps a fixed 1 mm past where the cast stopped include the one it stopped at, and maybe
	// others it touches there. The distance is fixed, not a fraction of the motion, so that a long cast is not already
	// past a thin object. Each candidate is cast against with the others excluded, and the one reached first is the hit.
	// (A plain rest_info where the cast stopped may report one of the others, out of distance order.) Stops closer together
	// than the cast's resolution count as equal, and of those the earliest-created object (lowest RID) is the hit.
	// The cost is one cast per object overlapping where the cast stops.
	PS3DT::ShapeParameters past_stop = p_parameters;
	const real_t motion_length = p_parameters.motion.length();
	const real_t probe = motion_length > real_t(0.0) ? MIN(closest_unsafe + CAST_PROBE_DISTANCE / motion_length, real_t(1.0)) : closest_unsafe;
	past_stop.transform.origin += p_parameters.motion * probe;
	past_stop.motion = Vector3();

	// Each object once, however many overlap: the objects found are excluded and the query repeated until it reports
	// fewer overlaps than it could. Every repeat finds at least one new object, so this ends.
	LocalVector<PS3DT::ShapeResult> candidates;
	PS3DT::ShapeResult batch[CAST_CANDIDATE_BATCH];
	int batch_count = CAST_CANDIDATE_BATCH;
	while (batch_count == CAST_CANDIDATE_BATCH) {
		batch_count = p_state.intersect_shape(past_stop, batch, CAST_CANDIDATE_BATCH);
		for (int i = 0; i < batch_count; i++) {
			if (!past_stop.exclude.has(batch[i].rid)) {
				past_stop.exclude.insert(batch[i].rid);
				candidates.push_back(batch[i]);
			}
		}
	}

	candidates.sort_custom<CandidateRidLess>();

	// One parameter set with every candidate excluded; each is let back in for its own cast. A later candidate is the
	// hit only if it stops strictly sooner, so equal stops keep the lowest RID.
	PS3DT::ShapeParameters single = p_parameters;
	for (const PS3DT::ShapeResult &candidate : candidates) {
		single.exclude.insert(candidate.rid);
	}

	uint32_t hit = UINT32_MAX;
	real_t hit_safe = real_t(1.0);
	real_t hit_unsafe = real_t(1.0);
	for (uint32_t i = 0; i < candidates.size(); i++) {
		single.exclude.erase(candidates[i].rid);
		real_t safe = real_t(1.0);
		real_t unsafe = real_t(1.0);
		if (p_state.cast_motion(single, safe, unsafe) && unsafe < hit_unsafe) {
			hit = i;
			hit_safe = safe;
			hit_unsafe = unsafe;
		}
		single.exclude.insert(candidates[i].rid);
	}

	ERR_FAIL_COND_V_MSG(hit == UINT32_MAX, Dictionary(), "The shape cast hit an object it could not identify.");

	const PS3DT::ShapeResult &candidate = candidates[hit];

	Dictionary result;
	result["destination"] = p_parameters.transform.origin + p_parameters.motion * hit_safe;
	result["shape"] = candidate.shape;
	result["rid"] = candidate.rid;
	result["collider_id"] = candidate.collider_id;
	if (candidate.collider_id.is_valid()) {
		result["collider"] = ObjectDB::get_instance(candidate.collider_id);
	}

	// The contact with that object alone, where the cast reaches it.
	PS3DT::ShapeParameters touching = single;
	touching.exclude.erase(candidate.rid);
	touching.transform.origin += p_parameters.motion * hit_unsafe;
	touching.motion = Vector3();

	PS3DT::ShapeRestInfo rest_info;
	if (p_state.rest_info(touching, &rest_info) && rest_info.rid == candidate.rid) {
		result["point"] = rest_info.point;
		result["normal"] = rest_info.normal;
		result["shape"] = rest_info.shape;
	} else {
		// Within the query margin, but not touching: the point is the shape's origin at the unsafe fraction (the first
		// overlap), not at the safe stop the destination uses, and the normal faces back along the motion.
		result["point"] = touching.transform.origin;
		result["normal"] = -p_parameters.motion.normalized();
	}

	return result;
}

} // namespace

void JoltPhysicsDirectSpaceState3D::_bind_methods() {
	ClassDB::bind_method(D_METHOD("cast_shape", "parameters"), &JoltPhysicsDirectSpaceState3D::cast_shape);
	ClassDB::bind_method(D_METHOD("cast_shape_all", "parameters", "max_results"), &JoltPhysicsDirectSpaceState3D::cast_shape_all, DEFVAL(32));
}

Dictionary JoltPhysicsDirectSpaceState3D::cast_shape(const Ref<PhysicsShapeQueryParameters3D> &p_parameters) {
	ERR_FAIL_COND_V(p_parameters.is_null(), Dictionary());

	return cast_nearest(*this, p_parameters->get_parameters());
}

TypedArray<Dictionary> JoltPhysicsDirectSpaceState3D::cast_shape_all(const Ref<PhysicsShapeQueryParameters3D> &p_parameters, int p_max_results) {
	ERR_FAIL_COND_V(p_parameters.is_null(), TypedArray<Dictionary>());

	TypedArray<Dictionary> hits;

	PS3DT::ShapeParameters parameters = p_parameters->get_parameters();

	for (int i = 0; i < p_max_results; i++) {
		const Dictionary hit = cast_nearest(*this, parameters);
		if (hit.is_empty()) {
			break;
		}

		hits.push_back(hit);
		parameters.exclude.insert(static_cast<RID>(hit["rid"]));
	}

	return hits;
}
