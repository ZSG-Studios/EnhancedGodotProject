#pragma once

#include "dedicated_runtime.h"

#include <functional>
#include <variant>
#include <vector>

namespace egp {

enum class DedicatedExit {
	Clean,
	MissingProvider,
	InvalidProviders,
	MissingControl,
	StartupFailed,
	ControlFailed,
	AdvanceFailed,
	ShutdownFailed,
};

struct DedicatedStop {};
struct DedicatedFailure {};
using DedicatedStep = std::variant<FixedStep::Count, DedicatedStop, DedicatedFailure>;
using DedicatedControl = std::function<DedicatedStep()>;

// Trusted local coordinator. Pass the nine non-World inventory services by ID.
// DedicatedRuntime owns World. All captured dependencies must outlive this call.
// Control supplies elapsed clock units (zero drains debt), stop or failure at
// batch boundaries. Only Clean can map to successful entrypoint completion.
[[nodiscard]] DedicatedExit run_dedicated(const documents::Draft &draft, const documents::Key &root,
		RuntimeConfig config, std::vector<Lifecycle::Service> providers, const DedicatedControl &control);

} // namespace egp
