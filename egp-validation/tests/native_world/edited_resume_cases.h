#pragma once

#include "cell_cases.h"
#include "core/egp_world/authoring_publication.h"
#include "scene_role_record_cases.h"

#include <optional>
#include <utility>
#include <vector>

namespace egp::native_world_test::edited_resume_cases {

using namespace documents;
namespace roles = scene_role_record_cases;

inline bool edited_dormant_generation() {
	using cell_cases::check;
	constexpr Cell cell{ 1 };
	constexpr Instance other{ 10 };
	constexpr Vec3 saved_local{ 1, 5, 0 };
	constexpr Vec3 later{ -2, 6, 1 };
	const Snapshot expected{ { 19, 71, saved_local }, { 71, 0, { 2, 0, 0 } } };
	const std::vector<StableId> reserved{ 19, 71 };
	TypeRegistry types;
	auto clock = FixedStep::from_completed(10, 1, 7);
	const auto record = roles::author();
	const auto image = record ? make_authoring_image(*record) : std::nullopt;
	if (!check(clock && types.freeze() && image && roles::roles_match(image->scene, {}),
				"reopen the actor, tree and sequence at the completed barrier")) {
		return false;
	}

	// A distinct level reuses both numbers but owns its own keys and defaults.
	Scene scene = image->scene;
	scene.instance = other;
	for (auto &node : scene.roles->nodes) {
		node.key.scene = other;
	}
	const Key player{ other, {}, roles::player.object };
	const Key game{ other, {}, roles::game.object };
	auto draft = Draft::rehydrate(std::move(scene), { { player, 19 }, { game, 71 } }, {}, 100);
	if (!check(draft && draft->scene().roles && draft->scene().roles->nodes.front().key.scene == other,
				"bind the replacement actor to its new instance")) {
		return false;
	}
	History replacement(std::move(*draft));
	LevelTransition levels(types, *clock);
	AuthoringPublisher next(replacement, levels);
	const auto target = capture_authoring_reference(replacement.current(), player);
	std::optional<LevelResume> saved;
	Handle original{};
	LevelTransition::Ticket issued = 0;
	LevelTransition::Ticket successor = 0;
	{
		auto source = decode_authoring(*image);
		if (!check(source && roles::membership(source->current()) &&
							source->commit(source->revision(), { Property{ roles::local, roles::edited, saved_local } }) &&
							source->current().activation_snapshot() == expected && roles::roles_match(source->current().scene(), {}),
					"commit a distinct player override before publishing the donor")) {
			return false;
		}
		AuthoringPublisher first(*source, levels);
		const auto reference = capture_authoring_reference(source->current(), roles::player);
		issued = first.prepare({ cell });
		if (!check(reference && reference->id == 19 && issued && first.publish(issued) && levels.world(),
					"publish the edited instance")) {
			return false;
		}
		original = levels.world()->find(19);
		{
			const auto receipt = first.resolve(*source, levels, issued);
			const auto view = receipt ? observe_authoring_availability(*receipt, *reference) : std::nullopt;
			if (!check(view && resolve_authoring_reference(*source, *reference, *view) == ReferenceDecision::Resolved &&
								levels.world()->alive(original) && levels.world()->snapshot() == expected,
						"the player resolves with the saved edit")) {
				return false;
			}
		}
		if (!check(levels.deactivate_for_resume(cell) && !levels.world()->alive(original) &&
							levels.world()->size() == 0 && levels.world()->retired_ids() == reserved,
					"unload the entire edited forest before capture")) {
			return false;
		}
		{
			const auto receipt = first.resolve(*source, levels, issued);
			const auto proof = levels.capture_resume();
			if (!check(receipt && !observe_authoring_availability(*receipt, *reference) && proof && proof->tick() == 7,
						"the issued level has no loaded player and owns a dormant checkpoint")) {
				return false;
			}
			saved.emplace(*proof);
		}
		if (!check(source->commit(source->revision(), { Property{ roles::local, saved_local, later } }) &&
							source->current().explicit_value(roles::local) == later && !first.resolve(*source, levels, issued),
					"a later edit invalidates the receipt without rewriting the saved generation")) {
			return false;
		}
		successor = next.prepare({ cell });
		if (!check(target && target->id == 19 && successor && successor != issued && next.publish(successor) &&
							levels.instance() == other && levels.world() && !first.resolve(*source, levels, issued),
					"replace the dormant donor with the same stable IDs under another owner")) {
			return false;
		}
	} // The original History, publisher and level are gone.

	const auto peer = levels.world()->find(19);
	const auto peer_image = levels.capture();
	const auto peer_resolves = [&]() {
		const auto receipt = next.resolve(replacement, levels, successor);
		const auto view = receipt ? observe_authoring_availability(*receipt, *target) : std::nullopt;
		return view && resolve_authoring_reference(replacement, *target, *view) == ReferenceDecision::Resolved;
	};
	if (!check(peer_image && peer_resolves() && levels.world()->alive(peer) && !levels.world()->alive(original) &&
						levels.world()->local_position(peer) == Vec3{ 0, 3, 0 },
				"replacement uses the unmodified definition")) {
		return false;
	}

	LevelTransition resumed(types, *clock);
	AuthoringPublisher observer(replacement, resumed);
	const auto ticket = resumed.prepare_resume(*saved);
	saved.reset();
	if (!check(ticket && ticket != issued && ticket != successor && !resumed.world() && resumed.publish(ticket) &&
						resumed.instance() == roles::instance && resumed.world() && resumed.cells() && resumed.cells()->valid() &&
						!resumed.cells()->active(cell) && resumed.world()->size() == 0 && resumed.world()->retired_ids() == reserved,
				"publish an independently owned dormant level after releasing the save")) {
		return false;
	}
	const auto reload = resumed.cells()->prepare(cell);
	if (!check(reload && resumed.cells()->activate(reload) && !resumed.cells()->activate(reload),
				"reactivate the qualified generation exactly once")) {
		return false;
	}
	// Reconstruct the donor edit independently. The instance, rows and live
	// epoch all match, but this publisher has never issued a receipt.
	auto matching = decode_authoring(*image);
	const Property replay{ roles::local, roles::edited, saved_local };
	if (!check(matching && matching->commit(matching->revision(), { replay }) &&
						matching->current().scene().instance == resumed.instance() &&
						matching->current().id(roles::player) == 19 && matching->current().activation_snapshot() == expected &&
						resumed.world()->epoch() == ticket,
				"rebuild the saved actor under the matching instance and live epoch")) {
		return false;
	}
	AuthoringPublisher unissued(*matching, resumed);
	if (!check(!unissued.resolve(*matching, resumed, ticket),
				"a matching History and live resume ticket alone cannot issue a receipt")) {
		return false;
	}
	const auto member = resumed.cells()->member(19);
	const auto child = resumed.world()->find(19);
	return check(member && member->owner == roles::instance && member->placed_root == 71 && member->cell == cell &&
					resumed.world()->alive(child) && resumed.world()->snapshot() == expected &&
					resumed.world()->world_position(child) == Vec3{ 3, 5, 0 } && resumed.world()->retired_ids().empty() &&
					!resumed.world()->alive(original) && !resumed.world()->alive(peer) && !levels.world()->alive(child) &&
					!next.resolve(replacement, resumed, successor) && !observer.resolve(replacement, resumed, ticket) &&
					levels.world()->find(19) == peer && levels.world()->alive(peer) && levels.capture() == peer_image && peer_resolves() &&
					clock->begun() == 7 && clock->completed() == 7,
			"recover only the saved edit and preserve the other level's handles, values and publication");
}

} // namespace egp::native_world_test::edited_resume_cases

inline bool run_edited_resume_cases() {
	return egp::native_world_test::edited_resume_cases::edited_dormant_generation();
}
