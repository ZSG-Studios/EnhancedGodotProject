#pragma once

#include "behavior_sequence.h"

#include <memory>
#include <set>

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
	friend class Standalone;
	friend class RestoredSequence;
	friend struct SequenceSharingProbe;

	// Detached rows share structure and generator identity without component or tag payloads.
	struct Image {
		Snapshot records;
		std::vector<StableId> retired;
		std::optional<terrain::GeneratorIdentity> generator;
	};
	struct Saved;
	BehaviorSequenceState(const BehaviorSequence &player, std::shared_ptr<const Image> structure);
	std::shared_ptr<const Image> image() const;
	static bool eligible(const BehaviorSequence &player);
	static std::optional<BehaviorSequenceState> capture_bound(const BehaviorSequence &player,
			const World &world, const FixedStep &clock, const std::shared_ptr<const Image> &structure);

	// Local to one synchronous resume or batch attachment, before any dispatch.
	struct Validation {
		explicit Validation(const World &source) : world(source) {}
		Validation(const Validation &) = delete;
		Validation &operator=(const Validation &) = delete;
		bool matches(const std::shared_ptr<const Image> &candidate);

		const World &world;
		std::optional<Image> actual;
		std::set<std::shared_ptr<const Image>, std::owner_less<>> checked;
	};
	std::unique_ptr<BehaviorSequence> resume_checked(Validation &validation, const FixedStep &clock,
			const documents::CookedScene &product, Handle actor, const documents::Key &key,
			std::optional<Handle> target) const;

	std::shared_ptr<const Saved> saved;
};

} // namespace egp
