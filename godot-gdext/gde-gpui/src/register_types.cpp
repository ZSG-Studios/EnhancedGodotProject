#include "register_types.h"

#include "gpui_host.h"
#include "gpui_log.h"
#include "gpui_view.h"

#include <gdextension_interface.h>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>
#include <godot_cpp/variant/string.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

namespace {

void godot_gpui_log_sink(const char *data, int len) {
	if (!data || len <= 0) {
		return;
	}
	int trimmed = len;
	while (trimmed > 0 && (data[trimmed - 1] == '\n' || data[trimmed - 1] == '\r')) {
		trimmed--;
	}
	if (trimmed <= 0) {
		return;
	}
	UtilityFunctions::print(String("[gpui] ") + String::utf8(data, trimmed));
}

} // namespace

void initialize_gpui_module(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}
	gde_gpui::set_log_sink(&godot_gpui_log_sink);
	GDREGISTER_CLASS(GpuiView);
}

void uninitialize_gpui_module(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}
	gde_gpui::GpuiHostWindow::shutdown_shared_app();
	gde_gpui::set_log_sink(nullptr);
}

extern "C" {

GDExtensionBool GDE_EXPORT gde_gpui_init(
		GDExtensionInterfaceGetProcAddress p_get_proc_address,
		GDExtensionClassLibraryPtr p_library,
		GDExtensionInitialization *r_initialization) {
	godot::GDExtensionBinding::InitObject init_obj(
			p_get_proc_address, p_library, r_initialization);

	init_obj.register_initializer(initialize_gpui_module);
	init_obj.register_terminator(uninitialize_gpui_module);
	init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);

	return init_obj.init();
}

}
