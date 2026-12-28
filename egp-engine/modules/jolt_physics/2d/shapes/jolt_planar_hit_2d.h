/**************************************************************************/
/*  jolt_planar_hit_2d.h                                                  */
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

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Collision/CollideShape.h>
#include <Jolt/Physics/Collision/Shape/Shape.h>

// Every 2D shape is a 3D shape symmetric about z = 0: rectangles, polygons and segments are prisms ±shape_half_depth
// thick, circles are spheres and capsules are capsules, which reach ±radius. When two shapes overlap in the plane by
// more than they overlap along Z (the prism depth, or about a radius for a circle or capsule), Jolt's penetration
// search resolves the overlap along Z and the contact has no depth in the plane. This puts such a hit back in the XY
// plane, for shape_collide and for the 2D solver.
class JoltPlanarHit2D {
public:
	// A hit whose normalized penetration axis has a Z part of at most this is in the plane (a zero axis too): make_planar
	// only sets that Z part to 0. A caller may skip make_planar for such a hit by the same test.
	static constexpr float MAX_AXIS_Z = 1.0e-3f;

	// The leaves are the shapes the hit's sub-shape IDs resolve to, each with the rest of its sub-shape ID (the triangle
	// of a mesh), its centre-of-mass transform and its scale. A hit whose axis is in the plane, or nearly (its Z part then
	// set to 0), is kept as it is. Any other is searched again in the plane when both leaves are convex shapes other than
	// a separation ray, or one is a mesh triangle: then the axis, depth, contact points and both faces are replaced, in
	// Jolt units. Returns false when the outlines do not overlap in the plane: the hit is no contact and must be dropped.
	static bool make_planar(const JPH::Shape &p_leaf1, const JPH::SubShapeID &p_leaf_sub_shape_id1, JPH::Mat44Arg p_com_transform1, JPH::Vec3Arg p_scale1, const JPH::Shape &p_leaf2, const JPH::SubShapeID &p_leaf_sub_shape_id2, JPH::Mat44Arg p_com_transform2, JPH::Vec3Arg p_scale2, JPH::CollideShapeResult &r_hit);
};
