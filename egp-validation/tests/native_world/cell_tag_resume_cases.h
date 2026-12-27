#pragma once

#include "cell_resume_cases.h"
#include "cell_tag_empty_cases.h"
#include "core/egp_world/runtime_tag_policy.h"

#include <array>
#include <cstdint>
#include <optional>

namespace egp::native_world_test::cell_tag_resume_cases {

using namespace cell_cases;
namespace base = cell_resume_cases;
using base::marker;

inline constexpr TagId a{ 51 }, b{ 52 }, c{ 53 };
inline constexpr Vec3 moved{ 9, 1, 0 };

inline auto revisions(const SparseTags &tags) {
	return std::array<std::uint64_t, 4>{ tags.revision(), tags.revision(a), tags.revision(b), tags.revision(c) };
}

inline WorldCheckpoint expected(bool scalar, bool dormant, bool edited) {
	auto image = base::expected(dormant);
	TagSnapshot columns{ { a, {} }, { b, {} }, { c, {} } };
	columns[edited ? 2 : 0].members.push_back(west_child);
	if (!dormant) {
		image.records[2].local = moved;
		columns[0].members.push_back(east_root);
		columns[1].members = { east_root, east_child };
		if (scalar) {
			image.components.front().rows.push_back({ east_child, StableId{ 92 }, ComponentSwitch{ false } });
		}
	}
	image.tags = columns;
	return image;
}

struct Saved {
	LevelResume proof;
	Handle root;
	Handle child;
	Handle west_owner;
};

inline bool reenter(LevelTransition &level, const Saved &saved, bool scalar, bool edited) {
	auto *world = level.world();
	auto *cells = level.cells();
	auto *store = level.components();
	const auto *tags = level.tags();
	if (!world || !cells || !store || !tags || tags->capacity() != 4) {
		return false;
	}
	const auto epoch = world->epoch();
	const auto survivor = world->find(west_child);
	const auto prior = revisions(*tags);
	const Observation before(*world);
	const auto same = [&]() {
		return level.world() == world && level.cells() == cells && level.components() == store &&
				level.tags() == tags && world->epoch() == epoch && world->find(west_child) == survivor;
	};
	const auto hidden = [&]() {
		return same() && before.matches(*world) && !cells->active(east) && !cells->member(east_root) &&
				!cells->member(east_child) && tags->size() == 1 && tags->contains(survivor, edited ? c : a) &&
				revisions(*tags) == prior && level.capture() == expected(scalar, true, edited);
	};
	const auto *descriptor = scalar ? &marker : nullptr;
	const auto cancelled = cells->prepare(east);
	if (!cancelled || !hidden() || level.capture_resume() || cells->activate(cancelled) ||
			level.set_tag(survivor, edited ? c : a, false) || !hidden() ||
			!cells->cancel(cancelled) || !hidden() || !level.capture_resume()) {
		return false;
	}
	const auto ticket = cells->prepare(east);
	if (!ticket || ticket == cancelled || level.activate_for_resume_with_tags(epoch, east, cancelled, descriptor) ||
			level.activate_for_resume_with_tags(epoch, east, ticket, scalar ? nullptr : &marker) ||
			!hidden() || !level.activate_for_resume_with_tags(epoch, east, ticket, descriptor) || !same()) {
		return false;
	}
	const auto root = world->find(east_root), child = world->find(east_child);
	auto after = prior;
	after[0] += 3;
	after[1] += 1;
	after[2] += 2;
	if (!world->alive(root) || !world->alive(child) || world->alive(saved.root) || world->alive(saved.child) ||
			world->parent(child) != root || world->world_position(root) != moved ||
			world->world_position(child) != Vec3{ 9, 4, 0 } || !owns(*cells, east_root, east_root, east) ||
			!owns(*cells, east_child, east_root, east) || !owns(*cells, west_child, west_root, west) ||
			tags->size() != 4 || !tags->contains(root, a) || !tags->contains(root, b) || !tags->contains(child, b) ||
			tags->contains(saved.root, a) || tags->contains(saved.child, b) || tags->contains(child, c) ||
			!tags->contains(survivor, edited ? c : a) || revisions(*tags) != after ||
			store->find(survivor, marker.id) != ComponentValue{ StableId{ 91 } } ||
			store->find(saved.child, marker.id) || level.capture() != expected(scalar, false, edited)) {
		return false;
	}
	if (scalar && (store->find(child, marker.id) != ComponentValue{ StableId{ 92 } } ||
			store->activation(child, marker.id) != ComponentSwitch{ false })) {
		return false;
	}
	const Observation visible(*world);
	return !level.activate_for_resume_with_tags(epoch, east, ticket, descriptor) && same() &&
			visible.matches(*world) && revisions(*tags) == after && level.capture() == expected(scalar, false, edited);
}

inline bool direct(bool scalar, std::optional<Saved> &saved) {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	LevelTransition level(types, *clock);
	const documents::Draft draft(fixture_scene(), west_root);
	// Configured with no declarations is distinct from an unconfigured scene.
	{
		LevelTransition empty(types, *clock);
		const auto ticket = empty.prepare_tagged(draft, { east }, RuntimeTags{});
		if (!ticket || !empty.publish(ticket) || !empty.cells() || !empty.tags()) {
			return false;
		}
		const auto image = empty.capture();
		if (!image || image->tags != TagSnapshot{} || empty.cells()->deactivate(east) ||
				empty.capture() != image || !empty.cells()->active(east)) {
			return false;
		}
	}
	const RuntimeTags initial{ { { a, b, c }, 4 }, { { a, west_child }, { a, east_root }, { b, east_root }, { c, east_child } } };
	const auto components = expected(scalar, false, false).components;
	const auto launch = level.prepare_tagged(draft, { east, west }, initial, components);
	if (!launch || !base::hidden(level) || level.tags() || !level.publish(launch) || !level.world() ||
			!level.cells() || !level.components() || !level.tags()) {
		return false;
	}
	auto &world = *level.world();
	const auto *tags = level.tags();
	const auto root = world.find(east_root), child = world.find(east_child), survivor = world.find(west_child);
	const auto temporary = world.create(base::unrelated);
	if (!world.alive(temporary) || !world.destroy(temporary) || !world.apply_root_translations({ { east_root, root, moved } })) {
		return false;
	}
	auto seeded = expected(scalar, false, false);
	seeded.tags = TagSnapshot{ { a, { west_child, east_root } }, { b, { east_root } }, { c, { east_child } } };
	const auto prior = revisions(*tags);
	auto duplicate = initial;
	duplicate.seeds.back() = duplicate.seeds.front();
	auto excess = initial;
	excess.seeds.push_back({ b, east_child });
	if (level.capture() != seeded || level.prepare_tagged(draft, { east, west }, duplicate, components) ||
			level.prepare_tagged(draft, { east, west }, excess, components) || level.cells()->deactivate(east) ||
			level.world() != &world || level.tags() != tags || revisions(*tags) != prior || level.capture() != seeded ||
			!level.set_tag(child, c, false) || !level.set_tag(child, b, true) ||
			level.capture() != expected(scalar, false, false)) {
		return false;
	}
	const auto full = revisions(*tags);
	if (!level.deactivate_for_resume_with_tags(east, scalar ? &marker : nullptr) ||
			level.world() != &world || level.tags() != tags || world.find(west_child) != survivor ||
			world.alive(root) || world.alive(child) || level.capture() != expected(scalar, true, false)) {
		return false;
	}
	const auto proof = level.capture_resume();
	const auto reduced = revisions(*tags);
	if (!proof || proof->tick() != 7 || reduced[0] != full[0] + 3 || reduced[1] != full[1] + 1 ||
			reduced[2] != full[2] + 2 || reduced[3] != full[3]) {
		return false;
	}
	saved.emplace(Saved{ *proof, root, child, survivor });
	// Three dormant pairs still count. A live removal frees exactly one slot.
	if (level.set_tag(survivor, c, true) || level.set_tag(child, b, false) || !level.set_tag(survivor, a, true) ||
			revisions(*tags) != reduced || level.capture() != expected(scalar, true, false) ||
			!level.set_tag(survivor, a, false) || !level.set_tag(survivor, c, true) || world.find(west_child) != survivor) {
		return false;
	}
	return reenter(level, *saved, scalar, true) && clock->begun() == 7 && clock->completed() == 7;
}

inline bool round_trip(bool scalar) {
	std::optional<Saved> saved;
	if (!direct(scalar, saved) || !saved) {
		return false;
	}
	// The donor and its registry are gone. Its later west edit must not enter this fork.
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	LevelTransition receiver(types, *clock);
	if (receiver.prepare_resume(saved->proof) ||
			receiver.prepare_resume_tagged(saved->proof, TagPolicy{ { a, b, c }, 3 }) ||
			receiver.prepare_resume_tagged(saved->proof, TagPolicy{ { a, b, TagId{ 54 } }, 4 }) ||
			!base::hidden(receiver) || receiver.tags()) {
		return false;
	}
	const auto ticket = receiver.prepare_resume_tagged(saved->proof, TagPolicy{ { a, b, c }, 4 });
	return ticket && ticket != saved->west_owner.epoch && base::hidden(receiver) && !receiver.tags() &&
			receiver.publish(ticket) && receiver.world() && receiver.world()->epoch() == ticket &&
			!receiver.world()->alive(saved->west_owner) && reenter(receiver, *saved, scalar, false) &&
			clock->begun() == 7 && clock->completed() == 7;
}

} // namespace egp::native_world_test::cell_tag_resume_cases

inline bool run_cell_tag_resume_cases() {
	namespace cases = egp::native_world_test::cell_tag_resume_cases;
	const bool tags_only = cases::round_trip(false);
	const bool with_scalar = cases::round_trip(true);
	const bool empty = ::run_cell_tag_empty_cases();
	return tags_only && with_scalar && empty;
}
