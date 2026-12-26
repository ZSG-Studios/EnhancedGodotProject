#pragma once

#include "core/egp_world/player_travel.h"
#include "player_travel_cases.h"

#include <array>
#include <initializer_list>
#include <iostream>
#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::player_chain_cases {

using namespace documents;
namespace f = persistent_transfer_fixture;
using Ticket = PlayerTravel::Ticket;
using Handles = std::array<Handle, 4>;

// C and D deliberately reuse the stable IDs of A and B in different documents.
inline std::unique_ptr<History> next_level(bool last) {
	const auto base = f::make_history(last ? f::Layout::Destination : f::Layout::Donor);
	if (!base) {
		return {};
	}
	auto scene = base->current().scene();
	const Instance host = last ? Instance{ 10 } : Instance{ 9 };
	scene.instance = host;
	scene.entry.doc = last ? Doc{ 105 } : Doc{ 104 };
	scene.definitions.front().pin = scene.entry;
	const SceneTreeId tree{ last ? "delta" : "charlie" };
	const SceneSequenceId task{ last ? "delta_task" : "charlie_task" };
	scene.roles = SceneRoles{
		{ { f::root(host), "traveller", SceneNodeRole::scene_root, {} },
			{ last ? f::right(host) : f::left(host), "traveller_actor", SceneNodeRole::behavior_player, tree } },
		{ { tree, task, {}, {} } },
		{ { task, {}, {} } },
	};
	const Target offset{ f::right(host), Component::transform, Field::local, {} };
	auto draft = Draft::rehydrate(std::move(scene),
			{ { f::root(host), last ? 140 : 40 }, { f::left(host), last ? 170 : 70 },
					{ f::right(host), last ? 120 : 20 }, { f::excluded(host), 90 } },
			{ { offset, { 0, 0, 5 } } }, 170);
	if (!draft) {
		return {};
	}
	return std::make_unique<History>(std::move(*draft));
}

inline std::optional<PersistentSelection> crossing(const History &from, const History &to) {
	const auto ref = [](const History &history, auto key) {
		const auto &draft = history.current();
		return capture_authoring_reference(draft, key(draft.scene().instance));
	};
	const auto root = ref(from, f::root), left = ref(from, f::left), right = ref(from, f::right);
	const auto parent = ref(to, f::root), first = ref(to, f::left), second = ref(to, f::right);
	if (!root || !left || !right || !parent || !first || !second) {
		return {};
	}
	return PersistentSelection{ { *root, *parent }, { { *left, *second }, { *right, *first } }, { f::marker.id } };
}

inline Handles handles(const World &world, bool right) {
	return { world.find(right ? 120 : 70), world.find(right ? 140 : 40),
		world.find(right ? 170 : 20), world.find(90) };
}

inline bool retired(const World &world, const Handles &old) {
	for (const auto handle : old) {
		if (world.alive(handle)) {
			return false;
		}
	}
	return true;
}

inline bool current(LevelTransition &levels, const PlayerTravel &owner, Ticket ticket, Instance host,
		const Handles &expected, const char *tree, const char *task) {
	const auto actor = owner.resolve(ticket);
	const auto *world = levels.world();
	const bool right = host == f::destination || host == Instance{ 10 };
	const auto key = right ? f::right(host) : f::left(host);
	if (!actor || !world || levels.instance() != host || world->epoch() != ticket ||
			handles(*world, right) != expected || actor->handle != expected[0] ||
			actor->id != (right ? 120u : 70u) || world->parent(actor->handle) != expected[1] ||
			owner.record().key != 501 || owner.record().value != -37 ||
			actor->player.key != 501 || actor->player.value != -37 ||
			actor->role.key < key || key < actor->role.key || actor->role.identity != "traveller_actor" ||
			actor->role.role != SceneNodeRole::behavior_player || !actor->role.behavior_tree ||
			actor->role.behavior_tree->value != tree || actor->task.value != task) {
		return false;
	}
	for (const auto handle : expected) {
		if (!world->alive(handle)) {
			return false;
		}
	}
	const ComponentSnapshot remapped{
		{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, { 170, StableId{ 303 }, ComponentSwitch{ false } } } },
		{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } },
	};
	const auto image = levels.capture();
	return image && image->components == (right ? remapped : f::expected_components(f::Payload::Carried)) &&
			image->retired_ids.empty() && !image->tags;
}

inline bool retained_publisher_chain() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	auto a = player_travel_cases::role_history(false);
	auto b = player_travel_cases::role_history(true);
	auto c = next_level(false);
	auto d = next_level(true);
	if (!a || !b || !c || !d || !f::register_types(types)) {
		return false;
	}
	const auto ab = crossing(*a, *b), bc = crossing(*b, *c), cd = crossing(*c, *d);
	for (const auto *history : { a.get(), b.get(), c.get(), d.get() }) {
		const auto &roles = history->current().scene().roles;
		if (!roles || roles->nodes.size() != 2) {
			return false;
		}
	}
	const auto role = [](const History &history) {
		return history.current().scene().roles->nodes[1];
	};
	auto publisher = std::make_unique<AuthoringPublisher>(*a, levels);
	const auto donor = f::publish_donor(*publisher, *a, levels);
	if (!donor || !ab || !bc || !cd) {
		return false;
	}
	LocalPlayerRecord input{ 501, -37 };
	auto first = PlayerTravel::bind(input, *publisher, *a, *b, levels, donor->ticket, role(*a));
	input = {};
	if (!first) {
		return false;
	}
	const auto tb = first->prepare(*ab, role(*b), { f::cell });
	if (!tb || tb == donor->ticket || !first->publish(tb) || !levels.world() || !retired(*levels.world(), donor->handles) ||
			first->bind_next(donor->ticket, *c)) {
		return false;
	}
	const auto hb = handles(*levels.world(), true);
	auto abandoned = first->bind_next(tb, *c);
	auto peer = first->bind_next(tb, *c);
	if (!abandoned || !peer) {
		return false;
	}
	// Requires the retained-publisher contract. No borrower of the external A publisher remains.
	first.reset();
	publisher.reset();
	a.reset();
	const auto on_b = [&](const PlayerTravel &owner) {
		return current(levels, owner, tb, f::destination, hb, "arrival", "arrive_task");
	};
	if (!on_b(*abandoned) || !on_b(*peer)) {
		return false;
	}
	const auto dropped = abandoned->prepare(*bc, role(*c), { f::cell });
	if (!dropped || peer->prepare(*bc, role(*c), { f::cell }) || peer->publish(dropped) ||
			peer->cancel(dropped) || !on_b(*peer)) {
		return false;
	}
	abandoned.reset();
	if (levels.publish(dropped) || levels.cancel(dropped) || peer->resolve(dropped) || !on_b(*peer)) {
		return false;
	}
	const auto tc = peer->prepare(*bc, role(*c), { f::cell });
	if (!tc || tc == tb || tc == donor->ticket || tc == dropped || peer->publish(dropped) || peer->cancel(dropped) || !on_b(*peer) ||
			!peer->publish(tc) || !levels.world() || peer->resolve(tb) || !retired(*levels.world(), hb) ||
			!retired(*levels.world(), donor->handles) || peer->bind_next(tb, *d)) {
		return false;
	}
	const auto hc = handles(*levels.world(), false);
	auto last = peer->bind_next(tc, *d);
	if (!last) {
		return false;
	}
	peer.reset();
	b.reset();
	const auto on_c = [&] {
		return current(levels, *last, tc, Instance{ 9 }, hc, "charlie", "charlie_task");
	};
	auto copy = last->record();
	copy.value = 0;
	if (!on_c() || copy.value == last->record().value) {
		return false;
	}
	const auto stale = last->prepare(*cd, role(*d), { f::cell });
	const auto revision = d->revision();
	const auto pin = d->current().scene().entry;
	if (!stale || !d->commit(revision, { Rename{ pin, Object{ 1 }, "Changed" } }) ||
			!d->undo(d->revision()) || d->revision() != revision + 2 || last->publish(stale) ||
			last->cancel(stale) || last->resolve(stale) || !on_c()) {
		return false;
	}
	const auto td = last->prepare(*cd, role(*d), { f::cell });
	if (!td || td == stale || last->publish(stale) || last->cancel(stale) || !on_c() ||
			!last->publish(td) || !levels.world()) {
		return false;
	}
	const auto hd = handles(*levels.world(), true);
	for (const auto old : { donor->ticket, tb, dropped, tc, stale }) {
		if (old == td || last->resolve(old) || last->publish(old) || last->cancel(old)) {
			return false;
		}
	}
	if (!retired(*levels.world(), donor->handles) || !retired(*levels.world(), hb) ||
			!retired(*levels.world(), hc) || clock.begun() || clock.completed() ||
			!current(levels, *last, td, Instance{ 10 }, hd, "delta", "delta_task")) {
		return false;
	}
	// A matching ticket passes the initial guard, but an edited donor fails bind itself.
	return d->commit(d->revision(), { Rename{ pin, Object{ 1 }, "After arrival" } }) &&
			!last->bind_next(td, *c) && !last->resolve(td) && levels.world()->epoch() == td &&
			handles(*levels.world(), true) == hd;
}

} // namespace egp::native_world_test::player_chain_cases

inline bool run_player_chain_cases() {
	if (!egp::native_world_test::player_chain_cases::retained_publisher_chain()) {
		std::cerr << "native_world player chain: retained publisher or barrier mismatch\n";
		return false;
	}
	return true;
}
