#pragma once

#include "cooked_scene.h"
#include "fixed_step.h"

#include <cstddef>
#include <memory>
#include <optional>
#include <span>
#include <string_view>
#include <vector>

namespace egp {

enum class SequenceStatus { Ready, Running, Succeeded, Cancelled, Rejected };
enum class SequenceEvent { Entered, Succeeded, Cancelled };

struct SequenceTrace {
	FixedStep::Count tick;
	SequenceEvent event;
	std::string_view task;
	std::size_t depth; // Root is zero.

	bool operator==(const SequenceTrace &) const = default;
};

// One invocation on one actor. Coordinator only. World and clock must
// outlive the invocation. All definition and trace views are owned here.
class BehaviorSequence {
public:
	static constexpr std::size_t max_visits = 4096;
	static constexpr std::size_t max_depth = 64;

	[[nodiscard]] static std::unique_ptr<BehaviorSequence> bind(const World &world, const FixedStep &clock,
			const documents::CookedScene &product, Handle actor, const documents::Key &key,
			std::size_t budget, std::optional<Handle> target = std::nullopt);
	static std::unique_ptr<BehaviorSequence> bind(const World &, const FixedStep &&, const documents::CookedScene &,
			Handle, const documents::Key &, std::size_t, std::optional<Handle> = std::nullopt) = delete;
	BehaviorSequence(const BehaviorSequence &) = delete;
	BehaviorSequence &operator=(const BehaviorSequence &) = delete;

	// After structural commit and before clock acknowledgement. Rejected
	// describes an invalid call, never a transition of the running sequence.
	[[nodiscard]] SequenceStatus tick();
	[[nodiscard]] bool cancel();
	SequenceStatus status() const { return state; }
	FixedStep::Count last_tick() const { return last; }
	Handle actor() const { return owner; }
	std::span<const SequenceTrace> trace() const { return events; }

private:
	friend class BehaviorSequenceState;

	// Preorder range [index, end) includes exactly this occurrence and its
	// descendants. Shared tasks have distinct occurrences along each path.
	struct Visit {
		std::string_view task;
		std::size_t end;
	};

	BehaviorSequence(const World &, const FixedStep &, const documents::CookedScene &,
			Handle, std::size_t, std::optional<Handle>);
	bool compile(const documents::SceneTree &tree);

	const World &world;
	const FixedStep &clock;
	const documents::CookedScene retained;
	const Handle owner;
	const std::size_t limit;
	const std::optional<Handle> target;
	std::vector<Visit> visits;
	std::vector<std::size_t> open;
	std::vector<SequenceTrace> events;
	std::size_t next = 0;
	FixedStep::Count last = 0;
	SequenceStatus state = SequenceStatus::Ready;
};

} // namespace egp
