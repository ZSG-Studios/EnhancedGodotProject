#include "authoring_availability.h"

#include <algorithm>

namespace egp::documents {

std::optional<ReferenceAvailabilityView> observe_authoring_availability(const AuthoringPublication &publication,
		const AuthoringReference &reference, const ReferenceAvailabilityView *absence) {
	const History &host = publication.host;
	if (!publication.ticket || publication.revision != host.revision()) {
		return {};
	}

	// Reacquire both borrows after every publication, even for the same instance.
	const World *world = publication.levels.world();
	const CellLifecycle *cells = publication.levels.cells();
	if (!world || !cells || world->epoch() != publication.ticket || !cells->valid() ||
			publication.levels.instance() != host.current().scene().instance) {
		return {};
	}

	ReferenceAvailabilityView view{ host, publication.revision, reference };
	if (absence) {
		// An assertion of absence must never fall through to a live lookup.
		const auto decision = resolve_authoring_reference(host, reference, *absence);
		if (world->find(reference.id) != Handle{}) {
			return {};
		}
		if (decision == ReferenceDecision::Deleted) {
			view.state = ReferenceAvailability::Deleted;
			return view;
		}
		if (decision != ReferenceDecision::Unloaded || cells->active(reference.cell)) {
			return {};
		}

		// Inactivity alone includes cells that have never been activated.
		// Retired IDs alone also include destruction. Require both the exact
		// unload observation and reservations for the target and its owner.
		const auto member = host.current().member(reference.id);
		const auto retired = world->retired_ids();
		if (!member || !std::binary_search(retired.begin(), retired.end(), reference.id) ||
				!std::binary_search(retired.begin(), retired.end(), member->placed_root)) {
			return {};
		}
		view.state = ReferenceAvailability::Unloaded;
		return view;
	}

	view.state = ReferenceAvailability::Loaded;
	if (resolve_authoring_reference(host, reference, view) != ReferenceDecision::Resolved) {
		return {};
	}
	const auto authored = host.current().member(reference.id);
	if (!authored || !cells->active(reference.cell)) {
		return {};
	}

	// Cell membership survives a live reparent, even between siblings.
	// Compare every edge against the Draft's stable-ID-sorted records.
	const auto records = host.current().activation_snapshot();
	if (!records) {
		return {};
	}
	Handle cursor = world->find(reference.id);
	while (world->alive(cursor)) {
		const StableId id = world->id(cursor);
		const auto live = cells->member(id);
		if (!live || live->owner != authored->owner || live->cell != authored->cell ||
				live->placed_root != authored->placed_root) {
			return {};
		}
		const auto row = std::lower_bound(records->begin(), records->end(), id,
				[](const Record &record, StableId value) { return record.id < value; });
		if (row == records->end() || row->id != id) {
			return {};
		}
		cursor = world->parent(cursor);
		if (id == authored->placed_root) {
			if (row->parent != 0 || cursor != Handle{}) {
				return {};
			}
			return view;
		}
		if (!row->parent || world->id(cursor) != row->parent) {
			return {};
		}
	}
	return {};
}

} // namespace egp::documents
