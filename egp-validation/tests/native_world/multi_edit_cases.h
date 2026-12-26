#pragma once

#include "core/egp_world/multi_edit.h"

#include <iostream>
#include <limits>

namespace egp::native_world_test::multi_edit_cases {

using namespace documents;

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world multi_edit: " << description << '\n';
	}
	return condition;
}

inline bool exercises_grouped_local_edit() {
	const Pin pin{ Doc{ 1 }, 1 };
	const Instance instance{ 1 };
	const Scene scene{ pin, instance, { { pin, {
		{ Object{ 1 }, {}, { 2, 0, 0 }, "same" },
		{ Object{ 2 }, Object{ 1 }, { 3, 0, 0 }, "same" },
	}, {} } } };
	EditorSession editor{ Draft(scene) };
	MultiEdit edit(editor);
	const auto &history = editor.history();
	const Target parent{ { instance, {}, Object{ 1 } }, Component::transform, Field::local, {} };
	const Target child{ { instance, {}, Object{ 2 } }, Component::transform, Field::local, {} };
	const Vec3 shared{ 8, 0, 0 };
	const Vec3 huge{ (std::numeric_limits<double>::max)(), 0, 0 };

	const auto poses = [&](double parent_x, double child_x) {
		World world;
		return history.current().spawn(world) && world.world_position(world.find(1)) == Vec3{ parent_x, 0, 0 } &&
				world.world_position(world.find(2)) == Vec3{ child_x, 0, 0 };
	};
	const auto inherited = [&] {
		return !history.current().explicit_value(parent) && !history.current().explicit_value(child) && poses(2, 5);
	};

	if (!check(editor.select(1, 1, SelectionScope::Subtree), "select the typed parent and child subtree")) {
		return false;
	}
	auto view = edit.begin(1);
	if (!check(view && view->members.size() == 2 && view->mixed && !view->common && !view->mixed_overrides &&
						view->members[0].id == 1 && view->members[1].id == 2 &&
						view->members[0].target.key.object == Object{ 1 } && view->members[1].target.key.object == Object{ 2 } &&
						view->members[0].target.key.scene == instance && view->members[1].target.key.scene == instance &&
						view->members[0].target.component == Component::transform && view->members[1].target.field == Field::local &&
						view->members[0].effective == Vec3{ 2, 0, 0 } && view->members[1].effective == Vec3{ 3, 0, 0 } &&
						!view->members[0].explicit_value && !view->members[1].explicit_value,
				"same-label members resolve distinct typed targets and mixed inherited values") ||
			!check(edit.set_local(view->token, shared) && inherited() && history.revision() == 1 &&
							edit.cancel(view->token) && !edit.commit(view->token) && inherited() &&
							history.revision() == 1 && history.undo_count() == 0,
					"staging is private and cancellation leaves both members and history unchanged")) {
		return false;
	}

	view = edit.begin(1);
	if (!check(view && edit.set_local(view->token, shared) && !edit.set_local(view->token, huge) &&
						!edit.commit(view->token) && inherited() && history.revision() == 1 &&
						history.undo_count() == 0 && history.redo_count() == 0,
				"child overflow rejects the entire group and discards the previously staged candidate")) {
		return false;
	}
	const auto drag = editor.begin_drag(1, Preserve::Local);
	if (!check(drag && editor.update_drag(*drag, { 4, 0, 0 }) &&
						edit.set_local(view->token, shared) && edit.commit(view->token) && !editor.preview(*drag) &&
						history.current().explicit_value(parent) == shared && history.current().explicit_value(child) == shared &&
						poses(8, 16) && history.revision() == 2 && history.undo_count() == 1 && history.redo_count() == 0,
				"one grouped commit writes both overrides, cancels preview and creates exactly one undo entry")) {
		return false;
	}
	view = edit.begin(2);
	if (!check(view && !view->mixed && view->common == shared && !view->mixed_overrides &&
						edit.clear_local(view->token) && editor.undo(2) && !edit.commit(view->token) &&
						inherited() && history.revision() == 3 && history.undo_count() == 0 && history.redo_count() == 1,
				"one Undo restores both inherited values and makes a staged clear stale")) {
		return false;
	}

	view = edit.begin(3);
	if (!check(view && edit.set_local(view->token, shared) && editor.select(3, 1, SelectionScope::Subtree) &&
						!edit.commit(view->token) && inherited() && history.revision() == 3 && history.redo_count() == 1,
				"reselecting the same IDs invalidates the original token at the same history revision")) {
		return false;
	}
	view = edit.begin(3);
	if (!check(view && edit.set_local(view->token, shared) && editor.start_play() &&
						!edit.begin(3) && !edit.commit(view->token),
				"Play blocks grouped edit admission and commit")) {
		return false;
	}
	const auto epoch = editor.runtime().epoch();
	if (!check(epoch && editor.stop_play(epoch) && !edit.commit(view->token) && inherited() &&
						history.revision() == 3 && history.redo_count() == 1,
				"Stop renews authoring selection identity without changing the timeline")) {
		return false;
	}

	if (!check(editor.select(3, 1) && !edit.begin(3), "single-node selection does not start a grouped edit")) {
		return false;
	}
	const auto single = editor.selection();
	if (!check(single && editor.set_local(single->token, { 3, 0, 0 }) && editor.select(4, 1, SelectionScope::Subtree),
				"give one member an explicit override that equals the other's inherited value")) {
		return false;
	}
	view = edit.begin(4);
	return check(view && !view->mixed && view->common == Vec3{ 3, 0, 0 } && view->mixed_overrides &&
						edit.clear_local(view->token) && edit.commit(view->token) && inherited() &&
						editor.undo(5) && history.current().explicit_value(parent) == Vec3{ 3, 0, 0 } &&
						!history.current().explicit_value(child) && poses(3, 6),
				"equal effective values can have mixed overrides and Undo restores exact explicit states");
}

} // namespace egp::native_world_test::multi_edit_cases

inline bool run_multi_edit_cases() {
	return egp::native_world_test::multi_edit_cases::exercises_grouped_local_edit();
}
