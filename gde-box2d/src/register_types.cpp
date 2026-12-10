#include "register_types.h"
#include "bodies/box2d_direct_body_state_2d.h"
#include "box2d_physics_server_2d.h"
#include "box2d_project_settings.h"
#include "native/box2d_native.h"
#include <gdextension_interface.h>
#include <godot_cpp/classes/physics_server2d_manager.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>

using namespace godot;

Box2DPhysicsServer2D *create_box2d_physics_server() {
	return memnew(Box2DPhysicsServer2D);
}

void initialize_gdextension_types(ModuleInitializationLevel p_level) {
	switch (p_level) {
		case MODULE_INITIALIZATION_LEVEL_SERVERS: {
			GDREGISTER_VIRTUAL_CLASS(Box2DDirectBodyState2D);
			GDREGISTER_VIRTUAL_CLASS(Box2DDirectSpaceState2D);
			GDREGISTER_CLASS(Box2DPhysicsServer2D);

			PhysicsServer2DManager::get_singleton()->register_server(
					"Box2D",
					callable_mp_static(&create_box2d_physics_server));
			// EGP has no built-in 2D physics server: a project left at DEFAULT uses Box2D when this addon is loaded.
			PhysicsServer2DManager::get_singleton()->set_default_server("Box2D", 0);
		} break;
		case MODULE_INITIALIZATION_LEVEL_SCENE: {
			Box2DProjectSettings::register_settings();
			GDREGISTER_CLASS(Box2DNative);
			GDREGISTER_CLASS(Box2DNativeDynamicTree);
		} break;
		default:
			break;
	}
}

void uninitialize_gdextension_types(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}
}

extern "C" {
// Initialization
GDExtensionBool GDE_EXPORT gde_box2d_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
	init_obj.register_initializer(initialize_gdextension_types);
	init_obj.register_terminator(uninitialize_gdextension_types);
	init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);

	return init_obj.init();
}
}
