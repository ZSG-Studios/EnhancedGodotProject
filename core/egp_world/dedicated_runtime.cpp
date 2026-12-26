#include "dedicated_runtime.h"

#include <set>
#include <utility>

namespace egp {
namespace {

// Lifecycle rejects an empty graph and validates every callback and edge
// before acquisition. Also require the caller's independent list of roots.
std::vector<Lifecycle::Service> checked_services(const std::vector<std::string> &required,
		std::vector<Lifecycle::Service> services) {
	std::set<std::string> missing(required.begin(), required.end());
	if (missing.empty() || missing.size() != required.size()) {
		return {};
	}
	for (const auto &service : services) {
		missing.erase(service.name);
	}
	if (!missing.empty()) {
		return {};
	}
	return services;
}

} // namespace

DedicatedRuntime::DedicatedRuntime(std::vector<std::string> required, std::vector<Lifecycle::Service> services) :
		providers(checked_services(required, std::move(services))) {}

DedicatedRuntime::~DedicatedRuntime() {
	stop();
}

bool DedicatedRuntime::start(const documents::Draft &draft, const documents::Key &root, RuntimeConfig config) {
	return start_impl(draft, root, std::move(config), nullptr);
}

bool DedicatedRuntime::start_with_physics(const documents::Draft &draft, const documents::Key &root,
		RuntimeConfig config, const PhysicsFactory &make) {
	return start_impl(draft, root, std::move(config), &make);
}

bool DedicatedRuntime::start_impl(const documents::Draft &draft, const documents::Key &root,
		RuntimeConfig config, const PhysicsFactory *make) {
	if (providers.state() != Lifecycle::State::Ready) {
		return false;
	}
	if (requested.load() || (make && !*make) || !providers.start()) {
		stop();
		return false;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		bool ready = false;
		if (!requested.load()) {
			if (make) {
				const PhysicsFactory guarded = [this, make](const World &world) -> std::unique_ptr<PhysicsParticipant> {
					if (requested.load()) {
						return nullptr;
					}
					auto candidate = (*make)(world);
					if (requested.load()) {
						return nullptr;
					}
					return candidate;
				};
				ready = session.start_with_physics(draft, root, std::move(config), guarded);
			} else {
				ready = session.start(draft, root, std::move(config));
			}
		}
		if (ready && !requested.load()) {
			started = true;
			return true;
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Draft materialization or factory setup can fail after acquisition.
	}
#endif
	stop();
	return false;
}

bool DedicatedRuntime::advance(FixedStep::Count elapsed) {
	if (!running()) {
		return false;
	}
	if (requested.load()) {
		stop();
		return false;
	}
	const bool advanced = session.advance(elapsed);
	if (!session.running()) {
		// A failed dispatch closes the World. Accounting rejection alone
		// leaves the clock available for a corrected advance.
		started = false;
		stop();
	} else if (requested.load()) {
		stop();
	}
	return advanced;
}

void DedicatedRuntime::stop() noexcept {
	session.stop(); // Scheduler destruction joins before any local dependency is released.
	providers.stop();
}

} // namespace egp
