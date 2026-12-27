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

        opt_in = "runtime.timer->require_clean_terminal = true;"

        def attach(source):
            self.assertEqual(source.count("runtime.completion"), 2)
            self.assertEqual(source.count("require_clean_terminal"), 1)
            require_order(source, "if (!runtime.running() || runtime.dispatch != WorldRuntime::DispatchState::Ready || "
                          "runtime.completion) { return std::nullopt; }",
                          "if (capacity && !valid_capacity(*capacity)) { return std::nullopt; }",
                          "auto owner = std::make_unique<Completion>(); owner->state->limit = capacity;",
                          "if (!owner->bind(*runtime.world(), *runtime.clock())) { return std::nullopt; }",
                          "RuntimeTimers result(*owner); runtime.completion = std::move(owner); "
                          f"{opt_in} return result;")

        self.check(PROVIDER, "RuntimeTimers::attach_impl(", attach,
                   ("if (capacity && !valid_capacity(*capacity)) { return std::nullopt; }", ""),
                   (" || runtime.completion", ""),
                   ("auto owner = std::make_unique<Completion>();",
                    "runtime.completion.reset(); auto owner = std::make_unique<Completion>();"),
                   ("owner->state->limit = capacity;", ""),
                   ("owner->bind(*runtime.world(), *runtime.clock())", "owner->bind(*runtime.world(), alternate_clock)"),
                   (opt_in, ""),
                   ("runtime.completion = std::move(owner); " + opt_in,
                    opt_in + " runtime.completion = std::move(owner);"),
                   ("if (!owner->bind", opt_in + " if (!owner->bind"))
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
                return TimerCheckpoint(std::move(*world), std::move(*timers), state->changes);
            """, (guard, "true"), (" || world->tick != timers->tick", ""),
                ("state->queue->capture()", "foreign_queue.capture()"),
                ("std::move(*timers), state->changes", "std::move(*timers), {}"))

    def test_restore_validates_typed_tick_and_duration_before_transferring_clock(self):
        for entry, capacity in (("restore", "std::nullopt"), ("restore_bounded", "capacity")):
            self.exact(PROVIDER, f"RuntimeTimers::{entry}(", f"""
                return restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), {capacity});
            """, (f"std::move(policy), {capacity}", f"std::move(policy), {'0' if capacity == 'std::nullopt' else 'std::nullopt'}"),
                ("saved, clock, workers", "saved, alternate_clock, workers"))

        self.exact(PROVIDER, "RuntimeTimers::restore_bounded_with_history(", """
            return restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy),
                capacity, max_changes);
        """, ("capacity, max_changes", "max_changes, capacity"),
            ("capacity, max_changes", "capacity, std::nullopt"))

        opt_in = "runtime->timer->require_clean_terminal = true;"

        def verify(source):
            self.assertEqual(source.count("require_clean_terminal"), 1)
            self.assertNotIn(compact("std::move(clock)"), source)
            self.assertNotIn(compact("clock->elapsed_room"), source)
            require_order(source, """
                if (!clock || !clean(*clock) || saved.world().tick != saved.timers().tick ||
                    clock->completed() != saved.world().tick || clock->duration() != saved.timers().duration) {
                    return std::nullopt;
                }
            """, """
                if (capacity && (!valid_capacity(*capacity) || saved.timers().pending.size() > *capacity)) {
                    return std::nullopt;
                }
                const auto &changes = saved.image->changes;
                if (max_changes && (*max_changes > changes.max_size() || changes.size() > *max_changes)) {
                    return std::nullopt;
                }
                std::optional<Count> room;
                if (!changes.empty()) {
                    const auto now = step_history_time(saved.timers(), changes);
                    if (!now) { return std::nullopt; }
                    room = maximum - *now;
                    for (const auto &row : saved.timers().pending) {
                        if (!reachable(row.remaining, clock->duration(), *room / clock->duration())) {
                            return std::nullopt;
                        }
                    }
                }
                auto owner = std::make_unique<Completion>(saved.timers());
                owner->state->changes = changes;
                owner->state->limit = capacity;
                owner->state->max_changes = max_changes;
                RuntimeTimers result(*owner);
                auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                    std::move(systems), std::move(policy), std::move(owner));
                if (!runtime) { return std::nullopt; }
                runtime->timer->elapsed_room = room;
                runtime->timer->require_clean_terminal = true;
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
                   ("if (!changes.empty())", "if (true)"),
                   ("if (!now) { return std::nullopt; }", ""),
                   ("*room / clock->duration()", "maximum"),
                   ("owner->state->changes = changes;", ""),
                   ("*max_changes > changes.max_size() || ", ""),
                   ("changes.size() > *max_changes", "changes.size() >= *max_changes"),
                   ("const auto &changes = saved.image->changes;",
                    "const auto changes = saved.image->changes;"),
                   ("const auto &changes = saved.image->changes; if (max_changes",
                    "auto copy = saved.image->changes; const auto &changes = saved.image->changes; if (max_changes"),
                   ("owner->state->max_changes = max_changes;", ""),
                   ("""owner->state->max_changes = max_changes;
                       RuntimeTimers result(*owner);
                       auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                           std::move(systems), std::move(policy), std::move(owner));
                       if (!runtime) { return std::nullopt; }""",
                    """auto *participant = owner.get();
                       RuntimeTimers result(*owner);
                       auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                           std::move(systems), std::move(policy), std::move(owner));
                       if (!runtime) { return std::nullopt; }
                       participant->state->max_changes = max_changes;"""),
                   ("runtime->timer->elapsed_room = room;", ""),
                   (opt_in, ""),
                   ("if (!runtime) { return std::nullopt; }", opt_in + " if (!runtime) { return std::nullopt; }"),
                   ("RuntimeTimers result(*owner);", "clock->require_clean_terminal = true; RuntimeTimers result(*owner);"),
                   ("RuntimeTimers result(*owner);", "clock->elapsed_room = room; RuntimeTimers result(*owner);"),
                   ("} catch (...) { return std::nullopt; }", "} catch (...) { throw; }"))

        def bind(source):
            self.assertNotIn("require_clean_terminal", source)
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
                   (" || state->queue->capture() != initial", ""),
                   ("if (initial) {", "clock.require_clean_terminal = true; if (initial) {"))

        def transfer(source):
            self.assertNotIn("require_clean_terminal", source)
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
                   ("if (participant) {", "if (participant) { clock->require_clean_terminal = true;"),
                   ("if (!runtime->completion->bind(runtime->scene.world(), *clock)) { return nullptr; }",
                    "runtime->completion->bind(runtime->scene.world(), *clock);"),
                   ("} catch (...) { return nullptr; }", "} catch (...) {}"))

    def test_rate_change_preflights_both_live_owners_before_nonthrowing_publication(self):
        for signature, dispatch, alias in (
            ("Standalone &session", "WorldRuntime", "auto &runtime = session.runtime;"),
            ("RestoredRuntime &runtime", "RestoredRuntime", ""),
        ):
            self.exact(PROVIDER, f"RuntimeTimers::change_step({signature}, Count next)", f"""
                {alias}
                using Dispatch = {dispatch}::DispatchState;
                return runtime.running() && (runtime.dispatch == Dispatch::Ready || runtime.dispatch == Dispatch::Started) &&
                    !runtime.physics && !runtime.behavior &&
                    change_step_impl(runtime.completion.get(), runtime.world(), *runtime.timer, next);
            """, ("runtime.running() && ", ""), (" || runtime.dispatch == Dispatch::Started", ""),
                ("!runtime.physics && ", ""), ("!runtime.behavior && ", ""),
                ("runtime.world(), *runtime.timer", "runtime.world(), foreign_clock"))

        self.exact(PROVIDER, "bool reachable(", """
            return remaining && 1 + (remaining - 1) / duration <= steps;
        """, ("1 + (remaining - 1) / duration", "remaining / duration"),
            ("<= steps", "< steps"))
        self.exact(PROVIDER, "RuntimeTimers::change_step_impl(", """
            const auto state = view.lock();
            if (!state || !next || next == clock.duration() || !state->can_capture(slot, world, &clock)) {
                return false;
            }
            if (state->max_changes && state->changes.size() >= *state->max_changes) { return false; }
            const auto &queue = *state->queue;
            const Count tick = clock.completed();
            if (!queue.at_boundary() || queue.tick != tick || tick == maximum) { return false; }
            if (!clock.elapsed_room && tick > maximum / clock.duration()) { return false; }
            const Count now = clock.elapsed_room ? maximum - *clock.elapsed_room : tick * clock.duration();
            const Count steps = (maximum - now) / next;
            if (!steps) { return false; }
            for (const auto &entry : queue.entries) {
                if (!queue.live(entry) || !reachable(entry.timer.remaining, next, steps) ||
                    !reachable(entry.timer.remaining, next, maximum - tick)) { return false; }
            }
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            try {
#endif
                state->changes.push_back({ tick, now, clock.duration(), next });
#if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            } catch (...) { return false; }
#endif
            clock.elapsed_room = maximum - now;
            clock.step = next;
            return true;
        """, (" || !next || next == clock.duration()", ""),
            (" || !state->can_capture(slot, world, &clock)", ""),
            ("state->changes.size() >= *state->max_changes", "state->changes.size() > *state->max_changes"),
            ("state->changes.size() >= *state->max_changes", "state->queue->pending_count() >= *state->max_changes"),
            ("if (state->max_changes && state->changes.size() >= *state->max_changes) { return false; }", ""),
            (" || queue.tick != tick || tick == maximum", ""),
            ("if (!clock.elapsed_room && tick > maximum / clock.duration()) { return false; }", ""),
            ("clock.elapsed_room ? maximum - *clock.elapsed_room : tick * clock.duration()", "tick * clock.duration()"),
            ("if (!steps) { return false; }", ""),
            ("!queue.live(entry) || ", ""),
            ("!reachable(entry.timer.remaining, next, steps)", "false"),
            ("!reachable(entry.timer.remaining, next, maximum - tick)", "false"),
            ("state->changes.push_back({ tick, now, clock.duration(), next });",
             "clock.step = next; state->changes.push_back({ tick, now, clock.duration(), next });"),
            ("} catch (...) { return false; }", "} catch (...) {}"),
            ("clock.elapsed_room = maximum - now;", ""))

    def test_elapsed_admission_refuses_before_mutating_debt_or_room(self):
        terminal = """if (require_clean_terminal && next_partial && room - whole == static_cast<Count>(carry)) {
            return false;
        }"""
        self.exact(WORLD / "fixed_step.cpp", "bool FixedStep::advance(", """
            if (!valid() || begun_count != completed_count) { return false; }
            if (paused_flag) { return true; }
            const Count whole = elapsed / step;
            const Count fraction = elapsed % step;
            const Count until_next = step - partial;
            const bool carry = fraction >= until_next;
            const Count room = (std::numeric_limits<Count>::max)() - scheduled_count;
            if (whole > room || (whole == room && carry)) { return false; }
            const Count next_partial = carry ? fraction - until_next : partial + fraction;
        """ + terminal + """
            if (elapsed_room) {
                if (elapsed > *elapsed_room) { return false; }
                const Count remaining = *elapsed_room - elapsed;
                if (next_partial && remaining < step - next_partial) { return false; }
                *elapsed_room = remaining;
            }
            partial = next_partial;
            scheduled_count += whole + (carry ? 1 : 0);
            budget = limit;
            return true;
        """, ("if (paused_flag) { return true; }", ""),
            ("whole > room || (whole == room && carry)", "whole > room"),
            (terminal, ""),
            ("require_clean_terminal && ", ""),
            (" && next_partial", ""),
            ("room - whole == static_cast<Count>(carry)", "room == whole"),
            (terminal, "partial = next_partial; " + terminal),
            ("elapsed > *elapsed_room", "elapsed >= *elapsed_room"),
            ("const Count remaining = *elapsed_room - elapsed;", "const Count remaining = *elapsed_room - whole * step;"),
            ("if (elapsed_room) {", "budget = limit; if (elapsed_room) {"),
            ("if (elapsed > *elapsed_room) { return false; } const Count remaining = *elapsed_room - elapsed;",
             "const Count remaining = *elapsed_room - elapsed; *elapsed_room = remaining;"),
            ("remaining < step - next_partial", "remaining <= step - next_partial"),
            ("step - next_partial", "step - partial"),
            ("if (next_partial && remaining < step - next_partial) { return false; }", ""),
            ("if (next_partial && remaining < step - next_partial) { return false; } *elapsed_room = remaining;",
             "*elapsed_room = remaining; if (next_partial && remaining < step - next_partial) { return false; }"),
            ("if (elapsed_room) {", "partial = next_partial; if (elapsed_room) {"))

        def layout(source):
            public, private = source.split("private:", 1)
            self.assertNotRegex(public, r"RuntimeTimers|elapsed_room|require_clean_terminal")
            self.assertNotRegex(private, r"public:|protected:")
            require_order(private, "friend class RuntimeTimers;", "std::optional<Count> elapsed_room;",
                          "Count step;", "bool require_clean_terminal = false;")
        self.check(WORLD / "fixed_step.h", "class FixedStep", layout,
                   ("friend class RuntimeTimers;", ""),
                   ("bool require_clean_terminal = false;", "bool require_clean_terminal = true;"),
                   ("bool require_clean_terminal = false;", "public: bool require_clean_terminal = false;"),
                   ("std::optional<Count> elapsed_room;", "std::optional<Count> elapsed_room = 0;"),
                   ("std::optional<Count> elapsed_room;", "public: std::optional<Count> elapsed_room;"))

    def test_switch_requires_the_same_completed_barrier_before_consuming_delivery(self):
        for receiver, alias, dispatch, sources in (
            ("Standalone &session", "auto &runtime = session.runtime;", "WorldRuntime",
             "*runtime.world(), *runtime.clock(), *runtime.registry(), *runtime.store"),
            ("RestoredRuntime &runtime", "", "RestoredRuntime",
             "runtime.scene.world(), runtime.clock(), runtime.scene.types(), runtime.scene.components()"),
        ):
            self.exact(PROVIDER, f"RuntimeTimers::consume_switch({receiver},", f"""
                {alias}
                if (!runtime.running() || runtime.dispatch != {dispatch}::DispatchState::Started) {{
                    return SwitchResult::Rejected;
                }}
                return consume_switch_impl(runtime.completion.get(), {sources}, request);
            """, ("!runtime.running() || ", ""),
                ("DispatchState::Started", "DispatchState::Ready"),
                ("runtime.completion.get()", "nullptr"))

        self.exact(PROVIDER, "bool at_barrier() const", """
            return queue && clock->begun() == last && clock->completed() == last;
        """, ("clock->begun() == last && ", ""), (" && clock->completed() == last", ""))

        self.exact(PROVIDER, "RuntimeTimers::consume_switch_impl(", """
            const auto state = view.lock();
            if (!state || !slot || state->slot != slot || state->world != &world || state->clock != &clock ||
                    state->due != deliveries || !state->at_barrier() || !clean(clock) ||
                    !state->queue->at_boundary() || state->queue->tick != state->last) {
                return SwitchResult::Rejected;
            }
            if (state->due->size() != 1 || state->unread != (state->limit ? 1u : 0u)) {
                return SwitchResult::Rejected;
            }
            const auto &batch = state->due->front();
            if (!batch.tick || batch.tick != state->last || batch.tick != request.expected.tick ||
                    batch.events.size() != 1 || batch.events.front() != request.expected.event) {
                return SwitchResult::Rejected;
            }
            const auto &event = batch.events.front();
            if (!world.alive(request.owner) || world.find(event.owner) != request.owner ||
                    !world.alive(request.target) || world.find(event.target) != request.target) {
                return SwitchResult::Rejected;
            }
            const auto id = request.type.id;
            const auto *type = types.find(id);
            const ComponentValue value{ request.scalar };
            if (!types.frozen() || !type || *type != request.type || type->kind != ValueKind::StableId ||
                    !store.accepts(id, value) || store.find(request.target, id) != value ||
                    store.activation(request.target, id) != request.before) {
                return SwitchResult::Rejected;
            }
            const auto result = store.set_enabled(request.target, id, request.enabled);
            if (result != SwitchResult::Rejected) {
                state->due->clear();
                state->unread = 0;
            }
            return result;
        """, *((guard, "") for guard in (
            " || !slot", " || state->slot != slot", " || state->world != &world", " || state->clock != &clock",
            " || state->due != deliveries", " || !state->at_barrier()", " || !clean(clock)",
            " || !state->queue->at_boundary()", " || state->queue->tick != state->last",
            " || state->unread != (state->limit ? 1u : 0u)", " || batch.tick != request.expected.tick",
            " || batch.events.front() != request.expected.event", " || world.find(event.owner) != request.owner",
            " || world.find(event.target) != request.target", " || *type != request.type",
            " || store.find(request.target, id) != value", " || store.activation(request.target, id) != request.before",
        )), ("state->due->size() != 1", "state->due->empty()"),
            ("result != SwitchResult::Rejected", "result == SwitchResult::Changed"),
            ("state->due->clear();", "take_due();"),
            ("state->unread = 0;", ""),
            ("const auto &batch = state->due->front();",
             "state->unread = 0; const auto &batch = state->due->front();"))

    def test_exact_elapsed_history_is_shared_with_standalone_timeline_restore(self):
        self.exact(WORLD / "step_timeline.h", "step_history_time(", """
            using Count = FixedStep::Count;
            constexpr Count maximum = (std::numeric_limits<Count>::max)();
            Count tick = 0;
            Count elapsed = 0;
            Count duration = changes.empty() ? timers.duration : changes.front().before;
            for (const StepChange &change : changes) {
                if (!duration || duration != change.before || !change.after || change.after == duration ||
                    change.tick < tick || change.tick - tick > (maximum - elapsed) / duration) { return std::nullopt; }
                elapsed += (change.tick - tick) * duration;
                if (change.simulated != elapsed) { return std::nullopt; }
                tick = change.tick;
                duration = change.after;
            }
            if (!duration || duration != timers.duration || timers.tick < tick ||
                timers.tick - tick > (maximum - elapsed) / duration) { return std::nullopt; }
            return elapsed + (timers.tick - tick) * duration;
        """, ("change.tick < tick", "change.tick <= tick"),
            ("duration != change.before || ", ""),
            (" || change.tick - tick > (maximum - elapsed) / duration", ""),
            ("if (change.simulated != elapsed) { return std::nullopt; }", ""),
            (" || duration != timers.duration", ""),
            (" || timers.tick - tick > (maximum - elapsed) / duration", ""),
            ("elapsed + (timers.tick - tick) * duration", "timers.tick * duration"))

        def restore_timeline(source):
            require_order(source, "if (step_history_time(saved.timers, saved.changes) != saved.simulated) { return nullptr; }",
                          """for (const auto &item : saved.timers.pending) {
                              if (!reachable(saved.simulated, saved.timers.duration, item.remaining)) { return nullptr; }
                          }""",
                          "FixedStep::from_completed(saved.timers.duration, max_ticks_per_batch, saved.timers.tick)",
                          "result->timers = TimerQueue::restore(source, *result->step, saved.timers);",
                          "if (!result->timers) { return nullptr; }",
                          "result->history = saved.changes;", "if (saved.paused) { result->pause(); }", "return result;")
        self.check(WORLD / "step_timeline.cpp", "StepTimeline::restore(", restore_timeline,
                   ("step_history_time(saved.timers, saved.changes) != saved.simulated", "false"),
                   ("!reachable(saved.simulated, saved.timers.duration, item.remaining)", "false"),
                   ("result->history = saved.changes;", ""),
                   ("if (saved.paused) { result->pause(); }", ""))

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
            ("auto events = state->queue->poll();", "state->queue->poll(); auto events = state->queue->poll();"),
            ("if (!events) { return false; }", "state->last = tick; if (!events) { return false; }"),
            ("state->world != &world || ", ""),
            ("state->clock != &clock || ", ""),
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
            if (!state->changes.empty()) {
                const auto &anchor = state->changes.back();
                const Count horizon = (maximum - anchor.simulated) / anchor.after;
                const Count used = state->last - anchor.tick;
                if (used > horizon || delay_ticks > horizon - used) { return 0; }
            }
            return state->queue->schedule(owner, target, version, cause, delay_ticks);
        """, (" || !state->at_barrier()", ""),
            ("state->unread >= *state->limit ||", ""),
            ("pending_count() >= *state->limit - state->unread", "pending_count() > *state->limit - state->unread"),
            ("*state->limit - state->unread", "*state->limit"),
            ("return 0; } if (!state->changes.empty())", "} if (!state->changes.empty())"),
            ("used > horizon || ", ""),
            ("delay_ticks > horizon - used", "delay_ticks > horizon"),
            ("(maximum - anchor.simulated) / anchor.after", "maximum / anchor.after"),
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
            ("world_runtime.cpp", "WorldRuntime::advance_impl(", "scene->epoch()", "*scene"),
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


    def test_observed_advance_preserves_one_completion_before_each_observation(self):
        runtime = WORLD / "world_runtime.cpp"
        shell = WORLD / "standalone.h"
        self.exact(shell, "bool advance(", "return runtime.advance(elapsed);",
                   ("runtime.advance(elapsed)", "true"))
        self.exact(shell, "bool advance_observed(", "return runtime.advance_observed(elapsed, sink);",
                   ("runtime.advance_observed(elapsed, sink)", "runtime.advance(elapsed)"))
        self.exact(runtime, "WorldRuntime::advance(", "return advance_impl(elapsed, nullptr);",
                   ("return advance_impl", "completion.reset(); return advance_impl"))
        self.exact(runtime, "WorldRuntime::advance_observed(", "return advance_impl(elapsed, &sink);",
                   ("&sink", "nullptr"),
                   ("return advance_impl", "completion.reset(); return advance_impl"),
                   ("return advance_impl", "advance(elapsed); return advance_impl"))

        def callback(owner, call):
            return f"""
                if ({owner}) {{
                    dispatch = DispatchState::Callback;
                    if (!{call} || dispatch == DispatchState::StopRequested) {{
                        services.stop();
                        return false;
                    }}
                    dispatch = DispatchState::Started;
                }}
            """

        physics = callback("physics", "physics->commit(*scene, tick)")
        behavior = callback("behavior", "behavior->tick()")
        complete = "if (!timer->complete_tick(tick)) { stop(); return false; }"
        delivery = callback("completion", "completion->completed(*scene, *timer, tick)")
        observation = callback("sink", "sink->observe(*scene, *timer, tick)")
        expected = """
            if (!running() || (dispatch != DispatchState::Ready && dispatch != DispatchState::Started)) {
                return false;
            }
            dispatch = DispatchState::Started;
            if (!timer->advance(elapsed)) { return false; }
            #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            try {
            #endif
                const auto epoch = completion ? scene->epoch() : 0;
                while (const auto tick = timer->begin_tick()) {
                    if (!graph->run(*scene, *pool) || (completion && scene->epoch() != epoch)) {
                        stop();
                        return false;
                    }
                    store->prune_stale();
                    if (tags) { tags->store().prune_stale(); }
        """ + physics + behavior + complete + delivery + observation + """
                }
            #if defined(__cpp_exceptions) || defined(_CPPUNWIND)
            } catch (...) { services.stop(); return false; }
            #endif
            return true;
        """
        self.exact(runtime, "WorldRuntime::advance_impl(", expected,
                   ("completion ? scene->epoch() : 0", "sink ? scene->epoch() : 0"),
                   ("scene->epoch() != epoch", "scene->epoch() != scene->epoch()"),
                   ("stop(); return false; } store->prune_stale();", "stop(); } store->prune_stale();"),
                   ("dispatch != DispatchState::Started", "dispatch != DispatchState::Callback"),
                   (physics + behavior, behavior + physics),
                   (complete, "timer->complete_tick(tick);"),
                   (complete + delivery, delivery + complete),
                   (delivery, "completion.reset();" + delivery),
                   (delivery, delivery + delivery),
                   (delivery, delivery.replace("return false;", "return true;")),
                   (delivery, compact(delivery).replace("services.stop();returnfalse;", "")),
                   (delivery, delivery.replace(" || dispatch == DispatchState::StopRequested", "")),
                   (delivery + observation, observation + delivery),
                   (observation, observation + observation),
                   (observation, observation.replace("if (sink)", "if (sink && completion)")),
                   (observation, observation.replace("DispatchState::Callback", "DispatchState::Started")),
                   (observation, observation.replace(" || dispatch == DispatchState::StopRequested", "")),
                   ("sink->observe(*scene, *timer, tick)", "sink->observe(*scene, *timer, tick - 1)"),
                   ("catch (...) { services.stop(); return false; }", "catch (...) { return true; }"))


if __name__ == "__main__":
    unittest.main()
