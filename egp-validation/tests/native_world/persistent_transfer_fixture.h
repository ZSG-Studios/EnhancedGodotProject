#pragma once

#include "core/egp_world/authoring_publication.h"

#include <array>
#include <cstddef>
#include <memory>
#include <optional>
#include <utility>

namespace egp::native_world_test::persistent_transfer_fixture {

using namespace documents;

enum class Layout { Donor, Destination, WrongParent };
enum class Payload { Seed, Live, Carried, Defaults };
inline constexpr Cell cell{ 1 };
inline constexpr Instance source{ 7 }, destination{ 8 };
inline constexpr StableId root_id = 40, left_id = 70, right_id = 20, excluded_id = 90;
inline const TypeDescriptor marker{ 41, "travel.marker", 1, ValueKind::StableId };
inline const TypeDescriptor link{ 42, "travel.link", 1, ValueKind::StableId };

inline bool register_types(TypeRegistry &registry) {
	return registry.register_type(marker) == RegistrationResult::Added &&
			registry.register_type(link) == RegistrationResult::Added && registry.freeze();
}

inline Key root(Instance host) { return { host, {}, Object{ 1 } }; }
inline Key excluded(Instance host) { return { host, {}, Object{ 2 } }; }
inline Key left(Instance host) { return { host, { Placement{ 10 } }, Object{ 3 } }; }
inline Key right(Instance host) { return { host, { Placement{ 20 } }, Object{ 3 } }; }

// The two target layouts change only the parent edge of placement 20.
inline Snapshot expected_rows(Layout layout) {
	return {
		{ 20, layout == Layout::WrongParent ? excluded_id : root_id, { 0, 0, 5 } },
		{ 40, 0, { layout == Layout::Donor ? 2.0 : 12.0, 0, 0 } },
		{ 70, 40, { 0, 3, 0 } },
		{ 90, 0, { -6, 0, 0 } },
	};
}

inline std::unique_ptr<History> make_history(Layout layout) {
	const bool donor = layout == Layout::Donor;
	const Instance host = donor ? source : destination;
	const Pin entry{ donor ? Doc{ 101 } : Doc{ 102 }, 1 };
	const Pin prefab{ Doc{ 103 }, 1 };
	const Object other_parent = layout == Layout::WrongParent ? Object{ 2 } : Object{ 1 };
	Scene scene{ entry, host, {
		{ entry, { { Object{ 1 }, {}, { donor ? 2.0 : 12.0, 0, 0 }, "Traveller" },
						 { Object{ 2 }, {}, { -6, 0, 0 }, "Local" } },
			{ { Placement{ 10 }, prefab, Object{ 1 }, cell }, { Placement{ 20 }, prefab, other_parent, cell } } },
		{ prefab, { { Object{ 3 }, {}, { 0, 3, 0 }, "Child" } }, {} },
	} };
	const Target offset{ right(host), Component::transform, Field::local, {} };
	auto draft = Draft::rehydrate(std::move(scene),
			{ { root(host), root_id }, { left(host), left_id }, { right(host), right_id }, { excluded(host), excluded_id } },
			{ { offset, { 0, 0, 5 } } }, 100);
	if (!draft || draft->activation_snapshot() != expected_rows(layout)) {
		return {};
	}
	return std::make_unique<History>(std::move(*draft));
}

struct Bindings {
	AuthoringReference root, left, right, excluded;
};

inline std::optional<Bindings> bindings(const History &history) {
	const auto &draft = history.current();
	const auto host = draft.scene().instance;
	const auto a = capture_authoring_reference(draft, root(host));
	const auto b = capture_authoring_reference(draft, left(host));
	const auto c = capture_authoring_reference(draft, right(host));
	const auto d = capture_authoring_reference(draft, excluded(host));
	if (!a || !b || !c || !d || a->id != root_id || b->id != left_id || c->id != right_id || d->id != excluded_id) {
		return {};
	}
	return Bindings{ *a, *b, *c, *d };
}

// Only marker.id is scalar. The root links to the right child, which links to the left.
inline ComponentSnapshot expected_components(Payload payload) {
	if (payload == Payload::Defaults) {
		return {};
	}
	ComponentSnapshot result{
		{ marker, { { 20, StableId{ 303 }, ComponentSwitch{ payload == Payload::Seed } }, { 40, StableId{ 101 } },
						  { 70, payload == Payload::Seed ? StableId{ 202 } : StableId{ 212 } } } },
		{ link, { { 20, StableId{ 70 } }, { 40, StableId{ 20 } } } },
	};
	if (payload != Payload::Carried) {
		result.front().rows.push_back({ 90, StableId{ 909 } });
	}
	return result;
}

inline bool matches(const AuthoringPublication &publication, const Bindings &refs, Layout layout, Payload payload) {
	auto &levels = publication.levels;
	const auto *world = levels.world();
	const auto *cells = levels.cells();
	const auto *store = levels.components();
	const Instance host = layout == Layout::Donor ? source : destination;
	const auto image = levels.capture();
	if (!world || !cells || !store || !image || !publication.ticket || publication.ticket != world->epoch() ||
			levels.instance() != host || !cells->valid() || !cells->active(cell) ||
			image->records != expected_rows(layout) || image->components != expected_components(payload) ||
			!image->retired_ids.empty() || image->tags) {
		return false;
	}
	const auto owns = [&](const AuthoringReference &ref, StableId id, StableId placed, std::size_t order) {
		const auto member = cells->member(id);
		const auto view = observe_authoring_availability(publication, ref);
		const auto handle = world->find(id);
		return ref.id == id && ref.cell == cell && ref.key.scene == host && member && member->owner == host &&
				member->placed_root == placed && member->cell == cell && member->order == order &&
				world->alive(handle) && world->parent(handle) == (placed == id ? Handle{} : world->find(placed)) &&
				view && resolve_authoring_reference(publication.host, ref, *view) == ReferenceDecision::Resolved;
	};
	const bool wrong = layout == Layout::WrongParent;
	return owns(refs.root, 40, 40, 0) && owns(refs.left, 70, 40, 0) &&
			owns(refs.right, 20, wrong ? 90 : 40, wrong ? 0 : 1) && owns(refs.excluded, 90, 90, 1) &&
			(payload == Payload::Seed || payload == Payload::Live || !store->find(world->find(excluded_id), marker.id));
}

struct Donor {
	AuthoringPublisher::Ticket ticket;
	Bindings refs;
	std::array<Handle, 4> handles;
	WorldCheckpoint checkpoint;
};

inline std::optional<Donor> publish_donor(AuthoringPublisher &publisher, const History &history, LevelTransition &levels) {
	const auto refs = bindings(history);
	if (!refs) {
		return {};
	}
	// Supply deliberately unsorted seeds independently of the canonical output.
	const ComponentSnapshot seeds{
		{ link, { { root_id, right_id }, { right_id, left_id } } },
		{ marker, { { excluded_id, StableId{ 909 } }, { left_id, StableId{ 202 } },
						  { root_id, StableId{ 101 } }, { right_id, StableId{ 303 } } } },
	};
	const auto ticket = publisher.prepare({ cell }, seeds);
	if (!ticket || !publisher.publish(ticket)) {
		return {};
	}
	const auto live = publisher.resolve(history, levels, ticket);
	if (!live || !matches(*live, *refs, Layout::Donor, Payload::Seed)) {
		return {};
	}
	const auto &world = *levels.world();
	auto &store = *levels.components();
	const auto child = world.find(left_id);
	if (!store.remove(child, marker.id) || !store.insert(child, marker.id, StableId{ 212 }) ||
			store.set_enabled(world.find(right_id), marker.id, false) != SwitchResult::Changed ||
			!matches(*live, *refs, Layout::Donor, Payload::Live)) {
		return {};
	}
	const auto image = levels.capture();
	if (!image) {
		return {};
	}
	return Donor{ ticket, *refs, { world.find(root_id), child, world.find(right_id), world.find(excluded_id) }, *image };
}

inline bool unchanged(const Donor &donor, const AuthoringPublisher &publisher, const History &history, LevelTransition &levels) {
	const auto live = publisher.resolve(history, levels, donor.ticket);
	if (!live || levels.capture() != donor.checkpoint || !matches(*live, donor.refs, Layout::Donor, Payload::Live)) {
		return false;
	}
	for (const auto handle : donor.handles) {
		if (!levels.world()->alive(handle)) {
			return false;
		}
	}
	return true;
}

inline bool replaced(const Donor &donor, const AuthoringPublication &live, const Bindings &refs, Payload payload) {
	if ((payload != Payload::Carried && payload != Payload::Defaults) || live.ticket == donor.ticket ||
			!matches(live, refs, Layout::Destination, payload)) {
		return false;
	}
	for (const auto handle : donor.handles) {
		if (live.levels.world()->alive(handle)) {
			return false;
		}
	}
	return true;
}

} // namespace egp::native_world_test::persistent_transfer_fixture
