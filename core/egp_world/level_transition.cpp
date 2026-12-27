#include "level_transition.h"

#include <algorithm>
#include <set>
#include <utility>

namespace egp {

LevelTransition::Level::Level(TypeRegistry &types, const documents::Draft &draft) :
		pinned(draft), scene(types) {}

LevelTransition::LevelTransition(TypeRegistry &types, FixedStep &timer) :
		registry(types), clock(timer) {}

bool LevelTransition::at_boundary() const {
	return clock.valid() && clock.begun() == clock.completed();
}

std::uint64_t LevelTransition::active_epoch() const {
	return active ? active->scene.world().epoch() : 0;
}

LevelTransition::Ticket LevelTransition::prepare(const documents::Draft &draft,
		std::vector<documents::Cell> requested, const ComponentSnapshot &seeds) {
	return prepare_for(nullptr, draft, std::move(requested), seeds);
}

LevelTransition::Ticket LevelTransition::prepare_for(const documents::AuthoringPublisher *owner,
		const documents::Draft &draft, std::vector<documents::Cell> requested, const ComponentSnapshot &seeds) {
	if (pending || !registry.frozen() || !at_boundary() || requested.empty()) {
		return 0;
	}
	std::sort(requested.begin(), requested.end());
	if (std::adjacent_find(requested.begin(), requested.end()) != requested.end()) {
		return 0;
	}

	// Never expose a partial activation. The World address remains fixed from
	// construction through publication, including all component owner handles.
	auto candidate = std::make_unique<Level>(registry, draft);
	candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
	for (const auto cell : requested) {
		const auto ticket = candidate->cells->prepare(cell);
		if (!ticket || !candidate->cells->activate(ticket)) {
			return 0;
		}
	}

	// Restoring a whole checkpoint here would invalidate the cell controller.
	// Bind only the destination rows to handles from the activated cells.
	auto &scene = candidate->scene;
	std::set<TypeId> seen;
	for (const auto &column : seeds) {
		const auto *type = registry.find(column.type.id);
		if (!type || *type != column.type || column.rows.empty() || !seen.insert(type->id).second) {
			return 0;
		}
		for (const auto &row : column.rows) {
			if (!scene.components().insert(scene.world().find(row.owner), type->id, row.value, row.activation)) {
				return 0;
			}
		}
	}
	// Apply the checkpoint's finite-value policy before accepting seeded data.
	if (!seeds.empty() && !scene.capture(clock.completed())) {
		return 0;
	}

	prepared_tick = clock.completed();
	source_epoch = active_epoch();
	pending = std::move(candidate);
	pending_owner = owner;
	return pending->scene.world().epoch();
}

std::optional<LevelResume::Groups> LevelTransition::resume_groups(Level &level, const WorldCheckpoint &image,
		const CellLifecycle::Group *completing) {
	const auto &controller = *level.cells;
	if (!controller.valid() || !controller.resume_origin || image.tags) {
		return std::nullopt;
	}
	const auto authored = level.pinned.activation_snapshot();
	if (!authored || authored->size() != controller.membership.size()) {
		return std::nullopt;
	}

	auto same_member = [](const documents::Member &a, const documents::Member &b) {
		return a.owner == b.owner && a.placed_root == b.placed_root && a.cell == b.cell && a.order == b.order;
	};
	std::map<StableId, Record> expected;
	for (const auto &row : *authored) {
		if (!expected.emplace(row.id, row).second) {
			return std::nullopt;
		}
	}

	LevelResume::Groups result;
	std::size_t residents = 0;
	for (const auto &[cell, group] : controller.groups) {
		if ((group.pending && &group != completing) || group.records.empty() || (group.live && group.unloaded) ||
				group.unloaded != group.resume_qualified) {
			return std::nullopt;
		}
		const auto proof = level.evidence.find(cell);
		if (group.unloaded && (proof == level.evidence.end() || proof->second.rows != group.records ||
				proof->second.resume_rows != group.resume_rows || proof->second.members.size() != group.records.size())) {
			return std::nullopt;
		}
		if (group.requires_scalar != (group.unloaded && proof->second.scalar.has_value()) ||
				(group.requires_scalar && !proof->second.valid_scalar(level.scene.types(), level.scene.components()))) {
			return std::nullopt;
		}
		for (const auto &row : group.records) {
			const auto original = expected.find(row.id);
			const auto member = level.pinned.member(row.id);
			const auto current = controller.membership.find(row.id);
			if (original == expected.end() || original->second != row || !member || member->cell != cell ||
					current == controller.membership.end() || !same_member(*member, current->second)) {
				return std::nullopt;
			}
			expected.erase(original);
			if (group.unloaded) {
				const auto saved = proof->second.members.find(row.id);
				if (saved == proof->second.members.end() || !same_member(*member, saved->second)) {
					return std::nullopt;
				}
			}
			const auto live = std::lower_bound(image.records.begin(), image.records.end(), row.id,
					[](const Record &record, StableId id) { return record.id < id; });
			const bool present = live != image.records.end() && live->id == row.id;
			if (present != group.live || (present && live->parent != row.parent) ||
					std::binary_search(image.retired_ids.begin(), image.retired_ids.end(), row.id) != group.unloaded) {
				return std::nullopt;
			}
		}
		if (group.live) {
			residents += group.records.size();
			result.emplace(cell, LevelResume::Resident{});
		} else if (group.unloaded) {
			result.emplace(cell, proof->second);
		} else {
			result.emplace(cell, LevelResume::NeverActivated{});
		}
	}
	if (!expected.empty() || residents != image.records.size()) {
		return std::nullopt;
	}
	return result;
}

bool LevelTransition::deactivate_for_resume(documents::Cell cell) {
	return unload_for_resume(cell, false);
}

bool LevelTransition::deactivate_for_resume_with_pose(documents::Cell cell) {
	return unload_for_resume(cell, true);
}

bool LevelTransition::deactivate_for_resume_with_scalar(documents::Cell cell, const TypeDescriptor &scalar) {
	return unload_for_resume(cell, true, &scalar);
}

bool LevelTransition::unload_for_resume(documents::Cell cell, bool preserve_pose, const TypeDescriptor *scalar) {
	if (pending || !active || !active->cells->active(cell)) {
		return false;
	}
	const auto before = capture();
	if (!before || !resume_groups(*active, *before)) {
		return false;
	}
	auto proof = LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose, scalar);
	if (!proof || (scalar && !proof->valid_scalar(registry, active->scene.components()))) {
		return false;
	}
	// Allocate before removal. Only a successful transition qualifies this
	// residency. A later direct unload cannot reuse a stale map entry.
	auto staged = active->evidence;
	const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;
	auto &controller = *active->cells;
	auto &group = controller.groups.at(cell);
	if (!controller.deactivate(cell)) {
		return false;
	}
	if (scalar) {
		active->scene.components().prune_stale();
		group.requires_scalar = true;
	}
	group.resume_rows = entry->second.resume_rows;
	active->evidence.swap(staged);
	group.resume_qualified = true;
	return true;
}

bool LevelTransition::activate_for_resume_with_scalar(std::uint64_t expected_epoch, documents::Cell cell,
		CellLifecycle::Ticket ticket, const TypeDescriptor &scalar) {
	if (pending || !active || active_epoch() != expected_epoch) {
		return false;
	}
	auto &controller = *active->cells;
	const auto it = controller.groups.find(cell);
	if (it == controller.groups.end() || controller.request(ticket) != &it->second || !it->second.requires_scalar) {
		return false;
	}
	auto &group = it->second;
	if (const auto before = capture(); !before || !resume_groups(*active, *before, &group)) {
		return false;
	}
	const auto proof = active->evidence.find(cell);
	const auto &column = *proof->second.scalar;
	if (column.type != scalar) {
		return false;
	}

	// Check capacity for every incoming node without relying on stale cleanup.
	auto &store = active->scene.components();
	if (column.rows.size() > store.entries.max_size() - store.entries.size()) {
		return false;
	}
	decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());
	for (const auto &row : column.rows) {
		const auto key = std::make_pair(column.type.id, row.owner);
		const auto existing = store.entries.find(key);
		if (existing != store.entries.end() && store.world.alive(existing->second.owner)) {
			return false;
		}
		if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) {
			return false;
		}
	}
	if (!controller.reload_scalar_group(group)) {
		return false;
	}

	// The published forest contains every owner. Stale generations cannot
	// revive, so pruning leaves disjoint keys for equal-allocator node transfer.
	for (auto &[key, entry] : staged) {
		entry.owner = store.world.find(key.second);
	}
	store.prune_stale();
	store.entries.merge(staged);
	group.pending = 0;
	group.unloaded = false;
	group.live = true;
	group.resume_qualified = false;
	group.requires_scalar = false;
	group.resume_rows.reset();
	active->evidence.erase(proof);
	return true;
}

std::optional<LevelResume> LevelTransition::capture_resume() const {
	if (pending) {
		return std::nullopt;
	}
	const auto image = capture();
	if (!image) {
		return std::nullopt;
	}
	const auto states = resume_groups(*active, *image);
	const auto document = active->pinned.save();
	if (!states || !document) {
		return std::nullopt;
	}
	return LevelResume(*document, *image, *states);
}

LevelTransition::Ticket LevelTransition::prepare_resume(const LevelResume &saved) {
	if (active || pending || !registry.frozen() || !at_boundary() || saved.tick() != clock.completed()) {
		return 0;
	}
	auto candidate = std::make_unique<Level>(registry, documents::Draft(saved.document));
	if (!candidate->scene.restore(saved.world, clock.completed())) {
		return 0;
	}
	// Restore replaces the World. Bind once, at its final address, while the
	// candidate is still private. No activation or new creation events here.
	auto &controller = candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
	if (!controller.valid() || controller.groups.size() != saved.groups.size()) {
		return 0;
	}
	for (auto &[cell, group] : controller.groups) {
		const auto state = saved.groups.find(cell);
		if (state == saved.groups.end() || state->second.valueless_by_exception()) {
			return 0;
		}
		group.live = std::holds_alternative<LevelResume::Resident>(state->second);
		if (const auto *proof = std::get_if<LevelResume::Unload>(&state->second)) {
			candidate->evidence.emplace(cell, *proof);
			group.requires_scalar = proof->scalar.has_value();
			group.resume_rows = proof->resume_rows;
			group.unloaded = true;
			group.resume_qualified = true;
		}
	}
	const auto restored = candidate->scene.capture(clock.completed());
	if (!restored || *restored != saved.world || !resume_groups(*candidate, *restored)) {
		return 0;
	}
	prepared_tick = clock.completed();
	source_epoch = 0;
	pending = std::move(candidate);
	pending_owner = nullptr;
	return pending->scene.world().epoch();
}

bool LevelTransition::cancel(Ticket ticket) {
	return cancel_for(nullptr, ticket);
}

bool LevelTransition::cancel_for(const documents::AuthoringPublisher *owner, Ticket ticket) {
	if (!pending || pending_owner != owner || pending->scene.world().epoch() != ticket) {
		return false;
	}
	pending_owner = nullptr;
	pending.reset();
	return true;
}

bool LevelTransition::publish(Ticket ticket) {
	return publish_for(nullptr, ticket);
}

bool LevelTransition::publish_for(const documents::AuthoringPublisher *owner, Ticket ticket) {
	if (!pending || pending_owner != owner || pending->scene.world().epoch() != ticket || !at_boundary() ||
			clock.completed() != prepared_tick || active_epoch() != source_epoch) {
		return false;
	}
	pending_owner = nullptr;
	active.swap(pending);
	pending.reset();
	return true;
}

documents::Instance LevelTransition::instance() const {
	return active ? active->pinned.scene().instance : documents::Instance{};
}

World *LevelTransition::world() {
	return active ? &active->scene.world() : nullptr;
}

ComponentStore *LevelTransition::components() {
	return active ? &active->scene.components() : nullptr;
}

CellLifecycle *LevelTransition::cells() {
	return active ? &*active->cells : nullptr;
}

std::optional<WorldCheckpoint> LevelTransition::capture() const {
	if (!active || !at_boundary() || !active->cells->valid()) {
		return std::nullopt;
	}
	return active->scene.capture(clock.completed());
}

} // namespace egp
