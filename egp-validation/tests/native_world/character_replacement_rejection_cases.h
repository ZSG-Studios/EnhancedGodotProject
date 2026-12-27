#pragma once

#include "core/egp_world/checkpoint.h"
#include "core/egp_world/structural_batch.h"

#include <cstdint>
#include <initializer_list>
#include <optional>
#include <vector>

namespace egp::native_world_test::character_replacement_rejection_cases {

inline constexpr TypeId link = 41, opaque = 42, vector_type = 43, edge = 44;
inline constexpr StableId player = 10, fresh = 20, actor = 30, peer = 40;

struct Observation {
	std::optional<WorldCheckpoint> image;
	std::vector<Event> events;
	std::uint64_t epoch;
	std::uint64_t hash;
	std::vector<Handle> handles;
	std::vector<std::vector<Handle>> children;
	std::vector<std::optional<Vec3>> positions;

	explicit Observation(CheckpointScene &scene) :
			image(scene.capture(7)), events(scene.world().events()), epoch(scene.world().epoch()),
			hash(scene.world().state_hash()) {
		if (image) {
			for (const auto &row : image->records) {
				const auto owner = scene.world().find(row.id);
				handles.push_back(owner);
				children.push_back(scene.world().children(owner));
				positions.push_back(scene.world().world_position(owner));
			}
		}
	}

	bool operator==(const Observation &) const = default;
};

struct Fixture {
	CheckpointScene scene;
	Handle stale_player, stale_actor, p, a, q;

	explicit Fixture(TypeRegistry &types) : scene(types) {}

	bool seed() {
		auto &world = scene.world();
		auto &store = scene.components();
		stale_player = world.create(91);
		if (!world.destroy(stale_player)) {
			return false;
		}
		p = world.create(player, { 2, 3, 4 });
		stale_actor = world.create(92);
		if (!world.destroy(stale_actor)) {
			return false;
		}
		a = world.create(actor, { 5, 6, 7 }, p);
		q = world.create(peer, { 8, 9, 10 }, p);
		return world.alive(p) && world.alive(a) && world.alive(q) &&
				stale_player.slot == p.slot && stale_player.generation != p.generation &&
				stale_actor.slot == a.slot && stale_actor.generation != a.generation &&
				store.insert(p, link, actor) && store.insert(a, vector_type, Vec3{ 1, 2, 3 }) &&
				store.insert(a, opaque, actor, ComponentSwitch{ false }) && store.insert(q, opaque, actor);
	}

	LeafReplacement request() const {
		return { p, a, fresh, link, { opaque, vector_type }, { opaque }, LeafParticipants::WorldAndComponentsOnly };
	}

	bool refuses(const LeafReplacement &candidate) {
		const Observation before(scene);
		return before.image && StructuralCommit::replace_leaf(scene.world(), scene.components(), candidate) == Handle{} &&
				before == Observation(scene);
	}
};

inline bool invalid_requests(Fixture &test, Fixture &control) {
	const Observation left(test.scene), right(control.scene);
	if (!left.image || !right.image || left.image != right.image ||
			StructuralCommit::replace_leaf(test.scene.world(), control.scene.components(), test.request()) != Handle{} ||
			left != Observation(test.scene) || right != Observation(control.scene)) {
		return false;
	}
	const auto reject = [&](auto change) {
		auto candidate = test.request();
		change(candidate);
		return test.refuses(candidate);
	};
	for (StableId id : { StableId{ 0 }, peer, actor, StableId{ 92 } }) {
		if (!reject([&](auto &r) { r.replacement = id; })) {
			return false;
		}
	}
	return reject([&](auto &r) { r.player = test.stale_player; }) &&
			reject([&](auto &r) { r.character = test.stale_actor; }) &&
			reject([&](auto &r) { r.player = control.p; }) &&
			reject([&](auto &r) { r.character = control.a; }) &&
			reject([](auto &r) { r.player = r.character; }) &&
			reject([](auto &r) { r.character_link = edge; }) &&
			reject([](auto &r) { r.carry_types = { vector_type }; }) &&
			reject([](auto &r) { r.carry_types.push_back(edge); }) &&
			reject([](auto &r) { r.carry_types.push_back(opaque); }) &&
			reject([](auto &r) { r.opaque_types.clear(); }) &&
			reject([](auto &r) { r.opaque_types.push_back(opaque); }) &&
			reject([](auto &r) { r.opaque_types.push_back(vector_type); }) &&
			reject([](auto &r) { r.opaque_types.push_back(link); }) &&
			reject([](auto &r) { r.participants = LeafParticipants::Unspecified; }) &&
			reject([](auto &r) { r.participants = LeafParticipants::Additional; });
}

inline bool relationships(Fixture &test, Fixture &control) {
	auto &world = test.scene.world();
	auto &store = test.scene.components();
	const auto request = test.request();
	// Mirror only the legal hierarchy edits so the control has the same journal.
	if (!world.reparent(test.q, test.a, Preserve::Local) ||
			!control.scene.world().reparent(control.q, control.a, Preserve::Local) || !test.refuses(request) ||
			!world.reparent(test.q, test.p, Preserve::Local) ||
			!control.scene.world().reparent(control.q, control.p, Preserve::Local)) {
		return false;
	}
	if (store.set_enabled(test.p, link, false) != SwitchResult::Changed || !test.refuses(request) ||
			store.set_enabled(test.p, link, true) != SwitchResult::Changed ||
			!store.remove(test.p, link) || !test.refuses(request) ||
			!store.insert(test.p, link, peer) || !test.refuses(request) ||
			!store.remove(test.p, link) || !store.insert(test.p, link, actor)) {
		return false;
	}
	auto outgoing = request;
	outgoing.carry_types.push_back(edge);
	if (!store.insert(test.a, edge, peer) || !test.refuses(outgoing) || !store.remove(test.a, edge) ||
			!store.insert(test.q, edge, actor) || !test.refuses(request) || !store.remove(test.q, edge)) {
		return false;
	}
	// A disabled link to either ID blocks replacement. The same number in
	// the opaque column must survive a successful retry unchanged.
	for (StableId id : { actor, fresh }) {
		if (!store.remove(test.q, opaque) || !store.insert(test.q, opaque, id, ComponentSwitch{ false }) ||
				!store.insert(test.q, edge, id, ComponentSwitch{ false }) || !test.refuses(request) ||
				!store.remove(test.q, edge)) {
			return false;
		}
	}
	auto &other = control.scene.components();
	if (!other.remove(control.q, opaque) || !other.insert(control.q, opaque, fresh, ComponentSwitch{ false })) {
		return false;
	}
	// Stale physical rows are hidden by capture. Only explicit cleanup may remove them.
	const auto obsolete = world.create(93);
	const auto unused = control.scene.world().create(93);
	return store.insert(obsolete, opaque, peer) && world.destroy(obsolete) && control.scene.world().destroy(unused) &&
			test.refuses(request) && store.prune_stale() == 1;
}

inline bool run() {
	TypeRegistry types;
	if (types.register_type({ link, "character.link", 1, ValueKind::StableId }) != RegistrationResult::Added ||
			types.register_type({ opaque, "character.number", 1, ValueKind::StableId }) != RegistrationResult::Added ||
			types.register_type({ vector_type, "character.vector", 1, ValueKind::Vec3 }) != RegistrationResult::Added ||
			types.register_type({ edge, "character.edge", 1, ValueKind::StableId }) != RegistrationResult::Added ||
			!types.freeze()) {
		return false;
	}
	Fixture test(types), control(types);
	if (!test.seed() || !control.seed()) {
		return false;
	}
	const auto original = test.request();
	if (!invalid_requests(test, control) || !relationships(test, control)) {
		return false;
	}
	auto &world = test.scene.world();
	auto &store = test.scene.components();
	auto &other = control.scene.world();
	const auto before = test.scene.capture(7);
	if (!before || before != control.scene.capture(7) || world.events() != other.events()) {
		return false;
	}
	const auto replacement = StructuralCommit::replace_leaf(world, store, original);
	const auto expected = StructuralCommit::replace_leaf(other, control.scene.components(), control.request());
	if (!world.alive(replacement) || !other.alive(expected) || world.find(fresh) != replacement ||
			replacement.slot != expected.slot || replacement.generation != expected.generation ||
			world.alive(test.a) || world.find(player) != test.p || world.find(peer) != test.q ||
			store.find(test.p, link) != ComponentValue{ fresh } || store.find(test.q, opaque) != ComponentValue{ fresh } ||
			store.activation(test.q, opaque) != ComponentSwitch{ false } ||
			store.find(replacement, opaque) != ComponentValue{ actor } ||
			store.activation(replacement, opaque) != ComponentSwitch{ false } ||
			store.prune_stale() != 0 || !test.refuses(original)) {
		return false;
	}
	const auto follow = world.create(60);
	const auto reference = other.create(60);
	const auto after = test.scene.capture(7);
	return world.alive(follow) && other.alive(reference) && follow.slot == reference.slot &&
			follow.generation == reference.generation && after && after == control.scene.capture(7) &&
			world.events() == other.events();
}

} // namespace egp::native_world_test::character_replacement_rejection_cases

inline bool run_character_replacement_rejection_cases() {
	return egp::native_world_test::character_replacement_rejection_cases::run();
}
