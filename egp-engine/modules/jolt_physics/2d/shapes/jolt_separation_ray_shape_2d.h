/**************************************************************************/
/*  jolt_separation_ray_shape_2d.h                                        */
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

// SeparationRayShape2D: JoltCustomRayShape2D from the origin to (0, length). It is massless and bypasses one-way
// collision, as in Godot.
class JoltSeparationRayShape2D final : public JoltShape2D {
	real_t length = real_t(0.0);
	bool slide_on_slope = false;

	virtual JPH::ShapeRefC _build() const override;
	virtual JPH::ShapeRefC _build_linear(const JPH::Shape *p_built, const Transform2D &p_linear) const override;

	// The ray along +Y, `p_length` metres long.
	JPH::ShapeRefC _build_ray(float p_length) const;

public:
	virtual PS2DE::ShapeType get_type() const override { return PS2DE::SHAPE_SEPARATION_RAY; }
	virtual bool is_convex() const override { return true; }

	virtual bool allows_one_way_collision() const override { return false; }

	// {length, slide_on_slope}.
	virtual Variant get_data() const override;
	virtual void set_data(const Variant &p_data) override;

	virtual Rect2 get_rect() const override;

	virtual real_t get_moment_of_inertia(real_t, const Size2 &) const override { return real_t(0.0); }
};
