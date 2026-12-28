/**************************************************************************/
/*  jolt_convex_polygon_shape_2d.h                                        */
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

// ConvexPolygonShape2D: a Jolt convex hull of the points at z = ±half depth (PLAN-B 5.1). Godot's legacy data form,
// a real array of (x, y, normal x, normal y) per point, is accepted as well; only the points are kept.
class JoltConvexPolygonShape2D final : public JoltShape2D {
	Vector<Vector2> points;

	virtual JPH::ShapeRefC _build() const override;
	virtual JPH::ShapeRefC _build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const override;

public:
	virtual PS2DE::ShapeType get_type() const override { return PS2DE::SHAPE_CONVEX_POLYGON; }
	virtual bool is_convex() const override { return true; }

	virtual Variant get_data() const override { return points; }
	virtual void set_data(const Variant &p_data) override;

	virtual Rect2 get_rect() const override;

	virtual real_t get_moment_of_inertia(real_t p_mass, const Size2 &p_scale) const override;
};
