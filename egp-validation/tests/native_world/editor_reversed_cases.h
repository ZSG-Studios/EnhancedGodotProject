#pragma once

#include "editor_cook_fixture.h"
#include "core/egp_world/standalone.h"

#include <utility>

namespace egp::native_world_test::editor_reversed_cases {

using namespace documents;
namespace fixture = editor_cook_fixture;
namespace nested = cooked_scene_cases;

// Reuse the already launched B and independent rows. Only the alternate graph needs a new cook.
inline bool check(const AuthoringImage &saved, std::size_t field_limit, const Draft &original,
		const Snapshot &rows, const Standalone &fresh, bool (&at_tick_zero)(const Standalone &),
		bool (&matches_reopened)(const Standalone &, const Draft &, const Snapshot &)) {
	if (!saved.scene.roles || saved.scene.roles->trees.size() != 1 || !at_tick_zero(fresh) ||
			rows != fixture::expected_rows(fixture::pose_b) || !matches_reopened(fresh, original, rows)) {
		return false;
	}
	auto reversed = saved;
	auto &children = reversed.scene.roles->trees.front().child_ids;
	if (children.size() != 2 || children[0] != "right" || children[1] != "left") {
		return false;
	}
	std::swap(children[0], children[1]);
	const auto history = decode_authoring(reversed, field_limit);
	if (!history || history->current().explicit_value(nested::actor_local) != fixture::pose_b.local) {
		return false;
	}
	const CookSelection selection(*history, history->revision(), nested::entry, nested::instance,
			nested::root, fixture::root_id, { { nested::root, fixture::root_id }, { nested::actor, fixture::actor_id } });
	const auto product = cook_entry(*history, selection);
	Standalone alternate;
	if (!product || !alternate.start_cooked(*product, RuntimeConfig{}) || !at_tick_zero(alternate)) {
		return false;
	}
	const auto *data = alternate.cooked_scene();
	const auto *world = alternate.world();
	if (!data || data != product->get() || data == fresh.cooked_scene() || data->trees.size() != 1 ||
			data->trees.front().child_ids != children || !world || !fresh.world() ||
			world->epoch() == fresh.world()->epoch() || data->scene != rows || world->snapshot() != rows) {
		return false;
	}
	const auto actor = world->find(fixture::actor_id);
	const auto &changed = history->current();
	const bool matched = world->alive(actor) && world->world_position(actor) == fixture::pose_b.projected &&
			matches_reopened(alternate, changed, rows) && !matches_reopened(alternate, original, rows) &&
			!matches_reopened(fresh, changed, rows);
	alternate.stop();
	return matched && !alternate.world() && !alternate.cooked_scene() && matches_reopened(fresh, original, rows);
}

} // namespace egp::native_world_test::editor_reversed_cases
