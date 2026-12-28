#include "prefab_inspector.h"

#include <algorithm>
#include <utility>

namespace egp::documents {

void PrefabInspector::discard() {
	if (!pending) {
		return;
	}
	if (const auto *apply = std::get_if<std::shared_ptr<const DefinitionPreview>>(&pending->detail)) {
		(void)edits.cancel_definition(*apply);
	} else {
		(void)edits.cancel(std::get<std::shared_ptr<const PrefabPreview>>(pending->detail));
	}
	pending.reset();
}

void PrefabInspector::clear() {
	discard();
	selected.reset();
	inspector.clear();
}

PrefabSelectionResult PrefabInspector::select_row(const History &owner, std::uint64_t expected, const HierarchyRow &row) {
	using Error = PrefabSelectionError;
	// Check the borrowed row before replacing the selection that may own it.
	const auto reject = [this](Error reason) {
		clear();
		return reason;
	};
	if (&owner != &history || row.key.scene != history.current().scene().instance ||
			row.membership.owner != row.key.scene) {
		return reject(Error::WrongOwner);
	}
	if (expected != history.revision()) {
		return reject(Error::StaleRevision);
	}
	if (row.key.path.empty()) {
		return reject(Error::NotPrefab);
	}
	const auto bound = history.current().id(row.key);
	if (!bound) {
		return reject(Error::Unavailable);
	}
	if (*bound != row.id) {
		return reject(Error::BindingMismatch);
	}
	const Pin pin = row.pin;
	auto view = select(expected, *bound);
	if (!view) {
		return Error::Unavailable;
	}
	if (view->row.pin.doc != pin.doc || view->row.pin.revision != pin.revision) {
		return reject(Error::BindingMismatch);
	}
	return view;
}

std::shared_ptr<const InspectorView> PrefabInspector::select(std::uint64_t expected, StableId id) {
	clear();
	if (!inspector.select(expected, id)) {
		return {};
	}
	auto view = inspector.inspect();
	if (!view || view->target.key.path.empty()) {
		inspector.clear();
		return {};
	}
	revision = expected;
	selected = std::make_shared<const InspectorView>(std::move(*view));
	return selected;
}

std::shared_ptr<const PrefabFieldPreview> PrefabInspector::preview(
		const std::shared_ptr<const InspectorView> &selection, PrefabFieldAction action) {
	if (!selected || selected != selection || revision != history.revision()) {
		return {};
	}
	discard();
	if (!selected->explicit_value) {
		return {};
	}
	const auto id = selected->row.id;
	if (action == PrefabFieldAction::ApplyDefinition) {
		auto apply = edits.preview_definition(revision, id);
		if (!apply) {
			return {};
		}
		const auto changed = std::count_if(apply->instances.begin(), apply->instances.end(),
				[](const DefinitionImpact &impact) { return impact.before != impact.after; });
		pending = std::make_shared<const PrefabFieldPreview>(PrefabFieldPreview{
				selected, apply, apply->instances.size(), static_cast<std::size_t>(changed) });
	} else if (action == PrefabFieldAction::RevertInstance) {
		auto revert = edits.preview_local(revision, id, { { id, std::nullopt } });
		if (!revert) {
			return {};
		}
		pending = std::make_shared<const PrefabFieldPreview>(PrefabFieldPreview{
				selected, revert, 1, selected->effective == selected->inherited ? 0u : 1u });
	}
	return pending;
}

bool PrefabInspector::commit(const std::shared_ptr<const PrefabFieldPreview> &request) {
	if (!pending || pending != request || pending->selection != selected || revision != history.revision()) {
		return false;
	}
	auto accepted = std::move(pending);
	if (const auto *apply = std::get_if<std::shared_ptr<const DefinitionPreview>>(&accepted->detail)) {
		return edits.commit_definition(*apply);
	}
	return edits.commit(std::get<std::shared_ptr<const PrefabPreview>>(accepted->detail));
}

bool PrefabInspector::cancel(const std::shared_ptr<const PrefabFieldPreview> &request) {
	if (!pending || pending != request) {
		return false;
	}
	discard();
	return true;
}

} // namespace egp::documents
