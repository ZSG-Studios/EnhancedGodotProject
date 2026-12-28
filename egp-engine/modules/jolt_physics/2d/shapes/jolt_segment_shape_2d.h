/**************************************************************************/
/*  jolt_segment_shape_2d.h                                               */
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

// SegmentShape2D: the line from A to B with no thickness, extruded from z = -half depth to +half depth
// (JoltCustomSegmentShape2D), so contacts are where GodotSegmentShape2D reports them. PLAN-B 5.1 planned a mesh, but a
// convex shape collides with every shape type, as Godot's segment does (also segment vs segment and vs concave
// polygons), and can be cast in queries.
class JoltSegmentShape2D final : public JoltShape2D {
	Vector2 a;
	Vector2 b;

	virtual JPH::ShapeRefC _build() const override;
	virtual JPH::ShapeRefC _build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const override;

	// The segment from A and B mapped by `p_linear`.
	JPH::ShapeRefC _build_segment(const Transform2D &p_linear) const;

public:
	virtual PS2DE::ShapeType get_type() const override { return PS2DE::SHAPE_SEGMENT; }
	virtual bool is_convex() const override { return true; }

	const Vector2 &get_a() const { return a; }
	const Vector2 &get_b() const { return b; }

	// Godot packs the two points into a Rect2: position is A, size is B.
	virtual Variant get_data() const override { return Rect2(a, b); }
	virtual void set_data(const Variant &p_data) override;

	virtual Rect2 get_rect() const override;

	virtual real_t get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const override;
};
