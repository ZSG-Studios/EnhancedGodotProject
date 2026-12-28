#include "lifecycle.h"

#include <map>
#include <set>
#include <utility>

namespace egp {

Lifecycle::Lifecycle(std::vector<Service> registrations) :
		services(std::move(registrations)) {}

Lifecycle::~Lifecycle() {
	stop();
}

bool Lifecycle::plan() {
	std::map<std::string, std::size_t> pending;
	for (std::size_t i = 0; i < services.size(); ++i) {
		const Service &service = services[i];
		if (service.name.empty() || !service.initialize || !service.shutdown ||
				!pending.emplace(service.name, i).second) {
			return false;
		}
	}

	// Resolve the full set first so forward references are legal.
	for (const Service &service : services) {
		std::set<std::string> seen;
		for (const std::string &dependency : service.dependencies) {
			if (!pending.count(dependency) || !seen.insert(dependency).second) {
				return false;
			}
		}
	}

	// Small startup graph. Always take the lexically first ready service.
	order.reserve(services.size());
	while (!pending.empty()) {
		auto next = pending.begin();
		for (; next != pending.end(); ++next) {
			bool ready = true;
			for (const std::string &dependency : services[next->second].dependencies) {
				if (pending.count(dependency)) {
					ready = false;
					break;
				}
			}
			if (ready) {
				break;
			}
		}
		if (next == pending.end()) {
			return false; // Cycle, including a self-dependency.
		}
		order.push_back(next->second);
		pending.erase(next);
	}
	return !order.empty();
}

bool Lifecycle::start() {
	if (current != State::Ready) {
		return false;
	}
	current = State::Starting;
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		if (!plan()) {
			current = State::Failed;
			return false;
		}
		for (std::size_t index : order) {
			if (!services[index].initialize()) {
				unwind(true);
				return false;
			}
			++completed;
			if (stop_requested) {
				unwind(false);
				return false;
			}
		}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		unwind(true);
		return false;
	}
#endif
	current = State::Running;
	return true;
}

void Lifecycle::stop() noexcept {
	if (current == State::Starting) {
		stop_requested = true;
	} else if (current == State::Running) {
		unwind(false);
	} else if (current == State::Ready) {
		current = State::Stopped;
	}
}

void Lifecycle::unwind(bool failed) noexcept {
	current = State::Stopping;
	while (completed != 0) {
		const std::size_t index = order[--completed];
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		try {
#endif
			services[index].shutdown();
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
		} catch (...) {
			failed = true; // Still release the remaining providers.
		}
#endif
	}
	current = failed ? State::Failed : State::Stopped;
}

} // namespace egp
