#include "authoring_reference.h"

#include <algorithm>

namespace egp::documents {

std::optional<AuthoringReference> capture_authoring_reference(const Draft &draft, const Key &key) {
	const auto id = draft.id(key);
	if (!id) {
		return {};
	}
	const auto member = draft.member(*id);
	if (!member || member->owner != key.scene) {
		return {};
	}
	return AuthoringReference{ draft.scene().entry.doc, key, *id, member->cell };
}

ReferenceDecision resolve_authoring_reference(const History &host,
		const AuthoringReference &reference, const ReferenceAvailabilityView &view) {
	using Result = ReferenceDecision;
	if (&host != &view.host) {
		return Result::WrongHost;
	}
	if (view.revision != host.revision()) {
		return Result::StaleRevision;
	}
	const Draft &draft = host.current();
	const Scene &scene = draft.scene();
	const auto &target = view.target;
	const auto &key = reference.key;
	if (reference.level == Doc{} || reference.level != scene.entry.doc || target.level != reference.level ||
			key.scene == Instance{} || key.scene != scene.instance || target.key.scene != key.scene) {
		return Result::WrongLevel;
	}
	if (reference.cell == Cell{} || reference.cell != target.cell) {
		return Result::WrongCell;
	}
	if (!reference.id || reference.id != target.id || key.object == Object{} || key.object != target.key.object ||
			key.path != target.key.path || std::find(key.path.begin(), key.path.end(), Placement{}) != key.path.end()) {
		return Result::BindingMismatch;
	}

	const auto bound = draft.id(key);
	const auto member = draft.member(reference.id);
	if (!bound && !member) {
		// An ID gap alone never proves deletion. An invalid Draft cannot
		// corroborate absence either. save() is its public validity check.
		if (view.state == ReferenceAvailability::Deleted && reference.id <= draft.high_water() && draft.save()) {
			return Result::Deleted;
		}
		return Result::Unavailable;
	}
	if (!bound || *bound != reference.id || !member || member->owner != key.scene) {
		return Result::BindingMismatch;
	}
	if (member->cell != reference.cell) {
		return Result::WrongCell;
	}

	switch (view.state) {
		case ReferenceAvailability::Loaded:
			return Result::Resolved;
		case ReferenceAvailability::Unloaded:
			return Result::Unloaded;
		case ReferenceAvailability::Deleted:
			return Result::BindingMismatch;
		default:
			return Result::Unavailable;
	}
}

} // namespace egp::documents
