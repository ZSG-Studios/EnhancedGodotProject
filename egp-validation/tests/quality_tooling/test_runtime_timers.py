"""Portable source controls for the optional runtime timer provider."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
PROVIDER = WORLD / "runtime_timers.cpp"


class RuntimeTimersTests(unittest.TestCase):
    def check(self, path, signature, verify, *mutations):
        source = compact(path.read_text(encoding="utf-8"))
        if signature:
            source = body(source, signature)
        verify(source)
        for before, after in mutations:
            with self.subTest(file=path.name, mutation=before, replacement=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                altered = source.replace(needle, compact(after), 1)
                self.assertNotEqual(source, altered)
                with self.assertRaises(AssertionError):
                    verify(altered)

    def exact(self, path, signature, expected, *mutations):
        self.check(path, signature, lambda source: self.assertEqual(source, compact(expected)), *mutations)

    def test_bounded_attachment_checks_representability_and_uses_actual_pending_rows(self):
        self.exact(PROVIDER, "RuntimeTimers::attach(Standalone &session)",
                   "return attach_impl(session, std::nullopt);",
                   ("std::nullopt", "0"))
        self.exact(PROVIDER, "RuntimeTimers::attach_bounded(",
                   "return attach_impl(session, capacity);",
                   ("capacity", "std::nullopt"))
        limits = ("TimerQueue::Entry", "PendingTimer", "Batch", "TimerEvent", "TimerDelivery")
        expected = "return capacity" + "".join(f" && capacity <= std::vector<{name}>{{}}.max_size()" for name in limits)
        self.exact(PROVIDER, "bool RuntimeTimers::valid_capacity(", expected + ";",
                   ("return capacity &&", "return true &&"),
                   *((f" && capacity <= std::vector<{name}>{{}}.max_size()", "") for name in limits))

        def attach(source):
            require_order(source, "if (!runtime.running() || runtime.dispatch != WorldRuntime::DispatchState::Ready || "
                          "runtime.completion) { return std::nullopt; }",
                          "if (capacity && !valid_capacity(*capacity)) { return std::nullopt; }",
                          "auto owner = std::make_unique<Completion>(); owner->state->limit = capacity;",
                          "if (!owner->bind(*runtime.world(), *runtime.clock())) { return std::nullopt; }",
                          "RuntimeTimers result(*owner); runtime.completion = std::move(owner); return result;")

        self.check(PROVIDER, "RuntimeTimers::attach_impl(", attach,
                   ("if (capacity && !valid_capacity(*capacity)) { return std::nullopt; }", ""),
                   ("owner->state->limit = capacity;", ""),
                   ("owner->bind(*runtime.world(), *runtime.clock())", "owner->bind(*runtime.world(), alternate_clock)"))
        self.exact(WORLD / "timers.h", "std::size_t pending_count() const noexcept",
                   "return entries.size();", ("entries.size()", "0"))

    def test_checkpoint_pairs_one_clean_runtime_and_excludes_unread_delivery(self):
        self.exact(PROVIDER, "bool clean(", """
            return clock.valid() && !clock.paused() && clock.begun() == clock.completed() &&
                !clock.outstanding() && !clock.remainder();
        """, ("!clock.paused() && ", ""), ("!clock.outstanding() && ", ""), (" && !clock.remainder()", ""),
            ("clock.begun() == clock.completed()", "true"))

        self.exact(PROVIDER, "bool can_capture(", """
            return slot == owner && world == scene && clock == timer &&
                at_barrier() && clean(*clock) && due->empty();
        """, ("slot == owner && ", ""), ("world == scene && ", ""), ("clock == timer && ", ""),
            (" && due->empty()", ""))

        for parameter, clock, snapshot, runtime_alias in (
            ("const Standalone &session", "runtime.clock()", "capture_runtime_checkpoint(runtime)",
             "const auto &runtime = session.runtime;"),
            ("const RestoredRuntime &runtime", "&runtime.clock()", "runtime.capture()", ""),
        ):
            guard = f"state->can_capture(runtime.completion.get(), runtime.world(), {clock})"
            self.exact(PROVIDER, f"RuntimeTimers::capture({parameter})", f"""
                const auto state = view.lock();
                {runtime_alias}
                if (!state || !{guard}) {{ return std::nullopt; }}
                auto world = {snapshot};
                auto timers = state->queue->capture();
                if (!world || !timers || world->tick != timers->tick) {{ return std::nullopt; }}
                return TimerCheckpoint(std::move(*world), std::move(*timers));
            """, (guard, "true"), (" || world->tick != timers->tick", ""),
                ("state->queue->capture()", "foreign_queue.capture()"))

    def test_restore_validates_typed_tick_and_duration_before_transferring_clock(self):
        for entry, capacity in (("restore", "std::nullopt"), ("restore_bounded", "capacity")):
            self.exact(PROVIDER, f"RuntimeTimers::{entry}(", f"""
                return restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), {capacity});
            """, (f"std::move(policy), {capacity}", f"std::move(policy), {'0' if capacity == 'std::nullopt' else 'std::nullopt'}"),
                ("saved, clock, workers", "saved, alternate_clock, workers"))

        def verify(source):
            self.assertNotIn(compact("std::move(clock)"), source)
            require_order(source, """
                if (!clock || !clean(*clock) || saved.world().tick != saved.timers().tick ||
                    clock->completed() != saved.world().tick || clock->duration() != saved.timers().duration) {
                    return std::nullopt;
                }
            """, """
                if (capacity && (!valid_capacity(*capacity) || saved.timers().pending.size() > *capacity)) {
                    return std::nullopt;
                }
                auto owner = std::make_unique<Completion>(saved.timers());
                owner->state->limit = capacity;
                RuntimeTimers result(*owner);
                auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                    std::move(systems), std::move(policy), std::move(owner));
                if (!runtime) { return std::nullopt; }
                return TimedReceiver{ std::move(runtime), std::move(result) };
            """)
            self.assertIn(compact("} catch (...) { return std::nullopt; }"), source)

        self.check(PROVIDER, "RuntimeTimers::restore_impl(", verify,
                   (" || !clean(*clock)", ""),
                   (" || saved.world().tick != saved.timers().tick", ""),
                   ("clock->completed() != saved.world().tick || ", ""),
                   (" || clock->duration() != saved.timers().duration", ""),
                   ("saved.world(), clock, workers", "saved.world(), alternate_clock, workers"),
                   ("std::move(policy), std::move(owner)", "std::move(policy), nullptr"),
                   ("!valid_capacity(*capacity) || ", ""),
                   ("saved.timers().pending.size() > *capacity", "saved.timers().last_id > *capacity"),
                   ("pending.size() > *capacity", "pending.size() >= *capacity"),
                   ("owner->state->limit = capacity;", ""),
                   ("} catch (...) { return std::nullopt; }", "} catch (...) { throw; }"))

        def bind(source):
            require_order(source, """
                if (state->queue || !world.epoch() || !clean(clock)) { return false; }
                if (initial) {
                    if (initial->tick != clock.completed() || initial->duration != clock.duration()) { return false; }
                    state->queue = TimerQueue::restore(world, clock, *initial);
                    if (!state->queue || state->queue->capture() != initial) { return false; }
                    initial.reset();
                } else { state->queue = std::make_unique<TimerQueue>(world, clock); }
                state->slot = this; state->world = &world; state->clock = &clock;
                state->last = clock.completed(); return true;
            """)
        self.check(PROVIDER, "bool bind(", bind, (" || !world.epoch()", ""),
                   (" || initial->duration != clock.duration()", ""),
                   (" || state->queue->capture() != initial", ""))

        def transfer(source):
            self.assertEqual(source.count(compact("std::move(clock)")), 1)
            require_order(source, "if (!runtime->scene.restore(saved, clock->completed())) { return nullptr; }",
                          "runtime->completion = std::move(participant);",
                          "if (!runtime->completion->bind(runtime->scene.world(), *clock)) { return nullptr; }",
                          "} catch (...) { return nullptr; }",
                          "if (runtime->graph->status() != GraphStatus::Ready) { return nullptr; }",
                          "if (runtime->pool->started() != workers || runtime->pool->joined() != 0) { return nullptr; }",
                          "runtime->timer = std::move(clock); return runtime;")
        self.check(WORLD / "runtime_restore.cpp", "RestoredRuntime::create_impl(", transfer,
                   ("if (participant) {", "if (participant) { runtime->timer = std::move(clock);"),
                   ("if (!runtime->completion->bind(runtime->scene.world(), *clock)) { return nullptr; }",
                    "runtime->completion->bind(runtime->scene.world(), *clock);"),
                   ("} catch (...) { return nullptr; }", "} catch (...) {}"))

    def test_completed_tick_appends_all_events_and_final_drain_shares_only_values(self):
        self.exact(PROVIDER, "bool completed(", """
            if (state->world != &world || state->clock != &clock || !tick || tick - 1 != state->last ||
                clock.begun() != tick || clock.completed() != tick) { return false; }
            auto &due = *state->due;
            const auto ceiling = state->limit.value_or(due.max_size());
            if (!state->limit || state->queue->pending_count()) {
                if (due.size() >= ceiling) { return false; }
                if (due.size() == due.capacity()) {
                    const auto growth = due.size() / 2 + 1;
                    due.reserve(growth > ceiling - due.size() ? ceiling : due.size() + growth);
                }
            }
            auto events = state->queue->poll();
            if (!events) { return false; }
            if (!events->empty()) {
                if (state->limit) { state->unread += events->size(); }
                due.push_back({ tick, std::move(*events) });
            }
            state->last = tick;
            return true;
        """, (" || tick - 1 != state->last", ""), (" || clock.completed() != tick", ""),
            ("due.reserve(growth > ceiling - due.size() ? ceiling : due.size() + growth);", ""),
            ("state->limit.value_or(due.max_size())", "due.max_size()"),
            ("if (!state->limit || state->queue->pending_count())", "if (true)"),
            ("state->unread += events->size();", "++state->unread;"),
            ("state->unread += events->size();", ""),
            ("if (!events) { return false; }", "if (!events) { return true; }"),
            ("if (!events->empty()) {", "due.clear(); if (!events->empty()) {"),
            ("due.push_back({ tick, std::move(*events) });", "due.push_back({ tick, { events->front() } });"))

        def identity(source):
            require_order(source, """struct RuntimeTimers::Batch {
                FixedStep::Count tick; std::vector<TimerEvent> events;
            };""", """RuntimeTimers::RuntimeTimers(const Completion &owner) :
                view(owner.state), deliveries(owner.state->due) {}""")
        self.check(PROVIDER, None, identity, ("deliveries(owner.state->due)", "deliveries(clone(owner.state->due))"),
                   ("std::vector<TimerEvent> events;", "std::vector<const TimerEvent *> events;"))
        self.exact(WORLD / "runtime_timers.h", "struct TimerDelivery",
                   "FixedStep::Count tick; TimerEvent event; bool operator==(const TimerDelivery &) const = default;",
                   ("TimerEvent event;", "const TimerEvent *event;"))

        def weak(source):
            require_order(source, "std::weak_ptr<State> view;", "std::shared_ptr<std::vector<Batch>> deliveries;")
        self.check(WORLD / "runtime_timers.h", "}; class RuntimeTimers", weak,
                   ("std::weak_ptr<State> view;", "std::shared_ptr<State> view;"),
                   ("std::shared_ptr<std::vector<Batch>> deliveries;", "std::vector<Batch> deliveries;"))

        self.exact(PROVIDER, "RuntimeTimers::take_due()", """
            const auto state = view.lock();
            if (!deliveries || (state ? !state->at_barrier() : deliveries->empty())) { return std::nullopt; }
            std::vector<TimerDelivery> result;
            for (const auto &batch : *deliveries) {
                for (const auto &event : batch.events) { result.push_back({ batch.tick, event }); }
            }
            deliveries->clear();
            if (state) { state->unread = 0; }
            return result;
        """, ("state ? !state->at_barrier() : deliveries->empty()", "!state || !state->at_barrier()"),
            (" : deliveries->empty()", " : false"), ("batch.tick, event", "state->last, event"),
            ("deliveries->clear();", ""), ("std::vector<TimerDelivery> result;",
                                           "deliveries->clear(); std::vector<TimerDelivery> result;"),
            ("if (state) { state->unread = 0; }", ""),
            ("deliveries->clear(); if (state) { state->unread = 0; }",
             "if (state) { state->unread = 0; } deliveries->clear();"))

    def test_cancellation_and_delivery_obey_bound_epoch_and_live_handles(self):
        self.exact(PROVIDER, "bool at_barrier()", """
            return queue && clock->begun() == last && clock->completed() == last;
        """, (" && clock->completed() == last", ""))
        self.exact(PROVIDER, "RuntimeTimers::schedule(", """
            const auto state = view.lock();
            if (!state || !state->at_barrier()) { return 0; }
            if (state->limit && (state->unread >= *state->limit ||
                    state->queue->pending_count() >= *state->limit - state->unread)) { return 0; }
            return state->queue->schedule(owner, target, version, cause, delay_ticks);
        """, (" || !state->at_barrier()", ""),
            ("state->unread >= *state->limit ||", ""),
            ("pending_count() >= *state->limit - state->unread", "pending_count() > *state->limit - state->unread"),
            ("*state->limit - state->unread", "*state->limit"),
            ("return 0; } return state->queue->schedule", "} return state->queue->schedule"),
            ("schedule(owner, target, version, cause, delay_ticks)", "schedule(owner, owner, version, cause, delay_ticks)"))
        self.exact(PROVIDER, "RuntimeTimers::cancel(", """
            const auto state = view.lock();
            return state && state->at_barrier() && state->queue->cancel(id);
        """, ("state->at_barrier() && ", ""),
            ("state->queue->cancel(id)", "state->queue->cancel_owner(id)"),
            ("return state &&", "if (state) { state->due->clear(); state->unread = 0; } return state &&"))
        self.exact(PROVIDER, "RuntimeTimers::cancel_owner(", """
            const auto state = view.lock();
            return state && state->at_barrier() ? state->queue->cancel_owner(owner) : 0;
        """, ("state && state->at_barrier()", "state"),
            ("return state &&", "if (state) { state->unread = 0; } return state &&"))

        queue = WORLD / "timers.cpp"
        self.exact(queue, "bool TimerQueue::at_boundary()", """
            return epoch && world.epoch() == epoch && clock.valid() &&
                clock.begun() == clock.completed() && clock.completed() >= tick;
        """, ("world.epoch() == epoch && ", ""))
        self.exact(queue, "bool TimerQueue::live(", """
            return world.alive(entry.owner) && world.alive(entry.target);
        """, (" && world.alive(entry.target)", ""), ("world.alive(entry.owner) && ", ""))
        self.exact(queue, "bool TimerQueue::cancel(", """
            return at_boundary() && std::erase_if(entries, [id](const Entry &item) {
                return item.timer.event.id == id;
            }) != 0;
        """, ("at_boundary() && ", ""), ("item.timer.event.id == id", "false"))
        self.exact(queue, "std::size_t TimerQueue::cancel_owner(", """
            if (!at_boundary()) { return 0; }
            return std::erase_if(entries, [owner](const Entry &item) { return item.timer.event.owner == owner; });
        """, ("if (!at_boundary()) { return 0; }", ""),
            ("item.timer.event.owner == owner", "item.timer.event.target == owner"))
        self.exact(queue, "TimerId TimerQueue::schedule(", """
            if (!at_boundary() || tick != clock.completed() || last_id == max_count ||
                    !delay_ticks || delay_ticks > max_count / clock.duration()) { return 0; }
            if (!insert({ { last_id + 1, owner, target, version, cause }, delay_ticks * clock.duration() })) {
                return 0;
            }
            return ++last_id;
        """, ("return 0; } return ++last_id;", "return ++last_id; } return ++last_id;"),
            ("last_id + 1", "++last_id"))

        def poll(source):
            require_order(source, "if (!at_boundary()) { return std::nullopt; }",
                          "if (live(entry)) { due.push_back(entry.timer.event); }",
                          "std::erase_if(entries, [&](const Entry &entry) { return entry.timer.remaining <= elapsed || !live(entry); });",
                          "entry.timer.remaining -= elapsed;", "tick = clock.completed(); return due;")
        self.check(queue, "TimerQueue::poll()", poll, ("if (live(entry))", "if (true)"),
                   (" || !live(entry)", ""), ("entry.timer.remaining <= elapsed", "entry.timer.remaining < elapsed"))

        for file, signature, epoch, world in (
            ("world_runtime.cpp", "WorldRuntime::advance(", "scene->epoch()", "*scene"),
            ("runtime_restore.cpp", "RestoredRuntime::advance(", "scene.world().epoch()", "scene.world()"),
        ):
            gate = f"(completion && {epoch} != epoch)"
            def verify(source):
                require_order(source, f"const auto epoch = completion ? {epoch} : 0;",
                              "while (const auto tick = timer->begin_tick()) {",
                              f"if (!graph->run({world}, *pool) || {gate}) {{",
                              "if (!timer->complete_tick(tick)) {", f"completion->completed({world}, *timer, tick)")
            self.check(WORLD / file, signature, verify, (f" || {gate}", ""),
                       (gate, f"({epoch} != epoch)"))


if __name__ == "__main__":
    unittest.main()
