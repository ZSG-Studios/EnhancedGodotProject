#pragma once

#include "cell_tag_resume_cases.h"

namespace egp::native_world_test::cell_tag_dormant_cases {

using namespace cell_cases;
using cell_tag_resume_cases::a;
using cell_tag_resume_cases::b;
using cell_tag_resume_cases::c;
using cell_tag_resume_cases::revisions;

inline constexpr Cell north{ 3 };
inline constexpr StableId north_root = 14, north_child = 15;

struct Fork {
	LevelResume proof;
	WorldCheckpoint partial;
	WorldCheckpoint complete;
	Handle survivor;
	Handle first;
	Handle second;
};

inline std::optional<Fork> save() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !types.freeze()) {
		return std::nullopt;
	}
	auto scene = fixture_scene();
	scene.definitions.front().placements.push_back({ Placement{ 3 }, scene.definitions.back().pin, {}, north });
	const Draft draft(scene, west_root);
	LevelTransition level(types, *clock);
	const RuntimeTags seeds{ { { a, b, c }, 4 }, { { a, west_child }, { a, east_root }, { b, east_root }, { c, north_child } } };
	const auto launch = level.prepare_tagged(draft, { west, east, north }, seeds);
	if (!launch || !level.publish(launch) || !level.world() || !level.cells() || !level.tags()) {
		return std::nullopt;
	}
	const auto &world = *level.world();
	const auto survivor = world.find(west_child), first = world.find(east_root), second = world.find(north_child);
	const auto complete = level.capture();
	if (!complete || !owns(*level.cells(), north_child, north_root, north) || !level.tags()->contains(second, c) ||
			!level.tags()->contains(first, a) || !level.tags()->contains(first, b) || !level.tags()->contains(survivor, a) ||
			!level.deactivate_for_resume_with_tags(north)) {
		return std::nullopt;
	}
	const auto partial = level.capture();
	if (!partial || level.tags()->size() != 3 || !level.deactivate_for_resume_with_tags(east) ||
			level.tags()->size() != 1 || world.alive(first) || world.alive(second) || !world.alive(survivor)) {
		return std::nullopt;
	}
	const auto proof = level.capture_resume();
	if (!proof || proof->tick() != 7) {
		return std::nullopt;
	}
	return Fork{ *proof, *partial, *complete, survivor, first, second };
}

inline bool restart(const Fork &saved) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !types.freeze()) {
		return false;
	}
	LevelTransition level(types, *clock);
	// Each group alone fits beside the survivor at three. Together they need four.
	if (level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 3 }) ||
			!cell_resume_cases::hidden(level) || level.tags()) {
		return false;
	}
	const auto epoch = level.prepare_resume_tagged(saved.proof, TagPolicy{ { a, b, c }, 4 });
	if (!epoch || epoch == saved.survivor.epoch || !level.publish(epoch) || !level.world() || !level.cells() || !level.tags()) {
		return false;
	}
	const auto &world = *level.world();
	auto &cells = *level.cells();
	const auto &tags = *level.tags();
	const auto survivor = world.find(west_child);
	const auto before = level.capture();
	const Observation original(world);
	const auto initial = revisions(tags);
	if (!before || world.epoch() != epoch || world.alive(saved.survivor) || tags.capacity() != 4 ||
			tags.size() != 1 || !tags.contains(survivor, a) || cells.active(east) || cells.active(north) ||
			level.set_tag(survivor, b, true) || !original.matches(world) || revisions(tags) != initial || level.capture() != before) {
		return false;
	}
	const auto other = cells.prepare(north);
	const auto first = cells.prepare(east);
	if (!other || !first || other == first || level.capture_resume() ||
			level.activate_for_resume_with_tags(epoch, east, first) || !cells.cancel(other) ||
			!original.matches(world) || revisions(tags) != initial || level.capture() != before || level.capture_resume()) {
		return false;
	}
	// L=1, K=2 on one owner, D=1. Cancelling north preserves its proof and east's original ticket.
	auto middle = initial;
	middle[0] += 2;
	++middle[1];
	++middle[2];
	if (!level.activate_for_resume_with_tags(epoch, east, first) || !level.capture_resume() ||
			level.capture() != saved.partial || revisions(tags) != middle || tags.size() != 3 ||
			world.find(west_child) != survivor || !tags.contains(survivor, a) || world.alive(saved.first) ||
			!tags.contains(world.find(east_root), a) || !tags.contains(world.find(east_root), b) ||
			!owns(cells, east_root, east_root, east) || cells.active(north) || cells.member(north_child)) {
		return false;
	}
	const Observation partial(world);
	if (level.set_tag(survivor, b, true) || !partial.matches(world) || level.capture() != saved.partial ||
			revisions(tags) != middle) {
		return false;
	}
	const auto last = cells.prepare(north);
	if (!last || last == other || level.activate_for_resume_with_tags(epoch, north, other) ||
			!partial.matches(world) || revisions(tags) != middle || !level.activate_for_resume_with_tags(epoch, north, last)) {
		return false;
	}
	++middle[0];
	++middle[3];
	return level.capture() == saved.complete && level.capture_resume() && revisions(tags) == middle &&
			tags.size() == 4 && tags.contains(world.find(north_child), c) && !world.alive(saved.second) &&
			owns(cells, north_child, north_root, north) && world.find(west_child) == survivor &&
			clock->begun() == 7 && clock->completed() == 7;
}

} // namespace egp::native_world_test::cell_tag_dormant_cases

inline bool run_cell_tag_dormant_cases() {
	namespace cases = egp::native_world_test::cell_tag_dormant_cases;
	const auto saved = cases::save();
	return saved && cases::restart(*saved);
}
