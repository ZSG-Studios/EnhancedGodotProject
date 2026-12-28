/**************************************************************************/
/*  display_server_headless.h                                             */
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

#pragma once

#include "servers/display/display_server.h"

class InputEvent;
class NativeMenu;

class DisplayServerHeadless : public DisplayServer {
	GDSOFTCLASS(DisplayServerHeadless, DisplayServer);

private:
	friend class DisplayServer;

	static Vector<String> get_rendering_drivers_func() {
		Vector<String> drivers;
		drivers.push_back("dummy");
		return drivers;
	}

	static DisplayServer *create_func(const String &p_rendering_driver, DisplayServerEnums::WindowMode p_mode, DisplayServerEnums::VSyncMode p_vsync_mode, uint32_t p_flags, const Vector2i *p_position, const Vector2i &p_resolution, int p_screen, DisplayServerEnums::Context p_context, int64_t p_parent_window, Error &r_error);

	static void _dispatch_input_events(const Ref<InputEvent> &p_event);
	void _dispatch_input_event(const Ref<InputEvent> &p_event);

	NativeMenu *native_menu = nullptr;
	Callable input_event_callback;

protected:
	Vector2i size = Size2i(64, 64);

public:
	bool has_feature([[maybe_unused]] DisplayServerEnums::Feature p_feature) const override { return false; }
	String get_name() const override { return "headless"; }

	// Stub implementations to prevent warnings from being printed for methods
	// that don't affect the project's behavior in headless mode.

	int get_screen_count() const override { return 0; }
	int get_primary_screen() const override { return 0; }
	Point2i screen_get_position([[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) const override { return Point2i(); }
	Size2i screen_get_size([[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) const override { return Size2i(); }
	Rect2i screen_get_usable_rect([[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) const override { return Rect2i(); }
	int screen_get_dpi([[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) const override { return 96; /* 0 might cause issues */ }
	float screen_get_scale([[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) const override { return 1; }
	float screen_get_max_scale() const override { return 1; }
	float screen_get_refresh_rate([[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) const override { return SCREEN_REFRESH_RATE_FALLBACK; }
	void screen_set_orientation([[maybe_unused]] DisplayServerEnums::ScreenOrientation p_orientation, [[maybe_unused]] int p_screen = DisplayServerEnums::SCREEN_OF_MAIN_WINDOW) override {}
	void screen_set_keep_on([[maybe_unused]] bool p_enable) override {}

	Vector<DisplayServerEnums::WindowID> get_window_list() const override { return Vector<DisplayServerEnums::WindowID>(); }

	DisplayServerEnums::WindowID create_sub_window([[maybe_unused]] DisplayServerEnums::WindowMode p_mode, [[maybe_unused]] DisplayServerEnums::VSyncMode p_vsync_mode, [[maybe_unused]] uint32_t p_flags, [[maybe_unused]] const Rect2i &p_rect = Rect2i(), [[maybe_unused]] bool p_exclusive = false, [[maybe_unused]] DisplayServerEnums::WindowID p_transient_parent = DisplayServerEnums::INVALID_WINDOW_ID) override { return 0; }
	void show_window([[maybe_unused]] DisplayServerEnums::WindowID p_id) override {}
	void delete_sub_window([[maybe_unused]] DisplayServerEnums::WindowID p_id) override {}

	DisplayServerEnums::WindowID get_window_at_screen_position([[maybe_unused]] const Point2i &p_position) const override { return 0; }

	void window_attach_instance_id([[maybe_unused]] ObjectID p_instance, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	ObjectID window_get_attached_instance_id([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return ObjectID(); }

	void window_set_rect_changed_callback([[maybe_unused]] const Callable &p_callable, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	void window_set_window_event_callback([[maybe_unused]] const Callable &p_callable, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	void window_set_input_event_callback(const Callable &p_callable, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {
		input_event_callback = p_callable;
	}

	void window_set_input_text_callback([[maybe_unused]] const Callable &p_callable, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	void window_set_drop_files_callback([[maybe_unused]] const Callable &p_callable, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	void window_set_title([[maybe_unused]] const String &p_title, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	void window_set_mouse_passthrough([[maybe_unused]] const Vector<Vector2> &p_region, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	int window_get_current_screen([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return DisplayServerEnums::INVALID_SCREEN; }
	void window_set_current_screen([[maybe_unused]] int p_screen, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	Point2i window_get_position([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return Point2i(); }
	Point2i window_get_position_with_decorations([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return Point2i(); }
	void window_set_position([[maybe_unused]] const Point2i &p_position, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	void window_set_transient([[maybe_unused]] DisplayServerEnums::WindowID p_window, [[maybe_unused]] DisplayServerEnums::WindowID p_parent) override {}

	void window_set_max_size([[maybe_unused]] const Size2i p_size, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	Size2i window_get_max_size([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return Size2i(); }

	void window_set_min_size([[maybe_unused]] const Size2i p_size, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	Size2i window_get_min_size([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return Size2i(); }

	void window_set_size(const Size2i p_size, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override { size = p_size; }
	Size2i window_get_size([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return size; }
	Size2i window_get_size_with_decorations([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return size; }

	void window_set_mode([[maybe_unused]] DisplayServerEnums::WindowMode p_mode, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	DisplayServerEnums::WindowMode window_get_mode([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return DisplayServerEnums::WINDOW_MODE_MINIMIZED; }

	void window_set_vsync_mode([[maybe_unused]] DisplayServerEnums::VSyncMode p_vsync_mode, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	DisplayServerEnums::VSyncMode window_get_vsync_mode([[maybe_unused]] DisplayServerEnums::WindowID p_window) const override { return DisplayServerEnums::VSyncMode::VSYNC_ENABLED; }

	bool window_is_maximize_allowed([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return false; }

	void window_set_flag([[maybe_unused]] DisplayServerEnums::WindowFlags p_flag, [[maybe_unused]] bool p_enabled, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	bool window_get_flag([[maybe_unused]] DisplayServerEnums::WindowFlags p_flag, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return false; }

	void window_request_attention([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	void window_set_taskbar_progress_value([[maybe_unused]] float p_value, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	void window_set_taskbar_progress_state([[maybe_unused]] DisplayServerEnums::ProgressState p_state, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	void window_move_to_foreground([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	bool window_is_focused([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return true; }

	bool window_can_draw([[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return false; }

	bool can_any_window_draw() const override { return false; }

	void window_set_ime_active([[maybe_unused]] const bool p_active, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	void window_set_ime_position([[maybe_unused]] const Point2i &p_pos, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}
	void window_set_ime_rect([[maybe_unused]] const Rect2i &p_rect, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) override {}

	int64_t window_get_native_handle([[maybe_unused]] DisplayServerEnums::HandleType p_handle_type, [[maybe_unused]] DisplayServerEnums::WindowID p_window = DisplayServerEnums::MAIN_WINDOW_ID) const override { return 0; }

	void process_events() override;

	void set_native_icon([[maybe_unused]] const String &p_filename) override {}
	void set_icon([[maybe_unused]] const Ref<Image> &p_icon) override {}

	void help_set_search_callbacks([[maybe_unused]] const Callable &p_search_callback = Callable(), [[maybe_unused]] const Callable &p_action_callback = Callable()) override {}

	bool tts_is_speaking() const override { return false; }
	bool tts_is_paused() const override { return false; }
	TypedArray<Dictionary> tts_get_voices() const override { return TypedArray<Dictionary>(); }
	void tts_speak([[maybe_unused]] const String &p_text, [[maybe_unused]] const String &p_voice, [[maybe_unused]] int p_volume = 50, [[maybe_unused]] float p_pitch = 1.0f, [[maybe_unused]] float p_rate = 1.0f, [[maybe_unused]] int64_t p_utterance_id = 0, [[maybe_unused]] bool p_interrupt = false) override {}
	void tts_pause() override {}
	void tts_resume() override {}
	void tts_stop() override {}

	void mouse_set_mode([[maybe_unused]] DisplayServerEnums::MouseMode p_mode) override {}
	void mouse_set_mode_override([[maybe_unused]] DisplayServerEnums::MouseMode p_mode) override {}
	void mouse_set_mode_override_enabled([[maybe_unused]] bool p_override_enabled) override {}
	Point2i mouse_get_position() const override { return Point2i(); }
	void clipboard_set([[maybe_unused]] const String &p_text) override {}
	void clipboard_set_primary([[maybe_unused]] const String &p_text) override {}

	void virtual_keyboard_show([[maybe_unused]] const String &p_existing_text, [[maybe_unused]] const Rect2 &p_screen_rect = Rect2(), [[maybe_unused]] DisplayServerEnums::VirtualKeyboardType p_type = DisplayServerEnums::KEYBOARD_TYPE_DEFAULT, [[maybe_unused]] int p_max_length = -1, [[maybe_unused]] int p_cursor_start = -1, [[maybe_unused]] int p_cursor_end = -1) override {}
	void virtual_keyboard_hide() override {}

	void cursor_set_shape([[maybe_unused]] DisplayServerEnums::CursorShape p_shape) override {}
	void cursor_set_custom_image([[maybe_unused]] const Ref<Resource> &p_cursor, [[maybe_unused]] DisplayServerEnums::CursorShape p_shape = DisplayServerEnums::CURSOR_ARROW, [[maybe_unused]] const Vector2 &p_hotspot = Vector2()) override {}

	Error dialog_show([[maybe_unused]] String p_title, [[maybe_unused]] String p_description, [[maybe_unused]] Vector<String> p_buttons, [[maybe_unused]] const Callable &p_callback) override { return ERR_UNAVAILABLE; }
	Error dialog_input_text([[maybe_unused]] String p_title, [[maybe_unused]] String p_description, [[maybe_unused]] String p_partial, [[maybe_unused]] const Callable &p_callback) override { return ERR_UNAVAILABLE; }
	Error file_dialog_show([[maybe_unused]] const String &p_title, [[maybe_unused]] const String &p_current_directory, [[maybe_unused]] const String &p_filename, [[maybe_unused]] bool p_show_hidden, [[maybe_unused]] DisplayServerEnums::FileDialogMode p_mode, [[maybe_unused]] const Vector<String> &p_filters, [[maybe_unused]] const Callable &p_callback, [[maybe_unused]] DisplayServerEnums::WindowID p_window_id) override { return ERR_UNAVAILABLE; }
	Error file_dialog_with_options_show([[maybe_unused]] const String &p_title, [[maybe_unused]] const String &p_current_directory, [[maybe_unused]] const String &p_root, [[maybe_unused]] const String &p_filename, [[maybe_unused]] bool p_show_hidden, [[maybe_unused]] DisplayServerEnums::FileDialogMode p_mode, [[maybe_unused]] const Vector<String> &p_filters, [[maybe_unused]] const TypedArray<Dictionary> &p_options, [[maybe_unused]] const Callable &p_callback, [[maybe_unused]] DisplayServerEnums::WindowID p_window_id) override { return ERR_UNAVAILABLE; }

	void release_rendering_thread() override {}
	void swap_buffers() override {}

	DisplayServerEnums::IndicatorID create_status_indicator([[maybe_unused]] const Ref<Texture2D> &p_icon, [[maybe_unused]] const String &p_tooltip, [[maybe_unused]] const Callable &p_callback) override { return DisplayServerEnums::INVALID_INDICATOR_ID; }
	void status_indicator_set_icon([[maybe_unused]] DisplayServerEnums::IndicatorID p_id, [[maybe_unused]] const Ref<Texture2D> &p_icon) override {}
	void status_indicator_set_tooltip([[maybe_unused]] DisplayServerEnums::IndicatorID p_id, [[maybe_unused]] const String &p_tooltip) override {}
	void status_indicator_set_callback([[maybe_unused]] DisplayServerEnums::IndicatorID p_id, [[maybe_unused]] const Callable &p_callback) override {}
	void delete_status_indicator([[maybe_unused]] DisplayServerEnums::IndicatorID p_id) override {}

	DisplayServerHeadless();
	~DisplayServerHeadless();
};
