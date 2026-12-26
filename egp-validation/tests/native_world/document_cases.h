#pragma once

#include "core/egp_world/documents.h"

#include <algorithm>
#include <cstdint>
#include <iostream>
#include <vector>

namespace egp::native_world_test::document_cases {

using namespace documents;

inline constexpr Pin scene_pin{ Doc{ 1 }, 1 };
inline constexpr Pin frame_pin{ Doc{ 2 }, 1 };
inline constexpr Pin lamp_pin{ Doc{ 3 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Object root_object{ 1 };
inline constexpr Placement left{ 10 };
inline constexpr Placement right{ 20 };
inline constexpr Placement lamp{ 30 };
inline constexpr Cell west{ 1 };
inline constexpr Cell east{ 2 };

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world documents: " << description << '\n';
	}
	return condition;
}

inline Scene repeated_prefab_scene() {
	return {
		scene_pin,
		instance,
		{
			{ scene_pin, {}, { { left, frame_pin, {}, west }, { right, frame_pin, {}, east } } },
			{ frame_pin, { { root_object, {}, { 2, 0, 0 }, "frame" } }, { { lamp, lamp_pin, root_object, west } } },
			{ lamp_pin, { { root_object, {}, { 0, 3, 0 }, "lamp" } }, {} },
		},
	};
}

struct WorldState {
	Snapshot records;
	std::vector<Event> events;
	std::uint64_t epoch;
	std::uint64_t hash;

	explicit WorldState(const World &world) :
			records(world.snapshot()), events(world.events()), epoch(world.epoch()), hash(world.state_hash()) {}

	bool matches(const World &world) const {
		return records == world.snapshot() && events == world.events() &&
				epoch == world.epoch() && hash == world.state_hash();
	}
};

inline bool check_repeated_spawn() {
	const Draft draft(repeated_prefab_scene());
	World first;
	World second;
	const Snapshot expected{
		{ 1, 0, { 2, 0, 0 } },
		{ 2, 1, { 0, 3, 0 } },
		{ 3, 0, { 2, 0, 0 } },
		{ 4, 3, { 0, 3, 0 } },
	};
	if (!check(draft.id({ instance, { left }, root_object }) == StableId{ 1 } &&
					draft.id({ instance, { left, lamp }, root_object }) == StableId{ 2 } &&
					draft.id({ instance, { right }, root_object }) == StableId{ 3 } &&
					draft.id({ instance, { right, lamp }, root_object }) == StableId{ 4 },
				"repeated placements assign distinct stable IDs by complete placement path") ||
			!check(draft.spawn(first) && draft.spawn(second), "one draft spawns into each fresh World") ||
			!check(first.snapshot() == expected && second.snapshot() == expected &&
							first.state_hash() == second.state_hash() && first.events() == second.events(),
					"fresh spawns produce the expected hierarchy and identical hashes and event sequences") ||
			!check(first.events().size() == expected.size(), "spawn emits one event per entity")) {
		return false;
	}

	for (const Record &record : expected) {
		const Event created{ EventKind::Created, record.id, record.parent };
		if (!check(std::count(first.events().begin(), first.events().end(), created) == 1,
					"each spawned entity reports its expected parent in one Created event")) {
			return false;
		}
	}

	const Handle left_root = first.find(1);
	const Handle left_lamp = first.find(2);
	const Handle right_root = first.find(3);
	const Handle right_lamp = first.find(4);
	const Vec3 lamp_world_position{ 2, 3, 0 };
	const auto left_member = draft.member(2);
	const auto right_member = draft.member(4);
	const WorldState before_retry(first);
	return check(first.parent(left_lamp) == left_root && first.parent(right_lamp) == right_root &&
						first.world_position(left_lamp) == lamp_world_position &&
						first.world_position(right_lamp) == lamp_world_position,
				   "nested prefab roots attach to their own frame and inherit its translation") &&
			check(left_member && left_member->owner == instance && left_member->placed_root == 1 && left_member->cell == west &&
							right_member && right_member->owner == instance && right_member->placed_root == 3 && right_member->cell == east,
					"each nested lamp inherits its own placement's membership") &&
			check(!draft.spawn(first), "repeated spawn into the same World rejects existing IDs") &&
			check(before_retry.matches(first) && first.find(1) == left_root && first.find(2) == left_lamp &&
							first.find(3) == right_root && first.find(4) == right_lamp,
					"duplicate spawn preserves state, events, epoch and handles");
}

inline bool check_rejected(const Scene &scene, const char *description) {
	World world;
	const Handle root = world.create(90, { 7, 0, 0 });
	const Handle child = world.create(91, { 0, 4, 0 }, root);
	const WorldState before(world);
	const auto unchanged = [&] {
		return before.matches(world) && world.find(90) == root && world.find(91) == child &&
				world.alive(root) && world.alive(child) && world.parent(child) == root;
	};
	const Draft draft(scene);
	return check(world.alive(root) && world.alive(child), "rejection fixture starts with a populated World") &&
			check(!draft.save().has_value(), description) &&
			check(!draft.spawn(world) && unchanged(), "rejected draft cannot append or change a populated World") &&
			check(!draft.publish(world) && unchanged(), "rejected draft cannot replace or change a populated World");
}

inline bool check_invalid_hierarchies() {
	Scene duplicate_document = repeated_prefab_scene();
	const Definition repeated_definition = duplicate_document.definitions.back();
	duplicate_document.definitions.push_back(repeated_definition);

	Scene duplicate_object = repeated_prefab_scene();
	duplicate_object.definitions[0].nodes = {
		{ root_object, {}, {}, "first object" },
		{ root_object, {}, {}, "duplicate object" },
	};

	Scene duplicate_placement = repeated_prefab_scene();
	duplicate_placement.definitions[0].placements[1].id = left;

	Scene recursive_prefab = repeated_prefab_scene();
	recursive_prefab.definitions[2].placements.push_back({ Placement{ 40 }, frame_pin, root_object, west });

	Scene cyclic_parent = repeated_prefab_scene();
	cyclic_parent.definitions[1].nodes.push_back({ Object{ 2 }, Object{ 3 }, {}, "cycle A" });
	cyclic_parent.definitions[1].nodes.push_back({ Object{ 3 }, Object{ 2 }, {}, "cycle B" });

	Scene missing_parent = repeated_prefab_scene();
	missing_parent.definitions[1].nodes.push_back({ Object{ 2 }, Object{ 99 }, {}, "dangling parent" });

	Scene missing_attachment = repeated_prefab_scene();
	missing_attachment.definitions[1].placements[0].parent = Object{ 99 };

	return check_rejected(duplicate_document, "duplicate document identities are invalid") &&
			check_rejected(duplicate_object, "duplicate object identities within one definition are invalid") &&
			check_rejected(duplicate_placement, "duplicate placement identities within one definition are invalid") &&
			check_rejected(recursive_prefab, "a cycle between two pinned prefabs is invalid") &&
			check_rejected(cyclic_parent, "an object parent cycle with a valid prefab root is invalid") &&
			check_rejected(missing_parent, "a dangling object parent is invalid") &&
			check_rejected(missing_attachment, "a dangling prefab attachment parent is invalid");
}

} // namespace egp::native_world_test::document_cases

inline bool run_document_cases() {
	using namespace egp::native_world_test::document_cases;
	return check_repeated_spawn() && check_invalid_hierarchies();
}
