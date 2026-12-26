#pragma once

#include "scene_role_record_cases.h"
#include "core/egp_world/cooked_scene.h"
#include "core/egp_world/standalone.h"

#include <cstddef>
#include <iostream>
#include <optional>
#include <utility>

namespace egp::native_world_test::cooked_start_cases {

namespace roles = scene_role_record_cases;

inline constexpr StableId root_id = 71;
inline constexpr StableId actor_id = 19;
inline constexpr StableId unrelated_id = 999;

inline std::optional<documents::CookedScene> cook_v2_fixture() {
	const auto record = roles::author();
	if (!record || record->version != 2) {
		return {};
	}
	const auto history = roles::reopen(*record);
	if (!history || !roles::membership(history->current()) ||
			!roles::roles_match(history->current().scene(), {})) {
		return {};
	}
	const documents::CookSelection selection(*history, history->revision(), roles::entry,
			roles::instance, roles::game, root_id, { { roles::player, actor_id }, { roles::game, root_id } });
	return documents::cook_entry(*history, selection);
}

inline RuntimeConfig config_for(std::size_t workers) {
	RuntimeConfig config;
	config.workers = workers;
	config.duration = 10;
	config.max_ticks_per_batch = 2;
	return config;
}

inline RuntimeConfig prefilled_config() {
	auto config = config_for(1);
	config.scene = { { unrelated_id, 0, {} } };
	return config;
}

inline RuntimeConfig late_failure_config() {
	auto config = config_for(1);
	// Clock startup runs after the World, components, tags and graph exist.
	config.duration = 0;
	return config;
}

inline RuntimeConfig terminal_config() {
	auto config = config_for(1);
	config.systems = {
		{ { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ unrelated_id } }; } }, {}, {}, {} },
	};
	return config;
}

struct LiveMembers {
	Handle root;
	Handle actor;
};

inline std::optional<LiveMembers> initial_members(const Standalone &session) {
	const World *world = session.world();
	const auto outcome = session.outcome();
	if (!session.running() || !world || !outcome || outcome->scheduled || outcome->completed ||
			outcome->outstanding || outcome->remainder || outcome->state_hash != world->state_hash()) {
		return {};
	}
	const Snapshot expected{ { actor_id, root_id, roles::edited }, { root_id, 0, { 2, 0, 0 } } };
	const Handle root = world->find(root_id);
	const Handle actor = world->find(actor_id);
	if (world->snapshot() != expected || !world->alive(root) || !world->alive(actor) ||
			world->parent(actor) != root || world->world_position(actor) != Vec3{ 2, 4, 0 }) {
		return {};
	}
	return LiveMembers{ root, actor };
}

inline bool distinct_sessions(const Standalone &first, const LiveMembers &first_members,
		const Standalone &second, const LiveMembers &second_members) {
	const World *a = first.world();
	const World *b = second.world();
	return a && b && a->epoch() != b->epoch() &&
			!a->alive(second_members.root) && !a->alive(second_members.actor) &&
			!b->alive(first_members.root) && !b->alive(first_members.actor);
}

inline bool closed(const Standalone &session) {
	return !session.running() && !session.world() && !session.outcome() &&
			!session.cooked_scene() && !session.role(root_id) && !session.role(actor_id);
}

inline bool roles_visible(const Standalone &session) {
	const auto *entry = session.cooked_scene();
	const auto *root = session.role(root_id);
	const auto *actor = session.role(actor_id);
	if (!entry || !root || !actor || session.role(unrelated_id) ||
			entry->entry.doc != roles::entry.doc || entry->entry.revision != roles::entry.revision ||
			entry->instance != roles::instance || entry->root != root_id || entry->nodes.size() != 2 ||
			entry->nodes[0].id != actor_id || entry->nodes[1].id != root_id ||
			entry->trees.size() != 1 || entry->sequences.size() != 1) {
		return false;
	}
	const auto &tree = entry->trees.front();
	const auto &sequence = entry->sequences.front();
	const Snapshot expected{ { actor_id, root_id, roles::edited }, { root_id, 0, { 2, 0, 0 } } };
	return root->id == root_id && root->binding.identity == "scene_17" &&
			roles::images::same_ordered_key(root->binding.key, roles::game) &&
			root->binding.role == documents::SceneNodeRole::scene_root && !root->binding.behavior_tree &&
			actor->id == actor_id && actor->binding.identity == "actor_53" &&
			roles::images::same_ordered_key(actor->binding.key, roles::player) &&
			actor->binding.role == documents::SceneNodeRole::behavior_player &&
			actor->binding.behavior_tree == tree.identity && tree.identity.value == "behavior_28" &&
			tree.root_task == sequence.identity && sequence.identity.value == "task_89" &&
			entry->scene == expected;
}

inline bool check_independent_sessions() {
	Standalone serial;
	Standalone parallel;
	{
		auto cooked = cook_v2_fixture();
		if (!cooked || !cooked->get() || !closed(serial) || !closed(parallel)) {
			return false;
		}
		const auto destination = std::move(*cooked);
		Standalone refused;
		// The optional remains engaged; its moved-from product has no data.
		if (!cooked || cooked->get() || !destination.get() || !closed(refused) ||
				refused.start_cooked(*cooked, config_for(1)) || !closed(refused) || refused.advance(10)) {
			return false;
		}
		if (!serial.start_cooked(destination, config_for(1)) ||
				!parallel.start_cooked(destination, config_for(2))) {
			return false;
		}
		const auto before = initial_members(serial);
		if (!before || serial.start_cooked(destination, config_for(2))) {
			return false;
		}
		const auto after = initial_members(serial);
		if (!after || after->root != before->root || after->actor != before->actor) {
			return false;
		}
	}
	const auto first = initial_members(serial);
	const auto second = initial_members(parallel);
	if (!first || !second || !roles_visible(serial) || !roles_visible(parallel) ||
			!distinct_sessions(serial, *first, parallel, *second) ||
			!serial.advance(35) || !parallel.advance(35)) {
		return false;
	}
	const auto a = serial.outcome();
	const auto b = parallel.outcome();
	if (!a || !b || a->scheduled != 3 || a->completed != 2 || a->outstanding != 1 || a->remainder != 5 ||
			a->scheduled != b->scheduled || a->completed != b->completed ||
			a->outstanding != b->outstanding || a->remainder != b->remainder ||
			a->state_hash != b->state_hash || !roles_visible(serial) || !roles_visible(parallel)) {
		return false;
	}
	serial.stop();
	return closed(serial) && !serial.advance(0) && roles_visible(parallel) &&
			parallel.world() && parallel.world()->find(actor_id) == second->actor;
}

inline bool check_destroyed_role() {
	Standalone session;
	{
		const auto cooked = cook_v2_fixture();
		auto config = config_for(1);
		config.systems = {
			{ { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ actor_id } }; } }, {}, {}, {} },
		};
		if (!cooked || !session.start_cooked(*cooked, std::move(config))) {
			return false;
		}
	}
	const auto members = initial_members(session);
	if (!members || !roles_visible(session) || !session.advance(10)) {
		return false;
	}

	const auto *world = session.world();
	const auto outcome = session.outcome();
	const auto *root = session.role(root_id);
	const auto *launch = session.cooked_scene();
	const Snapshot live_expected{ { root_id, 0, { 2, 0, 0 } } };
	const Snapshot launch_expected{ { actor_id, root_id, roles::edited }, { root_id, 0, { 2, 0, 0 } } };
	if (!session.running() || !world || !outcome || outcome->scheduled != 1 || outcome->completed != 1 ||
			outcome->outstanding != 0 || outcome->remainder != 0 || world->snapshot() != live_expected ||
			world->find(actor_id) != Handle{} || world->alive(members->actor) || session.role(actor_id) ||
			world->find(root_id) != members->root || !root || root->id != root_id ||
			root->binding.identity != "scene_17" || root->binding.role != documents::SceneNodeRole::scene_root ||
			!launch || launch->root != root_id || launch->scene != launch_expected ||
			launch->nodes.size() != 2 || launch->nodes[0].id != actor_id ||
			launch->nodes[0].binding.identity != "actor_53" || launch->nodes[1].id != root_id) {
		return false;
	}
	session.stop();
	return closed(session);
}

inline bool check_failure_visibility() {
	Standalone terminal;
	{
		const auto cooked = cook_v2_fixture();
		if (!cooked) {
			return false;
		}
		Standalone mixed;
		Standalone late;
		if (mixed.start_cooked(*cooked, prefilled_config()) || !closed(mixed) || mixed.advance(10) ||
				late.start_cooked(*cooked, late_failure_config()) || !closed(late) || late.advance(10) ||
				!terminal.start_cooked(*cooked, terminal_config())) {
			return false;
		}
	}
	return initial_members(terminal).has_value() && roles_visible(terminal) &&
			!terminal.advance(10) && closed(terminal) && !terminal.advance(0);
}

} // namespace egp::native_world_test::cooked_start_cases

inline bool run_cooked_start_cases() {
	using namespace egp::native_world_test::cooked_start_cases;
	if (!check_independent_sessions()) {
		std::cerr << "native_world cooked start: independent sessions or owned role bindings differ\n";
		return false;
	}
	if (!check_destroyed_role()) {
		std::cerr << "native_world cooked start: destroyed role or retained launch data differs\n";
		return false;
	}
	if (!check_failure_visibility()) {
		std::cerr << "native_world cooked start: failed or terminal startup published state\n";
		return false;
	}
	return true;
}
