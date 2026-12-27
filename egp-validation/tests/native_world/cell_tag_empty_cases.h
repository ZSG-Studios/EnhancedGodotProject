#pragma once

#include "cell_resume_cases.h"
#include "core/egp_world/runtime_tag_policy.h"

namespace egp::native_world_test::cell_tag_empty_cases {

using namespace cell_cases;

inline bool recover() {
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 2, 7);
	if (!clock || !types.freeze()) {
		return false;
	}
	const Draft draft(fixture_scene(), west_root);
	LevelTransition donor(types, *clock);
	const auto launch = donor.prepare_tagged(draft, { west, east }, RuntimeTags{});
	if (!launch || !donor.publish(launch)) {
		return false;
	}
	const auto complete = donor.capture();
	if (!complete || complete->tags != TagSnapshot{} || !donor.deactivate_for_resume_with_tags(east)) {
		return false;
	}
	const auto dormant = donor.capture();
	const auto proof = donor.capture_resume();
	if (!proof || !dormant || dormant->tags != TagSnapshot{} || dormant == complete) {
		return false;
	}

	LevelTransition receiver(types, *clock);
	if (receiver.prepare_resume(*proof) || !cell_resume_cases::hidden(receiver) || receiver.tags()) {
		return false;
	}
	const auto epoch = receiver.prepare_resume_tagged(*proof, TagPolicy{});
	if (!epoch || epoch == launch || !cell_resume_cases::hidden(receiver) || receiver.tags() || !receiver.publish(epoch)) {
		return false;
	}
	auto *world = receiver.world();
	auto *cells = receiver.cells();
	const auto *tags = receiver.tags();
	if (!world || world->epoch() != epoch || !cells || cells->active(east) || !tags ||
			tags->capacity() || tags->size() || receiver.capture() != dormant) {
		return false;
	}
	const Observation before(*world);
	const auto survivor = world->find(west_child);
	const auto revision = tags->revision();
	const auto ticket = cells->prepare(east);
	// Even zero pairs require tagged activation. Refusal must preserve the request.
	if (!ticket || cells->activate(ticket) || receiver.world() != world || receiver.cells() != cells ||
			receiver.tags() != tags || cells->active(east) || !before.matches(*world) ||
			tags->revision() != revision || receiver.capture() != dormant) {
		return false;
	}
	return receiver.activate_for_resume_with_tags(epoch, east, ticket) && receiver.world() == world &&
			receiver.cells() == cells && receiver.tags() == tags && world->epoch() == epoch &&
			world->find(west_child) == survivor && owns(*cells, east_child, east_root, east) &&
			!tags->size() && tags->revision() == revision && receiver.capture() == complete &&
			!cells->deactivate(east) && receiver.capture_resume().has_value();
}

} // namespace egp::native_world_test::cell_tag_empty_cases

inline bool run_cell_tag_empty_cases() {
	return egp::native_world_test::cell_tag_empty_cases::recover();
}
