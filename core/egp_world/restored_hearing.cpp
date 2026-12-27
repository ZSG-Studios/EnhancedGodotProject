#include "restored_hearing.h"

#include <cstddef>
#include <limits>
#include <memory>
#include <optional>
#include <set>
#include <span>
#include <utility>
#include <vector>

namespace egp {
namespace {

class RestoredHearingStep final : public BehaviorBatch {
public:
	RestoredHearingStep(const World &scene, const FixedStep &timer, HearingFeedOwner batch) :
			world(scene), clock(timer), owner(std::move(batch)) {}

	bool tick() override { return owner.tick(world, clock); }

private:
	const World &world;
	const FixedStep &clock;
	HearingFeedOwner owner;
};

} // namespace

std::optional<RestoredHearing> RestoredSequence::attach_with_hearing(RestoredRuntime &runtime,
		const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows,
		std::span<const HearingListener> listeners, std::size_t shared_budget) {
	if (!runtime.running() || runtime.behavior || runtime.dispatch != RestoredRuntime::DispatchState::Ready ||
			runtime.clock().completed() == (std::numeric_limits<FixedStep::Count>::max)()) {
		return std::nullopt;
	}

	const auto &world = *runtime.world();
	const auto &clock = runtime.clock();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		// Bind only live receiver handles. The listener set can be a subset
		// of the players, but no other live entity can claim a listener.
		auto owner = HearingFeedOwner::bind(world, clock, listeners, shared_budget);
		if (!owner) {
			return std::nullopt;
		}
		std::set<StableId> missing;
		for (const auto &listener : listeners) {
			missing.insert(listener.id);
		}
		for (const auto &row : rows) {
			missing.erase(row.actor);
			if (missing.empty()) {
				break;
			}
		}
		if (!missing.empty()) {
			return std::nullopt;
		}

		// The shared restore path validates every continuation and installs
		// both owners together. No observer escapes a failed attachment.
		auto feed = owner->feed();
		auto step = std::make_unique<RestoredHearingStep>(world, clock, std::move(*owner));
		auto sequences = attach_impl(runtime, product, rows, std::move(step));
		if (sequences) {
			return RestoredHearing{ std::move(*sequences), std::move(feed) };
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Allocation before the shared restore leaves the receiver available.
	}
#endif
	return std::nullopt;
}

} // namespace egp
