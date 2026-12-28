#include "scheduler.h"

#include <algorithm>
#include <tuple>

namespace egp {
namespace {

constexpr std::size_t MAX_WORKERS = 64;
constexpr std::size_t MAX_JOBS = 4096;

// Every producer saw the same epoch. Reject a mixed restore phase before
// committing even its first command, regardless of producer order.
bool valid_restore_boundary(const std::vector<Commands> &results) {
	bool has_commands = false;
	bool has_restore = false;
	for (const Commands &commands : results) {
		for (const Command &command : commands) {
			const bool restores = std::holds_alternative<Restore>(command);
			if (has_restore || (restores && has_commands)) {
				return false;
			}
			has_commands = true;
			has_restore = restores;
		}
	}
	return true;
}

bool commit(World &world, const Command &command) {
	if (const auto *spawn = std::get_if<Spawn>(&command)) {
		return world.spawn_batch(spawn->records);
	}
	if (const auto *move = std::get_if<Reparent>(&command)) {
		const Handle parent = world.find(move->parent);
		return (move->parent == 0 || parent != Handle{}) &&
				world.reparent(world.find(move->child), parent, move->mode);
	}
	if (const auto *remove = std::get_if<Destroy>(&command)) {
		return world.destroy(world.find(remove->id));
	}
	const auto *restore = std::get_if<Restore>(&command);
	return restore && world.restore(restore->records);
}

} // namespace

struct Scheduler::Batch {
	const Snapshot view;
	const Job *const *jobs;
	std::vector<Commands> results;
	bool failed = false; // Written under the pool mutex.
};

Scheduler::Scheduler(std::size_t workers) {
	if (workers == 0 || workers > MAX_WORKERS) {
		stopping = true;
		return;
	}
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	try {
#endif
		threads.reserve(workers);
		for (std::size_t i = 0; i < workers; ++i) {
			threads.emplace_back(&Scheduler::worker, this, i);
		}
		std::unique_lock<std::mutex> lock(mutex);
		done.wait(lock, [&] { return started_count == workers; });
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
	} catch (...) {
		// Even a partial pool owns joinable threads.
		stop();
	}
#endif
}

Scheduler::~Scheduler() {
	stop();
}

void Scheduler::stop() {
	{
		std::lock_guard<std::mutex> lock(mutex);
		if (stopping) {
			return;
		}
		stopping = true;
	}
	ready.notify_all();
	for (auto &thread : threads) {
		thread.join();
		++joined_count;
	}
}

void Scheduler::worker(std::size_t index) {
	std::unique_lock<std::mutex> lock(mutex);
	std::uint64_t observed = 0;
	++started_count;
	done.notify_one();
	for (;;) {
		ready.wait(lock, [&] { return stopping || generation != observed; });
		if (stopping) {
			return;
		}
		observed = generation;
		Batch &current = *batch;
		const std::size_t stride = threads.size();
		lock.unlock();

		// Disjoint slots, including when one worker finishes before others wake.
		bool failed = false;
		for (std::size_t i = index; i < current.results.size(); i += stride) {
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			try {
#endif
				current.results[i] = current.jobs[i]->produce(current.view);
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
			} catch (...) {
				// Finish the same phase's independent jobs regardless of worker
				// count. The barrier discards every result from this phase.
				failed = true;
			}
#endif
		}
		lock.lock();
		if (failed) {
			current.failed = true;
		}
		if (--remaining == 0) {
			done.notify_one();
		}
	}
}

bool Scheduler::run(World &world, const std::vector<Job> &jobs) {
	if (stopping || jobs.size() > MAX_JOBS) {
		return false;
	}

	std::vector<const Job *> order;
	order.reserve(jobs.size());
	for (const Job &job : jobs) {
		if (!job.produce || job.phase < Phase::Collect || job.phase > Phase::Publish) {
			return false;
		}
		order.push_back(&job);
	}
	std::sort(order.begin(), order.end(), [](const Job *a, const Job *b) {
		return std::tie(a->phase, a->producer) < std::tie(b->phase, b->producer);
	});
	for (std::size_t i = 1; i < order.size(); ++i) {
		if (order[i - 1]->phase == order[i]->phase && order[i - 1]->producer == order[i]->producer) {
			return false;
		}
	}

	for (std::size_t first = 0; first < order.size();) {
		std::size_t end = first + 1;
		while (end < order.size() && order[end]->phase == order[first]->phase) {
			++end;
		}
		Batch current{ world.snapshot(), order.data() + first, std::vector<Commands>(end - first) };
		{
			std::unique_lock<std::mutex> lock(mutex);
			batch = &current;
			remaining = threads.size();
			++generation;
			ready.notify_all();
			// The last arrival publishes all output slots. No worker can
			// access this stack-owned batch after the barrier.
			done.wait(lock, [&] { return remaining == 0; });
			batch = nullptr;
		}
		if (current.failed || !valid_restore_boundary(current.results)) {
			return false;
		}
		for (const Commands &commands : current.results) {
			for (const Command &command : commands) {
				if (!commit(world, command)) {
					return false;
				}
			}
		}
		first = end;
	}
	return true;
}

} // namespace egp
