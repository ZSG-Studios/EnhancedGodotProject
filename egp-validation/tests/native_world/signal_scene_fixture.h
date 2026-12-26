#pragma once

#include "core/egp_world/authoring_image.h"

#include <array>
#include <cstddef>
#include <memory>
#include <optional>
#include <string_view>
#include <utility>

namespace egp::native_world_test::signal_scene_fixture {

using namespace documents;

inline constexpr Pin entry{ Doc{ 1 }, 1 };
inline constexpr Instance instance{ 1 };
inline constexpr Cell cell{ 1 };
inline constexpr StableId root_id = 100, rover_id = 101, pad_id = 102;
inline constexpr std::array<StableId, 3> relay_ids{ 103, 104, 105 };
inline constexpr StableId diagnostic_id = relay_ids[1];

inline const Key root_key{ instance, {}, Object{ 1 } };
inline const Key rover_key{ instance, {}, Object{ 2 } };
inline const Key pad_key{ instance, {}, Object{ 3 } };
inline const std::array<Key, 3> relay_keys{
	Key{ instance, {}, Object{ 4 } }, Key{ instance, {}, Object{ 5 } }, Key{ instance, {}, Object{ 6 } }
};

// The rover starts at the logical pad position. The visual body lift and
// mast offsets do not belong to the simulation's target coordinates.
inline std::unique_ptr<History> make_history() {
	Scene scene{ entry, instance, {
		{ entry, {
			{ Object{ 1 }, {}, { 0, 0, 0 }, "SignalRecovery" },
			{ Object{ 2 }, {}, { 0, 0, 22 }, "Rover" },
			{ Object{ 3 }, Object{ 1 }, { 0, 0, 22 }, "Landing Pad" },
			{ Object{ 4 }, Object{ 1 }, { -16, 0, 10 }, "West Array" },
			{ Object{ 5 }, Object{ 1 }, { 16, 0, -5 }, "Survey Lab" },
			{ Object{ 6 }, Object{ 1 }, { -12, 0, -22 }, "North Mast" },
		}, {} },
	}, SceneRoles{ { { root_key, "SignalRecovery", SceneNodeRole::scene_root, {} } }, {}, {} } };
	auto draft = Draft::rehydrate(std::move(scene),
			{ { root_key, root_id }, { rover_key, rover_id }, { pad_key, pad_id },
					{ relay_keys[0], relay_ids[0] }, { relay_keys[1], relay_ids[1] }, { relay_keys[2], relay_ids[2] } },
			{}, 105);
	if (!draft) {
		return {};
	}
	return std::make_unique<History>(std::move(*draft));
}

// Independent expected World rows, also usable after cooked startup.
inline Snapshot expected_rows() {
	return {
		{ 100, 0, { 0, 0, 0 } },
		{ 101, 0, { 0, 0, 22 } },
		{ 102, 100, { 0, 0, 22 } },
		{ 103, 100, { -16, 0, 10 } },
		{ 104, 100, { 16, 0, -5 } },
		{ 105, 100, { -12, 0, -22 } },
	};
}

inline bool matches(const History &history) {
	const Draft &draft = history.current();
	const Scene &scene = draft.scene();
	const auto rows = expected_rows();
	if (draft.revision() != 1 || draft.high_water() != 105 || draft.activation_snapshot() != rows ||
			scene.entry.doc != entry.doc || scene.entry.revision != entry.revision || scene.instance != instance ||
			scene.definitions.size() != 1 || !scene.roles || scene.roles->nodes.size() != 1 ||
			!scene.roles->trees.empty() || !scene.roles->sequences.empty()) {
		return false;
	}
	const auto &role = scene.roles->nodes.front();
	const auto &definition = scene.definitions.front();
	if (role.role != SceneNodeRole::scene_root || role.identity != "SignalRecovery" || role.behavior_tree ||
			role.key.scene != instance || !role.key.path.empty() || role.key.object != Object{ 1 } ||
			definition.pin.doc != entry.doc || definition.pin.revision != entry.revision ||
			!definition.placements.empty() || definition.nodes.size() != rows.size()) {
		return false;
	}
	constexpr std::array<std::string_view, 6> labels{
		"SignalRecovery", "Rover", "Landing Pad", "West Array", "Survey Lab", "North Mast"
	};
	for (std::size_t i = 0; i < rows.size(); ++i) {
		const auto &node = definition.nodes[i];
		const auto &row = rows[i];
		const Key key{ instance, {}, Object{ i + 1 } };
		const auto member = draft.member(row.id);
		const auto parent = row.parent ? std::optional{ Object{ 1 } } : std::nullopt;
		if (node.id != key.object || node.label != labels[i] || node.parent != parent || node.local != row.local ||
				draft.id(key) != row.id || !member || member->owner != instance || member->cell != cell ||
				member->placed_root != (row.parent ? row.parent : row.id) || member->order != (row.parent ? i - 2 : i)) {
			return false;
		}
	}
	return true;
}

inline bool exact_bindings(const AuthoringImage &image) {
	if (image.version != 2 || image.revision != 1 || image.high_water != 105 || image.bindings.size() != 6 ||
			!image.overrides.empty() || !image.retained.empty()) {
		return false;
	}
	for (std::size_t i = 0; i < image.bindings.size(); ++i) {
		const auto &binding = image.bindings[i];
		if (binding.key.scene != instance || !binding.key.path.empty() ||
				binding.key.object != Object{ i + 1 } || binding.id != 100 + i) {
			return false;
		}
	}
	return true;
}

// Drop the initial History before reopening. No caller needs to retain the
// source draft or image to cook and inspect the returned owner.
inline std::unique_ptr<History> reopen() {
	auto original = make_history();
	if (!original || !matches(*original)) {
		return {};
	}
	const auto image = encode_authoring(*original);
	original.reset();
	if (!image || !exact_bindings(*image)) {
		return {};
	}
	auto restored = decode_authoring(*image);
	if (!restored || !matches(*restored)) {
		return {};
	}
	const auto roundtrip = encode_authoring(*restored);
	if (!roundtrip || !exact_bindings(*roundtrip)) {
		return {};
	}
	return restored;
}

} // namespace egp::native_world_test::signal_scene_fixture
