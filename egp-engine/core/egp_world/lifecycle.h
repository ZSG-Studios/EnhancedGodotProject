#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace egp {

// Single coordinator, built-in services only. Captured references must outlive
// the lifecycle. A failed initializer cleans up its own partial allocations.
class Lifecycle {
public:
	struct Service {
		std::string name;
		std::vector<std::string> dependencies;
		std::function<bool()> initialize;
		std::function<void()> shutdown;
	};

	enum class State { Ready, Starting, Running, Stopping, Stopped, Failed };

	explicit Lifecycle(std::vector<Service> registrations);
	~Lifecycle();
	Lifecycle(const Lifecycle &) = delete;
	Lifecycle &operator=(const Lifecycle &) = delete;

	// One attempt. Validate the entire graph before invoking any initializer.
	bool start();
	// During initialization, request rollback at the next callback boundary.
	void stop() noexcept;
	State state() const { return current; }

private:
	bool plan();
	void unwind(bool failed) noexcept;

	std::vector<Service> services;
	std::vector<std::size_t> order;
	std::size_t completed = 0;
	State current = State::Ready;
	bool stop_requested = false;
};

} // namespace egp
