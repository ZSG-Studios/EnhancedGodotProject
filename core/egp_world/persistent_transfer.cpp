#include "persistent_transfer.h"

#include <algorithm>
#include <map>
#include <set>
#include <utility>
#include <variant>

namespace egp::documents {
namespace {

using IdMap = std::map<StableId, StableId>;

bool matches(const Draft &draft, const AuthoringReference &reference) {
	const auto bound = capture_authoring_reference(draft, reference.key);
	return bound && bound->level == reference.level && bound->id == reference.id && bound->cell == reference.cell;
}

// Index the entire authored placement, including any required member omitted
// from the selection. A descendant cannot serve as a transfer root.
bool hierarchy(const Draft &draft, const AuthoringReference &root, IdMap &parents) {
	const auto rows = draft.activation_snapshot();
	if (!rows) {
		return false;
	}
	for (const auto &row : *rows) {
		const auto member = draft.member(row.id);
		if (member && member->placed_root == root.id) {
			if (member->cell != root.cell || member->owner != root.key.scene || !parents.emplace(row.id, row.parent).second) {
				return false;
			}
		}
	}
	return parents.contains(root.id) && !parents.at(root.id);
}

bool live_tree(const CellLifecycle &cells, const Snapshot &rows, const IdMap &parents, const AuthoringReference &root) {
	std::size_t count = 0;
	for (const auto &row : rows) {
		const auto expected = parents.find(row.id);
		if (expected == parents.end()) {
			// Also reject an unrelated entity reparented into the live group.
			if (parents.contains(row.parent)) {
				return false;
			}
			continue;
		}
		const auto member = cells.member(row.id);
		if (!member || member->owner != root.key.scene || member->placed_root != root.id ||
				member->cell != root.cell || row.parent != expected->second) {
			return false;
		}
		++count;
	}
	return count == parents.size();
}

bool carry(const ComponentSnapshot &columns, const IdMap &ids, const std::vector<TypeId> &scalars, ComponentSnapshot &seeds) {
	std::set<TypeId> markers(scalars.begin(), scalars.end());
	if (markers.size() != scalars.size()) {
		return false;
	}
	for (const auto &column : columns) {
		ComponentColumn mapped{ column.type, {} };
		const bool scalar = markers.contains(column.type.id);
		for (auto row : column.rows) {
			const auto owner = ids.find(row.owner);
			if (owner == ids.end()) {
				continue;
			}
			row.owner = owner->second;
			if (auto *link = std::get_if<StableId>(&row.value); link && !scalar) {
				const auto target = ids.find(*link);
				if (target == ids.end()) {
					return false;
				}
				*link = target->second;
			}
			mapped.rows.push_back(std::move(row));
		}
		if (!mapped.rows.empty()) {
			if (column.type.kind == ValueKind::StableId) {
				markers.erase(column.type.id);
			}
			seeds.push_back(std::move(mapped));
		}
	}
	return markers.empty();
}

} // namespace

PersistentTransfer::PersistentTransfer(const AuthoringPublisher &owner, const History &from,
		const History &to, LevelTransition &coordinator) :
		publisher(owner), source(from), destination(to), levels(coordinator),
		target(std::make_shared<AuthoringPublisher>(to, coordinator)) {}

PersistentTransfer::Ticket PersistentTransfer::prepare(Ticket donor, const PersistentSelection &selection, std::vector<Cell> cells) {
	if (pending || !publisher.resolve(source, levels, donor)) {
		return 0;
	}
	const auto &from = source.current();
	const auto &to = destination.current();
	const auto &root = selection.root;
	if (from.scene().instance == to.scene().instance ||
			std::find(cells.begin(), cells.end(), root.destination.cell) == cells.end()) {
		return 0;
	}

	IdMap before, after, ids;
	std::set<StableId> targets;
	const auto bind = [&](const PersistentBinding &pair) {
		return matches(from, pair.source) && matches(to, pair.destination) &&
				before.contains(pair.source.id) && after.contains(pair.destination.id) &&
				ids.emplace(pair.source.id, pair.destination.id).second && targets.insert(pair.destination.id).second;
	};
	if (!hierarchy(from, root.source, before) || !hierarchy(to, root.destination, after) ||
			before.size() != after.size() || !bind(root) || !std::all_of(selection.members.begin(), selection.members.end(), bind) ||
			ids.size() != before.size()) {
		return 0;
	}
	for (const auto &[id, parent] : before) {
		if (parent && (!ids.contains(parent) || after.at(ids.at(id)) != ids.at(parent))) {
			return 0;
		}
	}

	auto image = levels.capture();
	ComponentSnapshot seeds;
	if (!image || image->tags || !live_tree(*levels.cells(), image->records, before, root.source) ||
			!carry(image->components, ids, selection.scalar_types, seeds)) {
		return 0;
	}
	// The normal publisher activates the real destination cells in private
	// and validates the remapped seeds against their newly acquired handles.
	const Ticket ticket = target->prepare(std::move(cells), seeds);
	if (ticket) {
		pending.emplace(Pending{ ticket, donor, levels.world()->events().size(), std::move(*image) });
	}
	return ticket;
}

bool PersistentTransfer::cancel(Ticket ticket) {
	if (!pending || pending->ticket != ticket) {
		return false;
	}
	pending.reset();
	return target->cancel(ticket);
}

bool PersistentTransfer::publish(Ticket ticket) {
	if (!pending || pending->ticket != ticket) {
		return false;
	}
	// A same-tick edit may change payloads without a structural event. A
	// reload can restore identical rows while invalidating donor handles.
	if (!publisher.resolve(source, levels, pending->donor) || levels.world()->events().size() != pending->events ||
			levels.capture() != pending->checkpoint) {
		(void)cancel(ticket);
		return false;
	}
	pending.reset();
	return target->publish(ticket);
}

std::optional<AuthoringPublication> PersistentTransfer::resolve(Ticket ticket) const {
	return target->resolve(destination, levels, ticket);
}

} // namespace egp::documents
