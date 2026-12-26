#pragma once

#include "core/egp_world/documents.h"

#include <iostream>
#include <utility>

namespace egp::native_world_test::scene_role_membership_cases {

using namespace documents;

inline constexpr Pin entry{ Doc{ 31 }, 4 }, prefab{ Doc{ 32 }, 6 };
inline constexpr Instance instance{ 9 };
inline constexpr Object object{ 7 };
inline const Key root{ instance, {}, object };
inline const Key left{ instance, { Placement{ 3 } }, object };
inline const Key right{ instance, { Placement{ 9 } }, object };

inline Scene authored() {
	// Same object number and label in both definitions. Placement, binding
	// and stable ID order are deliberately different.
	return { entry, instance, {
		{ entry, { { object, {}, { 2, 0, 0 }, "same" } }, {
			{ Placement{ 9 }, prefab, object, Cell{ 2 } },
			{ Placement{ 3 }, prefab, object, Cell{ 3 } },
		} },
		{ prefab, { { object, {}, { 0, 3, 0 }, "same" } }, {} },
	}, SceneRoles{
		{
			{ right, " right ", SceneNodeRole::behavior_player, SceneTreeId{ "tree" } },
			{ root, "origin", SceneNodeRole::scene_root, {} },
			{ left, "left", SceneNodeRole::behavior_player, SceneTreeId{ "tree" } },
		},
		{ { SceneTreeId{ "tree" }, SceneSequenceId{ "start" }, { "leaf" }, { "z", "a" } } },
		{
			{ SceneSequenceId{ "leaf" }, {}, {} },
			{ SceneSequenceId{ "start" }, { "leaf" }, {} },
		},
	} };
}

inline bool exact(const Draft &draft) {
	const auto &roles = draft.scene().roles;
	if (!roles || roles->nodes.size() != 3 || roles->trees.size() != 1 || roles->sequences.size() != 2) {
		return false;
	}
	const auto &nodes = roles->nodes;
	const auto &tree = roles->trees.front();
	const auto &tasks = roles->sequences;
	const auto a = draft.member(19);
	const auto b = draft.member(83);
	const Snapshot expected{ { 19, 71, { 0, 3, 0 } }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } } };
	return draft.activation_snapshot() == expected && draft.high_water() == 100 &&
			draft.id(right) == 83 && draft.id(root) == 71 && draft.id(left) == 19 &&
			a && b && a->placed_root == 71 && b->placed_root == 71 && a->order == 1 && b->order == 0 &&
			draft.id(nodes[0].key) == 83 && nodes[0].identity == " right " &&
			draft.id(nodes[1].key) == 71 && nodes[1].identity == "origin" &&
			draft.id(nodes[2].key) == 19 && nodes[2].identity == "left" &&
			nodes[0].role == SceneNodeRole::behavior_player && nodes[2].role == nodes[0].role &&
			nodes[1].role == SceneNodeRole::scene_root && !nodes[1].behavior_tree &&
			nodes[0].behavior_tree == tree.identity && nodes[2].behavior_tree == tree.identity &&
			tree.identity.value == "tree" && tree.root_task.value == "start" &&
			tree.child_ids == std::vector<std::string>{ "leaf" } && tree.override_names == std::vector<std::string>{ "z", "a" } &&
			tasks[0].identity.value == "leaf" && tasks[0].child_ids.empty() &&
			tasks[1].identity == tree.root_task && tasks[1].child_ids == tree.child_ids;
}

inline bool replacement_key(const Draft &original) {
	// A fresh document can reuse 83 for another placement. Keep the entire
	// spatial snapshot identical and change only the key in the paired check.
	const Key replacement{ instance, { Placement{ 8 } }, object };
	auto scene = authored();
	scene.definitions[0].placements[0].id = Placement{ 8 };
	const std::map<Key, StableId> ids{ { root, 71 }, { left, 19 }, { replacement, 83 } };
	if (Draft::rehydrate(scene, ids, {}, 100)) return false;
	scene.roles->nodes[0].key = replacement;
	const auto corrected = Draft::rehydrate(scene, ids, {}, 100);
	return corrected && !corrected->id(right) && corrected->id(replacement) == 83 &&
			corrected->id(left) == 19 && corrected->activation_snapshot() == original.activation_snapshot() &&
			corrected->scene().roles && corrected->scene().roles->nodes.size() == 3 &&
			corrected->scene().roles->nodes[0].identity == " right " &&
			corrected->id(corrected->scene().roles->nodes[0].key) == 83;
}

inline bool retarget_player() {
	auto scene = authored();
	const Object other{ 8 };
	scene.definitions[0].nodes.push_back({ other, {}, {}, "same" });
	scene.definitions[0].placements.push_back({ Placement{ 5 }, prefab, other, Cell{ 4 } });
	const Key outside{ instance, { Placement{ 5 } }, object };
	const Key other_root{ instance, {}, other };
	const Draft valid(scene);
	const auto id = valid.id(outside);
	const auto member = id ? valid.member(*id) : std::nullopt;
	if (!member || valid.id(other_root) != member->placed_root || valid.id(root) == member->placed_root) {
		return false;
	}
	// All three placements remain live. Only the role target changes.
	scene.roles->nodes[0].key = outside;
	return !Draft(std::move(scene)).save();
}

inline bool run() {
	const auto source = authored();
	const std::map<Key, StableId> ids{ { root, 71 }, { left, 19 }, { right, 83 } };
	auto draft = Draft::rehydrate(source, ids, {}, 100);
	if (!draft || !exact(*draft) || !replacement_key(*draft) || !retarget_player() ||
			!draft->rename(prefab, object, "renamed") || !exact(*draft)) {
		return false;
	}
	const auto revision = draft->revision();
	if (draft->rename(prefab, object, "stale") || draft->revision() != revision ||
			draft->scene().definitions[1].nodes[0].label != "renamed" || !exact(*draft)) {
		return false;
	}
	const auto saved = draft->save();
	if (!saved || !exact(Draft(*saved))) {
		return false;
	}

	auto plain = source;
	plain.roles.reset();
	const Draft baseline(plain, 10);
	const Draft assigned(source, 10);
	auto minimal = source;
	minimal.roles = SceneRoles{ { { root, "origin", SceneNodeRole::scene_root, {} } }, {}, {} };
	if (!baseline.activation_snapshot() || assigned.activation_snapshot() != baseline.activation_snapshot() ||
			assigned.id(root) != 10 || assigned.id(left) != 11 || assigned.id(right) != 12 ||
			Draft(minimal, 10).activation_snapshot() != baseline.activation_snapshot()) {
		return false;
	}

	World world;
	if (!draft->publish(world)) return false;
	const auto before = world.snapshot();
	const auto events = world.events();
	const auto epoch = world.epoch();
	const auto handle = world.find(19);
	const auto refused = [&](const char *reason, Scene scene) {
		// The same spatial input and complete ID map must work without roles.
		auto spatial = scene;
		spatial.roles.reset();
		const Draft invalid(scene, 10);
		if (!Draft::rehydrate(std::move(spatial), ids, {}, 100) || Draft::rehydrate(std::move(scene), ids, {}, 100) ||
				invalid.save() || invalid.activation_snapshot() || invalid.id(root) || invalid.member(10) ||
				invalid.publish(world) || world.epoch() != epoch || world.find(19) != handle ||
				world.snapshot() != before || world.events() != events) {
			std::cerr << "native_world scene role membership: " << reason << '\n';
			return false;
		}
		return true;
	};
	auto detached = source;
	detached.definitions[0].placements[0].parent.reset();
	if (!refused("different placed root", detached)) return false;
	detached.roles->nodes[0] = { right, " right ", SceneNodeRole::scene_root, {} };
	if (!refused("two distinct roots", detached)) return false;
	minimal.roles->nodes.front().key = left;
	if (!refused("parented root", minimal)) return false;

	const auto reject = [&](const char *reason, auto change) {
		auto copy = source;
		change(*copy.roles);
		return refused(reason, std::move(copy));
	};
	return reject("empty membership", [](SceneRoles &r) { r = {}; }) &&
			reject("missing root", [](auto &r) { r.nodes.erase(r.nodes.begin() + 1); }) &&
			reject("duplicate key", [](auto &r) { r.nodes[0].key = left; }) &&
			reject("foreign instance", [](auto &r) { r.nodes[0].key.scene = Instance{ 8 }; }) &&
			reject("missing placement", [](auto &r) { r.nodes[0].key.path[0] = Placement{ 8 }; }) &&
			reject("missing object", [](auto &r) { r.nodes[0].key.object = Object{ 8 }; }) &&
			reject("duplicate identity", [](auto &r) { r.nodes[0].identity = "left"; }) &&
			reject("blank identity", [](auto &r) { r.nodes[0].identity = " \xe3\x80\x80\t"; }) &&
			reject("unknown role", [](auto &r) { r.nodes[0].role = SceneNodeRole::unknown; }) &&
			reject("unrecognized role", [](auto &r) { r.nodes[0].role = SceneNodeRole{ 99 }; }) &&
			reject("root with tree", [](auto &r) { r.nodes[1].behavior_tree = SceneTreeId{ "tree" }; }) &&
			reject("player without tree", [](auto &r) { r.nodes[0].behavior_tree.reset(); }) &&
			reject("dangling player", [](auto &r) { r.nodes[0].behavior_tree = SceneTreeId{ "absent" }; }) &&
			reject("blank linked tree", [](auto &r) {
				r.trees[0].identity.value = " ";
				r.nodes[0].behavior_tree = r.nodes[2].behavior_tree = r.trees[0].identity;
			}) &&
			reject("sequence as tree", [](auto &r) { r.nodes[0].behavior_tree = SceneTreeId{ "leaf" }; }) &&
			reject("duplicate tree", [](auto &r) { r.trees.push_back(r.trees.front()); }) &&
			reject("unreferenced tree", [](auto &r) { r.trees.push_back({ { "extra" }, { "start" }, {}, {} }); }) &&
			reject("tree as task", [](auto &r) { r.trees[0].root_task.value = "tree"; }) &&
			reject("missing task", [](auto &r) { r.trees[0].root_task.value = "absent"; }) &&
			reject("duplicate task", [](auto &r) { r.sequences.push_back(r.sequences.front()); }) &&
			reject("unreachable task", [](auto &r) { r.sequences.push_back({ { "unused" }, {}, {} }); }) &&
			reject("missing child", [](auto &r) { r.sequences[1].child_ids = { "absent" }; }) &&
			reject("duplicate child", [](auto &r) { r.sequences[1].child_ids.push_back("leaf"); }) &&
			reject("repeated root edge", [](auto &r) { r.trees[0].child_ids = { "start" }; }) &&
			reject("task cycle", [](auto &r) { r.sequences[0].child_ids = { "start" }; }) &&
			reject("duplicate override", [](auto &r) { r.trees[0].override_names = { "x", "x" }; }) &&
			reject("blank override", [](auto &r) { r.sequences[1].override_names = { " " }; }) &&
			reject("cross-kind identity", [](auto &r) { r.nodes[0].identity = "leaf"; });
}

} // namespace egp::native_world_test::scene_role_membership_cases

inline bool run_scene_role_membership_cases() {
	return egp::native_world_test::scene_role_membership_cases::run();
}
