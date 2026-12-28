#pragma once

#include "authoring_reference.h"
#include "type_registry.h"

#include <variant>
#include <vector>

namespace egp {

// Required needs a resident target for every resident source, even if disabled.
// Deferred also permits a target with a qualified unload proof.
enum class LinkRequirement { Required, Deferred };

// Supplied by the component schema owner, independently of any stored value.
// One field per opted-in column. Its stable ID is local to this descriptor.
struct CellLinkField {
	TypeDescriptor type;
	documents::Field field;
	LinkRequirement requirement;
};

struct CellLinkBinding {
	documents::AuthoringReference source;
	documents::AuthoringReference target;
};

enum class CellLinkFailure { InvalidSource, BindingMismatch, Disabled, Missing, Unloaded, RequiredMissing };
using CellLinkResult = std::variant<CellLinkFailure, Handle>;

// Trusted declaration only. Admission must separately check the frozen schema,
// pinned Draft, actual component rows and projected cell membership.
struct CellLinkPlan {
	const documents::Pin entry;
	const CellLinkField schema;
	const std::vector<CellLinkBinding> bindings;

	// Never reorder or silently collapse caller rows during recovery.
	[[nodiscard]] bool canonical() const {
		if (entry.doc == documents::Doc{} || !entry.revision || schema.field == documents::Field{} ||
				!schema.type.id || schema.type.id == parent_type_id || schema.type.id == local_position_type_id ||
				schema.type.kind != ValueKind::StableId || schema.type.name.empty() || !schema.type.version ||
				(schema.requirement != LinkRequirement::Required && schema.requirement != LinkRequirement::Deferred) ||
				bindings.empty()) {
			return false;
		}
		StableId previous = 0;
		for (const auto &[source, target] : bindings) {
			if (source.id <= previous || !target.id || source.id == target.id || source.cell == target.cell ||
					source.level != entry.doc || target.level != entry.doc || source.key.scene != target.key.scene) {
				return false;
			}
			previous = source.id;
		}
		return true;
	}

	[[nodiscard]] bool operator==(const CellLinkPlan &other) const {
		if (entry.doc != other.entry.doc || entry.revision != other.entry.revision ||
				schema.type != other.schema.type || schema.field != other.schema.field ||
				schema.requirement != other.schema.requirement || bindings.size() != other.bindings.size()) {
			return false;
		}
		const auto same = [](const documents::AuthoringReference &a, const documents::AuthoringReference &b) {
			return a.level == b.level && a.id == b.id && a.cell == b.cell && !(a.key < b.key) && !(b.key < a.key);
		};
		for (std::size_t i = 0; i < bindings.size(); ++i) {
			if (!same(bindings[i].source, other.bindings[i].source) || !same(bindings[i].target, other.bindings[i].target)) {
				return false;
			}
		}
		return true;
	}
};

} // namespace egp
