#pragma once

#include "authoring_ancestry_cases.h"

namespace egp::native_world_test::replacement_sibling_cases {

using namespace documents;
namespace ancestry = authoring_ancestry_cases;

inline bool same_id_sibling_replacement() {
	using cell_cases::check;
	constexpr Instance a = cell_cases::instance;
	constexpr Instance b{ 8 };
	constexpr Cell cell = cell_cases::west;
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	History source{ Draft(ancestry::fixture_scene(), 10) };
	auto scene = ancestry::fixture_scene();
	scene.instance = b;
	History replacement{ Draft(scene, 10) };
	AuthoringPublisher first(source, levels);
	AuthoringPublisher second(replacement, levels);

	const auto branch = [](const History &host, Instance instance, Placement side) {
		const Key key{ instance, { ancestry::outer, side }, ancestry::root };
		return capture_authoring_reference(host.current(), key);
	};
	const auto old_left = branch(source, a, ancestry::left);
	const auto old_right = branch(source, a, ancestry::right);
	const auto new_left = branch(replacement, b, ancestry::left);
	const auto new_right = branch(replacement, b, ancestry::right);
	const auto same_binding = [&](const AuthoringReference &old_ref, const AuthoringReference &new_ref) {
		return old_ref.key.scene == a && new_ref.key.scene == b && old_ref.level == new_ref.level &&
				old_ref.key.path == new_ref.key.path && old_ref.key.object == new_ref.key.object &&
				old_ref.cell == cell && new_ref.cell == cell && old_ref.id == new_ref.id;
	};
	if (!check(types.freeze() && a != b && old_left && old_right && new_left && new_right &&
						old_left->id != old_right->id && old_left->key.path != old_right->key.path &&
						same_binding(*old_left, *new_left) && same_binding(*old_right, *new_right),
				"distinct sibling paths reuse both stable IDs across instances")) {
		return false;
	}

	const auto issued = first.prepare({ cell });
	if (!check(issued && first.publish(issued) && levels.world() && levels.instance() == a,
				"publish the original assembly")) {
		return false;
	}
	const Handle left = levels.world()->find(old_left->id);
	const Handle right = levels.world()->find(old_right->id);
	const auto still_original = [&](const AuthoringReference &ref, Handle handle) {
		const auto receipt = first.resolve(source, levels, issued);
		if (!receipt || !levels.world()->alive(handle) || levels.world()->find(ref.id) != handle) {
			return false;
		}
		const auto view = observe_authoring_availability(*receipt, ref);
		return view && resolve_authoring_reference(source, ref, *view) == ReferenceDecision::Resolved;
	};
	if (!check(left != right && still_original(*old_left, left) && still_original(*old_right, right),
				"both original siblings resolve before replacement")) {
		return false;
	}
	const auto cancelled = second.prepare({ cell });
	if (!check(cancelled && !second.resolve(replacement, levels, cancelled) && second.cancel(cancelled) &&
						!second.publish(cancelled) && levels.instance() == a &&
						still_original(*old_left, left) && still_original(*old_right, right),
				"cancelling replacement preserves both exact handles and the original publication")) {
		return false;
	}

	const auto ticket = second.prepare({ cell });
	if (!check(ticket && ticket != cancelled && ticket != issued && second.publish(ticket) &&
						levels.world() && levels.instance() == b && levels.world()->epoch() == ticket &&
						!levels.world()->alive(left) && !levels.world()->alive(right) &&
						!first.resolve(source, levels, issued),
				"publishing the replacement retires both handles and the original ticket")) {
		return false;
	}

	// Reacquire a receipt and a live B view for each path. Only the reference
	// changes in the WrongLevel check. Changing hosts would mask that result.
	const auto isolated = [&](const AuthoringReference &old_ref, const AuthoringReference &new_ref) {
		const auto receipt = second.resolve(replacement, levels, ticket);
		if (!receipt || !levels.world()->alive(levels.world()->find(new_ref.id))) {
			return false;
		}
		const auto view = observe_authoring_availability(*receipt, new_ref);
		return view && &view->host == &replacement && view->state == ReferenceAvailability::Loaded &&
				resolve_authoring_reference(replacement, new_ref, *view) == ReferenceDecision::Resolved &&
				!observe_authoring_availability(*receipt, old_ref) &&
				resolve_authoring_reference(replacement, old_ref, *view) == ReferenceDecision::WrongLevel &&
				resolve_authoring_reference(source, old_ref, *view) == ReferenceDecision::WrongHost;
	};
	return check(isolated(*old_left, *new_left) && isolated(*old_right, *new_right),
			"neither old sibling reference follows its stable ID into the replacement level");
}

} // namespace egp::native_world_test::replacement_sibling_cases

inline bool run_replacement_sibling_cases() {
	return egp::native_world_test::replacement_sibling_cases::same_id_sibling_replacement();
}
