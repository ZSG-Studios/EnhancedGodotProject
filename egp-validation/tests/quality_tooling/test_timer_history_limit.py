"""Portable source controls for the RuntimeTimers owner history policy."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
ATTACH = "std::optional<RuntimeTimers> RuntimeTimers::attach_impl("
RESTORE = "std::optional<TimedReceiver> RuntimeTimers::restore_impl("
CHANGE = "bool RuntimeTimers::change_step_impl("


class TimerHistoryLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = compact((WORLD / "runtime_timers.h").read_text(encoding="utf-8"))
        cls.provider = compact((WORLD / "runtime_timers.cpp").read_text(encoding="utf-8"))

    def check_mutations(self, source, verify, *mutations):
        verify(source)
        for original, replacement in mutations:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                mutant = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(mutant, source)
                with self.assertRaises(AssertionError):
                    verify(mutant)

    def test_history_factory_signatures_do_not_change_legacy_defaults_or_checkpoint(self):
        def verify_header(source):
            require_order(
                source,
                """static std::optional<RuntimeTimers> attach_bounded_with_history(Standalone &session,
                        std::size_t capacity, std::size_t max_changes);""",
                """static std::optional<TimedReceiver> restore_bounded_with_history(TypeRegistry &registry,
                        const TimerCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
                        std::vector<TickSystem> systems, std::size_t capacity, std::size_t max_changes,
                        std::optional<TagPolicy> policy = std::nullopt);""",
                """static std::optional<RuntimeTimers> attach_impl(Standalone &session, std::optional<std::size_t> capacity,
                        std::optional<std::size_t> max_changes = std::nullopt);""",
                """static std::optional<TimedReceiver> restore_impl(TypeRegistry &registry,
                        const TimerCheckpoint &saved, std::unique_ptr<FixedStep> &clock, std::size_t workers,
                        std::vector<TickSystem> systems, std::optional<TagPolicy> policy, std::optional<std::size_t> capacity,
                        std::optional<std::size_t> max_changes = std::nullopt);""",
            )
            checkpoint = body(source, "class TimerCheckpoint")
            self.assertNotIn("max_changes", checkpoint)
            self.assertEqual(body(checkpoint, "struct Image"),
                             compact("WorldCheckpoint world; TimerSnapshot timers; std::vector<StepChange> changes;"))
            self.assertIn(compact("std::shared_ptr<const Image> image;"), checkpoint)

        self.check_mutations(
            self.header, verify_header,
            ("std::optional<std::size_t> max_changes = std::nullopt); static std::optional<TimedReceiver> restore_impl(",
             "std::optional<std::size_t> max_changes = 0); static std::optional<TimedReceiver> restore_impl("),
            ("std::optional<std::size_t> max_changes = std::nullopt); explicit RuntimeTimers(",
             "std::optional<std::size_t> max_changes = 0); explicit RuntimeTimers("),
            ("std::vector<StepChange> changes;", "std::vector<StepChange> changes; std::optional<std::size_t> max_changes;"),
            ("std::shared_ptr<const Image> image;", "std::shared_ptr<Image> image;"),
        )

        def verify_factories(source):
            returns = {
                "RuntimeTimers::attach(": "attach_impl(session, std::nullopt)",
                "RuntimeTimers::attach_bounded(": "attach_impl(session, capacity)",
                "RuntimeTimers::attach_bounded_with_history(": "attach_impl(session, capacity, max_changes)",
                "RuntimeTimers::restore(": (
                    "restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), std::nullopt)"
                ),
                "RuntimeTimers::restore_bounded(": (
                    "restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), capacity)"
                ),
                "RuntimeTimers::restore_bounded_with_history(": (
                    "restore_impl(registry, saved, clock, workers, std::move(systems), std::move(policy), capacity, max_changes)"
                ),
            }
            for signature, expression in returns.items():
                self.assertEqual(body(source, signature), compact(f"return {expression};"))

        self.check_mutations(
            self.provider, verify_factories,
            ("return attach_impl(session, capacity, max_changes);", "return attach_impl(session, capacity);"),
            ("return attach_impl(session, capacity, max_changes);", "return attach_impl(session, max_changes, capacity);"),
            ("return attach_impl(session, capacity);", "return attach_impl(session, capacity, 0);"),
            ("std::move(policy), capacity, max_changes);", "std::move(policy), capacity);"),
            ("std::move(policy), capacity, max_changes);", "std::move(policy), max_changes, capacity);"),
            ("std::move(policy), capacity);", "std::move(policy), capacity, 0);"),
        )

    def test_attach_and_restore_preflight_bounds_before_owner_or_clock_transfer(self):
        attach_guard = "if (max_changes && *max_changes > std::vector<StepChange>{}.max_size()) { return std::nullopt; }"
        restore_guard = "if (max_changes && (*max_changes > changes.max_size() || changes.size() > *max_changes)) { return std::nullopt; }"
        make = "auto owner = std::make_unique<Completion>();"
        policy = "owner->state->limit = capacity; owner->state->max_changes = max_changes;"
        copy = "auto owner = std::make_unique<Completion>(saved.timers()); owner->state->changes = changes;"
        bind = "if (!owner->bind(*runtime.world(), *runtime.clock())) { return std::nullopt; }"
        install = "RuntimeTimers result(*owner); runtime.completion = std::move(owner);"
        live_opt_in = "runtime.timer->require_clean_terminal = true;"
        restored_opt_in = "runtime->timer->require_clean_terminal = true;"
        restored_elapsed = "runtime->timer->elapsed_room = room;"
        transfer_start = "RuntimeTimers result(*owner); auto runtime = RestoredRuntime::create_impl"

        def verify(source):
            self.assertEqual(source.count("require_clean_terminal"), 2)
            attach = body(source, ATTACH)
            restore = body(source, RESTORE)
            self.assertNotIn("elapsed_room", attach)
            self.assertEqual(restore.count("elapsed_room"), 1)
            require_order(body(source, "struct RuntimeTimers::State"),
                          "std::optional<std::size_t> limit; std::optional<std::size_t> max_changes;",
                          "std::vector<StepChange> changes;")
            require_order(
                attach,
                "if (capacity && !valid_capacity(*capacity)) { return std::nullopt; }",
                attach_guard, make, policy,
                bind + install + live_opt_in + "return result;",
            )
            require_order(
                restore,
                """if (!clock || !clean(*clock) || saved.world().tick != saved.timers().tick ||
                       clock->completed() != saved.world().tick || clock->duration() != saved.timers().duration) {
                    return std::nullopt;
                }""",
                "if (capacity && (!valid_capacity(*capacity) || saved.timers().pending.size() > *capacity)) { return std::nullopt; }",
                "const auto &changes = saved.image->changes;",
                restore_guard,
                "std::optional<Count> room;",
                "if (!changes.empty()) { const auto now = step_history_time(saved.timers(), changes);",
                copy, policy,
                """RuntimeTimers result(*owner);
                auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                    std::move(systems), std::move(policy), std::move(owner));
                if (!runtime) { return std::nullopt; }""" + restored_elapsed + restored_opt_in +
                "return TimedReceiver{ std::move(runtime), std::move(result) };",
            )

        self.check_mutations(
            self.provider, verify,
            (attach_guard, ""),
            ("*max_changes > std::vector<StepChange>{}.max_size()", "*max_changes >= std::vector<StepChange>{}.max_size()"),
            (attach_guard, "if (max_changes && (!*max_changes || *max_changes > std::vector<StepChange>{}.max_size())) { return std::nullopt; }"),
            (attach_guard + make, make + attach_guard),
            (make + policy, make + "owner->state->limit = capacity;"),
            (restore_guard, ""),
            ("*max_changes > changes.max_size() ||", ""),
            ("changes.size() > *max_changes", "changes.size() >= *max_changes"),
            ("changes.size() > *max_changes", "changes.size() > *capacity"),
            (restore_guard + "std::optional<Count> room; if (!changes.empty()) { const auto now = step_history_time(saved.timers(), changes);",
             "std::optional<Count> room; if (!changes.empty()) { const auto now = step_history_time(saved.timers(), changes);" + restore_guard),
            (copy + policy, copy + "owner->state->limit = capacity;"),
            (copy + policy, copy + "owner->state->limit = capacity; owner->state->max_changes = changes.size();"),
            (transfer_start, "RuntimeTimers result(*owner); clock->elapsed_room = room; "
             "auto runtime = RestoredRuntime::create_impl"),
            (live_opt_in, ""),
            (restored_opt_in, ""),
            (bind + install + live_opt_in, live_opt_in + bind + install),
            (install + live_opt_in, live_opt_in + install),
            (restored_elapsed + restored_opt_in, restored_opt_in + restored_elapsed),
            (transfer_start, "clock->require_clean_terminal = true; " + transfer_start),
            (restored_opt_in, "clock->require_clean_terminal = true;"),
            ("std::move(systems), std::move(policy), std::move(owner));",
             "std::move(systems), std::move(policy), nullptr);"),
        )

    def test_full_history_refuses_only_further_rate_changes(self):
        guard = "if (state->max_changes && state->changes.size() >= *state->max_changes) { return false; }"
        owner = "if (!state || !next || next == clock.duration() || !state->can_capture(slot, world, &clock)) { return false; }"
        queue = "const auto &queue = *state->queue;"

        def verify(source):
            change = body(source, CHANGE)
            self.assertEqual(change.count(compact(guard)), 1)
            self.assertEqual(change.count("state->max_changes"), 2)
            require_order(
                change,
                "const auto state = view.lock();", owner, guard, queue,
                "for (const auto &entry : queue.entries)",
                "state->changes.push_back({ tick, now, clock.duration(), next });",
                "clock.elapsed_room = maximum - now; clock.step = next; return true;",
            )
            for signature in (
                "bool at_barrier() const", "bool can_capture(", "bool completed(const World &world,",
                "TimerId RuntimeTimers::schedule(", "bool RuntimeTimers::cancel(", "std::size_t RuntimeTimers::cancel_owner(",
                "RuntimeTimers::take_due(", "RuntimeTimers::consume_switch(Standalone &session,",
                "RuntimeTimers::consume_switch(RestoredRuntime &runtime,", "RuntimeTimers::consume_switch_impl(",
                "RuntimeTimers::capture(const Standalone &session)",
                "RuntimeTimers::capture(const RestoredRuntime &runtime)",
            ):
                self.assertNotIn("max_changes", body(source, signature), signature)
            self.assertNotIn("elapsed_room", body(source, "RuntimeTimers::consume_switch_impl("))

        self.check_mutations(
            self.provider, verify,
            (guard, ""),
            ("state->changes.size() >= *state->max_changes", "state->changes.size() > *state->max_changes"),
            ("state->max_changes && state->changes.size()", "state->max_changes && *state->max_changes && state->changes.size()"),
            ("state->max_changes && state->changes.size() >= *state->max_changes",
             "state->limit && state->changes.size() >= *state->limit"),
            (owner + guard, guard + owner),
            (guard + queue, queue + guard),
            ("state->changes.push_back({ tick, now, clock.duration(), next });",
             "state->changes.push_back({ tick, now, clock.duration(), next }); " + guard),
            ("if (state->limit && (state->unread >= *state->limit ||",
             "if (state->max_changes) { return 0; } if (state->limit && (state->unread >= *state->limit ||"),
            ("return state && state->at_barrier() && state->queue->cancel(id);",
             "return state && !state->max_changes && state->at_barrier() && state->queue->cancel(id);"),
            ("if (!deliveries || (state ? !state->at_barrier() : deliveries->empty()))",
             "if (!deliveries || (state && state->max_changes) || (state ? !state->at_barrier() : deliveries->empty()))"),
            ("if (state->due->size() != 1 || state->unread != (state->limit ? 1u : 0u))",
             "if (state->max_changes || state->due->size() != 1 || state->unread != (state->limit ? 1u : 0u))"),
            ("if (state->due->size() != 1 || state->unread != (state->limit ? 1u : 0u))",
             "if ((clock.elapsed_room && !*clock.elapsed_room) || state->due->size() != 1 || "
             "state->unread != (state->limit ? 1u : 0u))"),
            ("auto world = capture_runtime_checkpoint(runtime);",
             "if (state->max_changes) { return std::nullopt; } auto world = capture_runtime_checkpoint(runtime);"),
        )


if __name__ == "__main__":
    unittest.main()
