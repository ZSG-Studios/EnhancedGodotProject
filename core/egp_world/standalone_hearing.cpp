#include "standalone.h"

#include "behavior_sequence.h"
#include "hearing_feed.h"

#include <memory>
#include <utility>

namespace egp {
namespace {

// Only this opt-in unit needs the concrete feed. The existing sequence batch
// owns the step and invokes it on the same open tick as the players.
class HearingStep final : public BehaviorBatch {
public:
	HearingStep(const World &scene, const FixedStep &timer, HearingFeedOwner batch) :
			world(scene), clock(timer), owner(std::move(batch)) {}

	bool tick() override { return owner.tick(world, clock); }

private:
	const World &world;
	const FixedStep &clock;
	HearingFeedOwner owner;
};

} // namespace

std::optional<HearingFeed> Standalone::attach_hearing(std::span<const HearingListener> listeners,
		std::size_t shared_budget) {
	if (!sequences || !runtime.running() || runtime.dispatch != WorldRuntime::DispatchState::Ready ||
			listeners.size() > Hearing::max_listeners) {
		return std::nullopt;
	}
	for (const auto &listener : listeners) {
		const auto *player = sequence_owner(listener.id);
		if (!player || player->actor() != listener.owner) {
			return std::nullopt;
		}
	}

	const auto &scene = *runtime.world();
	const auto &timer = *runtime.clock();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		auto owner = HearingFeedOwner::bind(scene, timer, listeners, shared_budget);
		if (owner) {
			auto feed = owner->feed();
			if (install_hearing(std::make_unique<HearingStep>(scene, timer, std::move(*owner)))) {
				return feed;
			}
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// The candidate is private until the nonthrowing ownership transfer.
	}
#endif
	return std::nullopt;
}

} // namespace egp
