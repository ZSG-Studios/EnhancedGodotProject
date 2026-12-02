#ifndef GDE_GPUI_VIEW_H_
#define GDE_GPUI_VIEW_H_

#include "gpui_host.h"

#include <godot_cpp/classes/control.hpp>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/string.hpp>

namespace godot {

class Window;

// Godot Control that embeds a native GPUI window as a child of the Godot
// window (Win32 WS_CHILD + Direct2D/DirectWrite on Windows; ERR_UNAVAILABLE
// seam on Linux/macOS).
//
// Bound API (GDScript / C#):
//   - Error open(String title = "GPUI")
//   - void close()
//   - void notify()
//   - bool is_open()
//   - signal gpui_ready()   (Node already owns signal "ready")
//
// C++-only API:
//   - void set_view(GpuiViewAdapter *adapter)
//   - GpuiViewAdapter *get_view() const
class GpuiView : public Control {
	GDCLASS(GpuiView, Control)

public:
	GpuiView();
	~GpuiView() override;

	Error open(const String &p_title = String("GPUI"));
	void close();
	void notify();
	bool is_open() const;

	// C++-side adapter (not bound to Godot ClassDB). Passing nullptr falls back
	// to the built-in Hello World view.
	void set_view(GpuiViewAdapter *p_adapter);
	GpuiViewAdapter *get_view() const;

	void _process(double p_delta) override;

protected:
	static void _bind_methods();
	void _notification(int p_what);

private:
	Window *_resolve_native_window() const;
	void _connect_host_window();
	void _disconnect_host_window();
	void _on_host_window_changed();
	void _sync_child_bounds();
	gde_gpui::HostRect _compute_client_px_rect() const;

	gde_gpui::GpuiHostWindow host_;
	Window *connected_window_ = nullptr;
};

} // namespace godot

#endif // GDE_GPUI_VIEW_H_
