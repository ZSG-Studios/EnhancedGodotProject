"""Source controls for the opt-in Session timer receiver refusal fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "egp-validation/tests/native_world/session_timer_rejection_cases.h"
PROVIDER = ROOT / "egp-engine/core/egp_world/runtime_timers.h"


class SessionTimerRejectionCasesTests(unittest.TestCase):
    def check_mutations(self, source, verify, mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                mutated = source.replace(needle, compact(after), 1)
                self.assertNotEqual(mutated, source)
                with self.assertRaises(AssertionError):
                    verify(mutated)

    def test_refusal_preserves_clock_identity_counters_and_both_saved_values(self):
        def verify(source):
            self.assertEqual(body(source, "struct ClockImage"), compact("""
                const FixedStep *identity;
                FixedStep::Count duration, scheduled, begun, completed, outstanding, remainder;
                bool valid, paused;
                bool operator==(const ClockImage &) const = default;
            """))
            self.assertEqual(body(source, "ClockImage observe_clock("), compact("""
                return { &clock, clock.duration(), clock.scheduled(), clock.begun(), clock.completed(),
                    clock.outstanding(), clock.remainder(), clock.valid(), clock.paused() };
            """))
            self.assertEqual(body(source, "struct Baseline"), compact("""
                WorldCheckpoint world;
                TimerSnapshot timers;
                bool matches(const TimerCheckpoint &saved) const {
                    return saved.world() == world && saved.timers() == timers;
                }
            """))
            refusal = body(source, "std::optional<TagPolicy> policy = std::nullopt)")
            self.assertEqual(refusal, compact("""
                if (!clock || !baseline.matches(saved)) { return false; }
                const auto before = observe_clock(*clock);
                auto rejected = RuntimeTimers::restore(registry, saved, clock, 1, std::move(systems), std::move(policy));
                return !rejected && clock && observe_clock(*clock) == before && baseline.matches(saved);
            """))

        self.check_mutations(compact(FIXTURE.read_text(encoding="utf-8")), verify, (
            ("&clock, clock.duration()", "nullptr, clock.duration()"),
            ("clock.scheduled()", "clock.completed()"),
            ("clock.begun()", "clock.completed()"),
            ("clock.outstanding()", "0"),
            ("clock.remainder()", "0"),
            ("clock.valid(), clock.paused()", "true, false"),
            ("WorldCheckpoint world;", "const WorldCheckpoint &world;"),
            ("TimerSnapshot timers;", "const TimerSnapshot &timers;"),
            (" && saved.timers() == timers", ""),
            ("auto rejected = RuntimeTimers::restore(registry, saved, clock, 1, std::move(systems), std::move(policy));",
             "std::optional<TimedReceiver> rejected;"),
            ("return !rejected && clock && observe_clock(*clock) == before && baseline.matches(saved);",
             "return clock && observe_clock(*clock) == before && baseline.matches(saved);"),
            (" && clock && observe_clock(*clock) == before && baseline.matches(saved)",
             " && baseline.matches(saved)"),
            (" && observe_clock(*clock) == before", ""),
            ("observe_clock(*clock) == before && baseline.matches(saved);", "observe_clock(*clock) == before;"),
        ))

    def test_all_clock_refusals_are_exercised_before_corrective_reuse(self):
        def verify(source):
            require_order(
                source,
                """auto wrong_rate = FixedStep::from_completed(11, 1, 1);
                auto ahead = FixedStep::from_completed(10, 1, 2);
                auto dirty = FixedStep::from_completed(10, 1, 1);
                if (!refused(registry, *saved, first, wrong_rate) || !refused(registry, *saved, first, ahead) ||
                    !dirty || !dirty->advance(4) || dirty->remainder() != 4 || !refused(registry, *saved, first, dirty) ||
                    !dirty->advance(6) || dirty->outstanding() != 1 || dirty->remainder() != 0 ||
                    !refused(registry, *saved, first, dirty) || dirty->begin_tick() != 2 ||
                    !refused(registry, *saved, first, dirty)) { return false; }""",
                """if (!source.advance(10) || !dirty->complete_tick(2)) { return false; }
                const auto later = timers->capture(source);
                if (!later || later->world().tick != 2 || later->timers() != TimerSnapshot{ 2, 10, 1, { { event, 20 } } }) {
                    return false;
                }
                const Baseline second{ later->world(), later->timers() };
                if (!retry(registry, *later, second, dirty) || !retry(registry, *later, second, ahead)) {
                    return false;
                }""",
                """auto clock = FixedStep::from_completed(10, 1, 1);
                if (!clock) { return false; }
                clock->pause();
                if (!refused(registry, *saved, first, clock)) { return false; }
                clock->resume();
                if (!refused(registry, *saved, first, clock, {}, TagPolicy{}) ||
                    !refused(registry, *saved, first, clock, { TickSystem{ Phase::Simulate, 1, {}, {}, {}, {} } })) {
                    return false;
                }""",
                """const auto before = observe_clock(*clock);
                auto receiver = RuntimeTimers::restore(registry, *saved, clock, 1, {});
                if (!receiver || !receiver->runtime || clock || observe_clock(receiver->runtime->clock()) != before ||""",
            )

        source = compact(FIXTURE.read_text(encoding="utf-8"))
        self.check_mutations(body(source, "bool exercise()"), verify, (
            ("!refused(registry, *saved, first, wrong_rate) || ", ""),
            ("!refused(registry, *saved, first, ahead) || ", ""),
            ("dirty->remainder() != 4 || !refused(registry, *saved, first, dirty)", "dirty->remainder() != 4"),
            ("!refused(registry, *saved, first, dirty) || dirty->begin_tick() != 2", "dirty->begin_tick() != 2"),
            ("dirty->begin_tick() != 2 || !refused(registry, *saved, first, dirty)", "dirty->begin_tick() != 2"),
            ("!dirty->complete_tick(2)", "false"),
            ("const auto later = timers->capture(source);", "const auto later = other->capture(twin);"),
            ("!retry(registry, *later, second, dirty) || ", ""),
            (" || !retry(registry, *later, second, ahead)", ""),
            ("clock->pause();", ""),
            ("clock->resume();", ""),
            ("!refused(registry, *saved, first, clock, {}, TagPolicy{}) || ", ""),
            ("!refused(registry, *saved, first, clock, { TickSystem{ Phase::Simulate, 1, {}, {}, {}, {} } })", "false"),
            ("RuntimeTimers::restore(registry, *saved, clock, 1, {});",
             "RuntimeTimers::restore(registry, *saved, fork_clock, 1, {});"),
            (" || observe_clock(receiver->runtime->clock()) != before", ""),
        ))

    def test_positive_recaptures_and_foreign_rejections_are_required(self):
        def verify(source):
            self.assertEqual(body(source, "bool retry("), compact("""
                if (!clock) { return false; }
                const auto before = observe_clock(*clock);
                auto receiver = RuntimeTimers::restore(registry, saved, clock, 1, {});
                if (!receiver || !receiver->runtime || clock || observe_clock(receiver->runtime->clock()) != before) {
                    return false;
                }
                const auto replay = receiver->timers.capture(*receiver->runtime);
                return replay && baseline.matches(*replay) && baseline.matches(saved);
            """))
            exercise = body(source, "bool exercise()")
            require_order(
                exercise,
                """Standalone source, twin;
                if (!owner || !target || *owner == *target || !source.start(draft, fixture::root_key, config) ||
                    !twin.start(draft, fixture::root_key, config)) { return false; }
                auto timers = RuntimeTimers::attach(source);
                auto other = RuntimeTimers::attach(twin);
                const TimerEvent event{ 1, *owner, *target, 3, 17 };
                if (!timers || !other || timers->schedule(*owner, *target, 3, 17, 4) != event.id ||
                    other->schedule(*owner, *target, 3, 17, 4) != event.id ||
                    !source.advance(10) || !twin.advance(10) || !source.world() || !twin.world() ||
                    source.world()->epoch() == twin.world()->epoch()) { return false; }""",
                """const auto saved = timers->capture(source);
                const auto equivalent = other->capture(twin);
                if (!saved || !equivalent || saved->world().tick != 1 || saved->world().tags ||
                    saved->timers() != TimerSnapshot{ 1, 10, 1, { { event, 30 } } }) { return false; }
                const Baseline first{ saved->world(), saved->timers() };
                if (!first.matches(*equivalent) || timers->capture(twin) || other->capture(source)) { return false; }""",
                """receiver->timers.capture(twin) || other->capture(*receiver->runtime)) { return false; }
                auto fork_clock = FixedStep::from_completed(10, 1, 1);
                auto fork = RuntimeTimers::restore(registry, *saved, fork_clock, 1, {});
                if (!fork || !fork->runtime || fork_clock || !fork->runtime->world() ||
                    fork->runtime->world()->epoch() == receiver->runtime->world()->epoch() ||
                    fork->timers.capture(*receiver->runtime) || receiver->timers.capture(*fork->runtime)) { return false; }""",
            )
            self.assertTrue(exercise.endswith(compact("""
                const auto fork_image = fork->timers.capture(*fork->runtime);
                const auto local = receiver->timers.capture(*receiver->runtime);
                const auto sibling = other->capture(twin);
                return fork_image && first.matches(*fork_image) && local && sibling &&
                    first.matches(*local) && first.matches(*sibling) && first.matches(*saved) &&
                    first.matches(*equivalent) && second.matches(*later);
            """)))
            self.assertEqual(exercise.count("return"), exercise.count("returnfalse;") + 1)
            self.assertEqual(body(source, "bool run_session_timer_rejection_cases()"), compact(
                "return egp::native_world_test::session_timer_rejection_cases::exercise();"
            ))

        self.check_mutations(compact(FIXTURE.read_text(encoding="utf-8")), verify, (
            ("return replay && baseline.matches(*replay) && baseline.matches(saved);", "return true;"),
            (" || !twin.advance(10)", ""),
            ("TimerSnapshot{ 1, 10, 1, { { event, 30 } } }", "TimerSnapshot{ 1, 10, 1, {} }"),
            ("|| timers->capture(twin) || other->capture(source)", ""),
            ("receiver->timers.capture(twin) || other->capture(*receiver->runtime)", "false"),
            ("fork->timers.capture(*receiver->runtime) || receiver->timers.capture(*fork->runtime)", "false"),
            ("first.matches(*local) && first.matches(*sibling)", "true"),
            ("return fork_image && first.matches(*fork_image)", "return true; return fork_image && first.matches(*fork_image)"),
            ("return egp::native_world_test::session_timer_rejection_cases::exercise();", "return true;"),
        ))

    def test_checkpoint_public_api_cannot_create_or_edit_independent_halves(self):
        def verify(source):
            private, marker, public = body(source, "class TimerCheckpoint").partition("public:")
            self.assertEqual(marker, "public:")
            self.assertEqual(private, compact("""
                friend class RuntimeTimers;
                struct Image {
                    WorldCheckpoint world;
                    TimerSnapshot timers;
                    std::vector<StepChange> changes;
                };
                std::shared_ptr<const Image> image;
                TimerCheckpoint(WorldCheckpoint world, TimerSnapshot timers, const std::vector<StepChange> &changes) :
                    image(std::make_shared<const Image>(Image{ std::move(world), std::move(timers), changes })) {}
            """))
            self.assertEqual(public, compact("""
                TimerCheckpoint(const TimerCheckpoint &) = default;
                TimerCheckpoint &operator=(const TimerCheckpoint &) = default;
                const WorldCheckpoint &world() const { return image->world; }
                const TimerSnapshot &timers() const { return image->timers; }
            """))

        source = compact(PROVIDER.read_text(encoding="utf-8"))
        self.check_mutations(source, verify, (
            ("std::shared_ptr<const Image> image;", "std::shared_ptr<Image> image;"),
            ("TimerCheckpoint(WorldCheckpoint world, TimerSnapshot timers, const std::vector<StepChange> &changes)",
             "public: TimerCheckpoint(WorldCheckpoint world, TimerSnapshot timers, const std::vector<StepChange> &changes)"),
            ("std::vector<StepChange> changes;", ""),
            ("Image{ std::move(world), std::move(timers), changes }",
             "Image{ std::move(world), std::move(timers), {} }"),
            ("Image{ std::move(world), std::move(timers), changes }",
             "Image{ std::move(world), changes, std::move(timers) }"),
            ("const TimerSnapshot &timers() const { return image->timers; }",
             "const TimerSnapshot &timers() const { return image->timers; } "
             "const std::vector<StepChange> &history() const { return image->changes; }"),
            ("const WorldCheckpoint &world() const", "WorldCheckpoint &world()"),
            ("const TimerSnapshot &timers() const", "TimerSnapshot &timers()"),
        ))


    def test_duration_mismatch_and_unread_delivery_guard_remain_before_use(self):
        restore_guard = """
            if (!clock || !clean(*clock) || saved.world().tick != saved.timers().tick ||
                clock->completed() != saved.world().tick || clock->duration() != saved.timers().duration) {
                return std::nullopt;
            }
        """
        transfer = """
            auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                std::move(systems), std::move(policy), std::move(owner));
        """
        admission = """
            if (!state || !next || next == clock.duration() || !state->can_capture(slot, world, &clock)) {
                return false;
            }
        """

        def verify(source):
            restore = body(source, "RuntimeTimers::restore_impl(")
            self.assertTrue(restore.startswith(compact(restore_guard)))
            require_order(restore, restore_guard, transfer)
            self.assertEqual(body(source, "bool can_capture("), compact("""
                return slot == owner && world == scene && clock == timer && at_barrier() && clean(*clock) && due->empty();
            """))
            for signature, guard, capture in (
                ("RuntimeTimers::capture(const Standalone &session)",
                 "if (!state || !state->can_capture(runtime.completion.get(), runtime.world(), runtime.clock()))",
                 "auto world = capture_runtime_checkpoint(runtime);"),
                ("RuntimeTimers::capture(const RestoredRuntime &runtime)",
                 "if (!state || !state->can_capture(runtime.completion.get(), runtime.world(), &runtime.clock()))",
                 "auto world = runtime.capture();"),
            ):
                require_order(body(source, signature), guard + " { return std::nullopt; }", capture)
            require_order(body(source, "RuntimeTimers::change_step_impl("), admission, "state->changes.push_back(")

        self.check_mutations(compact(PROVIDER.with_suffix(".cpp").read_text(encoding="utf-8")), verify, (
            (" || clock->duration() != saved.timers().duration", ""),
            (restore_guard, ""),
            (restore_guard, transfer + restore_guard),
            ("&& clean(*clock) && due->empty();", "&& clean(*clock);"),
            (admission, admission.replace(" || !state->can_capture(slot, world, &clock)", "")),
            ("!state->can_capture(runtime.completion.get(), runtime.world(), runtime.clock())", "false"),
            ("!state->can_capture(runtime.completion.get(), runtime.world(), &runtime.clock())", "false"),
        ))


if __name__ == "__main__":
    unittest.main()
