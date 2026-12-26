#include "standalone.h"

#include <utility>

namespace egp {

bool Standalone::start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	if (running() || !config.scene.empty()) {
		return false;
	}

	const auto id = draft.id(root);
	if (!id) {
		return false;
	}
	const auto member = draft.member(*id);
	if (!member || member->placed_root != *id) {
		return false;
	}

	auto scene = draft.activation_snapshot();
	if (!scene) {
		return false;
	}
	config.scene = std::move(*scene);
	return runtime.start(std::move(config));
}

std::optional<StandaloneOutcome> Standalone::outcome() const {
	const FixedStep *clock = runtime.clock();
	if (!clock) {
		return std::nullopt;
	}
	return StandaloneOutcome{ clock->scheduled(), clock->completed(), clock->outstanding(),
		clock->remainder(), runtime.world()->state_hash() };
}

} // namespace egp
