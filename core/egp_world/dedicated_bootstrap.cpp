#include "dedicated_bootstrap.h"

#include <algorithm>
#include <string>
#include <utility>

namespace egp {

DedicatedExit run_dedicated(const documents::Draft &draft, const documents::Key &root,
		RuntimeConfig config, std::vector<Lifecycle::Service> providers, const DedicatedControl &control) {
	// native_dedicated_providers.required_providers, excluding the built-in
	// World. A caller cannot shrink the product contract to a local subset.
	std::vector<std::string> required{
		"jolt", "navigation", "networking", "guest_broker", "validation",
		"storage", "cli", "administration", "update_supervisor"
	};
	for (const auto &id : required) {
		const auto provider = std::find_if(providers.begin(), providers.end(),
				[&id](const Lifecycle::Service &service) { return service.name == id; });
		if (provider == providers.end()) {
			return DedicatedExit::MissingProvider;
		}
		if (!provider->initialize || !provider->shutdown) {
			return DedicatedExit::InvalidProviders;
		}
	}
	if (providers.size() != required.size()) {
		return DedicatedExit::InvalidProviders;
	}
	if (!control) {
		return DedicatedExit::MissingControl;
	}

	DedicatedRuntime runtime(std::move(required), std::move(providers));
	if (!runtime.start(draft, root, std::move(config))) {
		return DedicatedExit::StartupFailed;
	}

	// On failure DedicatedRuntime's destructor still unwinds before returning.
	for (;;) {
		DedicatedStep step;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		try {
#endif
			step = control();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		} catch (...) {
			return DedicatedExit::ControlFailed;
		}
#endif
		if (const auto *elapsed = std::get_if<FixedStep::Count>(&step)) {
			if (!runtime.advance(*elapsed)) {
				return DedicatedExit::AdvanceFailed;
			}
			continue;
		}
		if (!std::holds_alternative<DedicatedStop>(step)) {
			return DedicatedExit::ControlFailed;
		}
		runtime.request_stop();
		runtime.stop();
		return runtime.clean_exit() ? DedicatedExit::Clean : DedicatedExit::ShutdownFailed;
	}
}

} // namespace egp
