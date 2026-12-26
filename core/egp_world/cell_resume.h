#pragma once

#include "checkpoint.h"
#include "documents.h"

#include <cstdint>
#include <map>
#include <optional>
#include <variant>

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
	};

	static std::optional<Unload> stage_unload(const documents::Draft &pinned, Cell cell,
			const WorldCheckpoint &before) {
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
		for (const auto &row : before.records) {
			const auto it = expected.find(row.id);
			if (it == expected.end()) {
				if (result.members.count(row.id) || result.members.count(row.parent)) {
					return std::nullopt;
				}
				continue;
			}
			if (row != it->second || (row.parent && !result.members.count(row.parent))) {
				return std::nullopt;
			}
			result.rows.push_back(row);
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
		// Reload currently restores authored rows only. Never drop a component
		// (even a disabled one) or a tag on the assumption it can be recreated.
		for (const auto &column : before.components) {
			for (const auto &row : column.rows) {
				if (result.members.count(row.owner)) {
					return std::nullopt;
				}
			}
		}
		if (before.tags) {
			for (const auto &column : *before.tags) {
				for (StableId id : column.members) {
					if (result.members.count(id)) {
						return std::nullopt;
					}
				}
			}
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

	// Called after checking the entire controller, pinned expansion and
	// checkpoint at one completed barrier. Copy to isolate producer storage.
	LevelResume(const documents::Checkpoint &source, const WorldCheckpoint &saved, const Groups &states) :
			document(source), world(saved), groups(states) {}

public:
	LevelResume(const LevelResume &) = default;
	LevelResume &operator=(const LevelResume &) = delete;

	std::uint64_t tick() const noexcept { return world.tick; }
};

} // namespace egp
