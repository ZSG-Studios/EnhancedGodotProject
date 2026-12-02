#ifndef GDE_GPUI_HOST_H_
#define GDE_GPUI_HOST_H_

#include <cstdint>

namespace gpui {
struct App;
struct ClickEvent;
struct Ctx;
struct El;
struct Window;
} // namespace gpui

namespace godot {

// C++-side view adapter base class (not bound to Godot ClassDB).
// C++ callers subclass this and pass an instance to GpuiView::set_view().
class GpuiViewAdapter {
public:
	virtual ~GpuiViewAdapter() = default;
	virtual gpui::El *Render(gpui::Ctx *cx) = 0;
	virtual void OnResize(float w, float h) {
		(void)w;
		(void)h;
	}
};

} // namespace godot

namespace gde_gpui {

enum class HostError : int {
	Ok = 0,
	AlreadyOpen,
	Unavailable,
	InvalidParent,
	InitFailed,
	WindowCreateFailed,
	ReparentFailed,
};

struct HostRect {
	int x = 0;
	int y = 0;
	int w = 0;
	int h = 0;
};

// Pure GPUI + native child-window embedding bridge (no godot-cpp dependency).
// Manages the lazy process-wide gpui::App singleton and one embedded child
// gpui::Window per instance.
class GpuiHostWindow {
public:
	GpuiHostWindow();
	~GpuiHostWindow();

	GpuiHostWindow(const GpuiHostWindow &) = delete;
	GpuiHostWindow &operator=(const GpuiHostWindow &) = delete;

	// Opens a GPUI window and embeds it as a child of native_parent_handle.
	// On Windows, native_parent_handle is the Godot HWND cast to uint64_t.
	// On Linux/macOS, returns HostError::Unavailable (embedding seam).
	HostError open(const char *title_utf8, uint64_t native_parent_handle,
			HostRect client_px_rect, bool visible);
	void close();
	bool is_open() const;

	void set_adapter(godot::GpuiViewAdapter *adapter);
	godot::GpuiViewAdapter *get_adapter() const;

	void notify();
	void set_bounds(HostRect client_px_rect, bool visible);
	void set_visible(bool visible);

	// Returns the embedded native handle (HWND as uint64_t on Windows, 0 otherwise).
	uint64_t native_handle() const;
	gpui::Window *gpui_window() const;
	void dip_size(float *out_w, float *out_h) const;

	// Shared process-wide gpui::App access and non-blocking event-loop pump.
	static gpui::App *shared_app();
	static bool pump();
	static void shutdown_shared_app();

private:
	struct Impl;
	Impl *impl_ = nullptr;
};

// Builds the built-in "Hello World" fallback view used when no GpuiViewAdapter
// is attached (from gpui-kit-cpp examples/hello_world.cpp: Div / TextEl /
// ButtonEl with a click handler). Exposed so standalone tests can exercise the
// exact same default view inside TestAppNew / TestWindowOpen.
struct DefaultHelloView {
	int click_count = 0;

	static void OnGo(DefaultHelloView *self, gpui::Ctx *cx, const gpui::ClickEvent *ev);
	static gpui::El *Render(DefaultHelloView *self, gpui::Ctx *cx);
};

} // namespace gde_gpui

#endif // GDE_GPUI_HOST_H_
