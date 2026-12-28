/**************************************************************************/
/*  accessibility_server_dummy.h                                          */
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

#include "servers/display/accessibility_server.h"

class AccessibilityServerDummy : public AccessibilityServer {
	GDSOFTCLASS(AccessibilityServerDummy, AccessibilityServer)
	friend class AccessibilityServer;

protected:
	static AccessibilityServer *create_func(Error &r_error) {
		r_error = OK;
		return memnew(AccessibilityServerDummy);
	}

public:
	virtual bool window_create([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] void *p_handle) override { return true; }
	virtual void window_destroy([[maybe_unused]] DisplayServerEnums::WindowID p_window_id) override {}
	virtual bool has_window([[maybe_unused]] DisplayServerEnums::WindowID p_window_id) override { return true; }

	virtual RID create_element([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] AccessibilityServerEnums::AccessibilityRole p_role) override { return RID(); }
	virtual RID create_sub_element([[maybe_unused]] const RID &p_parent_rid, [[maybe_unused]] AccessibilityServerEnums::AccessibilityRole p_role, [[maybe_unused]] int p_insert_pos = -1) override { return RID(); }
	virtual RID create_sub_text_edit_elements([[maybe_unused]] const RID &p_parent_rid, [[maybe_unused]] const RID &p_shaped_text, [[maybe_unused]] float p_min_height, [[maybe_unused]] int p_insert_pos = -1, [[maybe_unused]] bool p_is_last_line = false) override { return RID(); }
	virtual bool has_element([[maybe_unused]] const RID &p_id) const override { return false; }
	virtual void free_element([[maybe_unused]] const RID &p_id) override {}

	virtual void element_set_meta([[maybe_unused]] const RID &p_id, [[maybe_unused]] const Variant &p_meta) override {}
	virtual Variant element_get_meta([[maybe_unused]] const RID &p_id) const override { return Variant(); }

	virtual void update_if_active([[maybe_unused]] const Callable &p_callable) override {}

	virtual RID get_window_root([[maybe_unused]] DisplayServerEnums::WindowID p_window_id) const override { return RID(); }
	virtual void update_set_focus([[maybe_unused]] const RID &p_id) override {}

	virtual void set_window_rect([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] const Rect2 &p_rect_out, [[maybe_unused]] const Rect2 &p_rect_in) override {}
	virtual void set_window_focused([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] bool p_focused) override {}
	virtual void set_window_callbacks([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] const Callable &p_activate_callable, [[maybe_unused]] const Callable &p_deativate_callable) override {}
	virtual void window_activation_completed([[maybe_unused]] DisplayServerEnums::WindowID p_window_id) override {}
	virtual void window_deactivation_completed([[maybe_unused]] DisplayServerEnums::WindowID p_window_id) override {}

	virtual void update_set_role([[maybe_unused]] const RID &p_id, [[maybe_unused]] AccessibilityServerEnums::AccessibilityRole p_role) override {}
	virtual void update_set_name([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_name) override {}
	virtual void update_set_braille_label([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_name) override {}
	virtual void update_set_braille_role_description([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_description) override {}
	virtual void update_set_extra_info([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_name_extra_info) override {}
	virtual void update_set_description([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_description) override {}
	virtual void update_set_value([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_value) override {}
	virtual void update_set_tooltip([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_tooltip) override {}
	virtual void update_set_bounds([[maybe_unused]] const RID &p_id, [[maybe_unused]] const Rect2 &p_rect) override {}
	virtual void update_set_transform([[maybe_unused]] const RID &p_id, [[maybe_unused]] const Transform2D &p_transform) override {}
	virtual void update_add_child([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_child_id) override {}
	virtual void update_add_related_controls([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_related_id) override {}
	virtual void update_add_related_details([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_related_id) override {}
	virtual void update_add_related_described_by([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_related_id) override {}
	virtual void update_add_related_flow_to([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_related_id) override {}
	virtual void update_add_related_labeled_by([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_related_id) override {}
	virtual void update_add_related_radio_group([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_related_id) override {}
	virtual void update_set_active_descendant([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_other_id) override {}
	virtual void update_set_next_on_line([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_other_id) override {}
	virtual void update_set_previous_on_line([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_other_id) override {}
	virtual void update_set_member_of([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_group_id) override {}
	virtual void update_set_in_page_link_target([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_other_id) override {}
	virtual void update_set_error_message([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_other_id) override {}
	virtual void update_set_live([[maybe_unused]] const RID &p_id, [[maybe_unused]] AccessibilityServerEnums::AccessibilityLiveMode p_live) override {}
	virtual void update_add_action([[maybe_unused]] const RID &p_id, [[maybe_unused]] AccessibilityServerEnums::AccessibilityAction p_action, [[maybe_unused]] const Callable &p_callable) override {}
	virtual void update_add_custom_action([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_action_id, [[maybe_unused]] const String &p_action_description) override {}
	virtual void update_set_table_row_count([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_count) override {}
	virtual void update_set_table_column_count([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_count) override {}
	virtual void update_set_table_row_index([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_index) override {}
	virtual void update_set_table_column_index([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_index) override {}
	virtual void update_set_table_cell_position([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_row_index, [[maybe_unused]] int p_column_index) override {}
	virtual void update_set_table_cell_span([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_row_span, [[maybe_unused]] int p_column_span) override {}
	virtual void update_set_list_item_count([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_size) override {}
	virtual void update_set_list_item_index([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_index) override {}
	virtual void update_set_list_item_level([[maybe_unused]] const RID &p_id, [[maybe_unused]] int p_level) override {}
	virtual void update_set_list_item_selected([[maybe_unused]] const RID &p_id, [[maybe_unused]] bool p_selected) override {}
	virtual void update_set_list_item_expanded([[maybe_unused]] const RID &p_id, [[maybe_unused]] bool p_expanded) override {}
	virtual void update_set_popup_type([[maybe_unused]] const RID &p_id, [[maybe_unused]] AccessibilityServerEnums::AccessibilityPopupType p_popup) override {}
	virtual void update_set_checked([[maybe_unused]] const RID &p_id, [[maybe_unused]] bool p_checekd) override {}
	virtual void update_set_num_value([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_position) override {}
	virtual void update_set_num_range([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_min, [[maybe_unused]] double p_max) override {}
	virtual void update_set_num_step([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_step) override {}
	virtual void update_set_num_jump([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_jump) override {}
	virtual void update_set_scroll_x([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_position) override {}
	virtual void update_set_scroll_x_range([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_min, [[maybe_unused]] double p_max) override {}
	virtual void update_set_scroll_y([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_position) override {}
	virtual void update_set_scroll_y_range([[maybe_unused]] const RID &p_id, [[maybe_unused]] double p_min, [[maybe_unused]] double p_max) override {}
	virtual void update_set_text_decorations([[maybe_unused]] const RID &p_id, [[maybe_unused]] bool p_underline, [[maybe_unused]] bool p_strikethrough, [[maybe_unused]] bool p_overline, [[maybe_unused]] const Color &p_color) override {}
	virtual void update_set_text_align([[maybe_unused]] const RID &p_id, [[maybe_unused]] HorizontalAlignment p_align) override {}
	virtual void update_set_text_selection([[maybe_unused]] const RID &p_id, [[maybe_unused]] const RID &p_text_start_id, [[maybe_unused]] int p_start_char, [[maybe_unused]] const RID &p_text_end_id, [[maybe_unused]] int p_end_char) override {}
	virtual void update_set_flag([[maybe_unused]] const RID &p_id, [[maybe_unused]] AccessibilityServerEnums::AccessibilityFlags p_flag, [[maybe_unused]] bool p_value) override {}
	virtual void update_set_classname([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_classname) override {}
	virtual void update_set_placeholder([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_placeholder) override {}
	virtual void update_set_language([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_language) override {}
	virtual void update_set_text_orientation([[maybe_unused]] const RID &p_id, [[maybe_unused]] bool p_vertical) override {}
	virtual void update_set_list_orientation([[maybe_unused]] const RID &p_id, [[maybe_unused]] bool p_vertical) override {}
	virtual void update_set_shortcut([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_shortcut) override {}
	virtual void update_set_url([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_url) override {}
	virtual void update_set_role_description([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_description) override {}
	virtual void update_set_state_description([[maybe_unused]] const RID &p_id, [[maybe_unused]] const String &p_description) override {}
	virtual void update_set_color_value([[maybe_unused]] const RID &p_id, [[maybe_unused]] const Color &p_color) override {}
	virtual void update_set_background_color([[maybe_unused]] const RID &p_id, [[maybe_unused]] const Color &p_color) override {}
	virtual void update_set_foreground_color([[maybe_unused]] const RID &p_id, [[maybe_unused]] const Color &p_color) override {}

	virtual void *native_create_node_info([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] void *p_host, [[maybe_unused]] int p_view_id) override { return nullptr; }
	virtual void *native_find_focus([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] void *p_host, [[maybe_unused]] int p_focus_type) override { return nullptr; }
	virtual bool native_perform_action([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] void *p_host, [[maybe_unused]] int p_view_id, [[maybe_unused]] int p_action, [[maybe_unused]] void *p_arguments) override { return false; }
	virtual bool native_on_hover([[maybe_unused]] DisplayServerEnums::WindowID p_window_id, [[maybe_unused]] void *p_host, [[maybe_unused]] int p_action, [[maybe_unused]] float p_x, [[maybe_unused]] float p_y) override { return false; }

	AccessibilityServerDummy() {}
	virtual ~AccessibilityServerDummy() {}
};
