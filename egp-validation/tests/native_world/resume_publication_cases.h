#pragma once

#include "cell_cases.h"
#include "core/egp_world/authoring_publication.h"

namespace egp::native_world_test::resume_publication_cases {

inline bool resumed_epoch_provenance() {
	using namespace egp::documents;
	namespace fixture = egp::native_world_test::cell_cases;

	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 1, 7);
	if (!fixture::check(clock && types.freeze(), "resume publication requires a completed clock and frozen registry")) {
		return false;
	}
	History host{ Draft(fixture::fixture_scene(), fixture::west_root) };
	const auto revision = host.revision();
	const Key key{ fixture::instance, { Placement{ 1 } }, Object{ 2 } };
	const auto target = capture_authoring_reference(host.current(), key);
	LevelTransition levels(types, *clock);
	AuthoringPublisher publisher(host, levels);
	const auto issued = publisher.prepare({ fixture::west });
	if (!fixture::check(target && target->id == fixture::west_child && issued && publisher.publish(issued) &&
						levels.world() && levels.world()->epoch() == issued,
				"issue west through the authoring coordinator")) {
		return false;
	}

	// Acquire a new observation at each barrier. No receipt or borrowed row
	// outlives the call that checks it.
	const auto resolves = [&](const AuthoringPublisher &owner, LevelTransition &destination, LevelTransition::Ticket ticket) {
		const auto receipt = owner.resolve(host, destination, ticket);
		if (!receipt || receipt->ticket != ticket || receipt->revision != revision) {
			return false;
		}
		const auto view = observe_authoring_availability(*receipt, *target);
		return view && resolve_authoring_reference(host, *target, *view) == ReferenceDecision::Resolved;
	};
	const auto original = levels.world()->find(target->id);
	const auto saved = levels.capture_resume();
	const auto image = levels.capture();
	const auto unchanged = [&]() {
		return levels.world() && levels.world()->alive(original) && levels.capture() == image &&
				resolves(publisher, levels, issued);
	};
	if (!fixture::check(saved && image && saved->tick() == 7 && unchanged() &&
						!levels.prepare_resume(*saved) && unchanged(),
				"active resume refusal preserves the original handle and issued reference")) {
		return false;
	}

	const auto cancelled = levels.prepare(host.current(), { fixture::west });
	if (!fixture::check(cancelled && cancelled != issued && unchanged() &&
						!publisher.resolve(host, levels, cancelled) && levels.cancel(cancelled) && unchanged() &&
						!levels.publish(cancelled) && unchanged(),
				"ordinary preparation and cancellation leave the issued owner intact")) {
		return false;
	}
	const auto replacement = levels.prepare(host.current(), { fixture::west });
	if (!fixture::check(replacement && replacement != cancelled && replacement != issued && levels.publish(replacement) &&
						levels.world() && levels.cells() && levels.components() && levels.cells()->valid() &&
						levels.world()->epoch() == replacement && levels.capture() == image &&
						!levels.world()->alive(original) && levels.world()->alive(levels.world()->find(target->id)) &&
						!publisher.resolve(host, levels, issued) && !publisher.resolve(host, levels, replacement),
				"direct replacement preserves the authored ID but invalidates the handle and publication")) {
		return false;
	}
	const auto replaced = levels.world()->find(target->id);

	LevelTransition resumed(types, *clock);
	AuthoringPublisher fresh(host, resumed);
	const auto hidden = [&]() {
		return !resumed.world() && !resumed.cells() && !resumed.components() && !resumed.capture();
	};
	const auto abandoned = resumed.prepare_resume(*saved);
	if (!fixture::check(abandoned && hidden() && !fresh.resolve(host, resumed, abandoned) &&
						resumed.cancel(abandoned) && hidden() && !resumed.publish(abandoned) && hidden(),
				"cancelled resume exposes neither a level nor an authoring receipt")) {
		return false;
	}
	const auto restored = resumed.prepare_resume(*saved);
	if (!fixture::check(restored && restored != abandoned && restored != replacement && restored != issued &&
						hidden() && !resumed.publish(abandoned) && hidden() && resumed.publish(restored) &&
						resumed.world() && resumed.cells() && resumed.components() && resumed.cells()->valid() &&
						resumed.world()->epoch() == restored && resumed.capture() == image &&
						fixture::owns(*resumed.cells(), target->id, fixture::west_root, fixture::west) &&
						!resumed.world()->alive(original) && !resumed.world()->alive(replaced) &&
						levels.world()->alive(replaced) && !publisher.resolve(host, resumed, issued) &&
						!fresh.resolve(host, resumed, issued) && !fresh.resolve(host, resumed, restored),
				"fresh resumed residency cannot inherit either prior handle or issue an authoring receipt")) {
		return false;
	}
	const auto child = resumed.world()->find(target->id);
	if (!fixture::check(resumed.world()->alive(child) && !levels.world()->alive(child),
				"the same stable child has a handle local to its resumed World")) {
		return false;
	}

	const auto authorized = fresh.prepare({ fixture::west });
	return fixture::check(authorized && authorized != restored && !fresh.resolve(host, resumed, authorized) &&
					fresh.publish(authorized) && resolves(fresh, resumed, authorized) &&
					!fresh.resolve(host, resumed, restored) && !resumed.world()->alive(child) &&
					host.revision() == revision && clock->begun() == 7 && clock->completed() == 7,
			"only an explicit authoring publication resolves the child at the unchanged revision and tick");
}

} // namespace egp::native_world_test::resume_publication_cases

inline bool run_resume_publication_cases() {
	return egp::native_world_test::resume_publication_cases::resumed_epoch_provenance();
}
