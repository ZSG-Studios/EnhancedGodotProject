#pragma once

#include "cell_cases.h"
#include "core/egp_world/authoring_publication.h"

inline bool run_authoring_epoch_cases() {
	using namespace egp;
	using namespace egp::documents;
	namespace fixture = egp::native_world_test::cell_cases;

	TypeRegistry types;
	FixedStep clock(10, 1);
	LevelTransition levels(types, clock);
	History host{ Draft(fixture::fixture_scene(), fixture::west_root) };
	AuthoringPublisher publisher(host, levels);
	const auto revision = host.revision();
	const Key key{ fixture::instance, { Placement{ 1 } }, Object{ 2 } };
	const auto target = capture_authoring_reference(host.current(), key);
	if (!fixture::check(types.freeze() && target && target->id == fixture::west_child,
				"epoch case has a registered level and authored child")) {
		return false;
	}

	const auto resolves = [&](const AuthoringPublication &receipt) {
		const auto view = observe_authoring_availability(receipt, *target);
		return view && resolve_authoring_reference(host, *target, *view) == ReferenceDecision::Resolved;
	};
	const auto issued = publisher.prepare({ fixture::west });
	if (!fixture::check(issued && publisher.publish(issued) && levels.world(),
				"publish initial west cell for an in-place restore")) {
		return false;
	}

	LevelTransition::Ticket restored_epoch{};
	{
		const auto receipt = publisher.resolve(host, levels, issued);
		World &world = *levels.world();
		const auto records = world.snapshot();
		const auto child = world.find(target->id);
		if (!fixture::check(receipt && receipt->ticket == issued && receipt->revision == revision &&
							resolves(*receipt) && world.epoch() == issued && world.alive(child),
					"issued receipt resolves immediately before restore") ||
				!fixture::check(world.restore(records) && world.snapshot() == records && world.epoch() != issued &&
								!world.alive(child) && world.alive(world.find(target->id)) && host.revision() == revision,
						"restore replaces handles while preserving IDs and History revision")) {
			return false;
		}
		restored_epoch = world.epoch();
		const fixture::Observation restored(world);
		if (!fixture::check(restored_epoch && levels.cells() && !levels.cells()->valid() &&
							!observe_authoring_availability(*receipt, *target) &&
							!publisher.resolve(host, levels, issued) && !publisher.resolve(host, levels, restored_epoch) &&
							restored.matches(world),
					"restored World rejects the old receipt and cannot issue a ticket by restore alone")) {
			return false;
		}
	}

	// Only values and the long-lived owners survive the level replacement.
	const auto fresh = publisher.prepare({ fixture::west });
	if (!fixture::check(fresh && fresh != issued && fresh != restored_epoch && publisher.publish(fresh) &&
						levels.world() && levels.world()->epoch() == fresh && host.revision() == revision,
				"republish unchanged History with a fresh epoch")) {
		return false;
	}
	const auto receipt = publisher.resolve(host, levels, fresh);
	return fixture::check(receipt && receipt->ticket == fresh && receipt->revision == revision && resolves(*receipt) &&
					!publisher.resolve(host, levels, issued) && !publisher.resolve(host, levels, restored_epoch),
			"only the newly issued ticket resolves the original child");
}
