#pragma once

#include "session_bridge.h"

#include "core/egp_world/cooked_scene.h"

#include <cstdint>
#include <memory>

namespace egp::bridge {

// Single coordinator. Inspect only between calls, after the worker barrier.
// Consumption is emission by Collect, not acknowledgement by World.
class DetachReceipt final {
	friend class SelectionLaunch;
	friend class EditorPlayOwner;
	std::shared_ptr<const std::uint64_t> count;

public:
	DetachReceipt() = default;
	DetachReceipt(const DetachReceipt &) = delete;
	DetachReceipt &operator=(const DetachReceipt &) = delete;

	bool armed() const noexcept { return static_cast<bool>(count); }
	bool consumed() const noexcept { return emissions() != 0; }
	std::uint64_t emissions() const noexcept { return count ? *count : 0; }
};

class SelectionLaunch final {
	static Status launch(SessionBridge &bridge, const documents::History &history,
			std::unique_ptr<const documents::CookSelection> request, const documents::Key *actor,
			StableId actor_id, DetachReceipt *receipt) noexcept;

	friend class EditorLaunch;
	SelectionLaunch() = delete;
	[[nodiscard]] static Status start(SessionBridge &bridge, const documents::History &history,
			std::unique_ptr<const documents::CookSelection> request) noexcept;
	[[nodiscard]] static Status start_detach(SessionBridge &bridge, const documents::History &history,
			std::unique_ptr<const documents::CookSelection> request, const documents::Key &actor,
			StableId actor_id, DetachReceipt &receipt) noexcept;
};

} // namespace egp::bridge
