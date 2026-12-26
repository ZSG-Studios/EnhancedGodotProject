#pragma once

#include "cooked_scene_cases.h"
#include "core/egp_world/inspector.h"
#include "core/egp_world/play_session.h"
#include "core/egp_world/standalone.h"

#include <iostream>
#include <optional>
#include <utility>

namespace egp::native_world_test::prefab_play_cook_cases {

using namespace documents;
namespace nested = cooked_scene_cases;
namespace images = authoring_image_cases;

inline constexpr Vec3 retained{ 0, 6, 0 };
inline constexpr Vec3 discarded{ 0, 8, 0 };

inline Snapshot expected() {
	return { { 19, 83, retained }, { 71, 0, { 2, 0, 0 } }, { 83, 71, { 0, 3, 0 } } };
}

// All three objects share a label and local object ID. Select the leaf by
// stable ID and check the complete placement path before editing its override.
inline std::optional<AuthoringImage> edit_and_save() {
	const auto seed = nested::author();
	if (!seed) {
		return {};
	}
	const auto history = decode_authoring(*seed);
	if (!history) {
		return {};
	}
	Inspector panel(*history);
	if (!panel.select(history->revision(), 19)) {
		return {};
	}
	const auto leaf = panel.inspect();
	if (!leaf || leaf->row.depth != 2 || leaf->row.parent != 83 ||
			!images::same_ordered_key(leaf->target, nested::actor_local) ||
			leaf->explicit_value || leaf->inherited != nested::original_local ||
			!panel.set_local(leaf->token, retained)) {
		return {};
	}
	const auto first = panel.inspect();
	if (!first || first->explicit_value != retained || !panel.set_local(first->token, discarded)) {
		return {};
	}
	const auto changed = panel.inspect();
	if (!changed || changed->effective != discarded || !panel.undo(history->revision()) ||
			panel.set_local(changed->token, discarded)) {
		return {};
	}
	const auto restored = panel.inspect();
	if (!restored || restored->explicit_value != retained || restored->inherited != nested::original_local ||
			history->undo_count() != 1 || history->redo_count() != 1 ||
			history->current().activation_snapshot() != expected()) {
		return {};
	}
	auto saved = encode_authoring(*history);
	if (!saved || saved->version != 2 || saved->overrides.size() != 1 ||
			!images::same_ordered_key(saved->overrides.front().target, nested::actor_local) ||
			saved->overrides.front().value != retained) {
		return {};
	}
	return saved;
}

// Only the saved image crosses the editor boundary. Cook from this reopened
// History while the live Play copy deliberately lacks the assigned actor.
inline std::optional<CookedScene> play_and_export() {
	const auto saved = edit_and_save();
	if (!saved) {
		return {};
	}
	const auto history = decode_authoring(*saved);
	if (!history || history->undo_count() || history->redo_count() ||
			history->current().explicit_value(nested::actor_local) != retained) {
		return {};
	}
	const auto revision = history->revision();
	PlaySession play;
	auto &runtime = play.runtime();
	if (!play.start(*history) || play.source_revision() != revision || runtime.snapshot() != expected()) {
		return {};
	}
	const auto actor = runtime.find(19);
	if (!runtime.alive(actor) || !runtime.destroy(actor) || runtime.alive(actor) || runtime.snapshot().size() != 2) {
		return {};
	}
	const CookSelection selection(*history, revision, nested::entry, nested::instance, nested::root, 71,
			{ { nested::root, 71 }, { nested::actor, 19 } });
	auto product = cook_entry(*history, selection);
	if (!product || !product->get() || product->get()->scene != expected() ||
			!play.cancel(runtime.epoch()) || play.active() || runtime.alive(actor)) {
		return {};
	}
	const auto after = encode_authoring(*history);
	if (!after || !images::same_image(*saved, *after) || history->revision() != revision) {
		return {};
	}
	return product;
}

inline bool matches_launch(const Standalone &session) {
	const auto *world = session.world();
	const auto *scene = session.cooked_scene();
	const auto *actor = session.role(19);
	const auto *root = session.role(71);
	if (!world || !scene || !actor || !root || session.role(83) || !world->alive(world->find(83)) ||
			scene->root != 71 || scene->scene != expected() || world->snapshot() != expected()) {
		return false;
	}
	const SceneRoles graph{ { actor->binding, root->binding }, scene->trees, scene->sequences };
	return actor->id == 19 && root->id == 71 && images::same_roles(graph, nested::authored_roles());
}

inline bool run() {
	Standalone session;
	{
		auto product = play_and_export();
		if (!product) {
			std::cerr << "native_world prefab: Inspector, reopen, Play or cook failed\n";
			return false;
		}
		RuntimeConfig config;
		config.duration = 10;
		config.max_ticks_per_batch = 1;
		if (!session.start_cooked(*product, std::move(config))) {
			std::cerr << "native_world prefab: fresh cooked startup failed\n";
			return false;
		}
	}
	// The caller's product and all editor and Play owners have been released.
	if (!matches_launch(session) || !session.advance(10) || !matches_launch(session)) {
		return false;
	}
	const auto result = session.outcome();
	session.stop();
	return result && result->scheduled == 1 && result->completed == 1 && !result->outstanding && !result->remainder &&
			!session.running() && !session.world() && !session.cooked_scene() && !session.role(19) && !session.outcome();
}

} // namespace egp::native_world_test::prefab_play_cook_cases

inline bool run_prefab_play_cook_cases() {
	return egp::native_world_test::prefab_play_cook_cases::run();
}
