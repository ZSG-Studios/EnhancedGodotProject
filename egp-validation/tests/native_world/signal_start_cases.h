#pragma once

#include "signal_scene_fixture.h"
#include "core/egp_world/cooked_scene.h"
#include "core/egp_world/standalone.h"

#include <array>
#include <cstddef>
#include <iostream>
#include <optional>

namespace egp::native_world_test::signal_start_cases {

using namespace documents;
namespace f = signal_scene_fixture;

inline bool matches_named_product(const CookedScene::Data &data, const Snapshot &rows) {
	if (data.entry.doc != f::entry.doc || data.entry.revision != f::entry.revision ||
			data.instance != f::instance || data.root != f::root_id || data.scene != rows ||
			data.nodes.size() != 1 || !data.trees.empty() || !data.sequences.empty()) {
		return false;
	}
	const auto &root = data.nodes.front();
	const auto &binding = root.binding;
	return root.id == f::root_id && binding.identity == "SignalRecovery" &&
			binding.key.scene == f::instance && binding.key.path.empty() &&
			binding.key.object == f::root_key.object && binding.role == SceneNodeRole::scene_root &&
			!binding.behavior_tree && root.member.owner == f::instance &&
			root.member.placed_root == f::root_id && root.member.cell == f::cell && root.member.order == 0;
}

inline std::optional<CookedScene> cook_signal(const Snapshot &rows) {
	const auto history = f::reopen();
	if (!history || history->current().activation_snapshot() != rows) {
		return {};
	}

	const auto revision = history->revision();
	const CookSelection wrong_root(*history, revision, f::entry, f::instance, f::root_key,
			f::rover_id, { { f::root_key, f::root_id } });
	const CookSelection missing_role(*history, revision, f::entry, f::instance, f::root_key, f::root_id, {});
	if (cook_entry(*history, wrong_root) || cook_entry(*history, missing_role)) {
		return {};
	}
	const CookSelection selection(*history, revision, f::entry, f::instance, f::root_key,
			f::root_id, { { f::root_key, f::root_id } });
	auto product = cook_entry(*history, selection);
	if (!product || !product->get() || !matches_named_product(*product->get(), rows)) {
		return {};
	}
	return product;
}

using SceneHandles = std::array<Handle, 6>;

inline std::optional<SceneHandles> live_handles(const Standalone &session, const Snapshot &rows) {
	const auto *world = session.world();
	const auto *data = session.cooked_scene();
	const auto outcome = session.outcome();
	SceneHandles handles{};
	if (!session.running() || !world || !world->epoch() || !data || !matches_named_product(*data, rows) ||
			rows.size() != handles.size() || world->size() != handles.size() || world->snapshot() != rows ||
			!outcome || outcome->scheduled || outcome->completed || outcome->outstanding || outcome->remainder ||
			outcome->state_hash != world->state_hash()) {
		return {};
	}

	const auto root = world->find(f::root_id);
	for (std::size_t i = 0; i < rows.size(); ++i) {
		const auto &row = rows[i];
		const auto handle = world->find(row.id);
		// The only parent is the scene root at the origin. Check live world
		// positions as well as the complete local translations in the snapshot.
		if (!world->alive(handle) || handle.epoch != world->epoch() ||
				world->parent(handle) != (row.parent ? root : Handle{}) ||
				world->world_position(handle) != row.local ||
				session.role(row.id) != (row.id == f::root_id ? &data->nodes.front() : nullptr)) {
			return {};
		}
		handles[i] = handle;
	}
	return handles;
}

inline bool run() {
	const auto rows = f::expected_rows();
	Standalone session;
	std::optional<SceneHandles> first;
	{
		// cook_signal has already dropped its reopened History. This is the
		// sole caller-owned copy of the confirmed launch product.
		const auto product = cook_signal(rows);
		if (!product || !session.start_cooked(*product, RuntimeConfig{}) ||
				session.cooked_scene() != product->get()) {
			return false;
		}
		first = live_handles(session, rows);
		if (!first || session.start_cooked(*product, RuntimeConfig{}) ||
				session.cooked_scene() != product->get() || live_handles(session, rows) != first) {
			return false;
		}
	}
	if (live_handles(session, rows) != first) {
		return false;
	}
	session.stop();
	if (session.running() || session.world() || session.cooked_scene() || session.outcome()) {
		return false;
	}
	for (const auto &row : rows) {
		if (session.role(row.id)) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::signal_start_cases

inline bool run_signal_start_cases() {
	if (!egp::native_world_test::signal_start_cases::run()) {
		std::cerr << "native_world signal start: authored product or live startup state differs\n";
		return false;
	}
	return true;
}
