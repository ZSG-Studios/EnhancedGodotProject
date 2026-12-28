/**************************************************************************/
/*  register_types_2d.cpp                                                 */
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

#include "register_types_2d.h"

#include "jolt_physics_server_2d.h"
#include "jolt_project_settings_2d.h"
#include "objects/jolt_group_filter_2d.h"
#include "shapes/jolt_custom_concave_polygon_shape_2d.h"
#include "spaces/jolt_physics_direct_space_state_2d.h"

#include "core/config/project_settings.h"
#include "core/object/callable_mp.h"
#include "core/object/class_db.h"
#include "servers/physics_2d/physics_server_2d_manager.h"
#include "servers/physics_2d/physics_server_2d_wrap_mt.h"

#include <Jolt/Jolt.h>

#include <Jolt/Physics/Collision/CollisionDispatch.h>

namespace {

// The same name as the 3D server; PhysicsServer2DManager has no constant for it.
constexpr const char *JOLT_PHYSICS_2D_NAME = "Jolt Physics";

PhysicsServer2D *create_jolt_physics_server_2d() {
#ifdef THREADS_ENABLED
	const bool run_on_separate_thread = GLOBAL_GET("physics/2d/run_on_separate_thread");
#else
	const bool run_on_separate_thread = false;
#endif

	JoltPhysicsServer2D *physics_server = memnew(JoltPhysicsServer2D(run_on_separate_thread));

	return memnew(PhysicsServer2DWrapMT(physics_server, run_on_separate_thread));
}

void jolt_collide_never(const JPH::Shape *, const JPH::Shape *, JPH::Vec3Arg, JPH::Vec3Arg, JPH::Mat44Arg, JPH::Mat44Arg, const JPH::SubShapeIDCreator &, const JPH::SubShapeIDCreator &, const JPH::CollideShapeSettings &, JPH::CollideShapeCollector &, const JPH::ShapeFilter &) {
}

void jolt_cast_never(const JPH::ShapeCast &, const JPH::ShapeCastSettings &, const JPH::Shape *, JPH::Vec3Arg, const JPH::ShapeFilter &, JPH::Mat44Arg, const JPH::SubShapeIDCreator &, const JPH::SubShapeIDCreator &, JPH::CastShapeCollector &) {
}

// Godot never collides two world boundaries, nor two concave shapes (GodotCollisionSolver2D::solve). Jolt has no
// collide or cast function for a mesh or a plane against a mesh or a plane, and asserts on them in debug builds; in
// release builds it reports nothing. Registering "no contact" for exactly these pairs gives Godot's result while the
// other shapes of the same bodies still collide. A 2D concave polygon is a JoltCustomConcavePolygonShape2D over its
// mesh, which collides with a world boundary as Godot does, and is registered here too. Neither is swept by a cast, as
// Godot's cast_motion does not sweep a concave shape. The dispatch table is process-wide and this only replaces Jolt's
// asserting placeholders for bare meshes and planes, so the 3D server's results do not change.
void jolt_register_non_convex_pairs() {
	static constexpr JPH::EShapeSubType non_convex_sub_types[] = { JPH::EShapeSubType::Mesh, JPH::EShapeSubType::Plane };

	for (const JPH::EShapeSubType sub_type1 : non_convex_sub_types) {
		for (const JPH::EShapeSubType sub_type2 : non_convex_sub_types) {
			JPH::CollisionDispatch::sRegisterCollideShape(sub_type1, sub_type2, jolt_collide_never);
			JPH::CollisionDispatch::sRegisterCastShape(sub_type1, sub_type2, jolt_cast_never);
		}
	}

	JoltCustomConcavePolygonShape2D::register_type();
}

} // namespace

void jolt_physics_2d_initialize() {
	jolt_register_non_convex_pairs();

	JoltGroupFilter2D::instance = new JoltGroupFilter2D();
	JoltGroupFilter2D::instance->SetEmbedded();

	PhysicsServer2DManager::get_singleton()->register_server(JOLT_PHYSICS_2D_NAME, callable_mp_static(&create_jolt_physics_server_2d));
	// EGP has no GodotPhysics2D: Jolt is what "DEFAULT" means. Priority 1 wins over any GDExtension server at 0.
	PhysicsServer2DManager::get_singleton()->set_default_server(JOLT_PHYSICS_2D_NAME, 1);
	JoltProjectSettings2D::register_settings();

	// Exposed for the class reference and the C# glue of the EGP extras (PLAN-B 6.9). Scripts get the server through
	// the Engine singleton "JoltPhysicsServer2D" and the space state through PhysicsServer2D.space_get_direct_state.
	GDREGISTER_ABSTRACT_CLASS(JoltPhysicsServer2D);
	GDREGISTER_ABSTRACT_CLASS(JoltPhysicsDirectSpaceState2D);
}

void jolt_physics_2d_uninitialize() {
	if (JoltGroupFilter2D::instance != nullptr) {
		delete JoltGroupFilter2D::instance;
		JoltGroupFilter2D::instance = nullptr;
	}
}
