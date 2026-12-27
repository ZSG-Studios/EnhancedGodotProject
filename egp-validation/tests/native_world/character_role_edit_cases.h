#pragma once

#include "authoring_image_cases.h"
#include "character_authored_source.h"
#include "core/egp_world/scene_operations.h"

#include <cstddef>
#include <cstdint>
#include <limits>

namespace egp::native_world_test::character_role_edit_cases {

using namespace documents;
using authoring_image_cases::same_scene;

inline const Key player{ Instance{ 9 }, {}, Object{ 1 } };
inline const Key old_actor{ Instance{ 9 }, {}, Object{ 2 } };
inline const Key peer{ Instance{ 9 }, {}, Object{ 3 } };
inline const Key successor{ Instance{ 9 }, {}, Object{ 4 } };
inline const Key alternate{ Instance{ 9 }, {}, Object{ 5 } };

inline SceneRoles roles_for(const Key &actor) {
	return {
		{ { player, "player_root", SceneNodeRole::scene_root, {} },
				{ actor, "new_actor", SceneNodeRole::behavior_player, SceneTreeId{ "departure" } } },
		{ { SceneTreeId{ "departure" }, SceneSequenceId{ "leave" }, {}, {} } },
		{ { SceneSequenceId{ "leave" }, {}, {} } },
	};
}

inline bool binding(const Draft &draft, const Key &key, StableId id) {
	const auto ref = capture_authoring_reference(draft, key);
	return ref && ref->level == Doc{ 1 } && ref->cell == Cell{ 1 } && ref->id == id &&
			!(key < ref->key) && !(ref->key < key);
}

inline bool state(const History &history, const Draft &oracle, std::uint64_t revision,
		std::size_t undo, std::size_t redo, StableId floor, StableId reserved) {
	const auto &draft = history.current();
	const auto saved = history.save_authoring();
	const auto image = saved ? History::reopen_authoring(*saved) : nullptr;
	const bool prior = !oracle.scene().roles;
	return history.revision() == revision && history.undo_count() == undo && history.redo_count() == redo &&
			draft.high_water() == floor && image && image->current().high_water() == reserved &&
			draft.revision() == oracle.revision() && same_scene(draft.scene(), oracle.scene()) &&
			draft.activation_snapshot() == oracle.activation_snapshot() &&
			binding(draft, player, 10) && binding(draft, peer, 30) &&
			(prior ? binding(draft, old_actor, 20) && !draft.id(successor) && !draft.member(40) :
					 binding(draft, successor, 40) && !draft.id(old_actor) && !draft.member(20));
}

inline bool branch(History &history, const Draft &original, const Draft &after, std::uint64_t revision,
		StableId floor, std::size_t redo) {
	const Node node{ alternate.object, player.object, { 0, 3, 0 }, "Character" };
	const auto proposal = stage_behavior_replacement(history, revision, 20, old_actor, node, roles_for(alternate));
	if (!proposal || proposal->selection_before != 20 || proposal->selection_after != 41 ||
			proposal->high_water != 41 || !state(history, original, revision, 0, redo, floor, 40) ||
			!history.commit_bound_scene(revision, *proposal)) {
		return false;
	}
	auto expected = after.scene();
	expected.definitions.front().nodes.back().id = alternate.object;
	expected.roles = roles_for(alternate);
	const auto &draft = history.current();
	return !history.redo(revision + 1) && history.revision() == revision + 1 &&
			history.undo_count() == 1 && history.redo_count() == 0 && draft.revision() == 2 &&
			draft.high_water() == 41 && same_scene(draft.scene(), expected) &&
			binding(draft, player, 10) && binding(draft, peer, 30) && binding(draft, alternate, 41) &&
			!draft.id(old_actor) && !draft.id(successor) && !draft.member(20) && !draft.member(40) &&
			draft.activation_snapshot() == Snapshot{ { 10, 0, { 2, 0, 0 } }, { 30, 10, { 0, 0, 7 } }, { 41, 10, { 0, 3, 0 } } };
}

inline bool run() {
	auto source = character_authored_source::make();
	if (!source) {
		return false;
	}
	auto &history = *source->before;
	const Draft original = history.current();
	const Draft after = source->after->current();
	const Node node{ successor.object, player.object, { 0, 3, 0 }, "Character" };
	const auto roles = roles_for(successor);
	if (!state(history, original, 1, 0, 0, 30, 30) || !state(*source->after, after, 1, 0, 0, 40, 40)) {
		return false;
	}
	const auto candidate = stage_behavior_replacement(history, 1, 20, old_actor, node, roles, 39);
	if (!candidate || candidate->revision != 1 || candidate->selection_before != 20 ||
			candidate->selection_after != 40 || candidate->high_water != 40 || !candidate->overrides.empty() ||
			candidate->ids.size() != 3 || candidate->ids.contains(old_actor) ||
			!candidate->ids.contains(successor) || candidate->ids.at(successor) != 40 ||
			!same_scene(candidate->scene, after.scene()) || after.activation_snapshot() != candidate->records ||
			!state(history, original, 1, 0, 0, 30, 30)) {
		return false;
	}
	for (const auto &[key, id] : candidate->ids) {
		if (after.id(key) != id) {
			return false;
		}
	}
	// Same authored contents, revision and floor. Only the candidate owner differs.
	History twin(original);
	if (twin.commit_bound_scene(1, *candidate) || !state(twin, original, 1, 0, 0, 30, 30) ||
			!history.commit_bound_scene(1, *candidate) || !state(history, after, 2, 1, 0, 40, 40) ||
			!history.undo(2) || !state(history, original, 3, 0, 1, 30, 40)) {
		return false;
	}
	const auto paired = stage_behavior_replacement(twin, 1, 20, old_actor, node, roles, 39);
	if (!paired || !twin.commit_bound_scene(1, *paired) || !twin.undo(2) ||
			!state(twin, original, 3, 0, 1, 30, 40)) {
		return false;
	}
	const auto undone = history.save_authoring();
	const auto unchanged = [&] { return state(history, original, 3, 0, 1, 30, 40); };
	auto broken = roles;
	broken.trees.front().root_task = SceneSequenceId{ "missing" };
	const Key foreign{ Instance{ 19 }, {}, old_actor.object };
	const Node reused{ old_actor.object, player.object, node.local, node.label };
	if (!undone || stage_behavior_replacement(history, 2, 20, old_actor, node, roles) || !unchanged() ||
			stage_behavior_replacement(history, 3, 20, foreign, node, roles) || !unchanged() ||
			stage_behavior_replacement(history, 3, 20, peer, node, roles) || !unchanged() ||
			stage_behavior_replacement(history, 3, 20, old_actor, reused, roles_for(old_actor)) || !unchanged() ||
			stage_behavior_replacement(history, 3, 20, old_actor, node, roles_for(peer)) || !unchanged() ||
			stage_behavior_replacement(history, 3, 20, old_actor, node, broken) || !unchanged() ||
			stage_behavior_replacement(history, 3, 20, old_actor, node, roles, (std::numeric_limits<StableId>::max)()) ||
			!unchanged()) {
		return false;
	}
	// A valid proposal at revision 3 must leave redo available. At 5 its
	// contents and floor still match, so revision alone rules it out.
	const auto stale = stage_behavior_replacement(history, 3, 20, old_actor, node, roles, 39);
	if (!stale || stale->selection_after != 41 || !unchanged() ||
			twin.commit_bound_scene(3, *stale) || !state(twin, original, 3, 0, 1, 30, 40) ||
			!twin.redo(3) || !state(twin, after, 4, 1, 0, 40, 40) ||
			!history.redo(3) || !state(history, after, 4, 1, 0, 40, 40) ||
			!history.undo(4) || !state(history, original, 5, 0, 1, 30, 40) ||
			history.commit_bound_scene(5, *stale) || !state(history, original, 5, 0, 1, 30, 40) ||
			!branch(history, original, after, 5, 30, 1)) {
		return false;
	}
	auto reopened = History::reopen_authoring(*undone);
	return reopened && state(*reopened, original, 1, 0, 0, 40, 40) &&
			branch(*reopened, original, after, 1, 40, 0) && state(*source->after, after, 1, 0, 0, 40, 40);
}

} // namespace egp::native_world_test::character_role_edit_cases

inline bool run_character_role_edit_cases() {
	return egp::native_world_test::character_role_edit_cases::run();
}
