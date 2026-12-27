#pragma once

#include "core/egp_world/persistent_transfer.h"

#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::character_authored_source {

using namespace documents;

// Independent authoring inputs. Start the donor from before->current(),
// never used to discover bindings or construct the later revision.
struct AuthoredSource {
	std::unique_ptr<History> before;
	std::unique_ptr<History> after;
	std::unique_ptr<History> destination;
	AuthoringReference prior_actor;
	SceneNodeBinding selected;
	SceneNodeBinding arrival;
	PersistentSelection selection;
};

inline std::unique_ptr<History> reopen(std::optional<Draft> draft) {
	if (!draft) {
		return {};
	}
	const History authored(std::move(*draft));
	const auto saved = authored.save_authoring();
	return saved ? History::reopen_authoring(*saved) : nullptr;
}

inline std::optional<AuthoredSource> make() {
	const Instance host{ 9 }, away{ 19 };
	const Pin first{ Doc{ 1 }, 1 }, second{ Doc{ 1 }, 2 }, next{ Doc{ 2 }, 1 };
	const Key p{ host, {}, Object{ 1 } }, a{ host, {}, Object{ 2 } };
	const Key peer{ host, {}, Object{ 3 } }, b{ host, {}, Object{ 4 } };
	const Key root{ away, {}, Object{ 11 } }, actor{ away, {}, Object{ 12 } }, other{ away, {}, Object{ 13 } };

	Scene initial{ first, host, { { first, {
		{ p.object, {}, { 2, 0, 0 }, "Player" },
		{ a.object, p.object, { 0, 3, 0 }, "Character" },
		{ peer.object, p.object, { 0, 0, 7 }, "Peer" },
	}, {} } } };
	auto before = reopen(Draft::rehydrate(std::move(initial), { { p, 10 }, { a, 20 }, { peer, 30 } }, {}, 30));

	// Reuse the display name only. The replacement has a new authored key,
	// explicit behavior binding and stable ID above the original reservation.
	Scene settled{ second, host, { { second, {
		{ p.object, {}, { 2, 0, 0 }, "Player" },
		{ peer.object, p.object, { 0, 0, 7 }, "Peer" },
		{ b.object, p.object, { 0, 3, 0 }, "Character" },
	}, {} } } };
	settled.roles = SceneRoles{
		{ { p, "player_root", SceneNodeRole::scene_root, {} },
				{ b, "new_actor", SceneNodeRole::behavior_player, SceneTreeId{ "departure" } } },
		{ { SceneTreeId{ "departure" }, SceneSequenceId{ "leave" }, {}, {} } },
		{ { SceneSequenceId{ "leave" }, {}, {} } },
	};
	auto after = reopen(Draft::rehydrate(std::move(settled), { { p, 10 }, { peer, 30 }, { b, 40 } }, {}, 40, 2));

	// Opposite sibling order. Arrival is selected by key, never by row index.
	Scene destination{ next, away, { { next, {
		{ root.object, {}, { 12, 0, 0 }, "Player" },
		{ actor.object, root.object, { 0, 5, 0 }, "Character" },
		{ other.object, root.object, { 0, 0, 9 }, "Peer" },
	}, {} } } };
	destination.roles = SceneRoles{
		{ { root, "destination_root", SceneNodeRole::scene_root, {} },
				{ actor, "arrival_actor", SceneNodeRole::behavior_player, SceneTreeId{ "arrival" } } },
		{ { SceneTreeId{ "arrival" }, SceneSequenceId{ "enter" }, {}, {} } },
		{ { SceneSequenceId{ "enter" }, {}, {} } },
	};
	auto target = reopen(Draft::rehydrate(std::move(destination),
			{ { root, 110 }, { actor, 140 }, { other, 130 } }, {}, 140));
	if (!before || !after || !target) {
		return {};
	}
	const auto &old = before->current();
	const auto &from = after->current();
	const auto &to = target->current();
	if (old.high_water() != 30 || from.high_water() != 40 || to.high_water() != 140 ||
			old.id(p) != 10 || old.id(peer) != 30 || old.id(b) || from.id(a) || from.member(20) ||
			from.revision() != 2 || !old.activation_snapshot() || !from.activation_snapshot() || !to.activation_snapshot()) {
		return {};
	}

	const auto prior = capture_authoring_reference(old, a);
	const auto player = capture_authoring_reference(from, p);
	const auto current = capture_authoring_reference(from, b);
	const auto survivor = capture_authoring_reference(from, peer);
	const auto landing = capture_authoring_reference(to, root);
	const auto arrived = capture_authoring_reference(to, actor);
	const auto companion = capture_authoring_reference(to, other);
	if (!prior || prior->id != 20 || !player || player->id != 10 || !current || current->id != 40 ||
			current->id <= old.high_water() || !survivor || survivor->id != 30 || !landing || landing->id != 110 ||
			!arrived || arrived->id != 140 || !companion || companion->id != 130) {
		return {};
	}
	const auto select = [](const Draft &draft, const AuthoringReference &ref) -> std::optional<SceneNodeBinding> {
		if (const auto &roles = draft.scene().roles) {
			for (const auto &node : roles->nodes) {
				if (node.role == SceneNodeRole::behavior_player && node.behavior_tree &&
						!(node.key < ref.key) && !(ref.key < node.key)) {
					return node;
				}
			}
		}
		return {};
	};
	const auto selected = select(from, *current);
	const auto arrival = select(to, *arrived);
	if (!selected || !arrival) {
		return {};
	}
	PersistentSelection selection{ { *player, *landing }, { { *current, *arrived }, { *survivor, *companion } }, { 43 } };
	return AuthoredSource{ std::move(before), std::move(after), std::move(target), *prior, *selected, *arrival, std::move(selection) };
}

} // namespace egp::native_world_test::character_authored_source
