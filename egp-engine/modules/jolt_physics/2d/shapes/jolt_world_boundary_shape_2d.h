/**************************************************************************/
/*  jolt_world_boundary_shape_2d.h                                        */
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

#include "jolt_shape_2d.h"

// WorldBoundaryShape2D: a Jolt plane through the 2D line, solid on the side opposite the normal. Its half extent is
// `physics/jolt_physics_2d/limits/world_boundary_shape_size` / 2, as in 3D (PLAN-B 5.1).
class JoltWorldBoundaryShape2D final : public JoltShape2D {
	Vector2 normal;
	real_t distance = real_t(0.0);

	virtual JPH::ShapeRefC _build() const override;
	virtual JPH::ShapeRefC _build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const override;

	// The plane of the line mapped by `p_linear`, as GodotCollisionSolver2D::solve_static_world_boundary maps it.
	JPH::ShapeRefC _build_plane(const Transform2D &p_linear) const;

public:
	virtual PS2DE::ShapeType get_type() const override { return PS2DE::SHAPE_WORLD_BOUNDARY; }
	virtual bool is_convex() const override { return false; }

	// [normal, d]: the boundary is the line through normal * d across the normal, as in Godot; for a unit normal, the
	// points p with normal · p = d.
	virtual Variant get_data() const override;
	virtual void set_data(const Variant &p_data) override;

	// GodotWorldBoundaryShape2D's bounds: ±1e15 px on both axes.
	virtual Rect2 get_rect() const override;

	virtual real_t get_moment_of_inertia(real_t, const Size2 &) const override { return real_t(0.0); }
};
