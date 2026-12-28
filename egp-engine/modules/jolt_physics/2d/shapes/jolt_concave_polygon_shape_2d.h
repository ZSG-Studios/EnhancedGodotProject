/**************************************************************************/
/*  jolt_concave_polygon_shape_2d.h                                       */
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

// ConcavePolygonShape2D: a Jolt mesh in which every segment is a quad from z = -half depth to +half depth, emitted in
// both windings so it collides from both sides (PLAN-B 5.1). Like any Jolt mesh it collides only with convex shapes;
// Godot 2D never collides two concave shapes either.
class JoltConcavePolygonShape2D final : public JoltShape2D {
	// Pairs of points, one pair per segment, exactly as set.
	Vector<Vector2> segments;

	virtual JPH::ShapeRefC _build() const override;
	virtual JPH::ShapeRefC _build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const override;

	// The mesh of the segments mapped by `p_linear`.
	JPH::ShapeRefC _build_mesh(const Transform2D &p_linear) const;

public:
	virtual PS2DE::ShapeType get_type() const override { return PS2DE::SHAPE_CONCAVE_POLYGON; }
	virtual bool is_convex() const override { return false; }

	virtual Variant get_data() const override { return segments; }
	virtual void set_data(const Variant &p_data) override;

	virtual Rect2 get_rect() const override;

	// GodotConcavePolygonShape2D has no inertia of its own.
	virtual real_t get_moment_of_inertia(real_t, const Size2 &) const override { return real_t(0.0); }
};
