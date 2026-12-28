/**************************************************************************/
/*  test_utils.cpp                                                        */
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

#include "tests/test_utils.h"

#include "core/config/project_settings.h"
#include "core/io/compression.h"
#include "core/io/dir_access.h"
#include "core/object/object.h"
#include "core/os/os.h"

String TestUtils::get_data_path(const String &p_file) {
	String data_path = "../tests/data";
	return get_executable_dir().path_join(data_path.path_join(p_file));
}

String TestUtils::get_module_data_path(const String &p_module, const String &p_file) {
	return get_executable_dir().path_join("../modules").path_join(p_module).path_join("tests/data").path_join(p_file);
}

String TestUtils::get_executable_dir() {
	return OS::get_singleton()->get_executable_path().get_base_dir();
}

String TestUtils::get_temp_path(const String &p_suffix) {
	const String temp_base = OS::get_singleton()->get_cache_path().path_join("godot_test");
	DirAccess::make_dir_absolute(temp_base); // Ensure the directory exists.
	return temp_base.path_join(p_suffix);
}

String &TestProjectSettingsInternalsAccessor::resource_path() {
	return ProjectSettings::get_singleton()->resource_path;
}

struct TestProjectSettingsInternalsAccessor::State {
	int last_order = 0;
	int last_builtin_order = 0;
	uint64_t last_save_time = 0;
	RBMap<StringName, ProjectSettings::VariantContainer> props;
	String resource_path;
	HashMap<StringName, PropertyInfo> custom_prop_info;
	bool using_datapack = false;
	bool project_loaded = false;
	List<String> input_presets;
	HashSet<String> custom_features;
	HashMap<StringName, LocalVector<Pair<StringName, StringName>>> feature_overrides;
	LocalVector<String> hidden_prefixes;
	HashMap<StringName, ProjectSettings::AutoloadInfo> autoloads;
	HashMap<StringName, String> global_groups;
	HashMap<StringName, HashSet<StringName>> scene_groups_cache;
	Array global_class_list;
	bool is_global_class_list_loaded = false;
	String project_data_dir_name;
#ifdef TOOLS_ENABLED
	HashMap<String, PropertyInfo> editor_settings_info;
#endif

	// ProjectSettings::setup() copies these from the settings.
	int zlib_level = 0;
	int gzip_level = 0;
	int zstd_level = 0;
	bool zstd_long_distance_matching = false;
	int zstd_window_log_size = 0;
};

TestProjectSettingsInternalsAccessor::State *TestProjectSettingsInternalsAccessor::save_state() {
	const ProjectSettings *ps = ProjectSettings::get_singleton();
	State *state = memnew(State);
	state->last_order = ps->last_order;
	state->last_builtin_order = ps->last_builtin_order;
	state->last_save_time = ps->last_save_time;
	state->props = ps->props;
	duplicate_props(state->props);
	state->resource_path = ps->resource_path;
	state->custom_prop_info = ps->custom_prop_info;
	state->using_datapack = ps->using_datapack;
	state->project_loaded = ps->project_loaded;
	state->input_presets = ps->input_presets;
	state->custom_features = ps->custom_features;
	state->feature_overrides = ps->feature_overrides;
	state->hidden_prefixes = ps->hidden_prefixes;
	state->autoloads = ps->autoloads;
	state->global_groups = ps->global_groups;
	state->scene_groups_cache = ps->scene_groups_cache;
	state->global_class_list = ps->global_class_list.duplicate(true);
	state->is_global_class_list_loaded = ps->is_global_class_list_loaded;
	state->project_data_dir_name = ps->project_data_dir_name;
#ifdef TOOLS_ENABLED
	state->editor_settings_info = ps->editor_settings_info;
#endif
	state->zlib_level = Compression::zlib_level;
	state->gzip_level = Compression::gzip_level;
	state->zstd_level = Compression::zstd_level;
	state->zstd_long_distance_matching = Compression::zstd_long_distance_matching;
	state->zstd_window_log_size = Compression::zstd_window_log_size;
	return state;
}

void TestProjectSettingsInternalsAccessor::restore_state(const State &p_state) {
	ProjectSettings *ps = ProjectSettings::get_singleton();
	ps->last_order = p_state.last_order;
	ps->last_builtin_order = p_state.last_builtin_order;
	ps->last_save_time = p_state.last_save_time;
	// The settings that differ now are reported as changed, as any other change is: added to changed_settings and the
	// settings_changed emission queued. is_changed and changed_settings are not rolled back, which could leave
	// is_changed set with no emission queued, and _version keeps rising, so GLOBAL_GET_CACHED never matches a version
	// it cached during the test.
	HashSet<StringName> differing;
	for (const KeyValue<StringName, ProjectSettings::VariantContainer> &E : ps->props) {
		// props is an RBMap: find() returns its Element, or nullptr.
		const RBMap<StringName, ProjectSettings::VariantContainer>::Element *saved = p_state.props.find(E.key);
		if (saved == nullptr || saved->value().variant != E.value.variant) {
			differing.insert(E.key);
		}
	}
	for (const KeyValue<StringName, ProjectSettings::VariantContainer> &E : p_state.props) {
		if (!ps->props.has(E.key)) {
			differing.insert(E.key);
		}
	}
	ps->props = p_state.props;
	duplicate_props(ps->props);
	ps->_version++;
	for (const StringName &name : differing) {
		ps->_queue_changed(name);
	}
	ps->resource_path = p_state.resource_path;
	ps->custom_prop_info = p_state.custom_prop_info;
	// A resource pack setup() found beside the executable stays mounted (PackedData, the res:// DirAccess, the class
	// list and UID cache it refreshed), so using_datapack is left as it is. The guard does not support that case.
	if (ps->using_datapack && !p_state.using_datapack) {
		ERR_PRINT("TestProjectStateGuard: setup() mounted a resource pack, which it cannot undo.");
	}
	ps->project_loaded = p_state.project_loaded;
	ps->input_presets = p_state.input_presets;
	ps->custom_features = p_state.custom_features;
	ps->feature_overrides = p_state.feature_overrides;
	ps->hidden_prefixes = p_state.hidden_prefixes;
	ps->autoloads = p_state.autoloads;
	ps->global_groups = p_state.global_groups;
	ps->scene_groups_cache = p_state.scene_groups_cache;
	ps->global_class_list = p_state.global_class_list.duplicate(true);
	ps->is_global_class_list_loaded = p_state.is_global_class_list_loaded;
	ps->project_data_dir_name = p_state.project_data_dir_name;
#ifdef TOOLS_ENABLED
	ps->editor_settings_info = p_state.editor_settings_info;
#endif
	Compression::zlib_level = p_state.zlib_level;
	Compression::gzip_level = p_state.gzip_level;
	Compression::zstd_level = p_state.zstd_level;
	Compression::zstd_long_distance_matching = p_state.zstd_long_distance_matching;
	Compression::zstd_window_log_size = p_state.zstd_window_log_size;
}

void TestProjectSettingsInternalsAccessor::free_state(State *p_state) {
	memdelete(p_state);
}

TestProjectStateGuard::TestProjectStateGuard() :
		state(TestProjectSettingsInternalsAccessor::save_state()) {}

TestProjectStateGuard::~TestProjectStateGuard() {
	TestProjectSettingsInternalsAccessor::restore_state(*state);
	TestProjectSettingsInternalsAccessor::free_state(state);
}
TestProjectSettingGuard::TestProjectSettingGuard(const String &p_name) :
		name(p_name) {
	ProjectSettings *ps = ProjectSettings::get_singleton();
	existed = ps->has_setting(name);
	if (existed) {
		value = ps->get_setting(name);
	}
}

TestProjectSettingGuard::~TestProjectSettingGuard() {
	ProjectSettings *ps = ProjectSettings::get_singleton();
	if (existed) {
		ps->set_setting(name, value);
	} else if (ps->has_setting(name)) {
		ps->clear(name);
	}
}

TestObjectGuard::TestObjectGuard(Object *p_object) :
		id(p_object != nullptr ? p_object->get_instance_id() : ObjectID()) {}

TestObjectGuard::~TestObjectGuard() {
	Object *object = ObjectDB::get_instance(id);
	// A RefCounted object is freed by its last Ref, not here.
	if (object != nullptr && !object->is_ref_counted()) {
		memdelete(object);
	}
}
