#pragma once

#include "world.h"

#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include <variant>

namespace egp {

enum class Phase { Collect, Prepare, Decide, Simulate, Finish, Publish };

struct Spawn {
	Snapshot records;
};

struct Reparent {
	StableId child;
	StableId parent; // Zero detaches. A nonzero missing parent must fail.
	Preserve mode;
};

struct Destroy {
	StableId id;
};

// Restore must be the only command across all producers in its phase.
// A mixed phase is rejected before any of its commands commit.
struct Restore {
	Snapshot records;
};

using Command = std::variant<Spawn, Reparent, Destroy, Restore>;
using Commands = std::vector<Command>;

struct Job {
	Phase phase;
	std::uint64_t producer;
	// Native callbacks read only the current phase view. Do not retain it,
	// access the live World or call the scheduler from a worker.
	std::function<Commands(const Snapshot &)> produce;
};

// A single coordinator owns the pool, including run(), stop() and destruction.
// Producers in a phase are independent. Each command is one World transaction.
class Scheduler {
public:
	explicit Scheduler(std::size_t workers);
	~Scheduler();
	Scheduler(const Scheduler &) = delete;
	Scheduler &operator=(const Scheduler &) = delete;

	// False on invalid input, stopped pool, producer failure or rejected command.
	// A producer exception discards its phase after all producers finish.
	// Successful earlier commands remain committed.
	bool run(World &world, const std::vector<Job> &jobs);
	void stop();
	std::size_t started() const { return started_count; }
	std::size_t joined() const { return joined_count; }

private:
	struct Batch;
	void worker(std::size_t index);

	std::mutex mutex;
	std::condition_variable ready;
	std::condition_variable done;
	std::vector<std::thread> threads;
	std::size_t started_count = 0;
	std::size_t joined_count = 0;
	std::size_t remaining = 0;
	std::uint64_t generation = 0;
	Batch *batch = nullptr;
	bool stopping = false;
};

} // namespace egp
