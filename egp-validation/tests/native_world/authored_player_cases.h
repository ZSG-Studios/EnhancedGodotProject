#pragma once

#include "core/egp_world/scene_player_launch.h"

#include <cstddef>
#include <iostream>
#include <optional>
#include <utility>

namespace egp::native_world_test::authored_player_cases {

using namespace documents;

inline RuntimeConfig config(std::size_t workers) {
	RuntimeConfig result;
	result.workers = workers;
	result.duration = 10;
	result.max_ticks_per_batch = 2;
	return result;
}

inline bool empty(const Standalone &session) {
	return !session.running() && !session.world() && !session.cooked_scene() &&
			!session.outcome() && !session.role(70) && !session.player(70);
}

inline bool at(const Standalone &session, Handle actor, Handle foreign,
		FixedStep::Count tick, FixedStep::Count remainder) {
	const auto *world = session.world();
	const auto *node = session.role(70);
	const auto player = session.player(70);
	const auto outcome = session.outcome();
	const Key key{ Instance{ 7 }, { Placement{ 10 } }, Object{ 3 } };
	if (!session.running() || !world || !node || !player || !outcome ||
			node->binding.role != SceneNodeRole::behavior_player || node->binding.identity != "traveller_actor" ||
			node->binding.key < key || key < node->binding.key ||
			!node->binding.behavior_tree || node->binding.behavior_tree->value != "departure") {
		return false;
	}
	const Snapshot expected{
		{ 20, 40, { 0, 0, 5 } },
		{ 40, 0, { 2, 0, 0 } },
		{ 70, 40, { 0, 3, 0 } },
		{ 90, 0, { -6, 0, 0 } },
	};
	return world->snapshot() == expected && !session.role(20) && !session.role(90) &&
			world->epoch() == actor.epoch && world->alive(actor) && !world->alive(foreign) &&
			world->find(70) == actor && world->parent(actor) == world->find(40) &&
			player->actor == actor && player->last_tick == tick &&
			!session.player(20) && !session.player(40) && !session.player(90) &&
			outcome->scheduled == tick && outcome->completed == tick && !outcome->outstanding &&
			outcome->remainder == remainder && outcome->state_hash == world->state_hash();
}

struct LaunchInputs {
	SceneExportEntry entry;
	CookedScene recook;
	SceneRoles expected;
	Key root;
	Key actor;
	Key sibling;
	Key local;
};

inline std::optional<LaunchInputs> issue() {
	const Pin entry_pin{ Doc{ 101 }, 1 };
	const Pin prefab{ Doc{ 103 }, 1 };
	const Instance host{ 7 };
	const Key root{ host, {}, Object{ 1 } };
	const Key local{ host, {}, Object{ 2 } };
	const Key actor{ host, { Placement{ 10 } }, Object{ 3 } };
	const Key sibling{ host, { Placement{ 20 } }, Object{ 3 } };
	const SceneTreeId departure{ "departure" };
	const SceneSequenceId start{ "depart_task" };
	Scene scene{ entry_pin, host, {
		{ entry_pin, { { Object{ 1 }, {}, { 2, 0, 0 }, "Traveller" },
						 { Object{ 2 }, {}, { -6, 0, 0 }, "Local" } },
			{ { Placement{ 10 }, prefab, Object{ 1 }, Cell{ 1 } },
					{ Placement{ 20 }, prefab, Object{ 1 }, Cell{ 1 } } } },
		{ prefab, { { Object{ 3 }, {}, { 0, 3, 0 }, "Child" } }, {} },
	}, SceneRoles{
		{ { root, "traveller", SceneNodeRole::scene_root, {} },
				{ actor, "traveller_actor", SceneNodeRole::behavior_player, departure } },
		{ { departure, start, {}, {} } },
		{ { start, {}, {} } },
	} };
	const Target offset{ sibling, Component::transform, Field::local, {} };
	auto draft = Draft::rehydrate(std::move(scene), { { root, 40 }, { local, 90 }, { actor, 70 }, { sibling, 20 } },
			{ { offset, { 0, 0, 5 } } }, 170);
	if (!draft) {
		return {};
	}
	EditorSession editor(std::move(*draft));
	const auto &history = editor.history();
	const LocalBounds box{ { -0.5, -0.5, -0.5 }, { 0.5, 0.5, 0.5 } };
	const auto frame = editor.capture({ { 20, box }, { 40, box }, { 70, box }, { 90, box } });
	if (!frame) {
		return {};
	}
	const CookSelection selection(history, history.revision(), entry_pin, host, root, 40, { { root, 40 }, { actor, 70 } });
	const auto entry = pick_and_export_entry(editor, frame, { { 2, 3, 2 }, { 0, 0, -1 } }, selection);
	const auto recook = cook_entry(history, selection);
	if (!entry || !entry->get() || !recook || !recook->get()) {
		return {};
	}

	// Author the comparison independently of both cooked products.
	const SceneTreeId tree{ "departure" };
	const SceneSequenceId task{ "depart_task" };
	const SceneRoles expected{
		{ { root, "traveller", SceneNodeRole::scene_root, {} },
				{ actor, "traveller_actor", SceneNodeRole::behavior_player, tree } },
		{ { tree, task, {}, {} } },
		{ { task, {}, {} } },
	};
	return LaunchInputs{ *entry, *recook, expected, root, actor, sibling, local };
}

inline bool run() {
	Standalone serial, parallel;
	Handle a{}, b{};
	{
		// The editor, History, frame and selection expired before any preflight.
		const auto inputs = issue();
		if (!inputs) {
			return false;
		}
		const auto &[entry, other, expected, root, actor, sibling, local] = *inputs;
		const auto *data = entry.get();
		if (!data || data->picked != 70) {
			return false;
		}
		const auto &rows = data->rows;
		if (rows.size() != 4 || rows[0].id != 20 || rows[1].id != 40 || rows[2].id != 70 || rows[3].id != 90 ||
				rows[0].label != "Child" || rows[2].label != rows[0].label ||
				rows[0].key < sibling || sibling < rows[0].key || rows[2].key < actor || actor < rows[2].key ||
				rows[3].key < local || local < rows[3].key) {
			return false;
		}
		const auto &issued = data->product;
		if (!entry.matches(issued, expected) || !other.get() || other.get() == issued.get() ||
				other.get()->scene != issued.get()->scene || entry.matches(other, expected)) {
			return false;
		}
		// Each refused preflight must leave the same one-shot owner usable.
		auto wrong_task = expected;
		wrong_task.trees.front().root_task = SceneSequenceId{ "arrive_task" };
		if (launch_scene_player(serial, entry, issued, wrong_task, actor, config(1)) || !empty(serial) ||
				launch_scene_player(serial, entry, other, expected, actor, config(1)) || !empty(serial) ||
				launch_scene_player(serial, entry, issued, expected, sibling, config(1)) || !empty(serial) ||
				launch_scene_player(serial, entry, issued, expected, local, config(1)) || !empty(serial) ||
				launch_scene_player(serial, entry, issued, expected, root, config(1)) || !empty(serial)) {
			return false;
		}
		const auto first = launch_scene_player(serial, entry, issued, expected, actor, config(1));
		const auto second = launch_scene_player(parallel, entry, issued, expected, actor, config(2));
		if (!first || !second || first->picked != 70 || second->picked != 70 ||
				first->player.last_tick || second->player.last_tick ||
				serial.cooked_scene() != issued.get() || parallel.cooked_scene() != issued.get()) {
			return false;
		}
		a = first->player.actor;
		b = second->player.actor;
	}

	// Both sessions now retain the issue independently of the editor and caller.
	if (a.epoch == b.epoch || !at(serial, a, b, 0, 0) || !at(parallel, b, a, 0, 0) ||
			serial.cooked_scene() != parallel.cooked_scene() ||
			!serial.advance(10) || !at(serial, a, b, 1, 0) || !at(parallel, b, a, 0, 0) ||
			!parallel.advance(5) || !at(serial, a, b, 1, 0) || !at(parallel, b, a, 0, 5) ||
			!parallel.advance(15) || !at(serial, a, b, 1, 0) || !at(parallel, b, a, 2, 0)) {
		return false;
	}
	serial.stop();
	if (!empty(serial) || !at(parallel, b, a, 2, 0) || !parallel.advance(10) ||
			!at(parallel, b, a, 3, 0) || !empty(serial)) {
		return false;
	}
	parallel.stop();
	return empty(parallel) && empty(serial);
}

} // namespace egp::native_world_test::authored_player_cases

inline bool run_authored_player_cases() {
	if (!egp::native_world_test::authored_player_cases::run()) {
		std::cerr << "native_world authored player: issued pick or independent session mismatch\n";
		return false;
	}
	return true;
}
