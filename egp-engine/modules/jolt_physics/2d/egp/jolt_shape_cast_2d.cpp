/**************************************************************************/
/*  jolt_shape_cast_2d.cpp                                                */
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

#include "../spaces/jolt_physics_direct_space_state_2d.h"

#include "core/object/class_db.h"
#include "core/object/object.h"
#include "core/templates/local_vector.h"
#include "core/variant/typed_array.h"
#include "servers/physics_2d/queries/physics_shape_query_parameters_2d.h"

// EGP shape casts (PLAN-B 6.9, PLAN-C F9). Owned by WP6. They are built on the public
// `cast_motion`, `intersect_shape` and `rest_info` queries (WP5): each cast finds the object the motion reaches first, and
// `cast_shape_all` repeats it with the objects already found excluded, so it reports each object once, at its first
// hit, in order of distance. Result keys: point, destination, normal, shape, rid, collider_id and collider.

namespace {

// How many (object, shape) overlaps one intersect_shape call reports; it is called again until a call reports fewer.
constexpr int CAST_CANDIDATE_BATCH = 64;

// How far past where a cast stops the overlapping objects are looked for, in world units.
constexpr real_t CAST_PROBE_DISTANCE = real_t(0.1);

// How close to the contact the returned stop is, in world units, and how many more casts may be made to get there.
constexpr real_t CAST_STOP_PRECISION = real_t(0.01);
constexpr int CAST_REFINE_LIMIT = 4;

// cast_motion bisects the motion in 8 steps, as Godot's does, so its stop is only within 1/256 of the motion of the
// contact (about 4 px short for a 1000 px cast). Narrows [r_safe, r_unsafe] by casting again over the part of the motion
// between them, from the safe stop, which does not overlap what is ahead. Each cast divides the interval by 256 again.
// r_safe_origin is the safe stop as the last cast that narrowed it computed it, so it is a position found free.
void refine_stop(JoltPhysicsDirectSpaceState2D &p_state, const PS2DT::ShapeParameters &p_parameters, real_t &r_safe, real_t &r_unsafe, Vector2 &r_safe_origin) {
	r_safe_origin = p_parameters.transform.get_origin() + p_parameters.motion * r_safe;
	const real_t motion_length = p_parameters.motion.length();
	PS2DT::ShapeParameters rest = p_parameters;
	for (int i = 0; i < CAST_REFINE_LIMIT && (r_unsafe - r_safe) * motion_length > CAST_STOP_PRECISION; i++) {
		const real_t span = r_unsafe - r_safe;
		rest.transform = p_parameters.transform;
		rest.transform.columns[2] += p_parameters.motion * r_safe;
		rest.motion = p_parameters.motion * span;

		real_t safe = real_t(1.0);
		real_t unsafe = real_t(1.0);
		if (!p_state.cast_motion(rest, safe, unsafe) || unsafe >= real_t(1.0)) {
			// Rounding can leave the contact just past the end: the interval stays as it is.
			return;
		}
		r_safe_origin = rest.transform.get_origin() + rest.motion * safe;
		r_unsafe = r_safe + span * unsafe;
		r_safe = r_safe + span * safe;
	}
}

// Orders candidates by RID, so of equal stops the earliest-created object wins, whatever order the queries list them
// in. RIDs come from one counter shared by every RID owner: a restore keeps them, but an object freed and created
// again (a respawn while resimulating, or peers that create objects in another order) gets a newer RID and can win
// ties differently, and the order inverts if the counter wraps after about 2^31 RIDs.
struct CandidateRidLess {
	_FORCE_INLINE_ bool operator()(const PS2DT::ShapeResult &p_a, const PS2DT::ShapeResult &p_b) const { return p_a.rid < p_b.rid; }
};

// The nearest hit of `p_parameters`, or an empty dictionary.
Dictionary cast_nearest(JoltPhysicsDirectSpaceState2D &p_state, const PS2DT::ShapeParameters &p_parameters) {
	real_t closest_safe = real_t(1.0);
	real_t closest_unsafe = real_t(1.0);

	if (!p_state.cast_motion(p_parameters, closest_safe, closest_unsafe) || closest_unsafe >= real_t(1.0)) {
		return Dictionary();
	}

	// The objects the shape overlaps a fixed 0.1 px past where the cast stopped include the one it stopped at, and maybe
	// others it touches there. The distance is fixed, not a fraction of the motion, so that a long cast is not already
	// past a thin object. Each candidate is cast against with the others excluded, and the one reached first is the hit.
	// (A plain rest_info where the cast stopped may report one of the others, out of distance order.) Stops closer together
	// than the cast's resolution count as equal, and of those the earliest-created object (lowest RID) is the hit.
	// The cost is one cast per object overlapping where the cast stops.
	PS2DT::ShapeParameters past_stop = p_parameters;
	const real_t motion_length = p_parameters.motion.length();
	const real_t probe = motion_length > real_t(0.0) ? MIN(closest_unsafe + CAST_PROBE_DISTANCE / motion_length, real_t(1.0)) : closest_unsafe;
	past_stop.transform.columns[2] += p_parameters.motion * probe;
	past_stop.motion = Vector2();

	// Each object once, however many overlap: the objects found are excluded and the query repeated until it reports
	// fewer overlaps than it could. Every repeat finds at least one new object, so this ends.
	LocalVector<PS2DT::ShapeResult> candidates;
	PS2DT::ShapeResult batch[CAST_CANDIDATE_BATCH];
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
	PS2DT::ShapeParameters single = p_parameters;
	for (const PS2DT::ShapeResult &candidate : candidates) {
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

	const PS2DT::ShapeResult &candidate = candidates[hit];

	// The cast against that object alone, with its stop narrowed to CAST_STOP_PRECISION. The contact is looked up where
	// the first cast reached the object: the refined unsafe stop overlaps it far less deeply, and rest_info finds no
	// contact more often there, which gives the fallback point and normal below instead of the surface's.
	PS2DT::ShapeParameters alone = single;
	alone.exclude.erase(candidate.rid);
	const real_t contact_unsafe = hit_unsafe;
	Vector2 destination;
	refine_stop(p_state, alone, hit_safe, hit_unsafe, destination);

	Dictionary result;
	result["destination"] = destination;
	result["shape"] = candidate.shape;
	result["rid"] = candidate.rid;
	result["collider_id"] = candidate.collider_id;
	// Always there, null without an object, as in the dictionaries of Godot's own queries.
	result["collider"] = ObjectDB::get_instance(candidate.collider_id);

	// The contact with that object alone, where the cast reaches it.
	PS2DT::ShapeParameters touching = alone;
	touching.transform.columns[2] += p_parameters.motion * contact_unsafe;
	touching.motion = Vector2();

	PS2DT::ShapeRestInfo rest_info;
	if (p_state.rest_info(touching, &rest_info) && rest_info.rid == candidate.rid) {
		result["point"] = rest_info.point;
		result["normal"] = rest_info.normal;
		result["shape"] = rest_info.shape;
	} else {
		// Within the query margin, but not touching: the point is the shape's origin at the unsafe fraction (the first
		// overlap), not at the safe stop the destination uses, and the normal faces back along the motion.
		result["point"] = touching.transform.get_origin();
		result["normal"] = -p_parameters.motion.normalized();
	}

	return result;
}

} // namespace

void JoltPhysicsDirectSpaceState2D::_bind_methods() {
	ClassDB::bind_method(D_METHOD("cast_shape", "parameters"), &JoltPhysicsDirectSpaceState2D::cast_shape);
	ClassDB::bind_method(D_METHOD("cast_shape_all", "parameters", "max_results"), &JoltPhysicsDirectSpaceState2D::cast_shape_all, DEFVAL(32));
}

Dictionary JoltPhysicsDirectSpaceState2D::cast_shape(const Ref<PhysicsShapeQueryParameters2D> &p_parameters) {
	ERR_FAIL_COND_V(p_parameters.is_null(), Dictionary());

	return cast_nearest(*this, p_parameters->get_parameters());
}

TypedArray<Dictionary> JoltPhysicsDirectSpaceState2D::cast_shape_all(const Ref<PhysicsShapeQueryParameters2D> &p_parameters, int p_max_results) {
	ERR_FAIL_COND_V(p_parameters.is_null(), TypedArray<Dictionary>());

	TypedArray<Dictionary> hits;

	PS2DT::ShapeParameters parameters = p_parameters->get_parameters();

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
