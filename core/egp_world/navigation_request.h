#pragma once

#include "level_transition.h"

#include <memory>
#include <optional>

namespace egp {

// Completed acknowledges only the lifetime of this query. Path validity and
// tile revisions belong to the navigation provider.
enum class NavigationFinish { Stale, Blocked, Cancelled, Completed };

// One slot per agent invocation, used only by the coordinator. Levels must
// outlive the slot. Never carry pending work across an invocation restart.
class NavigationRequest {
public:
	struct Query {
		Handle actor;
		Handle target;
		Vec3 start;
		Vec3 goal;
		FixedStep::Count tick;
	};

	// Copies carry immutable inputs, never references into a live level.
	// Reading these inputs says nothing about current delivery eligibility.
	class Ticket {
		friend class NavigationRequest;
		std::shared_ptr<const Query> identity;

		explicit Ticket(const std::shared_ptr<const Query> &value) : identity(value) {}

	public:
		[[nodiscard]] std::optional<Query> query() const;
	};

	explicit NavigationRequest(LevelTransition &levels) : coordinator(levels) {}
	NavigationRequest(const NavigationRequest &) = delete;
	NavigationRequest &operator=(const NavigationRequest &) = delete;

	// Issue and finish at completed, unstaged barriers. A blocked finish
	// preserves the request. A stale ticket cannot affect the current slot.
	[[nodiscard]] std::optional<Ticket> issue(Handle actor, Handle target);
	[[nodiscard]] NavigationFinish finish(const Ticket &ticket);
	[[nodiscard]] bool pending() const { return current != nullptr; }

	// Reconcile after structural commits and before resuming an agent.
	// True means this call retired one outstanding request.
	[[nodiscard]] bool reconcile();
	[[nodiscard]] bool cancel(const Ticket &ticket);

private:
	LevelTransition &coordinator;
	std::shared_ptr<const Query> current;

	std::optional<Vec3> endpoint(Handle handle) const;
};

} // namespace egp
