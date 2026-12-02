#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

class LiteNetTransportBridge : public Node {
	GDCLASS(LiteNetTransportBridge, Node);

	Callable transport;

	Variant invoke(const StringName &p_operation, const Array &p_args = Array()) const {
		return transport.is_valid() ? transport.call(p_operation, p_args) : Variant();
	}

	Error invoke_error(const StringName &p_operation, const Array &p_args) const {
		return is_bound() ? (Error)(int64_t)invoke(p_operation, p_args) : ERR_UNCONFIGURED;
	}

protected:
	static void _bind_methods() {
		ClassDB::bind_method(D_METHOD("bind_transport", "dispatch"), &LiteNetTransportBridge::bind_transport);
		ClassDB::bind_method(D_METHOD("is_bound"), &LiteNetTransportBridge::is_bound);
		ClassDB::bind_method(D_METHOD("create_server", "port", "max_clients", "connection_key", "channels", "loopback_only"),
				&LiteNetTransportBridge::create_server, DEFVAL(32), DEFVAL("GodotLiteNet"), DEFVAL(4), DEFVAL(false));
		ClassDB::bind_method(D_METHOD("create_client", "address", "port", "connection_key", "channels"),
				&LiteNetTransportBridge::create_client, DEFVAL("GodotLiteNet"), DEFVAL(4));
		ClassDB::bind_method(D_METHOD("send", "data", "target", "channel", "transfer_mode"),
				&LiteNetTransportBridge::send, DEFVAL(0), DEFVAL(0));
		ClassDB::bind_method(D_METHOD("get_next_packet"), &LiteNetTransportBridge::get_next_packet);
		ClassDB::bind_method(D_METHOD("get_available_packet_count"), &LiteNetTransportBridge::get_available_packet_count);
		ClassDB::bind_method(D_METHOD("get_unique_id"), &LiteNetTransportBridge::get_unique_id);
		ClassDB::bind_method(D_METHOD("get_local_port"), &LiteNetTransportBridge::get_local_port);
		ClassDB::bind_method(D_METHOD("get_status"), &LiteNetTransportBridge::get_status);
		ClassDB::bind_method(D_METHOD("close"), &LiteNetTransportBridge::close);
		ADD_SIGNAL(MethodInfo("peer_connected", PropertyInfo(Variant::INT, "peer_id")));
		ADD_SIGNAL(MethodInfo("peer_disconnected", PropertyInfo(Variant::INT, "peer_id")));
	}

public:
	Error bind_transport(const Callable &p_dispatch) {
		if (!p_dispatch.is_valid()) {
			return ERR_INVALID_PARAMETER;
		}
		if (is_bound()) {
			return ERR_ALREADY_IN_USE;
		}
		transport = p_dispatch;
		return OK;
	}

	bool is_bound() const { return transport.is_valid(); }

	Error create_server(int p_port, int p_max_clients, const String &p_key, int p_channels, bool p_loopback_only) const {
		return invoke_error("create_server", Array::make(p_port, p_max_clients, p_key, p_channels, p_loopback_only));
	}

	Error create_client(const String &p_address, int p_port, const String &p_key, int p_channels) const {
		return invoke_error("create_client", Array::make(p_address, p_port, p_key, p_channels));
	}

	Error send(const PackedByteArray &p_data, int p_target, int p_channel, int p_mode) const {
		return invoke_error("send", Array::make(p_data, p_target, p_channel, p_mode));
	}

	Dictionary get_next_packet() const {
		return is_bound() ? (Dictionary)invoke("get_next_packet") : Dictionary();
	}

	int get_available_packet_count() const { return invoke("get_available_packet_count"); }
	int get_unique_id() const { return invoke("get_unique_id"); }
	int get_local_port() const { return invoke("get_local_port"); }
	int get_status() const { return invoke("get_status"); }
	void close() const { invoke("close"); }
};

static void initialize_litenet(ModuleInitializationLevel p_level) {
	if (p_level == MODULE_INITIALIZATION_LEVEL_SCENE) {
		GDREGISTER_CLASS(LiteNetTransportBridge);
	}
}

static void uninitialize_litenet(ModuleInitializationLevel p_level) {}

extern "C" GDExtensionBool GDE_EXPORT gde_litenet_init(GDExtensionInterfaceGetProcAddress p_get_proc_address,
		GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	GDExtensionBinding::InitObject init(p_get_proc_address, p_library, r_initialization);
	init.register_initializer(initialize_litenet);
	init.register_terminator(uninitialize_litenet);
	init.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
	return init.init();
}
