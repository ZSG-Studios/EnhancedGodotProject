#pragma once

#include "core/egp_world/change_stream.h"
#include "core/egp_world/checkpoint.h"
#include "core/egp_world/fixed_step.h"
#include "core/egp_world/read_frame.h"
#include "core/egp_world/state_delta.h"
#include "core/egp_world/structural_batch.h"

#include <optional>
#include <vector>

namespace egp::native_world_test::character_replacement_cases {

inline constexpr StableId parent = 5, player = 10, replacement = 20, original = 30, peer = 40;
inline const TypeDescriptor link{ 41, "player.character", 1, ValueKind::StableId };
inline const TypeDescriptor motion{ 42, "character.motion", 1, ValueKind::Vec3 };
inline const TypeDescriptor marker{ 43, "character.number", 1, ValueKind::StableId };
inline constexpr Vec3 velocity{ 4, -2, 1 };
inline constexpr ComponentSwitch disabled{ false };

inline bool projected(const ReadFrame &frame, Handle p, ReadOwner actor, Handle other) {
	const auto *binding = frame.find({ player, p }, link.id);
	const auto *vector = frame.find(actor, motion.id);
	const auto *number = frame.find({ peer, other }, marker.id);
	return binding && *binding == ComponentValue{ actor.id } && vector && *vector == ComponentValue{ velocity } &&
			!frame.find(actor, marker.id) && number && *number == ComponentValue{ original };
}

inline bool observed(const StateDelta &delta) {
	const auto &changes = delta.records.changes;
	const std::vector<ComponentChange> expected{
		{ link, player, ComponentValue{ original }, ComponentValue{ replacement } },
		{ motion, replacement, std::nullopt, ComponentValue{ velocity } },
		{ motion, original, ComponentValue{ velocity }, std::nullopt },
		{ marker, replacement, std::nullopt, ComponentValue{ original }, {}, disabled },
		{ marker, original, ComponentValue{ original }, std::nullopt, disabled, {} },
	};
	return !delta.records.reset() && delta.before_tick == 50 && delta.after_tick == 50 &&
			changes.size() == 2 && changes[0].id == replacement && !changes[0].before && changes[0].after &&
			changes[1].id == original && changes[1].before && !changes[1].after &&
			changes[0].after->world == Vec3{ 2, 3, 0 } && changes[1].before->world == changes[0].after->world &&
			delta.components == expected && delta.retired_added == std::vector<StableId>{ original } &&
			delta.retired_removed.empty() && delta.tags.empty();
}

inline bool reopen(TypeRegistry &types, const WorldCheckpoint &saved, const LeafReplacement &request, Handle fresh) {
	CheckpointScene receiver(types);
	if (!receiver.restore(saved, 50) || receiver.capture(50) != saved) {
		return false;
	}
	auto &world = receiver.world();
	auto &store = receiver.components();
	const auto p = world.find(player), b = world.find(replacement);
	const auto journal = world.events();
	if (world.epoch() == fresh.epoch || world.alive(fresh) || world.alive(request.player) ||
			world.alive(request.character) || world.find(original) != Handle{} || world.create(original) != Handle{} ||
			StructuralCommit::replace_leaf(world, store, request) != Handle{} || receiver.capture(50) != saved ||
			store.find(p, link.id) != ComponentValue{ replacement } || store.activation(b, marker.id) != disabled ||
			store.set_enabled(b, marker.id, true) != SwitchResult::Changed || world.events() != journal) {
		return false;
	}
	const auto enabled = receiver.capture(50);
	if (!enabled) {
		return false;
	}
	const auto delta = diff_checkpoints(saved, world.epoch(), *enabled, world.epoch());
	return delta.records.changes.empty() && delta.retired_added.empty() && delta.retired_removed.empty() &&
			delta.components == std::vector<ComponentChange>{
				{ marker, replacement, ComponentValue{ original }, ComponentValue{ original }, disabled, ComponentSwitch{} }
			};
}

inline bool exercise() {
	TypeRegistry types;
	if (types.register_type(link) != RegistrationResult::Added || types.register_type(motion) != RegistrationResult::Added ||
			types.register_type(marker) != RegistrationResult::Added || !types.freeze()) {
		return false;
	}
	CheckpointScene scene(types);
	auto &world = scene.world();
	auto &store = scene.components();
	const auto clock = FixedStep::from_completed(100, 1, 50);
	const auto root = world.create(parent, { 2, 0, 0 });
	const auto p = world.create(player, { -1, 0, 0 });
	const auto a = world.create(original, { 0, 3, 0 }, root);
	const auto other = world.create(peer, { 0, 0, 7 }, root);
	if (!clock || !world.alive(root) || !store.insert(p, link.id, original) || !store.insert(p, marker.id, original) ||
			!store.insert(a, motion.id, velocity) || !store.insert(a, marker.id, original, disabled) ||
			!store.insert(other, motion.id, velocity) || !store.insert(other, marker.id, original)) {
		return false;
	}
	const auto epoch = world.epoch();
	const auto before = scene.capture(clock->completed());
	const std::vector<TypeId> reads{ link.id, motion.id, marker.id };
	const auto prior = ReadFrame::capture(scene, types, *clock, reads);
	auto journal = world.events();
	ChangeStream stream(1, epoch);
	SaveCursor save;
	QueryCursor query;
	if (!before || !prior || !stream.resync(save, stream.position()) || !stream.resync(query, stream.position())) {
		return false;
	}

	const LeafReplacement request{ p, a, replacement, link.id, { motion.id, marker.id }, { marker.id },
		LeafParticipants::WorldAndComponentsOnly };
	auto collision = request;
	collision.replacement = peer;
	if (StructuralCommit::replace_leaf(world, store, collision) != Handle{} || world.events() != journal ||
			scene.capture(clock->completed()) != before || world.find(original) != a || world.find(peer) != other ||
			world.find(player) != p || world.find(parent) != root) {
		return false;
	}
	const auto b = StructuralCommit::replace_leaf(world, store, request);
	journal.push_back({ EventKind::Created, replacement, parent });
	journal.push_back({ EventKind::Destroyed, original, parent });
	if (!world.alive(b) || world.find(replacement) != b || b.slot == a.slot || world.epoch() != epoch ||
			world.find(player) != p || world.find(peer) != other || world.find(parent) != root ||
			world.parent(b) != root || world.children(root) != std::vector<Handle>{ b, other } ||
			world.local_position(b) != Vec3{ 0, 3, 0 } || world.world_position(b) != Vec3{ 2, 3, 0 } ||
			world.alive(a) || world.find(original) != Handle{} || world.events() != journal ||
			store.find(a, motion.id) || store.activation(a, marker.id) || store.prune_stale() != 0) {
		return false;
	}
	const auto after = scene.capture(clock->completed());
	const auto current = ReadFrame::capture(scene, types, *clock, reads);
	const ComponentSnapshot expected{
		{ link, { { player, replacement } } },
		{ motion, { { replacement, velocity }, { peer, velocity } } },
		{ marker, { { player, original }, { replacement, original, disabled }, { peer, original } } },
	};
	if (!after || after->components != expected || after->retired_ids != std::vector<StableId>{ original } ||
			!current || !projected(*prior, p, { original, a }, other) || !projected(*current, p, { replacement, b }, other) ||
			prior->find({ replacement, b }, motion.id) || current->find({ original, a }, motion.id)) {
		return false;
	}

	// Publish the observed difference separately, after the structural barrier.
	const auto delta = diff_checkpoints(*before, epoch, *after, world.epoch());
	if (!observed(delta) || stream.publish_state(delta) != PublishStatus::Published) {
		return false;
	}
	const auto s = stream.read(save), q = stream.read(query);
	if (s.status != ChangeStatus::Ready || q.status != ChangeStatus::Ready || !s.state || q.state != s.state ||
			!observed(*s.state) || s.position.sequence != 1 || q.position.sequence != 1 ||
			stream.acknowledge(query, s) || !stream.acknowledge(save, s) || stream.read(save).status != ChangeStatus::CaughtUp ||
			stream.read(query).status != ChangeStatus::Ready || !stream.acknowledge(query, q)) {
		return false;
	}
	return StructuralCommit::replace_leaf(world, store, request) == Handle{} && world.create(original) == Handle{} &&
			world.events() == journal && scene.capture(clock->completed()) == after && world.find(replacement) == b &&
			world.find(player) == p && world.find(peer) == other && world.find(parent) == root &&
			stream.read(query).status == ChangeStatus::CaughtUp && reopen(types, *after, request, b);
}

} // namespace egp::native_world_test::character_replacement_cases

inline bool run_character_replacement_cases() {
	return egp::native_world_test::character_replacement_cases::exercise();
}
