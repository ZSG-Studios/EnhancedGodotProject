#include "cell_link.h"

#include <algorithm>
#include <utility>

namespace egp {
namespace {

bool matches_entry(const documents::History &host, documents::Pin pin) {
	const auto &actual = host.current().scene().entry;
	return pin.doc != documents::Doc{} && pin.revision && pin.doc == actual.doc && pin.revision == actual.revision;
}

// The publication helper checks the full key, ID, cell and every parent edge
// through the placed root. Also require the original member ordering.
bool resident(const documents::AuthoringPublication &publication, const documents::AuthoringReference &ref) {
	const auto observed = documents::observe_authoring_availability(publication, ref);
	if (!observed || observed->state != documents::ReferenceAvailability::Loaded) {
		return false;
	}
	const auto authored = publication.host.current().member(ref.id);
	const auto live = publication.levels.cells()->member(ref.id);
	return authored && live && authored->order == live->order;
}

} // namespace

CellLinkColumn::CellLinkColumn(LevelTransition::Ticket epoch, documents::Pin pin, CellLinkField declaration,
		std::vector<CellLinkBinding> ordered) :
		ticket(epoch), entry(pin), schema(std::move(declaration)), bindings(std::move(ordered)) {}

std::optional<CellLinkColumn> CellLinkColumn::bind(const documents::AuthoringPublisher &publisher,
		const documents::History &host, LevelTransition &levels, LevelTransition::Ticket ticket,
		documents::Pin entry, CellLinkField schema, std::vector<CellLinkBinding> bindings) {
	const auto publication = publisher.resolve(host, levels, ticket);
	if (!publication || !levels.action_clock() || !matches_entry(host, entry) || bindings.empty() ||
			schema.field == documents::Field{} || schema.type.kind != ValueKind::StableId ||
			schema.type.id == parent_type_id || schema.type.id == local_position_type_id ||
			(schema.requirement != LinkRequirement::Required && schema.requirement != LinkRequirement::Deferred)) {
		return std::nullopt;
	}

	// Capture supplies the actual frozen registry descriptor and all live
	// owners in stable ID order, including disabled rows.
	const auto image = levels.capture();
	if (!image) {
		return std::nullopt;
	}
	const auto &columns = image->components;
	const auto column = std::find_if(columns.begin(), columns.end(), [&](const ComponentColumn &candidate) {
		return candidate.type == schema.type;
	});
	if (column == columns.end() || column->rows.size() != bindings.size()) {
		return std::nullopt;
	}
	std::sort(bindings.begin(), bindings.end(), [](const CellLinkBinding &a, const CellLinkBinding &b) {
		return a.source.id < b.source.id;
	});
	for (std::size_t i = 0; i < bindings.size(); ++i) {
		const auto &link = bindings[i];
		const auto &row = column->rows[i];
		if (link.source.cell == link.target.cell || row.owner != link.source.id ||
				row.value != ComponentValue{ link.target.id } ||
				!resident(*publication, link.source) || !resident(*publication, link.target)) {
			return std::nullopt;
		}
	}
	return CellLinkColumn(ticket, entry, std::move(schema), std::move(bindings));
}

CellLinkResult CellLinkColumn::resolve(const documents::AuthoringPublisher &publisher,
		const documents::History &host, LevelTransition &levels, Handle source,
		TypeId type, documents::Field field) const {
	using Failure = CellLinkFailure;
	const auto publication = publisher.resolve(host, levels, ticket);
	if (!publication || !levels.action_clock() || !matches_entry(host, entry) ||
			type != schema.type.id || field != schema.field) {
		return Failure::BindingMismatch;
	}
	const auto &world = *levels.world();
	const auto id = world.id(source);
	const auto link = std::lower_bound(bindings.begin(), bindings.end(), id,
			[](const CellLinkBinding &binding, StableId owner) { return binding.source.id < owner; });
	if (!id || link == bindings.end() || link->source.id != id || !resident(*publication, link->source)) {
		return Failure::InvalidSource;
	}
	const auto &target = link->target;
	const auto &store = *levels.components();
	const auto activation = store.activation(source, type);
	if (!activation || store.find(source, type) != ComponentValue{ target.id }) {
		return Failure::BindingMismatch;
	}
	if (!activation->enabled()) {
		return Failure::Disabled;
	}
	const auto handle = world.find(target.id);
	if (world.alive(handle)) {
		if (!resident(*publication, target)) {
			return Failure::BindingMismatch;
		}
		return handle;
	}
	if (schema.requirement == LinkRequirement::Required) {
		return Failure::RequiredMissing;
	}

	// A valid recovery image proves that every reserved authored member
	// belongs to a qualified unload. The availability check additionally
	// requires this exact inactive target and its placed root to be reserved.
	if (!levels.capture_resume()) {
		return Failure::Missing;
	}
	const documents::ReferenceAvailabilityView absence{
		host, publication->revision, target, documents::ReferenceAvailability::Unloaded
	};
	const auto observed = documents::observe_authoring_availability(*publication, target, &absence);
	return observed && observed->state == documents::ReferenceAvailability::Unloaded ?
			Failure::Unloaded : Failure::Missing;
}

} // namespace egp
