#pragma once

#include "player_travel.h"
#include "scheduler.h"

#include <memory>
#include <optional>
#include <vector>

namespace egp::documents {

enum class PlayerActionResult { Stale, NotDue, Blocked, Failed, Rejected, Changed, Unchanged };

// One local player. All travel views share this coordinator's single slot.
// Registry and clock outlive it. Publishers and travel owners die before it.
// Use only on the coordinator, with ordinary PlayerTravel lifetime rules.
class PlayerActions {
	struct Request;

public:
	class Receipt {
		friend class PlayerActions;
		explicit Receipt(const std::shared_ptr<const Request> &value) : request(value) {}
		std::weak_ptr<const Request> request;
	};

	PlayerActions(TypeRegistry &registry, FixedStep &clock) : coordinator(registry, clock) {}
	LevelTransition &levels() & { return coordinator; }

	[[nodiscard]] std::optional<Receipt> queue_enabled(const std::shared_ptr<const PlayerTravel> &issuer,
			PlayerTravel::Ticket ticket, TypeId type, bool enabled);

	// After advance(), drive one due tick from begin through acknowledgement.
	// Supply the entire job set. Failed is terminal, Rejected completes the
	// tick without an effect. Other refusals never open a tick.
	[[nodiscard]] PlayerActionResult run(std::shared_ptr<const PlayerTravel> issuer,
			const Receipt &receipt, FixedStep &clock, Scheduler &scheduler, const std::vector<Job> &jobs);

private:
	struct Request {
		std::weak_ptr<const PlayerTravel> issuer;
		PlayerTravel::Ticket ticket;
		FixedStep::Count due;
		std::uint64_t player;
		StableId id;
		Handle actor;
		TypeId type;
		bool enabled;
	};

	LevelTransition coordinator;
	std::shared_ptr<const Request> pending;
	bool failed = false;
};

} // namespace egp::documents
