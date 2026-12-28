#include "player_action.h"

#include <limits>

namespace egp::documents {

std::optional<PlayerActions::Receipt> PlayerActions::queue_enabled(const std::shared_ptr<const PlayerTravel> &issuer,
		PlayerTravel::Ticket ticket, TypeId type, bool enabled) {
	const auto *clock = coordinator.action_clock();
	const auto *world = coordinator.world();
	if (failed || !issuer || !clock || !world || world->epoch() != ticket ||
			clock->completed() == (std::numeric_limits<FixedStep::Count>::max)()) {
		return {};
	}
	const auto due = clock->completed() + 1;
	// Peers can resolve the same donor. Neither a second issuer nor a
	// different component may displace a live reservation on this activation.
	if (pending && pending->ticket == ticket && pending->due == due && !pending->issuer.expired()) {
		return {};
	}
	const auto actor = issuer->resolve(ticket);
	const auto *store = coordinator.components();
	if (!actor || !world->alive(actor->handle) || !store || !store->activation(actor->handle, type)) {
		return {};
	}
	pending = std::make_shared<const Request>(Request{ issuer, ticket, due, actor->player.key,
			actor->id, actor->handle, type, enabled });
	return Receipt(pending);
}

PlayerActionResult PlayerActions::run(std::shared_ptr<const PlayerTravel> issuer,
		const Receipt &receipt, FixedStep &clock, Scheduler &scheduler, const std::vector<Job> &jobs) {
	using Result = PlayerActionResult;
	if (failed) {
		return Result::Failed;
	}
	const auto request = receipt.request.lock();
	auto *world = coordinator.world();
	if (!issuer || !request || request != pending || request->issuer.lock() != issuer ||
			request->issuer.owner_before(issuer) || issuer.owner_before(request->issuer) ||
			!world || world->epoch() != request->ticket) {
		return Result::Stale;
	}
	if (coordinator.action_clock() != &clock || jobs.empty()) {
		return Result::Blocked;
	}
	if (clock.completed() >= request->due) {
		return Result::Stale;
	}
	const auto tick = clock.begin_tick();
	if (!tick) {
		return Result::NotDue;
	}

	// Earlier structural commands can survive a later failure. Consume the
	// attempt before dispatch and never replay or acknowledge a failed run.
	pending.reset();
	failed = true;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (tick != request->due || !scheduler.run(*world, jobs)) {
			return Result::Failed;
		}
		Result result = Result::Rejected;
		const auto actor = issuer->resolve(request->ticket);
		auto *store = coordinator.components();
		if (actor && store && actor->player.key == request->player && actor->id == request->id &&
				actor->handle == request->actor && world->alive(request->actor)) {
			switch (store->set_enabled(request->actor, request->type, request->enabled)) {
				case SwitchResult::Changed:
					result = Result::Changed;
					break;
				case SwitchResult::Unchanged:
					result = Result::Unchanged;
					break;
				case SwitchResult::Rejected:
					break;
			}
		}
		if (!clock.complete_tick(tick)) {
			return Result::Failed;
		}
		failed = false;
		return result;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		return Result::Failed;
	}
#endif
}

} // namespace egp::documents
