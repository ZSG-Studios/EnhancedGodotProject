#include "gpui_view.h"

#include <godot_cpp/classes/canvas_item.hpp>
#include <godot_cpp/classes/display_server.hpp>
#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/classes/scene_tree.hpp>
#include <godot_cpp/classes/viewport.hpp>
#include <godot_cpp/classes/window.hpp>
#include <godot_cpp/variant/callable.hpp>
#include <godot_cpp/variant/rect2.hpp>
#include <godot_cpp/variant/transform2d.hpp>

#include <cmath>

namespace godot {

namespace {

Error host_error_to_godot(gde_gpui::HostError err) {
	switch (err) {
		case gde_gpui::HostError::Ok:
			return OK;
		case gde_gpui::HostError::AlreadyOpen:
			return ERR_ALREADY_IN_USE;
		case gde_gpui::HostError::Unavailable:
			return ERR_UNAVAILABLE;
		case gde_gpui::HostError::InvalidParent:
			return ERR_INVALID_PARAMETER;
		case gde_gpui::HostError::InitFailed:
		case gde_gpui::HostError::WindowCreateFailed:
		case gde_gpui::HostError::ReparentFailed:
		default:
			return ERR_CANT_CREATE;
	}
}

} // namespace

GpuiView::GpuiView() {
	set_notify_transform(true);
	set_process(false);
}

GpuiView::~GpuiView() {
	_disconnect_host_window();
	host_.close();
}

void GpuiView::_bind_methods() {
	ClassDB::bind_method(D_METHOD("open", "title"), &GpuiView::open, DEFVAL(String("GPUI")));
	ClassDB::bind_method(D_METHOD("close"), &GpuiView::close);
	ClassDB::bind_method(D_METHOD("notify"), &GpuiView::notify);
	ClassDB::bind_method(D_METHOD("is_open"), &GpuiView::is_open);
	ClassDB::bind_method(D_METHOD("_on_host_window_changed"), &GpuiView::_on_host_window_changed);

	// Node already owns signal "ready" (GDType::add_signal rejects duplicate member
	// names), so the GPUI open-complete signal is exposed as "gpui_ready".
	ADD_SIGNAL(MethodInfo("gpui_ready"));
}

Window *GpuiView::_resolve_native_window() const {
	Window *w = get_window();
	while (w && w->is_embedded()) {
		Node *parent = w->get_parent();
		w = parent ? parent->get_window() : nullptr;
	}
	if (!w && is_inside_tree()) {
		if (SceneTree *tree = get_tree()) {
			w = tree->get_root();
		}
	}
	return w;
}

void GpuiView::_connect_host_window() {
	Window *target = _resolve_native_window();
	if (target == connected_window_) {
		return;
	}
	_disconnect_host_window();
	if (!target) {
		return;
	}
	Callable cb(this, "_on_host_window_changed");
	if (target->has_signal("size_changed") && !target->is_connected("size_changed", cb)) {
		target->connect("size_changed", cb);
	}
	if (target->has_signal("dpi_changed") && !target->is_connected("dpi_changed", cb)) {
		target->connect("dpi_changed", cb);
	}
	if (target->has_signal("pos_changed") && !target->is_connected("pos_changed", cb)) {
		target->connect("pos_changed", cb);
	}
	if (target->has_signal("visibility_changed") && !target->is_connected("visibility_changed", cb)) {
		target->connect("visibility_changed", cb);
	}
	connected_window_ = target;
}

void GpuiView::_disconnect_host_window() {
	if (!connected_window_) {
		return;
	}
	Callable cb(this, "_on_host_window_changed");
	if (connected_window_->has_signal("size_changed") && connected_window_->is_connected("size_changed", cb)) {
		connected_window_->disconnect("size_changed", cb);
	}
	if (connected_window_->has_signal("dpi_changed") && connected_window_->is_connected("dpi_changed", cb)) {
		connected_window_->disconnect("dpi_changed", cb);
	}
	if (connected_window_->has_signal("pos_changed") && connected_window_->is_connected("pos_changed", cb)) {
		connected_window_->disconnect("pos_changed", cb);
	}
	if (connected_window_->has_signal("visibility_changed") && connected_window_->is_connected("visibility_changed", cb)) {
		connected_window_->disconnect("visibility_changed", cb);
	}
	connected_window_ = nullptr;
}

void GpuiView::_on_host_window_changed() {
	_sync_child_bounds();
}

gde_gpui::HostRect GpuiView::_compute_client_px_rect() const {
	Rect2 global_rect = get_global_rect();
	Transform2D vp_xform;
	if (Viewport *vp = get_viewport()) {
		vp_xform = vp->get_screen_transform();
	}
	Rect2 px_rect = vp_xform.xform(global_rect);
	gde_gpui::HostRect out;
	out.x = static_cast<int>(std::lround(px_rect.position.x));
	out.y = static_cast<int>(std::lround(px_rect.position.y));
	out.w = static_cast<int>(std::lround(px_rect.size.x));
	out.h = static_cast<int>(std::lround(px_rect.size.y));
	if (out.w < 0) {
		out.w = 0;
	}
	if (out.h < 0) {
		out.h = 0;
	}
	return out;
}

void GpuiView::_sync_child_bounds() {
	if (!host_.is_open()) {
		return;
	}
	bool visible = is_inside_tree() && is_visible_in_tree();
	if (visible && connected_window_) {
		visible = connected_window_->is_visible();
	}
	host_.set_bounds(_compute_client_px_rect(), visible);
}

Error GpuiView::open(const String &p_title) {
	if (host_.is_open()) {
		return ERR_ALREADY_IN_USE;
	}
#if !defined(_WIN32)
	(void)p_title;
	return ERR_UNAVAILABLE;
#else
	DisplayServer *ds = DisplayServer::get_singleton();
	if (!ds) {
		return ERR_UNAVAILABLE;
	}
	Window *native_win = _resolve_native_window();
	int32_t win_id = native_win ? native_win->get_window_id() : DisplayServer::MAIN_WINDOW_ID;
	if (win_id == DisplayServer::INVALID_WINDOW_ID) {
		win_id = DisplayServer::MAIN_WINDOW_ID;
	}
	uint64_t native_handle = static_cast<uint64_t>(
			ds->window_get_native_handle(DisplayServer::WINDOW_HANDLE, win_id));
	if (native_handle == 0) {
		return ERR_UNAVAILABLE;
	}

	_connect_host_window();

	CharString utf8_title = p_title.utf8();
	const char *title_cstr = utf8_title.get_data();
	bool visible = is_inside_tree() && is_visible_in_tree();
	gde_gpui::HostRect rect = _compute_client_px_rect();

	gde_gpui::HostError err = host_.open(title_cstr, native_handle, rect, visible);
	if (err != gde_gpui::HostError::Ok) {
		return host_error_to_godot(err);
	}

	set_process(true);
	emit_signal("gpui_ready");
	return OK;
#endif
}

void GpuiView::close() {
	set_process(false);
	host_.close();
}

void GpuiView::notify() {
	host_.notify();
}

bool GpuiView::is_open() const {
	return host_.is_open();
}

void GpuiView::set_view(GpuiViewAdapter *p_adapter) {
	host_.set_adapter(p_adapter);
}

GpuiViewAdapter *GpuiView::get_view() const {
	return host_.get_adapter();
}

void GpuiView::_process(double) {
	if (!host_.is_open()) {
		set_process(false);
		return;
	}
	_sync_child_bounds();
	gde_gpui::GpuiHostWindow::pump();
}

void GpuiView::_notification(int p_what) {
	switch (p_what) {
		case NOTIFICATION_ENTER_TREE:
			set_notify_transform(true);
			_connect_host_window();
			_sync_child_bounds();
			break;
		case NOTIFICATION_EXIT_TREE:
			_disconnect_host_window();
			close();
			break;
		case NOTIFICATION_RESIZED:
		case NOTIFICATION_VISIBILITY_CHANGED:
		case NOTIFICATION_TRANSFORM_CHANGED:
		case NOTIFICATION_WM_SIZE_CHANGED:
		case NOTIFICATION_WM_POSITION_CHANGED:
		case NOTIFICATION_WM_DPI_CHANGE:
			_sync_child_bounds();
			break;
		case NOTIFICATION_PREDELETE:
			_disconnect_host_window();
			close();
			break;
		default:
			break;
	}
}

} // namespace godot
