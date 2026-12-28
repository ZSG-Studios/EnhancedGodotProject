#pragma once

#include "cell_save_proposal.h"

#include <cstdint>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace egp {

struct CellMoveOutcome {
	CellMoveRequest request;
	CellMoveReceipt receipt;
	bool operator==(const CellMoveOutcome &) const = default;
};

// Only the selected slot can issue this witness. Attempt numbers are
// process-local, unrelated to runtime handles and never restart keys.
class CellMoveSelection {
	friend class CellMoveValue;

	CellSaveIdentity scope;
	std::uint64_t number, position, parent_attempt, attempt;

	CellMoveSelection(const CellSaveIdentity &identity, std::uint64_t generation,
			std::uint64_t tail, std::uint64_t parent, std::uint64_t id) :
			scope(identity), number(generation), position(tail), parent_attempt(parent), attempt(id) {}

public:
	bool operator==(const CellMoveSelection &) const = default;
};

// Independent snapshot of the already placed Draft. Never replay outcomes
// over this Draft. A staged value alone conveys no selection.
class CellMoveValue {
	struct Data {
		CellMoveSelection key;
		FixedStep::Count duration;
		WorldCheckpoint checkpoint;
		documents::Draft draft;
		std::vector<documents::Cell> active_cells;
		std::vector<TypeDescriptor> types;
		std::optional<TagPolicy> policy;
		std::vector<CellMoveOutcome> outcomes;
	};
	std::shared_ptr<const Data> data;

	explicit CellMoveValue(Data value) : data(std::make_shared<const Data>(std::move(value))) {}
	static std::optional<CellMoveValue> project(const CellMoveSave &, const CellMoveSave::Image &);

public:
	CellMoveValue(const CellMoveValue &) = default;
	CellMoveValue &operator=(const CellMoveValue &) = default;

	[[nodiscard]] static std::optional<CellMoveValue> selected(const CellMoveSave &, const CellSaveIdentity &);
	[[nodiscard]] static std::optional<CellMoveValue> staged(const CellMoveSave &, CellMoveTicket,
			const CellSaveIdentity &, const CellMoveRequest &);
	[[nodiscard]] static std::optional<CellMoveSelection> selection(const CellMoveSave &, const CellSaveIdentity &);

	bool matches(const CellMoveSelection &selected) const { return data->key == selected; }
	const CellSaveIdentity &identity() const { return data->key.scope; }
	std::uint64_t generation() const { return data->key.number; }
	std::uint64_t tail() const { return data->key.position; }
	[[nodiscard]] FixedStep::Count duration() const { return data->duration; }
	const WorldCheckpoint &checkpoint() const { return data->checkpoint; }
	const documents::Draft &draft() const { return data->draft; }
	const std::vector<documents::Cell> &active_cells() const { return data->active_cells; }
	const std::vector<TypeDescriptor> &types() const { return data->types; }
	const std::optional<TagPolicy> &tag_policy() const { return data->policy; }
	const std::vector<CellMoveOutcome> &outcomes() const { return data->outcomes; }
};

} // namespace egp
