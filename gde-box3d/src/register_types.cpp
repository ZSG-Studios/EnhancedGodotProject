#include "register_types.h"
#include "bodies/box3d_direct_body_state_3d.h"
#include "box3d_physics_server_3d.h"
#include "box3d_project_settings.h"
#include "native/box3d_native.gen.h"
#include "native/box3d_native_manual.h"
#include <gdextension_interface.h>
#include <godot_cpp/classes/physics_server3d_manager.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>

using namespace godot;

Box3DPhysicsServer3D *create_box3d_physics_server() {
	return memnew(Box3DPhysicsServer3D);
}

void initialize_gdextension_types(ModuleInitializationLevel p_level) {
	switch (p_level) {
		case MODULE_INITIALIZATION_LEVEL_SERVERS: {
			GDREGISTER_VIRTUAL_CLASS(Box3DDirectBodyState3D);
			GDREGISTER_VIRTUAL_CLASS(Box3DDirectSpaceState3D);
			GDREGISTER_ABSTRACT_CLASS(Box3DSpaceSnapshot);
			GDREGISTER_CLASS(Box3DPhysicsServer3D);

			// Direct access to the Box3D C API; see doc_classes/Box3DNative.xml
			GDREGISTER_CLASS(Box3DNative);
			GDREGISTER_CLASS(Box3DDynamicTree);
			GDREGISTER_CLASS(Box3DReplayPlayer);

			PhysicsServer3DManager::get_singleton()->register_server(
					"Box3D",
					callable_mp_static(&create_box3d_physics_server));
			// EGP has no built-in 3D physics server: a project left at DEFAULT uses Box3D when this addon is loaded.
			PhysicsServer3DManager::get_singleton()->set_default_server("Box3D", 0);
		} break;
		case MODULE_INITIALIZATION_LEVEL_SCENE: {
			Box3DProjectSettings::register_settings();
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
GDExtensionBool GDE_EXPORT gde_box3d_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
	init_obj.register_initializer(initialize_gdextension_types);
	init_obj.register_terminator(uninitialize_gdextension_types);
	init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SERVERS);

	return init_obj.init();
}
}
