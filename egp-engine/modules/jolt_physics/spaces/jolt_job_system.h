/**************************************************************************/
/*  jolt_job_system.h                                                     */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#pragma once

#include "core/os/mutex.h"
#include "core/os/spin_lock.h"
#include "core/templates/hash_map.h"
#include "core/templates/local_vector.h"

#include <Jolt/Jolt.h>

#include <Jolt/Core/FixedSizeFreeList.h>
#include <Jolt/Core/JobSystemWithBarrier.h>

#include <atomic>

class JoltJobSystem final : public JPH::JobSystemWithBarrier {
	class Job : public JPH::JobSystem::Job {
		friend class JoltJobSystem;

#ifdef DEBUG_ENABLED
		const char *name = nullptr;
#endif

		std::atomic<Job *> completed_next = nullptr;

	public:
		Job(const char *p_name, JPH::ColorArg p_color, JPH::JobSystem *p_job_system, const JPH::JobSystem::JobFunction &p_job_function, JPH::uint32 p_dependency_count);
		Job(const Job &p_other) = delete;
		Job(Job &&p_other) = delete;

		void queue();
		void run();

		Job &operator=(const Job &p_other) = delete;
		Job &operator=(Job &&p_other) = delete;
	};

#ifdef DEBUG_ENABLED
	// We use `const void*` here to avoid the cost of hashing the actual string, since the job names
	// are always literals and as such will point to the same address every time.
	// Each job system has its own, as the 2D and 3D servers each own one; workers add to it under timings_lock.
	HashMap<const void *, uint64_t> timings_by_job;

	// TODO: Check whether the usage of SpinLock is justified or if this should be a mutex instead.
	SpinLock timings_lock;

	// The times flush_timings takes out under timings_lock. Kept between flushes so that, once it has grown, copying into
	// it allocates nothing while workers may be spinning on the lock.
	LocalVector<KeyValue<const void *, uint64_t>> timings_to_flush;
#endif

	// Held by pointer so that a job system with leaked jobs can leave their memory allocated (see the destructor).
	JPH::FixedSizeFreeList<Job> *jobs = nullptr;

	// The jobs Jolt has freed, waiting for this job system to destroy them. Each job system has its own list: a job can
	// only go back to the free list it came from, and the 2D and 3D servers, and every server a test makes, each own one.
	std::atomic<Job *> completed_head = nullptr;

	// Jobs made and not yet destroyed. A job can be freed after the last step (its final reference is dropped on a worker
	// thread), so the destructor reclaims until this reaches zero before the free list goes away.
	std::atomic<uint32_t> live_jobs = 0;

	// Pool tasks that have not yet finished with this job system. Only when it is zero can no worker still release a job
	// or touch the job system.
	std::atomic<uint32_t> running_tasks = 0;

	// Under queue_lock: the queued jobs from queued_head on, each with one reference held by the queue; the number of tasks
	// still taking jobs from it, and of those the number running one; and the pool's ids of the tasks not yet collected.
	BinaryMutex queue_lock;
	LocalVector<Job *> queued;
	uint32_t queued_head = 0;
	int drainers = 0;
	int busy_drainers = 0;
	LocalVector<int64_t> drain_tasks;

	// The ids _collect_tasks is waiting for. Only the stepping thread and the destructor use it.
	LocalVector<int64_t> collected_tasks;

	int thread_count = 0;

	virtual int GetMaxConcurrency() const override;

	virtual JPH::JobHandle CreateJob(const char *p_name, JPH::ColorArg p_color, const JPH::JobSystem::JobFunction &p_job_function, JPH::uint32 p_dependency_count = 0) override;
	virtual void CreateJobs(const char *p_name, JPH::ColorArg p_color, const JPH::JobSystem::JobFunction &p_job_function, JPH::JobHandle *r_jobs, JPH::uint32 p_job_count, JPH::uint32 p_dependency_count = 0) override;
	virtual void QueueJob(JPH::JobSystem::Job *p_job) override;
	virtual void QueueJobs(JPH::JobSystem::Job **p_jobs, JPH::uint p_job_count) override;
	virtual void FreeJob(JPH::JobSystem::Job *p_job) override;

	Job *_create_job(const char *p_name, JPH::ColorArg p_color, const JPH::JobSystem::JobFunction &p_job_function, JPH::uint32 p_dependency_count);
	void _push_completed(Job *p_job);
	Job *_pop_completed();
	void _reclaim_jobs();

	static void _drain(void *p_user_data);
	void _enqueue(Job *p_job);
	void _release_done_jobs();
	void _collect_tasks(bool p_wait);

public:
	JoltJobSystem();
	~JoltJobSystem();

	void pre_step();
	void post_step();

	// Jobs made and not yet destroyed; zero after post_step once every job of the step has been released.
	uint32_t get_live_job_count() const { return live_jobs.load(std::memory_order_acquire); }

#ifdef DEBUG_ENABLED
	// p_label names the server in the profiler: "physics_2d" or "physics_3d".
	void flush_timings(const char *p_label);
#endif
};
