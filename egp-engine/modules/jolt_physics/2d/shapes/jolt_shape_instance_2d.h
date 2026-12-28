/**************************************************************************/
/*  jolt_shape_instance_2d.h                                              */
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

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Collision/Shape/Shape.h>

class JoltShapedObject2D;
class JoltShape2D;

// Contract (PLAN-B WP1, owned by WP2 after WP1's first commit). One shape attached to a body or area: the shape, its
// transform (rotation and origin; the rest of the 2x2, scale and skew, is kept apart in `linear`), whether it is
// disabled, and its one-way collision settings (PLAN-B 5.5). Its Jolt shape is wrapped so that sub-shape user data is
// the instance id, which `JoltShapedObject2D::find_shape_index` maps back to the Godot shape index.
class JoltShapeInstance2D {
	// RAII owner registration, as in JoltShapeInstance3D.
	struct ShapeReference {
		JoltShapedObject2D *parent = nullptr;
		JoltShape2D *shape = nullptr;

		ShapeReference() = default;
		ShapeReference(JoltShapedObject2D *p_parent, JoltShape2D *p_shape);
		ShapeReference(const ShapeReference &p_other) = delete;
		ShapeReference(ShapeReference &&p_other);
		~ShapeReference();

		ShapeReference &operator=(const ShapeReference &p_other) = delete;
		ShapeReference &operator=(ShapeReference &&p_other);

		JoltShape2D *operator*() const { return shape; }
		JoltShape2D *operator->() const { return shape; }
		operator JoltShape2D *() const { return shape; }
	};

	inline static uint32_t next_id = 1;

	Transform2D transform;
	Transform2D linear;
	// Godot's broad-phase rect for this shape (GodotCollisionObject2D::Shape::aabb_cache), in pixels; the owner updates it.
	Rect2 godot_aabb;
	// Its item in the space's Godot broad phase (GodotCollisionObject2D::Shape::bpid); 0 when it has none.
	uint32_t broad_phase_id = 0;
	ShapeReference shape;
	JPH::ShapeRefC jolt_ref;
	Vector2 one_way_direction = Vector2(0, 1);
	real_t one_way_margin = real_t(0.0);
	uint32_t id = next_id++;
	bool disabled = false;
	bool one_way = false;

public:
	JoltShapeInstance2D() = default;
	JoltShapeInstance2D(JoltShapedObject2D *p_parent, JoltShape2D *p_shape, const Transform2D &p_transform = Transform2D(), const Transform2D &p_linear = Transform2D(), bool p_disabled = false);

	uint32_t get_id() const { return id; }

	JoltShape2D *get_shape() const { return shape; }

	const JPH::Shape *get_jolt_ref() const { return jolt_ref; }

	// Rotation and origin only; `get_transform_scaled` is what Godot passed in, skew included.
	const Transform2D &get_transform_unscaled() const { return transform; }
	Transform2D get_transform_scaled() const { return transform * linear; }
	void set_transform(const Transform2D &p_transform) { transform = p_transform; }

	// The 2x2 part after the rotation: scale and skew. get_scale() is Godot's Transform2D::get_scale() of it.
	const Transform2D &get_linear() const { return linear; }
	void set_linear(const Transform2D &p_linear) { linear = p_linear; }
	Vector2 get_scale() const { return linear.get_scale(); }

	const Rect2 &get_godot_aabb() const { return godot_aabb; }
	void set_godot_aabb(const Rect2 &p_aabb) { godot_aabb = p_aabb; }
	uint32_t get_broad_phase_id() const { return broad_phase_id; }
	void set_broad_phase_id(uint32_t p_id) { broad_phase_id = p_id; }

	// Bounds in the owner's local space, in pixels.
	Rect2 get_rect() const;

	bool is_built() const { return jolt_ref != nullptr; }

	bool is_enabled() const { return !disabled; }
	bool is_disabled() const { return disabled; }

	void enable() { disabled = false; }
	void disable() { disabled = true; }

	// One-way collision: the direction is in the shape's local frame (Godot rotates it by the shape transform).
	bool is_one_way() const { return one_way; }
	real_t get_one_way_margin() const { return one_way_margin; }
	const Vector2 &get_one_way_direction() const { return one_way_direction; }
	void set_one_way(bool p_enabled, real_t p_margin, const Vector2 &p_direction);

	bool try_build();
};
