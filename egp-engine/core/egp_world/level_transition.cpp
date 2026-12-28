#include "level_transition.h"

#include "runtime_tag_policy.h"

#include <algorithm>
#include <initializer_list>
#include <set>
#include <utility>

namespace egp {
namespace {

// Reserve one removal per live pair and an addition plus removal per dormant pair.
bool fits_tags(const SparseTags &store, std::size_t live, std::size_t dormant, std::size_t charge = 0) {
	const auto remaining = UINT64_MAX - store.revision();
	return live <= store.capacity() && dormant <= store.capacity() - live &&
			charge <= remaining && live <= remaining - charge && dormant <= (remaining - charge - live) / 2;
}

} // namespace

LevelTransition::Level::Level(TypeRegistry &types, const documents::Draft &draft) :
		pinned(draft), scene(types) {}

LevelTransition::Level::Level(TypeRegistry &types, const documents::Draft &draft, terrain::GeneratorBinding binding) :
		pinned(draft), scene(types, binding) {}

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

LevelTransition::Ticket LevelTransition::prepare_tagged(const documents::Draft &draft,
		std::vector<documents::Cell> requested, const RuntimeTags &initial, const ComponentSnapshot &seeds) {
	return prepare_for(nullptr, draft, std::move(requested), seeds, &initial);
}

LevelTransition::Ticket LevelTransition::prepare_linked(const documents::Draft &draft,
		std::vector<documents::Cell> requested, const ComponentSnapshot &seeds, const CellLinkPlan &plan,
		const RuntimeTags *initial) {
	return prepare_for(nullptr, draft, std::move(requested), seeds, initial, &plan);
}

LevelTransition::Ticket LevelTransition::prepare_bound(terrain::GeneratorBinding destination, const documents::Draft &draft,
		std::vector<documents::Cell> requested, const ComponentSnapshot &seeds,
		const RuntimeTags *initial, const CellLinkPlan *plan) {
	return prepare_for(nullptr, draft, std::move(requested), seeds, initial, plan, &destination);
}

LevelTransition::Ticket LevelTransition::prepare_for(const documents::AuthoringPublisher *owner,
		const documents::Draft &draft, std::vector<documents::Cell> requested, const ComponentSnapshot &seeds,
		const RuntimeTags *initial, const CellLinkPlan *plan, const terrain::GeneratorBinding *destination) {
	if (pending || !registry.frozen() || !at_boundary() || requested.empty()) {
		return 0;
	}
	std::sort(requested.begin(), requested.end());
	if (std::adjacent_find(requested.begin(), requested.end()) != requested.end()) {
		return 0;
	}

	// Never expose a partial activation. The World address remains fixed from
	// construction through publication, including all component owner handles.
	auto candidate = destination ? std::make_unique<Level>(registry, draft, *destination) :
			std::make_unique<Level>(registry, draft);
	if (initial && (initial->seeds.size() > initial->policy.capacity ||
			!candidate->scene.configure_tags(initial->policy.declarations, initial->policy.capacity))) {
		return 0;
	}
	candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
	candidate->cells->tagged_controller = initial != nullptr;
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
	if (initial) {
		auto &store = *scene.tags();
		for (const auto &seed : initial->seeds) {
			const auto handle = scene.world().find(seed.owner);
			if (!candidate->cells->member(seed.owner) || store.contains(handle, seed.tag) || !store.add(handle, seed.tag)) {
				return 0;
			}
		}
	}
	if (plan) {
		candidate->plan = std::make_shared<const CellLinkPlan>(*plan);
		candidate->cells->linked_controller = true;
		const auto image = scene.capture(clock.completed());
		if (!image || !resume_groups(*candidate, *image)) {
			return 0;
		}
	} else if ((initial || !seeds.empty()) && !scene.capture(clock.completed())) {
		return 0;
	}

	prepared_tick = clock.completed();
	source_epoch = active_epoch();
	pending = std::move(candidate);
	pending_owner = owner;
	return pending->scene.world().epoch();
}

std::optional<LevelResume::Groups> LevelTransition::resume_groups(Level &level, const WorldCheckpoint &image,
		const CellLifecycle::Group *completing, std::size_t *dormant_count) {
	const auto &controller = *level.cells;
	const auto *store = level.scene.tags();
	std::size_t dormant = 0;
	if (!controller.valid() || !controller.resume_origin || controller.tagged_controller != image.tags.has_value() ||
			controller.tagged_controller != (store != nullptr) || (store && store->stored != store->size())) {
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
		if (group.requires_tags != (group.unloaded && controller.tagged_controller)) {
			return std::nullopt;
		}
		if (group.unloaded) {
			const auto &saved = proof->second;
			if (saved.tagged.has_value() != group.requires_tags) {
				return std::nullopt;
			}
			if (saved.tagged) {
				if (!saved.valid_tags(image) || saved.tagged->size() > store->capacity() - dormant) {
					return std::nullopt;
				}
				dormant += saved.tagged->size();
			}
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
	if (!expected.empty() || residents != image.records.size() || (store && !fits_tags(*store, store->stored, dormant))) {
		return std::nullopt;
	}
	if (controller.linked_controller != bool(level.plan) || (level.plan && !valid_links(level, image, result))) {
		return std::nullopt;
	}
	if (dormant_count) {
		*dormant_count = dormant;
	}
	return result;
}

// resume_groups already verified every member, parent edge and reservation.
// Match each row in its current residence before projecting a change.
bool LevelTransition::valid_links(const Level &level, const WorldCheckpoint &image, const LevelResume::Groups &states) {
	const auto &plan = *level.plan;
	const auto &draft = level.pinned;
	const auto &entry = draft.scene().entry;
	const auto &type = plan.schema.type;
	const auto *registered = level.scene.types().find(type.id);
	if (!level.scene.types().frozen() || !plan.canonical() || plan.entry.doc != entry.doc || plan.entry.revision != entry.revision ||
			!registered || *registered != type) {
		return false;
	}
	const auto endpoint = [&](const documents::AuthoringReference &ref) {
		const auto member = draft.member(ref.id);
		const auto state = states.find(ref.cell);
		return ref.key.scene == draft.scene().instance && draft.id(ref.key) == ref.id &&
				member && member->owner == ref.key.scene && member->cell == ref.cell &&
				state != states.end() && !std::holds_alternative<LevelResume::NeverActivated>(state->second);
	};
	std::map<StableId, const ComponentRecord *> rows;
	const auto collect = [&](const ComponentColumn &column, const LevelResume::Unload *proof) {
		if (column.type != type || column.rows.empty()) {
			return false;
		}
		StableId previous = 0;
		for (const auto &row : column.rows) {
			if (row.owner <= previous || (proof ? !proof->members.count(row.owner) : !level.cells->member(row.owner)) ||
					!rows.emplace(row.owner, &row).second) {
				return false;
			}
			previous = row.owner;
		}
		return true;
	};
	for (const auto &column : image.components) {
		if (column.type.id == type.id && !collect(column, nullptr)) {
			return false;
		}
	}
	for (const auto &[cell, state] : states) {
		if (const auto *proof = std::get_if<LevelResume::Unload>(&state)) {
			if (!proof->resume_rows || proof->resume_rows->size() != proof->rows.size() ||
					(proof->scalar && proof->scalar->type.id == type.id) ||
					(proof->links && !collect(*proof->links, proof))) {
				return false;
			}
			// The pose overlay may move roots, never change the returning forest.
			for (std::size_t i = 0; i < proof->rows.size(); ++i) {
				const auto &saved = (*proof->resume_rows)[i];
				const auto &original = proof->rows[i];
				if (saved.id != original.id || saved.parent != original.parent || (saved.parent && saved != original)) {
					return false;
				}
			}
		}
	}
	if (rows.size() != plan.bindings.size()) {
		return false;
	}
	for (const auto &[source, target] : plan.bindings) {
		const auto row = rows.find(source.id);
		if (!endpoint(source) || !endpoint(target) || row == rows.end() ||
				row->second->value != ComponentValue{ target.id }) {
			return false;
		}
	}
	return required_targets(level);
}

// Only a fully staged departure or qualified reload can change residency.
// Disabled sources still constrain their targets. No recursive traversal.
bool LevelTransition::required_targets(const Level &level, const CellLifecycle::Group *changing) {
	if (!level.plan || level.plan->schema.requirement == LinkRequirement::Deferred) {
		return true;
	}
	const auto resident = [&](documents::Cell cell) {
		const auto &group = level.cells->groups.at(cell);
		return &group == changing ? !group.live : group.live;
	};
	for (const auto &[source, target] : level.plan->bindings) {
		if (resident(source.cell) && !resident(target.cell)) {
			return false;
		}
	}
	return true;
}

CellLinkResult LevelTransition::resolve_link(Handle source, TypeId type, documents::Field field) const {
	using Failure = CellLinkFailure;
	if (pending || !active || !active->plan || type != active->plan->schema.type.id || field != active->plan->schema.field) {
		return Failure::BindingMismatch;
	}
	const auto &world = active->scene.world();
	const auto id = world.id(source);
	const auto &rows = active->plan->bindings;
	const auto link = std::lower_bound(rows.begin(), rows.end(), id,
			[](const CellLinkBinding &row, StableId owner) { return row.source.id < owner; });
	if (!id || link == rows.end() || link->source.id != id || !active->cells->member(id)) {
		return Failure::InvalidSource;
	}
	const auto &store = active->scene.components();
	const auto activation = store.activation(source, type);
	if (!activation || store.find(source, type) != ComponentValue{ link->target.id }) {
		return Failure::BindingMismatch;
	}
	const auto image = capture();
	const auto states = image ? resume_groups(*active, *image) : std::nullopt;
	if (!states) {
		if (active->plan->schema.requirement == LinkRequirement::Required && !world.alive(world.find(link->target.id))) {
			return Failure::RequiredMissing;
		}
		return Failure::Missing;
	}
	if (!activation->enabled()) {
		return Failure::Disabled;
	}
	const auto target = world.find(link->target.id);
	if (world.alive(target)) {
		return target;
	}
	if (active->plan->schema.requirement == LinkRequirement::Required) {
		return Failure::RequiredMissing;
	}
	const auto state = states->find(link->target.cell);
	return state != states->end() && std::holds_alternative<LevelResume::Unload>(state->second) ?
			Failure::Unloaded : Failure::Missing;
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

bool LevelTransition::deactivate_for_resume_with_tags(documents::Cell cell, const TypeDescriptor *scalar) {
	return unload_for_resume(cell, true, scalar, true);
}

bool LevelTransition::deactivate_for_resume_with_links(documents::Cell cell, const TypeDescriptor *scalar) {
	return active && unload_for_resume(cell, true, scalar, active->cells->tagged_controller, true);
}

bool LevelTransition::unload_for_resume(documents::Cell cell, bool preserve_pose, const TypeDescriptor *scalar,
		bool tagged, bool linked) {
	if (pending || !active || active->cells->tagged_controller != tagged ||
			active->cells->linked_controller != linked || !active->cells->active(cell)) {
		return false;
	}
	const auto before = capture();
	std::size_t dormant = 0;
	if (!before || !resume_groups(*active, *before, nullptr, &dormant)) {
		return false;
	}
	auto proof = LevelResume::stage_unload(active->pinned, cell, *before, preserve_pose, scalar, tagged, active->plan.get());
	if (!proof || (scalar && !proof->valid_scalar(registry, active->scene.components()))) {
		return false;
	}
	auto *membership = active->scene.tags();
	if (membership) {
		const auto departing = proof->tagged->size();
		// The current budget bounds dormant + stored by capacity.
		if (departing > membership->stored ||
				!fits_tags(*membership, membership->stored - departing, dormant + departing, departing)) {
			return false;
		}
	}
	// Allocate before removal. Only a successful transition qualifies this
	// residency. A later direct unload cannot reuse a stale map entry.
	auto staged = active->evidence;
	const auto entry = staged.insert_or_assign(cell, std::move(*proof)).first;
	auto &controller = *active->cells;
	auto &group = controller.groups.at(cell);
	if (!required_targets(*active, &group) || !controller.deactivate_group(cell)) {
		return false;
	}
	if (membership) {
		membership->prune_stale();
		group.requires_tags = true;
	}
	if (scalar || entry->second.links) {
		active->scene.components().prune_stale();
		group.requires_scalar = scalar != nullptr;
	}
	group.resume_rows = entry->second.resume_rows;
	active->evidence.swap(staged);
	group.resume_qualified = true;
	return true;
}

bool LevelTransition::activate_for_resume_with_scalar(std::uint64_t expected_epoch, documents::Cell cell,
		CellLifecycle::Ticket ticket, const TypeDescriptor &scalar) {
	return activate_payload(expected_epoch, cell, ticket, &scalar, false);
}

bool LevelTransition::activate_for_resume_with_tags(std::uint64_t expected_epoch, documents::Cell cell,
		CellLifecycle::Ticket ticket, const TypeDescriptor *scalar) {
	return activate_payload(expected_epoch, cell, ticket, scalar, true);
}

bool LevelTransition::activate_for_resume_with_links(std::uint64_t expected_epoch, documents::Cell cell,
		CellLifecycle::Ticket ticket, const TypeDescriptor *scalar) {
	return active && activate_payload(expected_epoch, cell, ticket, scalar, active->cells->tagged_controller, true);
}

bool LevelTransition::activate_payload(std::uint64_t expected_epoch, documents::Cell cell,
		CellLifecycle::Ticket ticket, const TypeDescriptor *scalar, bool tagged, bool linked) {
	if (pending || !active || active_epoch() != expected_epoch || active->cells->tagged_controller != tagged ||
			active->cells->linked_controller != linked) {
		return false;
	}
	auto &controller = *active->cells;
	const auto it = controller.groups.find(cell);
	if (it == controller.groups.end() || controller.request(ticket) != &it->second ||
			it->second.requires_tags != tagged || it->second.requires_scalar != (scalar != nullptr)) {
		return false;
	}
	auto &group = it->second;
	std::size_t dormant = 0;
	if (const auto before = capture(); !before || !resume_groups(*active, *before, &group, &dormant)) {
		return false;
	}
	const auto proof = active->evidence.find(cell);
	if (!group.unloaded || !group.resume_qualified || !group.resume_rows || proof == active->evidence.end() ||
			!required_targets(*active, &group)) {
		return false;
	}
	const auto &links = proof->second.links;
	const auto &column = proof->second.scalar;
	if (column && (!scalar || column->type != *scalar)) {
		return false;
	}

	// Check capacity for every incoming node without relying on stale cleanup.
	auto &store = active->scene.components();
	auto remaining = store.entries.max_size() - store.entries.size();
	decltype(store.entries) staged(store.entries.key_comp(), store.entries.get_allocator());
	for (const auto *payload : { &column, &links }) {
		if (!*payload) {
			continue;
		}
		const auto &incoming = **payload;
		if (incoming.rows.size() > remaining) {
			return false;
		}
		remaining -= incoming.rows.size();
		for (const auto &row : incoming.rows) {
			const auto key = std::make_pair(incoming.type.id, row.owner);
			const auto existing = store.entries.find(key);
			if (existing != store.entries.end() && store.world.alive(existing->second.owner)) {
				return false;
			}
			if (!staged.try_emplace(key, ComponentStore::Entry{ {}, row.value, row.activation }).second) {
				return false;
			}
		}
	}
	std::optional<SparseTags::Reload> staged_tags;
	auto *membership = active->scene.tags();
	if (membership) {
		const auto &pairs = *proof->second.tagged;
		// resume_groups counted this exact proof once among all dormant groups.
		if (!membership->stage_reload(pairs, dormant - pairs.size(), staged_tags.emplace())) {
			return false;
		}
	}
	if (!controller.reload_payload_group(group)) {
		return false;
	}

	// The published forest contains every owner. Stale generations cannot
	// revive, so pruning leaves disjoint keys for equal-allocator node transfer.
	for (auto &[key, entry] : staged) {
		entry.owner = store.world.find(key.second);
	}
	store.prune_stale();
	store.entries.merge(staged);
	if (membership) {
		membership->publish_reload(*staged_tags);
	}
	group.pending = 0;
	group.unloaded = false;
	group.live = true;
	group.resume_qualified = false;
	group.requires_scalar = false;
	group.requires_tags = false;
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
	return LevelResume(*document, *image, *states, active->plan);
}

LevelTransition::Ticket LevelTransition::prepare_resume(const LevelResume &saved) {
	return prepare_resume_impl(saved, nullptr);
}

LevelTransition::Ticket LevelTransition::prepare_resume_tagged(const LevelResume &saved, const TagPolicy &policy) {
	return prepare_resume_impl(saved, &policy);
}

LevelTransition::Ticket LevelTransition::prepare_resume_linked(const LevelResume &saved, const CellLinkPlan &expected,
		const TagPolicy *policy) {
	return prepare_resume_impl(saved, policy, &expected);
}

LevelTransition::Ticket LevelTransition::prepare_resume_bound(terrain::GeneratorBinding destination, const LevelResume &saved,
		const TagPolicy *policy, const CellLinkPlan *expected) {
	return prepare_resume_impl(saved, policy, expected, &destination);
}

LevelTransition::Ticket LevelTransition::prepare_resume_impl(const LevelResume &saved, const TagPolicy *policy,
		const CellLinkPlan *expected, const terrain::GeneratorBinding *destination) {
	if (active || pending || !registry.frozen() || !at_boundary() || saved.tick() != clock.completed() ||
			saved.world.generator.has_value() != (destination != nullptr) ||
			(destination && *saved.world.generator != destination->identity()) ||
			saved.world.tags.has_value() != (policy != nullptr) || bool(saved.plan) != (expected != nullptr) ||
			(expected && *saved.plan != *expected)) {
		return 0;
	}
	auto candidate = destination ? std::make_unique<Level>(registry, documents::Draft(saved.document), *destination) :
			std::make_unique<Level>(registry, documents::Draft(saved.document));
	if ((policy && !candidate->scene.configure_tags(policy->declarations, policy->capacity)) ||
			!candidate->scene.restore(saved.world, clock.completed())) {
		return 0;
	}
	// Restore replaces the World. Bind once, at its final address, while the
	// candidate is still private. No activation or new creation events here.
	auto &controller = candidate->cells.emplace(candidate->scene.world(), candidate->pinned);
	controller.tagged_controller = policy != nullptr;
	candidate->plan = saved.plan;
	controller.linked_controller = expected != nullptr;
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
			group.requires_tags = proof->tagged.has_value();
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

const SparseTags *LevelTransition::tags() const {
	return active ? active->scene.tags() : nullptr;
}

bool LevelTransition::set_tag(Handle owner, TagId tag, bool present) {
	if (pending || !active || !active->scene.tags()) {
		return false;
	}
	auto &store = *active->scene.tags();
	const auto id = active->scene.world().id(owner);
	if (!id || !active->cells->member(id) || !store.columns.contains(tag)) {
		return false;
	}
	std::size_t dormant = 0;
	const auto image = capture();
	if (!image || !resume_groups(*active, *image, nullptr, &dormant)) {
		return false;
	}
	if (store.contains(owner, tag) == present) {
		return true;
	}
	if (!present) {
		// Removal spends one revision and releases one reserved removal.
		return store.remove(owner, tag);
	}
	return store.stored < store.capacity() && fits_tags(store, store.stored + 1, dormant, 1) &&
			store.add(owner, tag);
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
