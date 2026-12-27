#include "cell_move.h"
#include "cell_move_value.h"

#include <algorithm>
#include <atomic>
#include <set>
#include <utility>
#include <vector>

namespace egp {
namespace {

// A fresh ID belongs to the generation, even across repeated captures.
// Zero permanently closes projection on exhaustion without changing moves.
std::uint64_t allocate_move_attempt() {
	static std::atomic<std::uint64_t> next{ 1 };
	auto id = next.load(std::memory_order_relaxed);
	while (id != 0) {
		if (next.compare_exchange_weak(id, id + 1, std::memory_order_relaxed)) {
			return id;
		}
	}
	return 0;
}

} // namespace

bool CellMoveRequest::operator==(const CellMoveRequest &other) const {
	return identity == other.identity && operation == other.operation && parent == other.parent &&
			tail == other.tail && draft_revision == other.draft_revision && entry_revision == other.entry_revision &&
			!(root < other.root) && !(other.root < root) && owner == other.owner &&
			source == other.source && destination == other.destination;
}

// A move changes placement only. All generations reference the same immutable
// runtime payload, including live poses, switches and sparse membership.
struct CellMovePublication::Generation {
	CellSaveIdentity identity;
	std::uint64_t number;
	std::uint64_t tail;
	documents::Draft draft;
	std::shared_ptr<const WorldCheckpoint> checkpoint;
	std::vector<documents::Cell> active_cells;
	std::vector<TypeDescriptor> types;
	// Pin only the original image for inspect_parent(), never a chain.
	Image original_pin;
	std::optional<CellMoveRequest> move;

	struct RetainedMove {
		CellMoveRequest request;
		CellMoveReceipt receipt;
	};
	std::optional<RetainedMove> prior;
	std::uint64_t parent_attempt = 0;
	std::uint64_t attempt = allocate_move_attempt();

	// Only generations produced by a move have an outcome.
	CellMoveReceipt outcome() const {
		return { move->operation, number, tail, checkpoint->tick };
	}
};

struct CellMovePublication::Pending {
	CellMoveTicket ticket;
	Image parent;
	Image successor;
	std::unique_ptr<CellLifecycle> cells;
	std::size_t event_count;
	std::uint64_t tag_revision;

	bool based_on(const Image &image) const noexcept {
		return parent == image && !parent.owner_before(image) && !image.owner_before(parent);
	}
};

CellMovePublication::CellMovePublication(TypeRegistry &registry, const FixedStep &timer, Image image) :
		clock(timer), active(std::move(image)), scene(registry) {}

CellMovePublication::~CellMovePublication() = default;

const documents::Draft &CellMovePublication::draft() const {
	return active->draft;
}

std::unique_ptr<CellMovePublication> CellMovePublication::create(TypeRegistry &registry, const FixedStep &clock,
		CellSaveIdentity identity, std::uint64_t generation, std::uint64_t tail, const documents::Draft &draft,
		const WorldCheckpoint &checkpoint, std::optional<TagPolicy> policy) {
	if (!identity.save || !identity.world_epoch || !identity.term || !identity.profile || !identity.profile_revision ||
			!identity.package_lock || !identity.schema || !generation || !registry.frozen() ||
			checkpoint.records.empty() || !checkpoint.retired_ids.empty()) {
		return nullptr;
	}
	std::set<documents::Cell> cells;
	for (const auto &record : checkpoint.records) {
		const auto member = draft.member(record.id);
		if (!member) {
			return nullptr;
		}
		cells.insert(member->cell);
	}
	const auto types = registry.view();
	auto image = std::make_shared<const Generation>(Generation{ identity, generation, tail, draft,
			std::make_shared<const WorldCheckpoint>(checkpoint), { cells.begin(), cells.end() },
			{ types.begin(), types.end() }, {}, {}, {} });
	return recover(registry, clock, identity, std::move(image), std::move(policy));
}

std::unique_ptr<CellMovePublication> CellMovePublication::recover(TypeRegistry &registry, const FixedStep &clock,
		CellSaveIdentity identity, Image image, std::optional<TagPolicy> policy) {
	if (!image || image->identity != identity || !image->checkpoint || !registry.frozen() ||
			!std::ranges::equal(registry.view(), image->types) || !clock.valid() ||
			clock.begun() != clock.completed() || clock.completed() != image->checkpoint->tick ||
			image->checkpoint->tags.has_value() != policy.has_value()) {
		return nullptr;
	}
	// Only published images are exposed. A successor embeds its receipt and
	// already includes the move at tail. Recovery must never replay it again.
	auto result = std::unique_ptr<CellMovePublication>(new CellMovePublication(registry, clock, image));
	if ((policy && !result->scene.configure_tags(policy->declarations, policy->capacity)) ||
			!result->scene.restore(*image->checkpoint, clock.completed())) {
		return nullptr;
	}
	result->resident.reset(new CellLifecycle(result->world(), image->draft, image->checkpoint->records, image->active_cells));
	if (!result->unchanged()) {
		return nullptr;
	}
	return result;
}

bool CellMovePublication::unchanged() const {
	return clock.valid() && clock.begun() == clock.completed() && clock.completed() == active->checkpoint->tick &&
			resident->fully_resident() && scene.capture(clock.completed()) == *active->checkpoint;
}

CellMovePublication::Image CellMovePublication::staged_for_save(CellMoveTicket ticket, const CellSaveIdentity &writer,
		const CellMoveRequest &request, CellMoveReceipt &prospective) const {
	if (!pending || pending->ticket != ticket || writer != active->identity || request.identity != writer) {
		return {};
	}
	const auto &image = *pending->successor;
	const World &current_world = resident->world;
	const auto *current_tags = scene.tags();
	if (!pending->based_on(active) || image.move != request || ticket.epoch != current_world.epoch() ||
			pending->event_count != current_world.events().size() ||
			pending->tag_revision != (current_tags ? current_tags->revision() : 0) || !unchanged()) {
		return {};
	}
	prospective = image.outcome();
	return pending->successor;
}

std::optional<CellMoveReceipt> CellMovePublication::receipt(const CellMoveRequest &request) const {
	if (active->move == request) {
		return active->outcome();
	}
	if (active->prior && active->prior->request == request) {
		return active->prior->receipt;
	}
	return {};
}

std::optional<CellMoveTicket> CellMovePublication::prepare(const CellMoveRequest &request, bool destination_ready) {
	if (active->move) {
		return {};
	}
	return stage(request, destination_ready);
}

std::optional<CellMoveTicket> CellMovePublication::prepare_successor(const CellMoveRequest &request, bool destination_ready) {
	// A changed body can miss receipt lookup but cannot reuse the first ID.
	if (!active->move || active->prior || request.operation == active->move->operation) {
		return {};
	}
	return stage(request, destination_ready);
}

std::optional<CellMoveTicket> CellMovePublication::stage(const CellMoveRequest &request, bool destination_ready) {
	if (!destination_ready || request.identity != active->identity || !request.operation ||
			request.parent != active->number || request.tail != active->tail ||
			request.draft_revision != draft().revision() || request.entry_revision != draft().scene().entry.revision ||
			!request.owner || draft().id(request.root) != request.owner || !draft().member(request.owner) ||
			!cells().active(request.source) || !cells().active(request.destination) || !unchanged()) {
		return {};
	}
	if (pending) {
		if (pending->based_on(active) && pending->successor->move == request &&
				pending->event_count == world().events().size() &&
				pending->tag_revision == (tags() ? tags()->revision() : 0)) {
			return pending->ticket;
		}
		return {};
	}
	if (!next || active->number == UINT64_MAX || active->tail == UINT64_MAX) {
		return {};
	}

	auto moved = draft();
	if (!moved.move(request.root, request.source, request.destination) || moved.id(request.root) != request.owner) {
		return {};
	}
	auto candidate = std::unique_ptr<CellLifecycle>(new CellLifecycle(world(), moved, active->checkpoint->records, active->active_cells));
	if (!candidate->valid()) {
		return {};
	}
	// A placement can have several parentless roots. Refuse an implicit
	// transfer of any other root, even when every entity ID survives.
	for (const auto &[id, before] : resident->membership) {
		const auto after = candidate->member(id);
		const bool moving = before.placed_root == request.owner;
		if (!after || before.owner != request.root.scene || after->owner != before.owner ||
				after->placed_root != before.placed_root || after->order != before.order ||
				(moving && before.cell != request.source) ||
				after->cell != (moving ? request.destination : before.cell)) {
			return {};
		}
	}
	std::optional<Generation::RetainedMove> prior;
	if (active->move) {
		prior.emplace(Generation::RetainedMove{ *active->move, active->outcome() });
	}
	auto successor = std::make_shared<const Generation>(Generation{ active->identity, active->number + 1,
			active->tail + 1, std::move(moved), active->checkpoint, active->active_cells, active->types,
			active->move ? active->original_pin : active, request, std::move(prior), active->attempt });
	const CellMoveTicket ticket{ world().epoch(), next };
	pending = std::make_unique<Pending>(Pending{ ticket, active, std::move(successor), std::move(candidate),
			world().events().size(), tags() ? tags()->revision() : 0 });
	++next;
	return ticket;
}

bool CellMovePublication::cancel(CellMoveTicket ticket) {
	if (!pending || pending->ticket != ticket) {
		return false;
	}
	pending.reset();
	return true;
}

std::optional<CellMoveReceipt> CellMovePublication::publish(CellMoveTicket ticket,
		const CellSaveIdentity &current_writer, bool destination_ready) {
	if (!pending || pending->ticket != ticket) {
		return {};
	}
	auto staged = std::move(pending);
	if (!destination_ready || current_writer != active->identity || !staged->based_on(active) ||
			ticket.epoch != world().epoch() || staged->event_count != world().events().size() ||
			staged->tag_revision != (tags() ? tags()->revision() : 0) || !unchanged()) {
		return {};
	}
	const auto &image = *staged->successor;
	const CellMoveReceipt result = image.outcome();
	// No allocation, callbacks or readers across this coordinator barrier.
	resident->adopt(*staged->cells);
	active.swap(staged->successor);
	return result;
}

std::optional<CellMoveSelection> CellMoveValue::selection(const CellMoveSave &slot, const CellSaveIdentity &writer) {
	const auto &image = slot.selected;
	if (writer != slot.scope || !image || image->identity != writer || !image->attempt) {
		return {};
	}
	return CellMoveSelection(writer, image->number, image->tail, image->parent_attempt, image->attempt);
}

std::optional<CellMoveValue> CellMoveValue::project(const CellMoveSave &slot, const CellMoveSave::Image &image) {
	const auto &clock = slot.clock;
	if (!image || !image->attempt || !image->checkpoint || image->identity != slot.scope ||
			!clock.valid() || clock.paused() || clock.remainder() || clock.outstanding() ||
			clock.begun() != clock.completed() || clock.completed() != image->checkpoint->tick) {
		return {};
	}
	Data value{ CellMoveSelection(image->identity, image->number, image->tail, image->parent_attempt, image->attempt),
		clock.duration(), *image->checkpoint, image->draft, image->active_cells, image->types, slot.policy, {} };
	if (image->prior) {
		value.outcomes.push_back({ image->prior->request, image->prior->receipt });
	}
	if (image->move) {
		value.outcomes.push_back({ *image->move, image->outcome() });
	}
	return CellMoveValue(std::move(value));
}

std::optional<CellMoveValue> CellMoveValue::selected(const CellMoveSave &slot, const CellSaveIdentity &writer) {
	if (!selection(slot, writer)) {
		return {};
	}
	return project(slot, slot.selected);
}

std::optional<CellMoveValue> CellMoveValue::staged(const CellMoveSave &slot, CellMoveTicket ticket,
		const CellSaveIdentity &writer, const CellMoveRequest &request) {
	if (writer != slot.scope || !slot.current()) {
		return {};
	}
	CellMoveReceipt prospective{};
	auto image = slot.live->staged_for_save(ticket, writer, request, prospective);
	if (!image || image->parent_attempt != slot.selected->attempt || image->outcome() != prospective) {
		return {};
	}
	return project(slot, image);
}

} // namespace egp
