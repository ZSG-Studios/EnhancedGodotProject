#pragma once

#include "cell_move.h"

#include <map>
#include <memory>
#include <optional>
#include <utility>

namespace egp {

// One serialized coordinator per save and logical epoch. Keep this slot, its
// frozen registry and clock alive across transient publisher loss. One fixed
// writer term and an optional second move. No durable or global selection.
class CellMoveSave {
public:
	using Image = CellMovePublication::Image;

	struct HistoricalView {
		Snapshot records;
		std::map<StableId, documents::Member> membership;
		std::optional<CellMoveReceipt> receipt;
	};

	CellMoveSave(const CellMoveSave &) = delete;
	CellMoveSave &operator=(const CellMoveSave &) = delete;

	[[nodiscard]] static std::unique_ptr<CellMoveSave> create(TypeRegistry &registry, const FixedStep &clock,
			CellSaveIdentity identity, std::uint64_t generation, std::uint64_t tail, const documents::Draft &draft,
			const WorldCheckpoint &checkpoint, std::optional<TagPolicy> policy = std::nullopt) {
		auto publisher = CellMovePublication::create(registry, clock, identity, generation, tail, draft, checkpoint, policy);
		if (!publisher) {
			return nullptr;
		}
		return std::unique_ptr<CellMoveSave>(new CellMoveSave(registry, clock, identity, std::move(policy), std::move(publisher)));
	}

	Image selected_image() const noexcept { return selected; }
	// Borrowed only until detach or destruction. Neither exposes a publisher.
	const World *world() const { return live ? &live->world() : nullptr; }
	const CellLifecycle *cells() const { return live ? &live->cells() : nullptr; }

	[[nodiscard]] bool detach(const CellSaveIdentity &writer) {
		if (writer != scope || !live) {
			return false;
		}
		live.reset();
		return true;
	}

	[[nodiscard]] bool recover_latest(const CellSaveIdentity &writer, const Image &supplied) {
		if (live || writer != scope || !same_image(selected, supplied)) {
			return false;
		}
		// Never let a caller-selected branch become the recovery authority.
		auto replacement = CellMovePublication::recover(registry, clock, scope, selected, policy);
		if (!replacement) {
			return false;
		}
		live = std::move(replacement);
		return true;
	}

	[[nodiscard]] std::optional<CellMoveReceipt> receipt(const CellMoveRequest &request, const CellSaveIdentity &writer) const {
		if (writer != scope || request.identity != scope || !current()) {
			return {};
		}
		return live->receipt(request);
	}

	[[nodiscard]] std::optional<CellMoveTicket> prepare(const CellMoveRequest &request, bool destination_ready) {
		if (request.identity != scope || !current()) {
			return {};
		}
		// The publisher checks parent generation, tail and both draft revisions.
		return live->prepare(request, destination_ready);
	}

	// Opt in to one further move from the exact selected first result.
	// Look up retries with receipt() first. Neither outcome is evicted.
	[[nodiscard]] std::optional<CellMoveTicket> prepare_successor(
			const Image &expected_selected, const CellMoveRequest &next, bool destination_ready) {
		if (next.identity != scope || !current() || !same_image(expected_selected, selected)) {
			return {};
		}
		return live->prepare_successor(next, destination_ready);
	}

	[[nodiscard]] bool cancel(CellMoveTicket ticket, const CellSaveIdentity &writer) {
		return writer == scope && current() && live->cancel(ticket);
	}

	[[nodiscard]] std::optional<CellMoveReceipt> publish(CellMoveTicket ticket, const CellSaveIdentity &writer, bool destination_ready) {
		if (!current()) {
			return {};
		}
		// Let the publisher consume a matching ticket on a failed writer recheck.
		auto result = live->publish(ticket, writer, destination_ready);
		if (result) {
			// Same exclusive barrier. published() copies one shared_ptr.
			selected = live->published();
		}
		return result;
	}

	// Explicitly inspect the original generation only after its successor was
	// selected. No writable historical owner or borrowed handle can escape.
	[[nodiscard]] std::optional<HistoricalView> inspect_parent(const CellSaveIdentity &writer, const CellMoveRequest &request) const {
		if (live || writer != scope || request.identity != scope) {
			return {};
		}
		auto parent = original.lock();
		if (!parent || same_image(parent, selected)) {
			return {};
		}
		auto historical = CellMovePublication::recover(registry, clock, scope, std::move(parent), policy);
		if (!historical) {
			return {};
		}
		HistoricalView view{ historical->world().snapshot(), {}, historical->receipt(request) };
		for (const auto &record : view.records) {
			const auto member = historical->cells().member(record.id);
			if (!member || !view.membership.emplace(record.id, *member).second) {
				return {};
			}
		}
		return view;
	}

private:
	friend class CellSaveProposal;
	friend class CellMoveValue;

	TypeRegistry &registry;
	const FixedStep &clock;
	const CellSaveIdentity scope;
	const std::optional<TagPolicy> policy;
	Image selected;
	const std::weak_ptr<Image::element_type> original;
	std::unique_ptr<CellMovePublication> live;

	CellMoveSave(TypeRegistry &types, const FixedStep &timer, CellSaveIdentity identity,
			std::optional<TagPolicy> tags, std::unique_ptr<CellMovePublication> publisher) :
			registry(types), clock(timer), scope(identity), policy(std::move(tags)),
			selected(publisher->published()), original(selected), live(std::move(publisher)) {}

	static bool same_image(const Image &a, const Image &b) noexcept {
		return a && a == b && !a.owner_before(b) && !b.owner_before(a);
	}

	bool current() const {
		return live && same_image(selected, live->published());
	}
};

} // namespace egp
