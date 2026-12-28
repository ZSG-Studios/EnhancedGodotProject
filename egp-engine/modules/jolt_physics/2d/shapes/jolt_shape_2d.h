/**************************************************************************/
/*  jolt_shape_2d.h                                                       */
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

#include "core/math/rect2.h"
#include "core/math/transform_2d.h"
#include "core/os/mutex.h"
#include "core/templates/hash_map.h"
#include "core/templates/rid.h"
#include "core/variant/variant.h"
#include "servers/physics_2d/physics_server_2d_enums.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Collision/Shape/Shape.h>

class JoltShapedObject2D;

// Contract (PLAN-B WP1, owned by WP2 after WP1's first commit). Base of every 2D shape. A shape keeps its Godot data
// in pixels and builds a Jolt shape in metres: a prism symmetric about z = 0 with half depth
// `physics/jolt_physics_2d/collisions/shape_half_depth` (spheres and capsules for circles and capsules, PLAN-B D6).
class JoltShape2D {
protected:
	HashMap<JoltShapedObject2D *, int> ref_counts_by_owner;
	// The built shape is a cache of the data, so building it is a const operation (shape_collide takes const shapes).
	mutable Mutex jolt_ref_mutex;
	RID rid;
	mutable JPH::ShapeRefC jolt_ref;
	real_t custom_solver_bias = real_t(0.0);

	// Builds the Jolt shape from the current data, or returns nullptr when the data cannot form a shape.
	virtual JPH::ShapeRefC _build() const = 0;

	// Builds the shape with the 2D linear map `p_linear` applied in its own space, as Godot applies the shape's transform,
	// starting from `p_built` (what _build returned). `p_linear` comes from try_build_with_basis, which has taken the
	// rotation out of it, so it is a scale (see _is_scale) or a scale with a skew. Returns nullptr when it fails.
	virtual JPH::ShapeRefC _build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const = 0;

	// True when `p_linear`, as _build_linear gets it, is a scale without a skew.
	static bool _is_scale(const Transform2D &p_linear);

	// A convex prism over 2D points in pixels mapped by `p_linear`, with sharp corners;
	// nullptr when the points do not span an area. `p_kind` names the shape in errors.
	JPH::ShapeRefC _build_prism_hull(const Vector<Vector2> &p_points, const Transform2D &p_linear, const char *p_kind) const;

	// A circle or capsule (`p_half_height` is the half height of its straight part, 0 for a circle) mapped by `p_linear`;
	// lengths in metres.
	JPH::ShapeRefC _build_round(float p_radius, float p_half_height, const Transform2D &p_linear, const char *p_kind) const;

	String _owners_to_string() const;

	// Half depth of every prism in metres (PLAN-B D6).
	static float _get_half_depth();

public:
	JoltShape2D() = default;
	// A shape owns its built Jolt shape and its owner counts; copying would share both.
	JoltShape2D(const JoltShape2D &) = delete;
	JoltShape2D &operator=(const JoltShape2D &) = delete;

	virtual ~JoltShape2D() = 0;

	// Creates the shape class for a Godot shape type. Implemented in jolt_shape_factory_2d.cpp (WP2).
	static JoltShape2D *create(PS2DE::ShapeType p_type);

	RID get_rid() const { return rid; }
	void set_rid(const RID &p_rid) { rid = p_rid; }

	void add_owner(JoltShapedObject2D *p_owner);
	void remove_owner(JoltShapedObject2D *p_owner);
	void remove_self();

	virtual PS2DE::ShapeType get_type() const = 0;
	virtual bool is_convex() const = 0;

	// False for shapes that bypass one-way checks (GodotShape2D::allows_one_way_collision: the separation ray).
	virtual bool allows_one_way_collision() const { return true; }

	virtual Variant get_data() const = 0;
	virtual void set_data(const Variant &p_data) = 0;

	// Local bounds in pixels, before the instance transform: GodotShape2D::get_aabb() for every shape type.
	virtual Rect2 get_rect() const = 0;

	// Godot's bounds of the shape under `p_xform` (body transform * shape transform), in pixels: the local bounds mapped
	// as GodotCollisionObject2D::_update_shapes maps them for the broad phase, before it grows them. Unlike Jolt's world
	// bounds, they have no convex radius.
	Rect2 get_godot_aabb(const Transform2D &p_xform) const { return p_xform.xform(get_rect()); }

	// The area that splits a body's mass between its shapes, in square pixels. Godot 2D uses the area of the shape's
	// bounding rectangle (GodotBody2D::update_mass_properties), not its exact area, so this does too. The moment of
	// inertia about the shape origin is in kg·px², with Godot's 2D formulas (GodotShape2D::get_moment_of_inertia), PLAN-B D7.
	virtual real_t get_area() const { return get_rect().get_area(); }
	virtual real_t get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const = 0;

	// Stored and returned; Jolt has no per-shape solver bias (PLAN-B 5.1), so a non-zero value warns once.
	real_t get_custom_solver_bias() const { return custom_solver_bias; }
	void set_custom_solver_bias(real_t p_bias);

	JPH::ShapeRefC try_build() const;

	// The shape under the 2x2 part `p_basis` of its transform, rotation, scale and skew alike: Godot projects every
	// shape through its full transform. The rotation is taken out into `r_rotation`, for the caller to apply with the
	// origin, and the rest is applied here. Returns nullptr when the shape cannot be built.
	JPH::ShapeRefC try_build_with_basis(const Transform2D &p_basis, real_t &r_rotation) const;

	// Drops the built shape after a data change and tells every owner to rebuild.
	void destroy();

	const JPH::Shape *get_jolt_ref() const { return jolt_ref; }

	// Wrappers, all in metres. Scale is (sx, sy, 1); the transform is the rotation about Z plus the origin.
	static JPH::ShapeRefC with_scale(const JPH::Shape *p_shape, const Vector2 &p_scale);
	static JPH::ShapeRefC with_transform(const JPH::Shape *p_shape, const Transform2D &p_transform_unscaled);
	static JPH::ShapeRefC with_center_of_mass(const JPH::Shape *p_shape, const Vector2 &p_center_of_mass);
	static JPH::ShapeRefC with_instance_overrides(const JPH::Shape *p_shape, uint64_t p_user_data);
};
