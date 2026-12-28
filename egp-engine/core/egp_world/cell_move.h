#pragma once

#include "cell_lifecycle.h"
#include "checkpoint.h"
#include "fixed_step.h"
#include "runtime_tag_policy.h"

#include <cstdint>
#include <memory>
#include <optional>

namespace egp {

// Trusted save scope. world_epoch survives reconstruction of runtime handles.
struct CellSaveIdentity {
	std::uint64_t save = 0, world_epoch = 0, term = 0, profile = 0, profile_revision = 0, package_lock = 0, schema = 0;
	bool operator==(const CellSaveIdentity &) const = default;
};

struct CellMoveRequest {
	CellSaveIdentity identity;
	std::uint64_t operation = 0, parent = 0, tail = 0, draft_revision = 0, entry_revision = 0;
	documents::Key root{};
	StableId owner = 0;
	documents::Cell source{}, destination{};

	bool operator==(const CellMoveRequest &other) const;
};

struct CellMoveReceipt {
	std::uint64_t operation, generation, tail, tick;
	bool operator==(const CellMoveReceipt &) const = default;
};

struct CellMoveTicket {
	std::uint64_t epoch, serial;
	bool operator==(const CellMoveTicket &) const = default;
};

// Ordinary preparation admits one move. Only the owning save slot can
// extend that result once, retaining both outcomes. The coordinator
// serializes all access at completed ticks. Registry and clock outlive this
// owner. An Image is an in-memory publication, never a durability guarantee.
class CellMovePublication {
	struct Generation;
	struct Pending;

public:
	using Image = std::shared_ptr<const Generation>;

	[[nodiscard]] static std::unique_ptr<CellMovePublication> create(TypeRegistry &registry, const FixedStep &clock,
			CellSaveIdentity identity, std::uint64_t generation, std::uint64_t tail, const documents::Draft &draft,
			const WorldCheckpoint &checkpoint, std::optional<TagPolicy> policy = std::nullopt);
	[[nodiscard]] static std::unique_ptr<CellMovePublication> recover(TypeRegistry &registry, const FixedStep &clock,
			CellSaveIdentity identity, Image image, std::optional<TagPolicy> policy = std::nullopt);
	~CellMovePublication();

	Image published() const { return active; }
	const documents::Draft &draft() const; // Borrow until the next publication.
	World &world() { return scene.world(); }
	CellLifecycle &cells() { return *resident; }
	ComponentStore &components() { return scene.components(); }
	SparseTags *tags() { return scene.tags(); }

	// Look up a lost reply before checking new-write preconditions. Readiness
	// is the coordinator's independent crossing check at each barrier.
	[[nodiscard]] std::optional<CellMoveReceipt> receipt(const CellMoveRequest &request) const;
	[[nodiscard]] std::optional<CellMoveTicket> prepare(const CellMoveRequest &request, bool destination_ready);
	[[nodiscard]] bool cancel(CellMoveTicket ticket);
	[[nodiscard]] std::optional<CellMoveReceipt> publish(CellMoveTicket ticket,
			const CellSaveIdentity &current_writer, bool destination_ready);

private:
	friend class CellSaveProposal;
	friend class CellMoveValue;
	friend class CellMoveSave;

	[[nodiscard]] std::optional<CellMoveTicket> prepare_successor(const CellMoveRequest &request, bool destination_ready);
	[[nodiscard]] std::optional<CellMoveTicket> stage(const CellMoveRequest &request, bool destination_ready);

	// Never expose a prepared Image to recover() before publication.
	[[nodiscard]] Image staged_for_save(CellMoveTicket ticket, const CellSaveIdentity &writer,
			const CellMoveRequest &request, CellMoveReceipt &prospective) const;

	CellMovePublication(TypeRegistry &registry, const FixedStep &clock, Image image);
	bool unchanged() const;

	const FixedStep &clock;
	Image active;
	CheckpointScene scene;
	std::unique_ptr<CellLifecycle> resident;
	std::unique_ptr<Pending> pending;
	std::uint64_t next = 1;
};

} // namespace egp
