#pragma once

#include "cooked_start_cases.h"
#include "core/egp_world/physics_participant.h"

#include <memory>
#include <utility>

namespace egp::native_world_test::cooked_generic_cases {

namespace launch = cooked_start_cases;
namespace roles = scene_role_record_cases;

struct Trace {
	int factories = 0;
	int commits = 0;
	int releases = 0;
};

class Observer final : public PhysicsParticipant {
	Trace &trace;
	const Snapshot &expected;
	const World *bound = nullptr;

public:
	Observer(Trace &calls, const Snapshot &rows) : trace(calls), expected(rows) {}
	~Observer() override { ++trace.releases; }

	bool bind(const World &world, const FixedStep &clock) override {
		bound = &world;
		return !clock.completed() && world.snapshot() == expected;
	}

	bool commit(World &world, FixedStep::Count tick) override {
		++trace.commits;
		return bound == &world && tick == 1 && world.snapshot() == expected;
	}
};

inline bool exercise(bool physics) {
	const Snapshot expected{ { launch::actor_id, launch::root_id, roles::edited }, { launch::root_id, 0, { 2, 0, 0 } } };
	Trace trace;
	const PhysicsFactory make = [&](const World &) {
		++trace.factories;
		return std::make_unique<Observer>(trace, expected);
	};
	Standalone generic;
	Standalone peer;
	{
		const auto record = roles::author();
		if (!record) {
			return false;
		}
		const auto history = roles::reopen(*record);
		const auto product = launch::cook_v2_fixture();
		if (!history || !product || !roles::roles_match(history->current().scene(), {}) ||
				history->current().activation_snapshot() != expected) {
			return false;
		}
		const auto &draft = history->current();
		const auto start = [&](RuntimeConfig config) {
			return physics ? generic.start_with_physics(draft, roles::game, std::move(config), make) :
							 generic.start(draft, roles::game, std::move(config));
		};
		auto config = launch::config_for(1);
		config.systems = {
			{ { Phase::Prepare, 1, [](const Snapshot &) { return Commands{ Destroy{ launch::actor_id } }; } }, {}, {}, {} },
		};
		if (start(launch::prefilled_config()) || !launch::closed(generic) || trace.factories ||
				!start(launch::config_for(1)) || !peer.start_cooked(*product, std::move(config)) ||
				generic.start_cooked(*product, launch::config_for(1)) ||
				peer.start_with_physics(draft, roles::game, launch::config_for(1), make)) {
			return false;
		}
	}

	// Both launch sources have expired. Only the cooked peer owns role metadata.
	const auto own = launch::initial_members(generic);
	const auto other = launch::initial_members(peer);
	const int attached = physics ? 1 : 0;
	const auto intact = [&] {
		const World *world = generic.world();
		return own && other && generic.running() && world && world->snapshot() == expected &&
				world->find(launch::actor_id) == own->actor && world->find(launch::root_id) == own->root &&
				world->alive(own->actor) && world->alive(own->root) && !world->alive(other->actor) &&
				!world->alive(other->root) && !generic.cooked_scene() && !generic.role(launch::actor_id) &&
				!generic.role(launch::root_id) && trace.factories == attached && !trace.releases;
	};
	if (!intact() || !launch::distinct_sessions(generic, *own, peer, *other) || !launch::roles_visible(peer) ||
			!peer.advance(10) || !peer.world() || peer.world()->alive(other->actor) ||
			!peer.world()->alive(other->root) || peer.role(launch::actor_id) || !peer.role(launch::root_id) ||
			!peer.cooked_scene() || peer.cooked_scene()->scene != expected || !intact() || trace.commits) {
		return false;
	}
	peer.stop();
	if (!launch::closed(peer) || !intact() || !generic.advance(10) || !intact() || trace.commits != attached) {
		return false;
	}
	const auto outcome = generic.outcome();
	generic.stop();
	return outcome && outcome->completed == 1 && launch::closed(generic) && trace.releases == attached;
}

} // namespace egp::native_world_test::cooked_generic_cases

inline bool run_cooked_generic_cases() {
	const bool plain = egp::native_world_test::cooked_generic_cases::exercise(false);
	const bool physics = egp::native_world_test::cooked_generic_cases::exercise(true);
	return plain && physics;
}
