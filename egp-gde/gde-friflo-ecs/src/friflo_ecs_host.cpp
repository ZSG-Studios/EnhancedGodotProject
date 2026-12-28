#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/classes/scene_tree.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>
#include <godot_cpp/variant/callable.hpp>

using namespace godot;

class FrifloEcsHost : public Node {
	GDCLASS(FrifloEcsHost, Node);

	Callable runtime_tick;
	bool enabled = true;
	bool exiting_tree = false;
	bool dispatching = false;
	int tick_divisor = 1;
	int pending_steps = 0;
	double pending_delta = 0.0;
	int64_t tick_count = 0;

	void clear_pending_steps() {
		pending_steps = 0;
		pending_delta = 0.0;
	}

	void update_physics_processing() {
		set_physics_process(enabled && !runtime_tick.is_null() && is_inside_tree() && !exiting_tree);
	}

	void route_physics_tick() {
		if (!enabled || exiting_tree || dispatching || runtime_tick.is_null() || !is_inside_tree())
			return;
		if (!runtime_tick.is_valid()) {
			detach_runtime();
			return;
		}
		if (get_tree()->is_paused()) {
			clear_pending_steps();
			return;
		}

		pending_delta += get_physics_process_delta_time();
		if (++pending_steps < tick_divisor)
			return;

		const double delta = pending_delta;
		const int64_t tick = ++tick_count;
		clear_pending_steps();

		// Keep the current callable alive if it detaches itself while running.
		const Callable callback = runtime_tick;
		dispatching = true;
		callback.call(delta, tick);
		emit_signal("physics_tick", delta, tick);
		dispatching = false;
	}

protected:
	static void _bind_methods() {
		ClassDB::bind_method(D_METHOD("attach_runtime", "tick_callback"), &FrifloEcsHost::attach_runtime);
		ClassDB::bind_method(D_METHOD("detach_runtime"), &FrifloEcsHost::detach_runtime);
		ClassDB::bind_method(D_METHOD("is_runtime_attached"), &FrifloEcsHost::is_runtime_attached);
		ClassDB::bind_method(D_METHOD("get_tick_count"), &FrifloEcsHost::get_tick_count);
		ClassDB::bind_method(D_METHOD("set_enabled", "enabled"), &FrifloEcsHost::set_enabled);
		ClassDB::bind_method(D_METHOD("is_enabled"), &FrifloEcsHost::is_enabled);
		ClassDB::bind_method(D_METHOD("set_tick_divisor", "tick_divisor"), &FrifloEcsHost::set_tick_divisor);
		ClassDB::bind_method(D_METHOD("get_tick_divisor"), &FrifloEcsHost::get_tick_divisor);

		ADD_PROPERTY(PropertyInfo(Variant::BOOL, "enabled"), "set_enabled", "is_enabled");
		ADD_PROPERTY(PropertyInfo(Variant::INT, "tick_divisor", PROPERTY_HINT_RANGE, "1,60,1,or_greater"),
				"set_tick_divisor", "get_tick_divisor");
		ADD_SIGNAL(MethodInfo("runtime_attached"));
		ADD_SIGNAL(MethodInfo("runtime_detached"));
		ADD_SIGNAL(MethodInfo("physics_tick", PropertyInfo(Variant::FLOAT, "delta"), PropertyInfo(Variant::INT, "tick_index")));
	}

	void _notification(int p_what) {
		switch (p_what) {
			case NOTIFICATION_ENTER_TREE:
				update_physics_processing();
				break;
			case NOTIFICATION_PAUSED:
			case NOTIFICATION_UNPAUSED:
				clear_pending_steps();
				break;
			case NOTIFICATION_PHYSICS_PROCESS:
				route_physics_tick();
				break;
			case NOTIFICATION_EXIT_TREE:
				exiting_tree = true;
				detach_runtime();
				update_physics_processing();
				exiting_tree = false;
				break;
		}
	}

public:
	bool attach_runtime(const Callable &p_tick_callback) {
		if (exiting_tree || runtime_tick.is_valid() || !p_tick_callback.is_valid())
			return false;

		if (!runtime_tick.is_null()) {
			detach_runtime();
			if (!runtime_tick.is_null())
				return false;
		}

		runtime_tick = p_tick_callback;
		tick_count = 0;
		clear_pending_steps();
		update_physics_processing();
		emit_signal("runtime_attached");
		return true;
	}

	bool detach_runtime() {
		if (runtime_tick.is_null())
			return false;
		runtime_tick = Callable();
		clear_pending_steps();
		update_physics_processing();
		emit_signal("runtime_detached");
		return true;
	}

	bool is_runtime_attached() const { return runtime_tick.is_valid(); }
	int64_t get_tick_count() const { return tick_count; }
	bool is_enabled() const { return enabled; }
	int get_tick_divisor() const { return tick_divisor; }

	void set_enabled(bool p_enabled) {
		if (enabled == p_enabled)
			return;
		enabled = p_enabled;
		clear_pending_steps();
		update_physics_processing();
	}

	void set_tick_divisor(int p_divisor) {
		const int divisor = p_divisor < 1 ? 1 : p_divisor;
		if (tick_divisor == divisor)
			return;
		tick_divisor = divisor;
		clear_pending_steps();
	}
};

static void initialize_friflo_ecs(ModuleInitializationLevel p_level) {
	if (p_level == MODULE_INITIALIZATION_LEVEL_SCENE)
		GDREGISTER_CLASS(FrifloEcsHost);
}

static void uninitialize_friflo_ecs(ModuleInitializationLevel) {}

extern "C" GDExtensionBool GDE_EXPORT gde_friflo_ecs_init(GDExtensionInterfaceGetProcAddress p_get_proc_address,
		GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	GDExtensionBinding::InitObject init(p_get_proc_address, p_library, r_initialization);
	init.register_initializer(initialize_friflo_ecs);
	init.register_terminator(uninitialize_friflo_ecs);
	init.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
	return init.init();
}
