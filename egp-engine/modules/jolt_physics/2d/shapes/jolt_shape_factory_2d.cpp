/**************************************************************************/
/*  jolt_shape_factory_2d.cpp                                             */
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

#include "jolt_shape_2d.h"

#include "jolt_capsule_shape_2d.h"
#include "jolt_circle_shape_2d.h"
#include "jolt_concave_polygon_shape_2d.h"
#include "jolt_convex_polygon_shape_2d.h"
#include "jolt_rectangle_shape_2d.h"
#include "jolt_segment_shape_2d.h"
#include "jolt_separation_ray_shape_2d.h"
#include "jolt_world_boundary_shape_2d.h"

JoltShape2D *JoltShape2D::create(PS2DE::ShapeType p_type) {
	switch (p_type) {
		case PS2DE::SHAPE_WORLD_BOUNDARY:
			return memnew(JoltWorldBoundaryShape2D);
		case PS2DE::SHAPE_SEPARATION_RAY:
			return memnew(JoltSeparationRayShape2D);
		case PS2DE::SHAPE_SEGMENT:
			return memnew(JoltSegmentShape2D);
		case PS2DE::SHAPE_CIRCLE:
			return memnew(JoltCircleShape2D);
		case PS2DE::SHAPE_RECTANGLE:
			return memnew(JoltRectangleShape2D);
		case PS2DE::SHAPE_CAPSULE:
			return memnew(JoltCapsuleShape2D);
		case PS2DE::SHAPE_CONVEX_POLYGON:
			return memnew(JoltConvexPolygonShape2D);
		case PS2DE::SHAPE_CONCAVE_POLYGON:
			return memnew(JoltConcavePolygonShape2D);
		case PS2DE::SHAPE_CUSTOM:
			break;
	}

	ERR_FAIL_V_MSG(nullptr, vformat("Shape type %d is not supported by Jolt Physics 2D.", static_cast<int>(p_type)));
}
