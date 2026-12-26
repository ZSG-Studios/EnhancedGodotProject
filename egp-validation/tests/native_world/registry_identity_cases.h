#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/read_frame.h"

#include <iostream>
#include <thread>
#include <vector>

namespace egp::native_world_test::registry_identity_cases {

inline bool check(bool condition, const char *description) {
	if (!condition) {
		std::cerr << "native_world registry identity: " << description << '\n';
	}
	return condition;
}

inline bool exercise() {
	const TypeDescriptor owned{ 41, "test.a", 1, ValueKind::StableId };
	const TypeDescriptor relabeled{ 41, "test.b", 2, ValueKind::StableId };
	const ComponentValue seeded{ StableId{ 7 } };
	TypeRegistry registry;
	TypeRegistry foreign_registry;
	TypeRegistry matching_registry;
	if (!check(registry.register_type(owned) == RegistrationResult::Added && registry.freeze() &&
						foreign_registry.register_type(relabeled) == RegistrationResult::Added && foreign_registry.freeze() &&
						matching_registry.register_type(owned) == RegistrationResult::Added && matching_registry.freeze(),
				"freeze the owner registry and two independent registries with the same ID and value kind")) {
		return false;
	}

	CheckpointScene scene(registry);
	const Handle handle = scene.world().create(10, { 2, 0, 0 });
	if (!check(scene.world().alive(handle) && scene.components().insert(handle, owned.id, seeded),
				"seed a live row under the owner registry")) {
		return false;
	}

	const FixedStep clock(10, 1);
	const ReadOwner owner{ 10, handle };
	const std::vector<TypeId> reads{ owned.id };
	const std::vector<ReadOwner> expected_owners{ owner };
	const auto checkpoint = scene.capture(clock.completed());
	if (!check(checkpoint && checkpoint->components == ComponentSnapshot{ { owned, { { owner.id, seeded } } } },
				"the initial checkpoint owns the expected descriptor and component value")) {
		return false;
	}

	const auto epoch = scene.world().epoch();
	const auto journal = scene.world().events();
	const auto hash = scene.world().state_hash();
	const auto unchanged = [&] {
		return scene.world().epoch() == epoch && scene.world().events() == journal &&
				scene.world().state_hash() == hash && scene.world().find(owner.id) == handle &&
				scene.world().alive(handle) && scene.components().find(handle, owned.id) == seeded &&
				scene.capture(clock.completed()) == checkpoint && clock.scheduled() == 0 &&
				clock.begun() == 0 && clock.completed() == 0;
	};
	const auto correct_view = [&](const ReadFrame &view) {
		const TypeDescriptor *type = view.descriptor(owned.id);
		const ComponentValue *value = view.find(owner, owned.id);
		return view.epoch() == epoch && view.tick() == clock.completed() &&
				type && *type == owned && value && *value == seeded && view.query(reads) == expected_owners;
	};

	unsigned dispatched = 0;
	bool observed = false;
	std::thread::id worker;
	const auto caller = std::this_thread::get_id();
	const ReadSystem reader{ 1, reads, {}, [&](const ReadFrame &view) {
		++dispatched;
		observed = correct_view(view);
		worker = std::this_thread::get_id();
		return Commands{};
	} };
	Scheduler scheduler(1);
	for (const TypeRegistry *candidate : { &foreign_registry, &matching_registry }) {
		const auto frame = ReadFrame::capture(scene, *candidate, clock, reads);
		if (!check(!frame && unchanged(), "a foreign registry cannot relabel or change the live row") ||
				!check(!run_read_stage(scene, *candidate, clock, scheduler, Phase::Prepare, { reader }) &&
								dispatched == 0 && unchanged(),
						"a foreign registry cannot dispatch or change the live row")) {
			return false;
		}
	}

	const auto frame = ReadFrame::capture(scene, registry, clock, reads);
	if (!check(frame && correct_view(*frame),
				"capture through the owner registry retains the correct schema and stable-ID lookup") ||
			!check(run_read_stage(scene, registry, clock, scheduler, Phase::Prepare, { reader }) &&
							dispatched == 1 && observed && worker != std::thread::id{} && worker != caller && unchanged(),
					"the same scheduler still reads the current row through its legitimate registry")) {
		return false;
	}
	scheduler.stop();
	return check(scheduler.started() == 1 && scheduler.joined() == 1, "the fixture joins its scheduler worker");
}

} // namespace egp::native_world_test::registry_identity_cases

inline bool run_registry_identity_cases() {
	return egp::native_world_test::registry_identity_cases::exercise();
}
