#pragma once

#include "player_action_lifetime_cases.h"
#include "player_action_schedule_cases.h"
#include "player_action_replacement_cases.h"
#include "player_travel_cases.h"
#include "core/egp_world/player_action.h"

#include <memory>
#include <vector>

namespace egp::native_world_test::player_action_cases {

using namespace documents;
using Result = PlayerActionResult;
namespace f = persistent_transfer_fixture;

inline bool handoff() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	PlayerActions actions(types, clock);
	auto &levels = actions.levels();
	const auto from = player_travel_cases::role_history(false);
	const auto to = player_travel_cases::role_history(true);
	if (!from || !to || !f::register_types(types)) {
		return false;
	}
	AuthoringPublisher publisher(*from, levels);
	const auto donor = f::publish_donor(publisher, *from, levels);
	const auto root = capture_authoring_reference(to->current(), f::root(f::destination));
	const auto left = capture_authoring_reference(to->current(), f::left(f::destination));
	const auto right = capture_authoring_reference(to->current(), f::right(f::destination));
	const auto &source = from->current().scene().roles;
	const auto &target = to->current().scene().roles;
	if (!donor || !root || !left || !right || !source || !target ||
			source->nodes.size() != 2 || target->nodes.size() != 2) {
		return false;
	}
	const auto &refs = donor->refs;
	const PersistentSelection outward{ { refs.root, *root },
		{ { refs.left, *right }, { refs.right, *left } }, { f::marker.id } };
	const PersistentSelection reverse{ { *root, refs.root },
		{ { *right, refs.left }, { *left, refs.right } }, { f::marker.id } };
	const auto a = donor->ticket;
	std::shared_ptr<PlayerTravel> player = PlayerTravel::bind({ 501, -37 }, publisher, *from, *to, levels, a, source->nodes[1]);
	const auto old = actions.queue_enabled(player, a, f::marker.id, false);
	if (!player || !old || !levels.world()->alive(donor->handles[1]) || levels.world()->find(70) != donor->handles[1]) {
		return false;
	}
	const auto b = player->prepare(outward, target->nodes[1], { f::cell });
	if (!b || b == a || !player->publish(b) || player->resolve(a) || !levels.world() ||
			levels.world()->alive(donor->handles[1]) || actions.queue_enabled(player, a, f::marker.id, false)) {
		return false;
	}
	std::shared_ptr<PlayerTravel> back = player->bind_next(b, *from);
	std::shared_ptr<PlayerTravel> peer = player->bind_next(b, *from);
	const auto actor = player->resolve(b);
	if (!back || !peer || !actor || actor->id != 120 || actor->player.key != 501 || actor->player.value != -37 ||
			actor->handle != levels.world()->find(120)) {
		return false;
	}
	const auto sibling = peer->resolve(b);
	const auto successor = back->resolve(b);
	if (!sibling || !successor || sibling->handle != actor->handle || successor->handle != actor->handle) {
		return false;
	}

	WorldCheckpoint expected{ 0,
		{ { 90, 0, { -6, 0, 0 } }, { 120, 140, { 0, 0, 5 } }, { 140, 0, { 12, 0, 0 } }, { 170, 140, { 0, 3, 0 } } },
		{
			{ f::marker, { { 120, StableId{ 212 } }, { 140, StableId{ 101 } }, { 170, StableId{ 303 }, ComponentSwitch{ false } } } },
			{ f::link, { { 140, StableId{ 170 } }, { 170, StableId{ 120 } } } },
		} };
	unsigned calls = 0;
	Scheduler scheduler(2);
	const std::vector<Job> jobs{
		{ Phase::Simulate, 1, [&calls, rows = expected.records](const Snapshot &view) {
			++calls;
			return view == rows ? Commands{} : Commands{ Destroy{ 999 } };
		} },
	};
	const auto receipt = actions.queue_enabled(player, b, f::marker.id, false);
	if (!receipt || actions.queue_enabled(back, b, f::marker.id, true) ||
			actions.queue_enabled(peer, b, f::marker.id, false) || !clock.advance(5) ||
			actions.run(player, *receipt, clock, scheduler, jobs) != Result::NotDue ||
			clock.remainder() != 5 || calls || levels.capture() != expected || !clock.advance(5)) {
		return false;
	}
	// A and B are due on the same tick. Neither an old receipt nor a different
	// live issuer may consume B's reservation, even with a full tick ready.
	const auto staged = back->prepare(reverse, source->nodes[1], { f::cell });
	if (!staged || actions.run(player, *receipt, clock, scheduler, jobs) != Result::Blocked ||
			!back->cancel(staged) || actions.run(player, *old, clock, scheduler, jobs) != Result::Stale ||
			actions.run(peer, *receipt, clock, scheduler, jobs) != Result::Stale ||
			actions.queue_enabled(peer, b, f::marker.id, false) || calls || clock.begun() || clock.completed() ||
			clock.outstanding() != 1 || levels.capture() != expected) {
		return false;
	}
	expected.tick = 1;
	expected.components.front().rows.front().activation = ComponentSwitch{ false };
	if (actions.run(player, *receipt, clock, scheduler, jobs) != Result::Changed || calls != 1 ||
			clock.completed() != 1 || clock.outstanding() || levels.capture() != expected ||
			actions.run(player, *receipt, clock, scheduler, jobs) != Result::Stale) {
		return false;
	}

	// A receipt does not keep its issuer alive. A previously blocked peer
	// can take the slot, but cannot use a receipt from the expired owner.
	const auto abandoned = actions.queue_enabled(peer, b, f::marker.id, true);
	if (!abandoned || actions.queue_enabled(back, b, f::marker.id, false)) {
		return false;
	}
	peer.reset();
	const auto again = actions.queue_enabled(back, b, f::marker.id, false);
	if (!again || !clock.advance(10) || actions.run(back, *abandoned, clock, scheduler, jobs) != Result::Stale ||
			calls != 1 || levels.capture() != expected || actions.run(back, *again, clock, scheduler, jobs) != Result::Unchanged) {
		return false;
	}
	expected.tick = 2;
	if (calls != 2 || clock.completed() != 2 || levels.capture() != expected || !levels.world()->alive(actor->handle)) {
		return false;
	}

	// Return to the same stable ID under a fresh epoch. A failed structural
	// command must leave the carried switch disabled and tick three open.
	const auto c = back->prepare(reverse, source->nodes[1], { f::cell });
	if (!c || c == a || c == b || !back->publish(c)) {
		return false;
	}
	const auto home = back->resolve(c);
	const auto enable = actions.queue_enabled(back, c, f::marker.id, true);
	const auto disabled = [&] {
		const auto *store = levels.components();
		return store && store->activation(home->handle, f::marker.id) == ComponentSwitch{ false } &&
				store->find(home->handle, f::marker.id) == ComponentValue{ StableId{ 212 } };
	};
	const std::vector<Job> invalid{
		{ Phase::Simulate, 1, [&calls](const Snapshot &) {
			++calls;
			return Commands{ Destroy{ 999 } };
		} },
	};
	return home && home->id == 70 && home->handle != donor->handles[1] && home->handle.epoch == c &&
			home->player.key == 501 && home->player.value == -37 && enable && disabled() && clock.advance(10) &&
			actions.run(back, *old, clock, scheduler, invalid) == Result::Stale && calls == 2 &&
			actions.run(back, *enable, clock, scheduler, invalid) == Result::Failed && calls == 3 && disabled() &&
			clock.begun() == 3 && clock.completed() == 2 && clock.outstanding() == 1 && !levels.capture() &&
			actions.run(back, *enable, clock, scheduler, invalid) == Result::Failed && calls == 3 &&
			!actions.queue_enabled(back, c, f::marker.id, true) && disabled() && clock.completed() == 2;
}

// A successful structural commit can remove the intended recipient.
// Unlike a failed run, this must acknowledge the tick without retargeting.
inline bool retired_target() {
	TypeRegistry types;
	FixedStep clock(10, 1);
	PlayerActions actions(types, clock);
	auto &levels = actions.levels();
	const auto from = player_travel_cases::role_history(false);
	const auto to = player_travel_cases::role_history(true);
	if (!from || !to || !f::register_types(types)) {
		return false;
	}
	AuthoringPublisher publisher(*from, levels);
	const auto donor = f::publish_donor(publisher, *from, levels);
	const auto &roles = from->current().scene().roles;
	if (!donor || !roles || roles->nodes.size() != 2) {
		return false;
	}
	std::shared_ptr<PlayerTravel> player = PlayerTravel::bind({ 501, -37 }, publisher, *from, *to,
			levels, donor->ticket, roles->nodes[1]);
	const auto receipt = actions.queue_enabled(player, donor->ticket, f::marker.id, true);
	const auto sibling = levels.world()->find(20);
	Scheduler scheduler(1);
	const std::vector<Job> remove{
		{ Phase::Simulate, 1, [](const Snapshot &) { return Commands{ Destroy{ 70 } }; } },
	};
	return player && receipt && clock.advance(10) &&
			actions.run(player, *receipt, clock, scheduler, remove) == Result::Rejected &&
			clock.completed() == 1 && !clock.outstanding() && !levels.world()->alive(donor->handles[1]) &&
			!player->resolve(donor->ticket) && levels.world()->alive(sibling) &&
			levels.components()->activation(sibling, f::marker.id) == ComponentSwitch{ false } &&
			actions.run(player, *receipt, clock, scheduler, remove) == Result::Stale;
}

} // namespace egp::native_world_test::player_action_cases

inline bool run_player_action_cases() {
	namespace cases = egp::native_world_test::player_action_cases;
	// Each path owns a fresh coordinator. A failure in one must not skip the rest.
	const auto run = [](bool (*check)()) {
		try {
			return check();
		} catch (...) {
			return false;
		}
	};
	const bool handoff = run(cases::handoff);
	const bool retired = run(cases::retired_target);
	const bool lifetime = run(::run_player_action_lifetime_cases);
	const bool schedule = run(::run_player_action_schedule_cases);
	const bool replacement = run(::run_player_action_replacement_cases);
	return handoff && retired && lifetime && schedule && replacement;
}
