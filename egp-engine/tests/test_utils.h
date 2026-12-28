/**************************************************************************/
/*  test_utils.h                                                          */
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

#include "core/variant/variant.h"

namespace TestUtils {

String get_data_path(const String &p_file);
// A file in a module's tests/data folder, found from the executable as get_data_path finds tests/data.
String get_module_data_path(const String &p_module, const String &p_file);
String get_executable_dir();
String get_temp_path(const String &p_suffix);
} // namespace TestUtils

// FIXME: This was originally constrained to `tests/core/config/test_project_settings.h`, but that
//  file is no longer a header. Some other tests relied on the ability to override the resource
//  path, so relocating the accessor is the least-intrusive workaround.
class TestProjectSettingsInternalsAccessor {
public:
	static String &resource_path();

	// Everything ProjectSettings::setup() can change: the settings themselves, res://, features, autoloads, groups and
	// the other ProjectSettings members, and the Compression levels it reads from them. The change tracking
	// (is_changed, changed_settings, _version) is not rolled back: the restored settings are reported as changed. A
	// resource pack setup() mounts from beside the executable is not supported.
	struct State;
	static State *save_state();
	static void restore_state(const State &p_state);
	static void free_state(State *p_state);

private:
	// Copies the Array and Dictionary values of a props map (ProjectSettings::props), which are shared by reference, so
	// a change made in place during the test touches neither the snapshot nor the restored settings.
	template <typename TProps>
	static void duplicate_props(TProps &r_props) {
		for (auto &E : r_props) {
			E.value.variant = E.value.variant.duplicate(true);
			E.value.initial = E.value.initial.duplicate(true);
		}
	}
};

// Puts back all of ProjectSettings' state (TestProjectSettingsInternalsAccessor::State) when it goes out of scope,
// even when a REQUIRE ends the test early. A test that points res:// at its own folder or calls ProjectSettings::setup()
// there then leaves nothing for the cases after it (they all run in one process).
class TestProjectStateGuard {
	TestProjectSettingsInternalsAccessor::State *state = nullptr;

public:
	TestProjectStateGuard();
	~TestProjectStateGuard();

	TestProjectStateGuard(const TestProjectStateGuard &) = delete;
	TestProjectStateGuard &operator=(const TestProjectStateGuard &) = delete;
};

// Frees an Object (a Node is also removed from its parent) when it goes out of scope, if it still exists then, so a
// test that returns early (REQUIRE_OR_RETURN) leaks nothing and leaves no node in the tree. It holds the ObjectID,
// so an object the test freed itself, or that went with its parent, is skipped.
class TestObjectGuard {
	ObjectID id;

public:
	explicit TestObjectGuard(Object *p_object);
	~TestObjectGuard();

	TestObjectGuard(const TestObjectGuard &) = delete;
	TestObjectGuard &operator=(const TestObjectGuard &) = delete;
};

// Puts back one project setting when it goes out of scope: its value, or no setting at all if it had none.
class TestProjectSettingGuard {
	String name;
	bool existed = false;
	Variant value;

public:
	explicit TestProjectSettingGuard(const String &p_name);
	~TestProjectSettingGuard();

	TestProjectSettingGuard(const TestProjectSettingGuard &) = delete;
	TestProjectSettingGuard &operator=(const TestProjectSettingGuard &) = delete;
};
