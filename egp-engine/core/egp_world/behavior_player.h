#pragma once

#include "cooked_scene.h"
#include "fixed_step.h"

#include <memory>

namespace egp {

enum class BehaviorTick { Rejected, Retired, Succeeded };

// Single coordinator. Bind at fresh cooked startup, once per actor, and
// release before the borrowed World and FixedStep services shut down.
class BehaviorPlayer {
public:
	[[nodiscard]] static std::unique_ptr<BehaviorPlayer> bind(const World &world, const FixedStep &clock,
			const documents::CookedScene &product, Handle actor, const documents::Key &key);
	static std::unique_ptr<BehaviorPlayer> bind(const World &, const FixedStep &&,
			const documents::CookedScene &, Handle, const documents::Key &) = delete;
	BehaviorPlayer(const BehaviorPlayer &) = delete;
	BehaviorPlayer &operator=(const BehaviorPlayer &) = delete;

	// Run after structural work, while the authoritative tick is still open.
	[[nodiscard]] BehaviorTick tick();
	bool retired() const { return !world.alive(owner); }
	FixedStep::Count last_tick() const { return last; }
	Handle actor() const { return owner; }

	// Immutable launch definitions remain inspectable even after retirement.
	const documents::CookedNode &node() const { return player_node; }
	const documents::SceneTree &tree() const { return behavior; }
	const documents::SceneSequence &sequence() const { return root; }

private:
	BehaviorPlayer(const World &world, const FixedStep &clock, const documents::CookedScene &product,
			Handle actor, const documents::CookedNode &node, const documents::SceneTree &tree,
			const documents::SceneSequence &sequence);

	const World &world;
	const FixedStep &clock;
	const Handle owner;
	// Own the shared immutable data behind all three references.
	const documents::CookedScene retained;
	const documents::CookedNode &player_node;
	const documents::SceneTree &behavior;
	const documents::SceneSequence &root;
	FixedStep::Count last = 0;
};

} // namespace egp
