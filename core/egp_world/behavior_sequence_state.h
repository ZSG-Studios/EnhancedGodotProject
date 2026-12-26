#pragma once

#include "behavior_sequence.h"

namespace egp {

// Trusted in-memory fork of a running invocation at a completed tick.
// The saved value owns its definitions and trace, never a live provider.
class BehaviorSequenceState {
public:
	[[nodiscard]] static std::optional<BehaviorSequenceState> capture(const BehaviorSequence &player);

	// Supply handles reacquired from the restored World. Both providers
	// must outlive the returned invocation, as at ordinary sequence bind.
	[[nodiscard]] std::unique_ptr<BehaviorSequence> resume(const World &world, const FixedStep &clock,
			const documents::CookedScene &product, Handle actor, const documents::Key &key,
			std::optional<Handle> target = std::nullopt) const;
	std::unique_ptr<BehaviorSequence> resume(const World &, const FixedStep &&, const documents::CookedScene &,
			Handle, const documents::Key &, std::optional<Handle> = std::nullopt) const = delete;

	FixedStep::Count tick() const;
	// Preorder occurrence indices. Resume validates both against the
	// authored walk and tick budget, even when a caller edits a copy.
	std::size_t next;
	std::vector<std::size_t> open;

private:
	struct Saved;
	explicit BehaviorSequenceState(const BehaviorSequence &player);
	std::shared_ptr<const Saved> saved;
};

} // namespace egp
