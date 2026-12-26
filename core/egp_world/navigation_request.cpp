#include "navigation_request.h"

namespace egp {

std::optional<NavigationRequest::Query> NavigationRequest::Ticket::query() const {
	if (!identity) {
		return std::nullopt;
	}
	return *identity;
}

std::optional<Vec3> NavigationRequest::endpoint(Handle handle) const {
	// Reacquire both borrows from the same active level after any publication.
	const auto *world = coordinator.world();
	const auto *cells = coordinator.cells();
	if (!world || !cells || !world->alive(handle) || !cells->member(world->id(handle))) {
		return std::nullopt;
	}
	return world->world_position(handle);
}

std::optional<NavigationRequest::Ticket> NavigationRequest::issue(Handle actor, Handle target) {
	const auto *clock = coordinator.action_clock();
	if (current || !clock) {
		return std::nullopt;
	}
	const auto start = endpoint(actor);
	const auto goal = endpoint(target);
	if (!start || !goal) {
		return std::nullopt;
	}

	// Even identical requests issued in the same tick have different owners.
	// A retained ticket keeps its identity alive, preventing address reuse.
	current = std::make_shared<const Query>(Query{ actor, target, *start, *goal, clock->completed() });
	return Ticket(current);
}

bool NavigationRequest::reconcile() {
	if (!current || (endpoint(current->actor) == current->start && endpoint(current->target) == current->goal)) {
		return false;
	}
	current.reset();
	return true;
}

bool NavigationRequest::cancel(const Ticket &ticket) {
	if (!current || ticket.identity != current) {
		return false;
	}
	current.reset();
	return true;
}

NavigationFinish NavigationRequest::finish(const Ticket &ticket) {
	if (!current || ticket.identity != current) {
		return NavigationFinish::Stale;
	}
	if (reconcile()) {
		return NavigationFinish::Cancelled;
	}
	if (!coordinator.action_clock()) {
		return NavigationFinish::Blocked;
	}
	current.reset();
	return NavigationFinish::Completed;
}

} // namespace egp
