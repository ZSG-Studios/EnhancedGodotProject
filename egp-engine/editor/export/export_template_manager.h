/**************************************************************************/
/*  export_template_manager.h                                             */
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

#include "scene/gui/dialogs.h"

class Button;
class EditorFileDialog;
class ItemList;
class Texture2D;
class Tree;
class TreeItem;

// Lists, installs from a file and removes export templates. Templates are never downloaded:
// the ones served under this version number are not built from this engine.
class ExportTemplateManager : public AcceptDialog {
	GDCLASS(ExportTemplateManager, AcceptDialog);

	const StringName PATH_META = "path";
	const StringName FILE_META = "file";

	enum class TemplateID {
		WINDOWS_X86_32,
		WINDOWS_X86_64,
		WINDOWS_ARM64,

		LINUX_X86_32,
		LINUX_X86_64,
		LINUX_ARM32,
		LINUX_ARM64,


		ICU_DATA,
	};

	enum class PlatformID {
		WINDOWS,
		LINUX,
		COMMON,
	};

	enum class ButtonID {
		REMOVE,
	};

	struct PlatformInfo {
		String name;
		Ref<Texture2D> icon;
		HashSet<TemplateID> templates;
	};

	struct TemplateInfo {
		String name;
		String description;
		PackedStringArray file_list;
	};

	HashMap<PlatformID, PlatformInfo> platform_map;
	HashMap<TemplateID, TemplateInfo> template_data;

	TreeItem *item_to_delete = nullptr;
	HashMap<String, bool> folding_cache;

	ItemList *version_list = nullptr;
	Tree *installed_templates_tree = nullptr;
	Button *open_folder_button = nullptr;
	Button *delete_all_button = nullptr;
	Button *tpz_button = nullptr;
	ConfirmationDialog *confirm_delete = nullptr;
	EditorFileDialog *tpz_selection_dialog = nullptr;

	void _delete_all();
	void _delete_confirmed();
	void _delete_file(const TreeItem *p_item);
	void _tpz_file_selected(const String &p_file);

	void _initialize_template_data();
	void _update_version_list();
	void _update_template_tree();
	void _fill_template_tree(const HashMap<TemplateID, LocalVector<String>> &p_installed_template_files);
	void _update_folding_cache(TreeItem *p_item);

	String _get_selected_version() const;
	String _get_template_folder_path(const String &p_version) const;
	Ref<Texture2D> _get_platform_icon(const String &p_platform_name);

	void _version_selected();
	void _tree_button_clicked(TreeItem *p_item, int p_column, int p_id, MouseButton p_button);
	void _open_template_directory();

	void _setup_item_text(TreeItem *p_item, const String &p_text);
	void _apply_item_folding(TreeItem *p_item, bool p_default = false);
	String _get_item_path(TreeItem *p_item) const;
	bool _item_is_file(const TreeItem *p_item) const;

	struct ThemeCache {
		Ref<Texture2D> remove_icon;

		Color current_version_color;
		Color incomplete_template_color;
		Color missing_file_color;

		int icon_width = 0;
	} theme_cache;

protected:
	void _notification(int p_what);

public:
	void popup_manager();

	ExportTemplateManager();
};
