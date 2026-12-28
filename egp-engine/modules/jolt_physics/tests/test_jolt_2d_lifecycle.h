/**************************************************************************/
/*  test_jolt_2d_lifecycle.h                                              */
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

#include "../2d/jolt_physics_server_2d.h"
#include "../spaces/jolt_job_system.h"
#include "test_jolt_2d_helpers.h"

#include "core/config/engine.h"
#include "core/object/worker_thread_pool.h"
#include "core/os/os.h"
#include "core/os/semaphore.h"

#include <Jolt/Physics/PhysicsSettings.h>

#include <atomic>

// Freeing objects in any order leaves nothing pointing at them (PLAN-B 12, lifecycle). Owned by WP1.
namespace TestJolt2DLifecycle {

using namespace TestJolt2D;

TEST_CASE("[Modules][JoltPhysics2D] Freeing a body removes it from other bodies' collision exceptions") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID box_shape = scope.rectangle(Vector2(10, 10));
	const RID keeper = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), box_shape);
	const RID freed = scope.server->body_create();
	scope.server->body_set_space(freed, scope.space);

	scope.server->body_add_collision_exception(keeper, freed);
	scope.server->body_add_collision_exception(freed, keeper);

	scope.server->free_rid(freed);

	List<RID> exceptions;
	scope.server->body_get_collision_exceptions(keeper, &exceptions);
	CHECK(exceptions.is_empty());
}

TEST_CASE("[Modules][JoltPhysics2D] A collision exception added twice is one exception") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID keeper = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.rectangle(Vector2(10, 10)));
	const RID freed = scope.server->body_create();
	scope.server->body_set_space(freed, scope.space);

	scope.server->body_add_collision_exception(keeper, freed);
	scope.server->body_add_collision_exception(keeper, freed);

	List<RID> exceptions;
	scope.server->body_get_collision_exceptions(keeper, &exceptions);
	CHECK(exceptions.size() == 1);

	SUBCASE("Removing it once leaves none") {
		scope.server->body_remove_collision_exception(keeper, freed);
		scope.server->free_rid(freed);
	}

	SUBCASE("Freeing the excepted body leaves none") {
		scope.server->free_rid(freed);
	}

	exceptions.clear();
	scope.server->body_get_collision_exceptions(keeper, &exceptions);
	CHECK(exceptions.is_empty());
}

TEST_CASE("[Modules][JoltPhysics2D] T-L3 Adding or removing a collision exception wakes a sleeping body; a call that changes nothing does not") {
	// GodotPhysicsServer2D::body_add_collision_exception and body_remove_collision_exception (godot_physics_server_2d.cpp
	// :906-919 before 858acc2f0) both call GodotBody2D::wakeup on the body (godot_body_2d.h:289-294), which wakes a rigid
	// body in a space, on every call. EGP wakes it only when the call changes its exceptions: a sleeping body given an
	// exception it already has, or a removal of one it does not have, stays asleep (coordinator's ruling (c); see
	// "Physics 2D: changing nothing in a body's collision exceptions does not wake it" in COMPAT_OVERLOADS.md).
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID body = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), scope.circle(real_t(10.0)));
	const RID other = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(100, 0)), scope.circle(real_t(10.0)));

	const auto asleep = [&]() {
		return static_cast<bool>(scope.server->body_get_state(body, PS2DE::BODY_STATE_SLEEPING));
	};

	// No gravity: the still body falls asleep after Godot's default 0.5 s.
	scope.step(60);
	REQUIRE_OR_RETURN(asleep(), "The still body did not fall asleep.");

	scope.server->body_add_collision_exception(body, other);
	CHECK_FALSE(asleep());

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(), "The still body did not fall asleep again.");

	// The same exception again changes nothing.
	scope.server->body_add_collision_exception(body, other);
	CHECK(asleep());

	scope.server->body_remove_collision_exception(body, other);
	CHECK_FALSE(asleep());

	scope.step(60);
	REQUIRE_OR_RETURN(asleep(), "The still body did not fall asleep a third time.");

	// Removing an exception it no longer has changes nothing.
	scope.server->body_remove_collision_exception(body, other);
	CHECK(asleep());
}

TEST_CASE("[Modules][JoltPhysics2D] Freeing a space before its bodies and joints leaves them usable") {
	ServerScope scope;
	REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");

	const RID other_space = scope.server->space_create();
	scope.server->space_set_active(other_space, true);

	const RID box_shape = scope.rectangle(Vector2(10, 10));
	const RID body_a = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(0, 0)), box_shape);
	const RID body_b = scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(40, 0)), box_shape);
	scope.server->body_set_space(body_a, other_space);
	scope.server->body_set_space(body_b, other_space);

	const RID joint = scope.server->joint_create();
	scope.server->joint_make_pin(joint, Vector2(20, 0), body_a, body_b);
	scope.step(2);

	scope.server->free_rid(other_space);

	CHECK(scope.server->body_get_space(body_a) == RID());
	CHECK(scope.server->body_get_space(body_b) == RID());

	// The joint and the bodies still answer, and joining a live space again works.
	scope.server->joint_set_param(joint, PS2DE::JOINT_PARAM_BIAS, real_t(0.0));
	scope.server->body_set_space(body_a, scope.space);
	scope.step(2);
	CHECK(scope.server->body_get_space(body_a) == scope.space);

	scope.server->free_rid(joint);
}

// Runs p_count jobs on p_system and waits for them, then drops every handle. A job's last reference can still be held by
// the worker that ran it, so the job may reach FreeJob after this returns.
inline void run_jobs(JoltJobSystem &p_system, int p_count, std::atomic<int> &r_ran) {
	JPH::JobSystem &base = p_system;
	JPH::JobSystem::Barrier *barrier = base.CreateBarrier();
	{
		LocalVector<JPH::JobHandle> handles;
		for (int i = 0; i < p_count; i++) {
			handles.push_back(base.CreateJob("Test job", JPH::Color::sGreen, [&r_ran]() { r_ran.fetch_add(1); }));
			barrier->AddJob(handles[handles.size() - 1]);
		}
		base.WaitForJobs(barrier);
	}
	base.DestroyBarrier(barrier);
}

// Reclaims until every job p_system made is destroyed; false if that never happens.
inline bool reclaim_all(JoltJobSystem &p_system) {
	for (int attempt = 0; attempt < 100000; attempt++) {
		p_system.post_step();
		if (p_system.get_live_job_count() == 0) {
			return true;
		}
		OS::get_singleton()->delay_usec(10);
	}
	return false;
}

// Holds one pool thread until the gate is posted.
inline void hold_pool_thread(void *p_gate) {
	static_cast<Semaphore *>(p_gate)->wait();
}

TEST_CASE("[Modules][JoltPhysics2D] Jobs the stepping thread ran are handed back while every worker is busy") {
	// The barrier runs jobs on the waiting thread. Their slots used to stay taken until a worker ran each job's pool
	// task, so steps without a free worker used up all JPH::cMaxPhysicsJobs.
	WorkerThreadPool *pool = WorkerThreadPool::get_singleton();
	const int threads = pool->get_thread_count();

	// One blocker per pool thread, and a probe queued behind them: while the probe has not run, no thread has come free
	// for anything queued after the blockers, so none has for the job system's tasks either.
	Semaphore gate;
	LocalVector<WorkerThreadPool::TaskID> blockers;
	for (int i = 0; i < threads; i++) {
		blockers.push_back(pool->add_native_task(&hold_pool_thread, &gate, true));
	}
	std::atomic<bool> probe_ran = false;
	const WorkerThreadPool::TaskID probe = pool->add_native_task([](void *p_ran) { static_cast<std::atomic<bool> *>(p_ran)->store(true); }, &probe_ran, true);

	JoltJobSystem *system = new JoltJobSystem();
	std::atomic<int> ran = 0;
	uint32_t live = 0;
	// Far below cMaxPhysicsJobs: a failure is reported, it does not wait for a free job.
	for (int step = 0; step < 8; step++) {
		run_jobs(*system, 64, ran);
		system->post_step();
		live = MAX(live, system->get_live_job_count());
	}

	// More jobs than the system has, with no post_step between: the wait for a free job must hand slots back itself.
	// Without that this never returns. Left out if the slots above were not handed back, so that failure is reported
	// below and does not hang here. The warning about the job limit is expected.
	constexpr int ROUNDS_PAST_LIMIT = JPH::cMaxPhysicsJobs / 64 + 1;
	const int rounds_past_limit = live == 0 ? ROUNDS_PAST_LIMIT : 0;
	ERR_PRINT_OFF;
	for (int round = 0; round < rounds_past_limit; round++) {
		run_jobs(*system, 64, ran);
	}
	ERR_PRINT_ON;
	system->post_step();
	live = MAX(live, system->get_live_job_count());

	const bool workers_stayed_busy = !probe_ran.load();

	gate.post(threads);
	for (WorkerThreadPool::TaskID task : blockers) {
		pool->wait_for_task_completion(task);
	}
	pool->wait_for_task_completion(probe);
	delete system;

	CHECK(workers_stayed_busy);
	CHECK(ran.load() == (8 + rounds_past_limit) * 64);
	CHECK(live == 0);
}

TEST_CASE("[Modules][JoltPhysics2D] Each job system reclaims only its own jobs, also after the last step") {
	// The 2D and 3D servers each own a job system, and every test server makes one. A job freed after a system's last
	// step used to stay on a list all job systems shared, and the next system destroyed it into a freed free list.
	constexpr int JOBS = 64;
	constexpr int ROUNDS = 200;
	std::atomic<int> ran = 0;

	JoltJobSystem *other = new JoltJobSystem();

	for (int round = 0; round < ROUNDS; round++) {
		JoltJobSystem *system = new JoltJobSystem();

		run_jobs(*system, JOBS, ran);
		run_jobs(*other, JOBS, ran);

		// Every job other made stays its own until other reclaims it.
		const bool reclaimed = reclaim_all(*system);
		CHECK(other->get_live_job_count() > 0);
		const bool other_reclaimed = reclaim_all(*other);
		if (!reclaimed || !other_reclaimed) {
			// Both are freed before the test ends: each destructor waits for the jobs whose last reference is still held.
			delete system;
			delete other;
		}
		REQUIRE_OR_RETURN(reclaimed, "The job system did not reclaim its jobs.");
		REQUIRE_OR_RETURN(other_reclaimed, "The other job system did not reclaim its jobs.");

		// Deleted straight after its jobs ran: the destructor waits for the jobs whose last reference is still held.
		run_jobs(*system, JOBS, ran);
		delete system;
	}

	delete other;
	CHECK(ran.load() == ROUNDS * JOBS * 3);
}

TEST_CASE("[Modules][JoltPhysics2D] Servers made one after another step without touching each other's jobs") {
	// The crash this guards against happened in a later test's step, after earlier servers were finished.
	for (int server = 0; server < 20; server++) {
		ServerScope scope;
		REQUIRE_OR_RETURN(scope.server != nullptr, "The Jolt Physics 2D server is not registered.");
		for (int i = 0; i < 16; i++) {
			scope.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(real_t(0.0), Vector2(real_t(i * 30), real_t(0.0))), scope.circle(real_t(10.0)));
		}
		scope.add_body(PS2DE::BODY_MODE_STATIC, Transform2D(real_t(0.0), Vector2(240, 40)), scope.rectangle(Vector2(400, 10)));
		scope.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));
		scope.step(30);
	}
}

// A ServerScope that a test can end before another one.
struct OwnedScope {
	ServerScope *scope = memnew(ServerScope);

	OwnedScope() = default;
	OwnedScope(const OwnedScope &) = delete;
	OwnedScope &operator=(const OwnedScope &) = delete;

	void end() {
		if (scope != nullptr) {
			memdelete(scope);
			scope = nullptr;
		}
	}
	~OwnedScope() { end(); }
};

// How many objects in p_scope's space contain p_point, with the first one in r_first; -1 without a direct state.
inline int count_at(ServerScope &p_scope, const Vector2 &p_point, RID &r_first) {
	PhysicsDirectSpaceState2D *state = p_scope.server->space_get_direct_state(p_scope.space);
	REQUIRE_OR_RETURN_VALUE(state != nullptr, "The space has no direct state.", -1);
	PS2DT::PointParameters parameters;
	parameters.position = p_point;
	PS2DT::ShapeResult results[4];
	const int count = state->intersect_point(parameters, results, 4);
	r_first = count > 0 ? results[0].rid : RID();
	return count;
}

TEST_CASE("[Modules][JoltPhysics2D] Two servers alive at once keep their spaces, queries and shapes apart") {
	// Each space and object uses the server that made it (5643112aa), and either server can be destroyed first
	// (9b155ec3f). A's body falls down and B's up, so a mix-up shows in where each one goes.
	// scope.server is a PhysicsServer2DWrapMT; the script singleton holds the JoltPhysicsServer2D inside it. The C++
	// singleton is the newest Jolt server, so each one is read right after its scope is made.
	OwnedScope owned_a;
	JoltPhysicsServer2D *const a_jolt = JoltPhysicsServer2D::get_singleton();
	OwnedScope owned_b;
	JoltPhysicsServer2D *const b_jolt = JoltPhysicsServer2D::get_singleton();
	ServerScope &a = *owned_a.scope;
	ServerScope &b = *owned_b.scope;
	REQUIRE_OR_RETURN(a.server != nullptr && b.server != nullptr, "The Jolt Physics 2D server is not registered.");
	REQUIRE_OR_RETURN(a.server != b.server, "The two scopes share one server.");
	REQUIRE_OR_RETURN(a_jolt != nullptr && b_jolt != nullptr && a_jolt != b_jolt, "The two scopes do not have two Jolt servers.");

	a.set_default_area(Vector2(0, 1), real_t(980.0), real_t(0.0), real_t(0.0));
	b.set_default_area(Vector2(0, -1), real_t(980.0), real_t(0.0), real_t(0.0));
	const RID a_shape = a.circle(real_t(10.0));
	const RID body_a = a.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), a_shape);
	const RID body_b = b.add_body(PS2DE::BODY_MODE_RIGID, Transform2D(), b.circle(real_t(10.0)));
	a.server->body_set_state(body_a, PS2DE::BODY_STATE_CAN_SLEEP, false);
	b.server->body_set_state(body_b, PS2DE::BODY_STATE_CAN_SLEEP, false);

	// Stepped alternately: half a second of fall, about 122 px, each in its own direction only.
	for (int i = 0; i < 30; i++) {
		a.step();
		b.step();
	}
	const Vector2 a_position = a.get_transform(body_a).get_origin();
	const Vector2 b_position = b.get_transform(body_b).get_origin();
	CAPTURE(a_position);
	CAPTURE(b_position);
	CHECK(a_position.y > real_t(100.0));
	CHECK(b_position.y < real_t(-100.0));
	CHECK(is_near(a_position.x, real_t(0.0)));
	CHECK(is_near(b_position.x, real_t(0.0)));

	// Each space's queries find its own body only.
	RID found;
	CHECK(count_at(a, a_position, found) == 1);
	CHECK(found == body_a);
	CHECK(count_at(a, b_position, found) == 0);
	CHECK(count_at(b, b_position, found) == 1);
	CHECK(found == body_b);
	CHECK(count_at(b, a_position, found) == 0);

	// A's shape grows from radius 10 to 30, and only A steps: a shape update sent to B's server would wait for B's step,
	// so A's queries must see the new radius before B steps. A point 20 px beside A's body is then inside it.
	CHECK(count_at(a, a_position + Vector2(20, 0), found) == 0);
	a.server->shape_set_data(a_shape, real_t(30.0));
	a.step();
	const Vector2 a_grown = a.get_transform(body_a).get_origin();
	CHECK(count_at(a, a_grown + Vector2(20, 0), found) == 1);
	CHECK(found == body_a);

	// Queries that read a shape through the server (get_shape): A's shape RID resolves on A's server, while B lives.
	PhysicsDirectSpaceState2D *a_state = a.server->space_get_direct_state(a.space);
	REQUIRE_OR_RETURN(a_state != nullptr, "A's space has no direct state.");
	PS2DT::ShapeParameters shape_query;
	shape_query.shape_rid = a_shape;
	shape_query.transform = Transform2D(real_t(0.0), a_grown);
	PS2DT::ShapeResult shape_results[4];
	CHECK(a_state->intersect_shape(shape_query, shape_results, 4) == 1);
	CHECK(shape_results[0].rid == body_a);
	// Cast away from A's body, which it starts in and so excludes: nothing stops it.
	shape_query.exclude.insert(body_a);
	shape_query.motion = Vector2(100, 0);
	real_t safe = real_t(0.0);
	real_t unsafe = real_t(0.0);
	CHECK(a_state->cast_motion(shape_query, safe, unsafe));
	CHECK(safe == doctest::Approx(1.0));

	// B, stepped now, keeps its own radius 10.
	b.step();
	const Vector2 b_after = b.get_transform(body_b).get_origin();
	CHECK(count_at(b, b_after + Vector2(20, 0), found) == 0);

	// The script singleton belongs to the oldest live Jolt 2D server (503f2ae56): A, unless the engine made an older one.
	Engine *engine = Engine::get_singleton();
	constexpr const char *SCRIPT_SINGLETON = "JoltPhysicsServer2D";
	REQUIRE_OR_RETURN(engine->has_singleton(SCRIPT_SINGLETON), "No Jolt Physics 2D script singleton is registered.");
	Object *const holder = engine->get_singleton_object(SCRIPT_SINGLETON);
	const bool a_holds = holder == a_jolt;
	CHECK(holder != b_jolt);

	SUBCASE("B destroyed first, then A steps and frees its objects") {
		owned_b.end();
		CHECK(engine->get_singleton_object(SCRIPT_SINGLETON) == holder);
		a.step(5);
		CHECK(a.get_transform(body_a).get_origin().y > a_grown.y);
	}
	SUBCASE("A destroyed first, then B steps and frees its objects") {
		owned_a.end();
		// Handed to B if A held it; an older server keeps it.
		CHECK(engine->get_singleton_object(SCRIPT_SINGLETON) == (a_holds ? b_jolt : holder));
		b.step(5);
		CHECK(b.get_transform(body_b).get_origin().y < b_after.y);
	}
}

} // namespace TestJolt2DLifecycle
