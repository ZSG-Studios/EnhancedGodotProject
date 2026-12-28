/**************************************************************************/
/*  test_accessibility.cpp                                                */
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

#include "tests/test_macros.h"

TEST_FORCE_LINK(test_accessibility)

#include "scene/gui/box_container.h"
#include "scene/gui/button.h"
#include "scene/gui/label.h"
#include "scene/main/scene_tree.h"
#include "scene/main/window.h"
#include "servers/display/accessibility_server_dummy.h"
#include "tests/display_server_mock.h"

namespace TestAccessibility {

// Records the tree the scene builds through AccessibilityServer, with the rules the AccessKit
// driver applies: elements belong to one window, updates are only allowed inside update_if_active,
// and an element's children are rebuilt by every update that touches it.
class RecordingAccessibilityServer : public AccessibilityServerDummy {
	GDSOFTCLASS(RecordingAccessibilityServer, AccessibilityServerDummy);

public:
	struct Element {
		DisplayServerEnums::WindowID window_id = DisplayServerEnums::INVALID_WINDOW_ID;
		AccessibilityServerEnums::AccessibilityRole role = AccessibilityServerEnums::ROLE_UNKNOWN;
		String name;
		String value;
		LocalVector<RID> children;
		uint64_t update_serial = 0;
	};

	mutable HashMap<RID, Element> elements;
	mutable HashMap<DisplayServerEnums::WindowID, RID> window_roots;
	mutable uint64_t last_id = 0;
	uint64_t update_serial = 0;
	bool in_update = false;
	int updates_outside = 0;
	int invalid_elements = 0;

	RID make(DisplayServerEnums::WindowID p_window_id, AccessibilityServerEnums::AccessibilityRole p_role) const {
		const RID rid = RID::from_uint64(++last_id);
		Element &element = elements[rid];
		element.window_id = p_window_id;
		element.role = p_role;
		return rid;
	}

	Element *touch(const RID &p_id) {
		if (!in_update) {
			updates_outside++;
		}
		Element *element = elements.getptr(p_id);
		if (!element) {
			invalid_elements++;
			return nullptr;
		}
		if (element->update_serial != update_serial) {
			element->update_serial = update_serial;
			element->children.clear();
		}
		return element;
	}

	const Element *get(const RID &p_id) const { return elements.getptr(p_id); }

	RID create_element(DisplayServerEnums::WindowID p_window_id, AccessibilityServerEnums::AccessibilityRole p_role) override {
		return make(p_window_id, p_role);
	}
	RID create_sub_element(const RID &p_parent_rid, AccessibilityServerEnums::AccessibilityRole p_role, int = -1) override {
		const Element *parent = elements.getptr(p_parent_rid);
		if (!parent) {
			invalid_elements++;
			return RID();
		}
		return make(parent->window_id, p_role);
	}
	bool has_element(const RID &p_id) const override { return elements.has(p_id); }
	void free_element(const RID &p_id) override {
		if (!elements.erase(p_id)) {
			invalid_elements++;
		}
	}
	RID get_window_root(DisplayServerEnums::WindowID p_window_id) const override {
		if (!window_roots.has(p_window_id)) {
			window_roots[p_window_id] = make(p_window_id, AccessibilityServerEnums::ROLE_WINDOW);
		}
		return window_roots[p_window_id];
	}
	void update_if_active(const Callable &p_callable) override {
		update_serial++;
		in_update = true;
		p_callable.call(static_cast<int>(DisplayServerEnums::MAIN_WINDOW_ID));
		in_update = false;
	}
	void update_set_role(const RID &p_id, AccessibilityServerEnums::AccessibilityRole p_role) override {
		if (Element *element = touch(p_id)) {
			element->role = p_role;
		}
	}
	void update_set_name(const RID &p_id, const String &p_name) override {
		if (Element *element = touch(p_id)) {
			element->name = p_name;
		}
	}
	void update_set_value(const RID &p_id, const String &p_value) override {
		if (Element *element = touch(p_id)) {
			element->value = p_value;
		}
	}
	void update_add_child(const RID &p_id, const RID &p_child_id) override {
		Element *element = touch(p_id);
		const Element *child = elements.getptr(p_child_id);
		if (!element || !child || child->window_id != element->window_id) {
			invalid_elements++;
			return;
		}
		element->children.push_back(p_child_id);
	}
};

TEST_CASE("[SceneTree][Accessibility] A small Control scene builds an accessibility tree") {
	DisplayServerMock *display_server = static_cast<DisplayServerMock *>(DisplayServer::get_singleton());
	const AccessibilityServerEnums::AccessibilityMode previous_mode = AccessibilityServer::get_mode();
	memdelete(AccessibilityServer::get_singleton()); // The test runner's dummy server; the runner deletes the recorder.
	RecordingAccessibilityServer *server = memnew(RecordingAccessibilityServer);
	VBoxContainer *form = nullptr;
	// On every exit, including an early REQUIRE_OR_RETURN: free the scene while accessibility is still on, then turn it off.
	TestScopeExit restore([&] {
		if (form) {
			memdelete(form);
			form = nullptr;
		}
		display_server->set_accessibility_screen_reader_feature(false);
		AccessibilityServer::set_mode(previous_mode);
	});
	REQUIRE_OR_RETURN(AccessibilityServer::get_singleton() == server, "The recording server is the accessibility singleton.");
	display_server->set_accessibility_screen_reader_feature(true);
	AccessibilityServer::set_mode(AccessibilityServerEnums::ACCESSIBILITY_ALWAYS);

	SceneTree *tree = SceneTree::get_singleton();
	REQUIRE_OR_RETURN(tree->is_accessibility_enabled(), "Accessibility is on for the scene tree.");

	form = memnew(VBoxContainer);
	Label *label = memnew(Label);
	label->set_text("Player name");
	Button *button = memnew(Button);
	button->set_text("OK");
	form->add_child(label);
	form->add_child(button);
	tree->get_root()->add_child(form);

	tree->_flush_accessibility_changes();

	const RID root_id = server->get_window_root(DisplayServerEnums::MAIN_WINDOW_ID);
	const RID form_id = form->get_accessibility_element();
	const RID label_id = label->get_accessibility_element();
	const RID button_id = button->get_accessibility_element();
	REQUIRE_OR_RETURN(form_id.is_valid(), "The container has an accessibility element.");
	REQUIRE_OR_RETURN(label_id.is_valid(), "The label has an accessibility element.");
	REQUIRE_OR_RETURN(button_id.is_valid(), "The button has an accessibility element.");
	CHECK(tree->get_root()->get_accessibility_element() == root_id);

	const RecordingAccessibilityServer::Element *root = server->get(root_id);
	const RecordingAccessibilityServer::Element *form_element = server->get(form_id);
	const RecordingAccessibilityServer::Element *label_element = server->get(label_id);
	const RecordingAccessibilityServer::Element *button_element = server->get(button_id);
	REQUIRE_OR_RETURN(root != nullptr, "The window root was recorded.");
	REQUIRE_OR_RETURN(form_element != nullptr, "The container element was recorded.");
	REQUIRE_OR_RETURN(label_element != nullptr, "The label element was recorded.");
	REQUIRE_OR_RETURN(button_element != nullptr, "The button element was recorded.");

	CHECK(root->role == AccessibilityServerEnums::ROLE_WINDOW);
	CHECK(root->children.has(form_id));

	CHECK(form_element->role == AccessibilityServerEnums::ROLE_CONTAINER);
	REQUIRE_OR_RETURN(form_element->children.size() == 2, "The container lists its two children.");
	CHECK(form_element->children[0] == label_id);
	CHECK(form_element->children[1] == button_id);

	CHECK(label_element->role == AccessibilityServerEnums::ROLE_STATIC_TEXT);
	CHECK(label_element->value == "Player name");
	CHECK(label_element->children.is_empty());

	CHECK(button_element->role == AccessibilityServerEnums::ROLE_BUTTON);
	CHECK(button_element->name == "OK");
	CHECK(button_element->children.is_empty());

	// A changed button text reaches the tree in the next update.
	button->set_text("Cancel");
	tree->_accessibility_force_update();
	tree->_flush_accessibility_changes();
	button_element = server->get(button_id);
	REQUIRE_OR_RETURN(button_element != nullptr, "The button element was recorded.");
	CHECK(button_element->name == "Cancel");
	CHECK(button_element->role == AccessibilityServerEnums::ROLE_BUTTON);

	CHECK(server->updates_outside == 0);
	CHECK(server->invalid_elements == 0);

	// Leaving the tree frees each node's element while accessibility is still on.
	memdelete(form);
	form = nullptr;
	CHECK_FALSE(server->has_element(form_id));
	CHECK_FALSE(server->has_element(label_id));
	CHECK_FALSE(server->has_element(button_id));
	CHECK(server->invalid_elements == 0);
}

#ifdef ACCESSKIT_ENABLED
TEST_CASE("[Accessibility][AccessKit] The AccessKit driver is registered and creates a supported server") {
	int index = -1;
	for (int i = 0; i < AccessibilityServer::get_create_function_count(); i++) {
		if (String("accesskit") == AccessibilityServer::get_create_function_name(i)) {
			index = i;
		}
	}
	REQUIRE_OR_RETURN(index >= 0, "The accesskit driver is registered.");
	// Outside [SceneTree] cases the runner creates no server; creating one over another would leave a dangling singleton.
	REQUIRE_OR_RETURN(AccessibilityServer::get_singleton() == nullptr, "No accessibility server exists yet.");

	Error err = FAILED;
	AccessibilityServer *server = AccessibilityServer::create(index, err);
	REQUIRE_OR_RETURN(server != nullptr, "The AccessKit server was created.");
	CHECK(err == OK);
	CHECK(AccessibilityServer::get_singleton() == server);
	CHECK(server->is_supported());
	CHECK_FALSE(server->has_window(DisplayServerEnums::MAIN_WINDOW_ID));
	memdelete(server);
	CHECK(AccessibilityServer::get_singleton() == nullptr);
}
#endif // ACCESSKIT_ENABLED

} // namespace TestAccessibility
