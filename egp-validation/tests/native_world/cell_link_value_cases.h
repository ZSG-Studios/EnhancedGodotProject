#pragma once

#include "cell_link_inputs.h"
#include "core/egp_world/cell_link.h"

#include <variant>
#include <vector>

namespace egp::native_world_test::cell_link_value_cases {

namespace input = cell_link_inputs;
namespace f = cell_cases;
using Failure = CellLinkFailure;

// Stable token assigned by this fixture's component schema, independent of the payload.
inline constexpr documents::Field target_field{ 73 };

inline bool exercise(LinkRequirement policy, ComponentSwitch number) {
	TypeRegistry types;
	if (!input::register_types(types)) {
		return false;
	}
	FixedStep clock(10, 1);
	documents::History host{ documents::Draft(f::fixture_scene(), f::west_root) };
	LevelTransition levels(types, clock);
	documents::AuthoringPublisher publisher(host, levels);
	const auto refs = input::endpoints(host.current());
	if (!refs) {
		return false;
	}
	const CellLinkField schema{ input::reference_id, target_field, policy };
	const auto bind = [&](LevelTransition::Ticket ticket, const documents::AuthoringReference &target) {
		return CellLinkColumn::bind(publisher, host, levels, ticket, refs->entry, schema, { { refs->source, target } });
	};
	const auto rows = input::seeds(number);
	const auto west_only = publisher.prepare({ f::west }, rows);
	if (!west_only || !publisher.publish(west_only) || !input::absent(levels, {}) ||
			!input::source_intact(levels, levels.world()->find(f::west_child), number) ||
			bind(west_only, refs->target)) {
		return false;
	}

	const auto issued = publisher.prepare({ f::west, f::east }, rows);
	if (!issued || !publisher.publish(issued) || !levels.world() || !levels.cells() || !levels.components() ||
			bind(issued, refs->substituted)) {
		return false;
	}
	const auto column = bind(issued, refs->target);
	if (!column || column->declaration().requirement != policy || column->rows().size() != 1) {
		return false;
	}
	const auto source = levels.world()->find(f::west_child);
	const auto resolve = [&](const CellLinkColumn &active, Handle owner) {
		return active.resolve(publisher, host, levels, owner, input::reference_id.id, target_field);
	};
	const auto initial = resolve(*column, source);
	const auto *original = std::get_if<Handle>(&initial);
	if (!original || !input::target_matches(levels, *original) || !input::source_intact(levels, source, number) ||
			column->resolve(publisher, host, levels, source, input::opaque.id, target_field) != CellLinkResult{ Failure::BindingMismatch } ||
			column->resolve(publisher, host, levels, source, input::reference_id.id, documents::Field{ 74 }) != CellLinkResult{ Failure::BindingMismatch } ||
			levels.components()->set_enabled(source, input::reference_id.id, false) != SwitchResult::Changed ||
			resolve(*column, source) != CellLinkResult{ Failure::Disabled } ||
			levels.components()->set_enabled(source, input::reference_id.id, true) != SwitchResult::Changed) {
		return false;
	}

	// Direct linked recovery restores the same endpoints without issuing a History receipt.
	{
		const CellLinkPlan plan{ refs->entry, column->declaration(), column->rows() };
		LevelTransition donor(types, clock);
		const auto prepared = donor.prepare_linked(host.current(), { f::west, f::east }, rows, plan);
		if (!prepared || !donor.publish(prepared)) {
			return false;
		}
		const auto proof = donor.capture_resume();
		LevelTransition receiver(types, clock);
		documents::AuthoringPublisher receiver_publisher(host, receiver);
		const auto restored = proof ? receiver.prepare_resume_linked(*proof, plan) : 0;
		if (!restored || restored == prepared || restored == issued || !receiver.publish(restored) || !receiver.world()) {
			return false;
		}
		const auto live = receiver.world()->find(f::west_child);
		const auto destination = receiver.world()->find(f::east_child);
		if (!input::source_intact(receiver, live, number) || !input::target_matches(receiver, destination) ||
				receiver.resolve_link(live, input::reference_id.id, target_field) != CellLinkResult{ destination } ||
				column->resolve(receiver_publisher, host, receiver, live, input::reference_id.id, target_field) !=
						CellLinkResult{ Failure::BindingMismatch }) {
			return false;
		}
	}

	// Only the generic coordinator performs the unload. The column classifies its result.
	const auto missing = [&](Failure deferred) {
		const auto expected = policy == LinkRequirement::Required ? Failure::RequiredMissing : deferred;
		return input::absent(levels, { f::east_root, f::east_child }) && !levels.world()->alive(*original) &&
				input::source_intact(levels, source, number) && resolve(*column, source) == CellLinkResult{ expected };
	};
	if (!levels.deactivate_for_resume(f::east) || !levels.capture_resume() || !missing(Failure::Unloaded)) {
		return false;
	}
	const auto cancelled = levels.cells()->prepare(f::east);
	if (!cancelled || levels.capture_resume() || !missing(Failure::Missing) ||
			!levels.cells()->cancel(cancelled) || !levels.capture_resume() || !missing(Failure::Unloaded)) {
		return false;
	}
	const auto retry = levels.cells()->prepare(f::east);
	if (!retry || retry == cancelled || levels.cells()->activate(cancelled) || !levels.cells()->activate(retry)) {
		return false;
	}
	const auto recovered = resolve(*column, source);
	const auto *current = std::get_if<Handle>(&recovered);
	if (!current || !input::fresh_target(levels, *original, *current, issued) ||
			!input::source_intact(levels, source, number) || !levels.cells()->deactivate(f::east) ||
			levels.capture_resume() || levels.world()->alive(*current) || !missing(Failure::Missing)) {
		return false;
	}

	// Republish the same authored identities. Only value observations survive replacement.
	const auto next = publisher.prepare({ f::west, f::east }, rows);
	if (!next || next == issued || !publisher.publish(next) || !levels.world() || levels.world()->alive(source)) {
		return false;
	}
	const auto owner = levels.world()->find(f::west_child);
	const auto rebound = bind(next, refs->target);
	if (!rebound || !input::source_intact(levels, owner, number) ||
			resolve(*column, owner) != CellLinkResult{ Failure::BindingMismatch } ||
			resolve(*rebound, source) != CellLinkResult{ Failure::InvalidSource }) {
		return false;
	}
	const auto fresh = resolve(*rebound, owner);
	const auto *target = std::get_if<Handle>(&fresh);
	if (!target || !input::fresh_target(levels, *current, *target, next) || levels.world()->alive(*original) ||
			!levels.world()->destroy(*target) || !levels.cells()->active(f::east) ||
			levels.world()->retired_ids() != std::vector<StableId>{ f::east_child } || levels.capture_resume()) {
		return false;
	}
	const auto deleted = policy == LinkRequirement::Required ? Failure::RequiredMissing : Failure::Missing;
	return input::source_intact(levels, owner, number) && resolve(*rebound, owner) == CellLinkResult{ deleted };
}

} // namespace egp::native_world_test::cell_link_value_cases

inline bool run_cell_link_value_cases() {
	using namespace egp;
	namespace cases = egp::native_world_test::cell_link_value_cases;
	const bool required = cases::exercise(LinkRequirement::Required, ComponentSwitch{ false });
	const bool deferred = cases::exercise(LinkRequirement::Deferred, ComponentSwitch{ false });
	const bool equal_enabled = cases::exercise(LinkRequirement::Deferred, ComponentSwitch{ true });
	return required && deferred && equal_enabled;
}
