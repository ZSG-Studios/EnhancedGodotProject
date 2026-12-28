#pragma once

#include "cell_link_values.h"
#include "checkpoint.h"
#include "documents.h"

#include <algorithm>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <utility>
#include <variant>
#include <vector>

namespace egp {

// Trusted, in-memory recovery of one level. No constructor from a bare
// WorldCheckpoint. Only the owning transition can attest to an actual unload.
class LevelResume final {
	friend class LevelTransition;

	using Cell = documents::Cell;
	using Members = std::map<StableId, documents::Member>;

	// Stage before removal. The producer must install this evidence only after
	// successful removal, and invalidate it on the next residency transition.
	struct Unload {
		Snapshot rows;
		Members members;
		std::shared_ptr<const Snapshot> resume_rows;
		std::optional<ComponentColumn> scalar;
		std::optional<ComponentColumn> links;
		// Engaged even for a configured group with no memberships. Declarations
		// (including empty columns) remain in the resident checkpoint.
		using TagPair = std::pair<TagId, StableId>;
		std::optional<std::vector<TagPair>> tagged;

		// Check after removal against a canonical resident capture. The caller
		// also checks the entire forest against the pinned draft and controller.
		bool valid_tags(const WorldCheckpoint &resident) const {
			if (!tagged || !resume_rows || !resident.tags) {
				return false;
			}
			auto column = resident.tags->begin();
			TagPair previous{};
			for (const auto &pair : *tagged) {
				const auto &[tag, owner] = pair;
				while (column != resident.tags->end() && column->tag < tag) {
					++column;
				}
				if (tag == TagId{} || !owner || pair <= previous || column == resident.tags->end() ||
						column->tag != tag || !members.count(owner) ||
						!std::binary_search(resident.retired_ids.begin(), resident.retired_ids.end(), owner)) {
					return false;
				}
				previous = pair;
			}
			return true;
		}

		bool valid_scalar(const TypeRegistry &types, const ComponentStore &store) const {
			if (!scalar || !resume_rows || scalar->rows.empty() || !types.frozen()) {
				return false;
			}
			const auto *type = types.find(scalar->type.id);
			if (!type || *type != scalar->type || type->kind != ValueKind::StableId) {
				return false;
			}
			StableId previous = 0;
			for (const auto &row : scalar->rows) {
				if (row.owner <= previous || !members.count(row.owner) || !store.accepts(type->id, row.value)) {
					return false;
				}
				previous = row.owner;
			}
			return true;
		}
	};

	static std::optional<Unload> stage_unload(const documents::Draft &pinned, Cell cell,
			const WorldCheckpoint &before, bool preserve_pose, const TypeDescriptor *scalar = nullptr,
			bool preserve_tags = false, const CellLinkPlan *plan = nullptr) {
		if (preserve_tags != before.tags.has_value() || (preserve_tags && !preserve_pose)) {
			return std::nullopt;
		}
		const auto authored = pinned.activation_snapshot();
		if (!authored || cell == Cell{}) {
			return std::nullopt;
		}
		Unload result;
		std::map<StableId, Record> expected;
		for (const auto &row : *authored) {
			const auto member = pinned.member(row.id);
			if (!member || member->owner != pinned.scene().instance) {
				return std::nullopt;
			}
			if (member->cell == cell && !expected.emplace(row.id, row).second) {
				return std::nullopt;
			}
			if (member->cell == cell) {
				result.members.emplace(row.id, *member);
			}
		}
		if (expected.empty()) {
			return std::nullopt;
		}
		Snapshot live;
		for (const auto &row : before.records) {
			const auto it = expected.find(row.id);
			if (it == expected.end()) {
				if (result.members.count(row.id) || result.members.count(row.parent)) {
					return std::nullopt;
				}
				continue;
			}
			const auto &original = it->second;
			if (row.parent != original.parent || (row.parent && !result.members.count(row.parent))) {
				return std::nullopt;
			}
			if (row != original && (!preserve_pose || row.parent || result.members.at(row.id).placed_root != row.id)) {
				return std::nullopt;
			}
			result.rows.push_back(original);
			if (preserve_pose) {
				live.push_back(row);
			}
			expected.erase(it);
		}
		if (!expected.empty()) {
			return std::nullopt;
		}
		for (StableId id : before.retired_ids) {
			if (result.members.count(id)) {
				return std::nullopt;
			}
		}
		// Keep the declared field separate even when the opaque value is identical.
		if (plan && scalar && scalar->id == plan->schema.type.id) {
			return std::nullopt;
		}
		if (scalar) {
			result.scalar = ComponentColumn{ *scalar, {} };
		}
		for (const auto &column : before.components) {
			for (const auto &row : column.rows) {
				if (!result.members.count(row.owner)) {
					continue;
				}
				if (plan && column.type == plan->schema.type) {
					if (!result.links) {
						result.links = ComponentColumn{ column.type, {} };
					}
					result.links->rows.push_back(row);
					continue;
				}
				if (!scalar || column.type != *scalar) {
					return std::nullopt;
				}
				result.scalar->rows.push_back(row); // Includes disabled rows and their switch.
			}
		}
		if (before.tags) {
			auto &pairs = result.tagged.emplace();
			TagId previous_tag{};
			for (const auto &column : *before.tags) {
				if (column.tag <= previous_tag) {
					return std::nullopt;
				}
				previous_tag = column.tag;
				StableId previous_owner = 0;
				for (StableId id : column.members) {
					if (id <= previous_owner) {
						return std::nullopt;
					}
					previous_owner = id;
					if (result.members.count(id)) {
						pairs.emplace_back(column.tag, id);
					}
				}
			}
		}
		if (preserve_pose) {
			result.resume_rows = std::make_shared<const Snapshot>(std::move(live));
		}
		return result;
	}

	// An explicit entry for every pinned cell. Only Unload carries a claim
	// on reservations. All other retired IDs stay inert in the world image.
	struct NeverActivated {};
	struct Resident {};
	using Groups = std::map<Cell, std::variant<NeverActivated, Resident, Unload>>;

	const documents::Checkpoint document;
	const WorldCheckpoint world;
	const Groups groups;
	const std::shared_ptr<const CellLinkPlan> plan;

	// Called after checking the entire controller, pinned expansion and
	// checkpoint at one completed barrier. Copy to isolate producer storage.
	LevelResume(const documents::Checkpoint &source, const WorldCheckpoint &saved, const Groups &states,
			const std::shared_ptr<const CellLinkPlan> &links) :
			document(source), world(saved), groups(states), plan(links) {}

public:
	LevelResume(const LevelResume &) = default;
	LevelResume &operator=(const LevelResume &) = delete;

	std::uint64_t tick() const noexcept { return world.tick; }
};

} // namespace egp
