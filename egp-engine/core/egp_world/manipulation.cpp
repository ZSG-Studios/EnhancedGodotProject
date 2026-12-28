#include "manipulation.h"

#include <bit>
#include <utility>

namespace egp::documents {
namespace {

bool valid_position(Vec3 position) {
	constexpr auto exponent = UINT64_C(0x7ff0000000000000);
	for (double value : { position.x, position.y, position.z }) {
		if ((std::bit_cast<std::uint64_t>(value) & exponent) == exponent) {
			return false;
		}
	}
	return true;
}

Vec3 translate(Vec3 parent, Vec3 local) {
	return { parent.x + local.x, parent.y + local.y, parent.z + local.z };
}

} // namespace

bool Manipulation::select(std::uint64_t revision, StableId id, SelectionScope scope) {
	if (!controller.select(revision, id, scope)) {
		return false;
	}
	gesture.reset();
	return true;
}

void Manipulation::clear() {
	gesture.reset();
	controller.clear();
}

bool Manipulation::current(const DragId &id) const {
	return gesture && gesture->id.basis == id.basis && gesture->revision == history.revision();
}

std::optional<DragId> Manipulation::begin(std::uint64_t revision, Preserve basis) {
	if (revision != history.revision() || (gesture && gesture->revision == revision) ||
			(basis != Preserve::Local && basis != Preserve::World)) {
		return {};
	}
	auto selected = controller.selection();
	if (!selected) {
		return {};
	}
	const auto tree = controller.hierarchy();
	if (!tree || !tree->conflicts.empty()) {
		return {};
	}

	const InspectorView &root = selected->root;
	const Draft &draft = history.current();
	std::vector<Vec3> ancestors;
	std::vector<Descendant> descendants;
	bool found = false;
	// Preorder keeps the current ancestor chain on the stack. Retain only
	// the branch locals needed to check derived positions during the drag.
	for (const HierarchyRow &row : tree->rows) {
		if (row.id == root.row.id) {
			ancestors.resize(row.depth);
			found = true;
			continue;
		}
		if (found && row.depth <= root.row.depth) {
			break;
		}
		const Target target{ row.key, Component::transform, Field::local, {} };
		const Vec3 local = draft.explicit_value(target).value_or(row.inherited);
		if (found) {
			descendants.push_back({ row.depth - root.row.depth, local });
		} else {
			ancestors.resize(row.depth);
			ancestors.push_back(translate(ancestors.empty() ? Vec3{} : ancestors.back(), local));
		}
	}
	if (!found) {
		return {};
	}
	const Vec3 parent = ancestors.empty() ? Vec3{} : ancestors.back();
	TranslationPreview initial{ root.row.id, root.effective, translate(parent, root.effective), std::move(selected->ids) };
	gesture = Gesture{ DragId(basis), revision, root.target, root.explicit_value, root.effective, parent,
		std::move(initial), std::move(descendants) };
	return gesture->id;
}

bool Manipulation::update(const DragId &id, Vec3 absolute_position) {
	if (!current(id) || !valid_position(absolute_position)) {
		return false;
	}
	Gesture &drag = *gesture;
	const Vec3 parent = drag.parent;
	Vec3 local = absolute_position;
	if (*id.basis == Preserve::World) {
		// Returning to the original display position must not introduce a
		// rounding-only override when a distant parent hides a small offset.
		const Vec3 start = translate(parent, drag.initial);
		local = {
			absolute_position.x == start.x ? drag.initial.x : absolute_position.x - parent.x,
			absolute_position.y == start.y ? drag.initial.y : absolute_position.y - parent.y,
			absolute_position.z == start.z ? drag.initial.z : absolute_position.z - parent.z
		};
	}
	const Vec3 world = translate(parent, local);
	if (!valid_position(local) || !valid_position(world) ||
			(*id.basis == Preserve::World && world != absolute_position)) {
		return false;
	}

	std::vector<Vec3> path{ world };
	for (const Descendant &child : drag.descendants) {
		path.resize(child.depth);
		const Vec3 position = translate(path.back(), child.local);
		if (!valid_position(position)) {
			return false;
		}
		path.push_back(position);
	}
	drag.preview.local = local;
	drag.preview.world = world;
	return true;
}

std::optional<TranslationPreview> Manipulation::preview(const DragId &id) const {
	if (!current(id)) {
		return {};
	}
	return gesture->preview;
}

bool Manipulation::cancel(const DragId &id) {
	if (!current(id)) {
		return false;
	}
	gesture.reset();
	return true;
}

bool Manipulation::commit(const DragId &id) {
	if (!current(id)) {
		return false;
	}
	Gesture drag = std::move(*gesture);
	gesture.reset();
	if (drag.preview.local == drag.initial) {
		return false;
	}
	// A single root edit translates every descendant exactly once.
	return history.commit(drag.revision, { Property{ std::move(drag.target), drag.before, drag.preview.local } });
}

} // namespace egp::documents
