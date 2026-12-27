"""Portable source controls for the local TimedLevel owner."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"


class TimedLevelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = compact((WORLD / "timed_level.h").read_text(encoding="utf-8"))
        cls.provider = compact((WORLD / "timed_level.cpp").read_text(encoding="utf-8"))

    def exact(self, source, expected, *mutations):
        def verify(candidate):
            self.assertEqual(candidate, compact(expected))

        verify(source)
        for before, after in mutations:
            with self.subTest(changed=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                candidate = source.replace(needle, compact(after), 1)
                self.assertNotEqual(candidate, source)
                with self.assertRaises(AssertionError):
                    verify(candidate)

    def test_owner_keeps_clock_level_and_queue_in_lifetime_order(self):
        owner = body(self.header, "class TimedLevel final")
        public, private = owner.split("private:", 1)
        for declaration in (
            "TimedLevel(const TimedLevel &) = delete;",
            "TimedLevel &operator=(const TimedLevel &) = delete;",
        ):
            self.assertIn(compact(declaration), public)
        self.assertEqual(public.count("TimedLevel("), 1)
        for borrowed_type in ("FixedStep*", "FixedStep&", "World*", "World&", "TimerQueue*", "TimerQueue&",
                              "LevelTransition*", "LevelTransition&"):
            self.assertNotIn(borrowed_type, public)
        members = "LevelTransition level; std::unique_ptr<TimerQueue> queue;"
        self.exact(private, f"""
            TimedLevel(TypeRegistry &types, std::unique_ptr<FixedStep> step);
            bool settled() const;
            std::unique_ptr<FixedStep> clock;
            {members}
            bool polling = false;
        """, (members, "std::unique_ptr<TimerQueue> queue; LevelTransition level;"),
             ("std::unique_ptr<FixedStep> clock;", "FixedStep *clock;"))
        self.assertIn(compact("""
            TimedLevel::TimedLevel(TypeRegistry &types, std::unique_ptr<FixedStep> step) :
                clock(std::move(step)), level(types, *clock) {}
        """), self.provider)

    def test_checkpoint_seals_one_settled_level_and_queue_at_matching_time(self):
        self.exact(body(self.header, "class TimedLevelCheckpoint final"), """
            friend class TimedLevel;
            const LevelResume level;
            const TimerSnapshot queue;
            TimedLevelCheckpoint(const LevelResume &saved, TimerSnapshot timers);
        public:
            TimedLevelCheckpoint(const TimedLevelCheckpoint &) = default;
            TimedLevelCheckpoint &operator=(const TimedLevelCheckpoint &) = delete;
            const TimerSnapshot &timers() const { return queue; }
        """, ("friend class TimedLevel;", "public:"),
             ("const TimerSnapshot queue;", "TimerSnapshot queue;"))
        self.assertIn(compact("""
            TimedLevelCheckpoint::TimedLevelCheckpoint(const LevelResume &saved, TimerSnapshot timers) :
                level(saved), queue(std::move(timers)) {}
        """), self.provider)
        self.exact(body(self.provider, "TimedLevel::settled() const"), """
            return !polling && level.action_clock() == clock.get() && !clock->outstanding() && !clock->remainder();
        """, ("!polling && ", ""), (" && !clock->outstanding()", ""), (" && !clock->remainder()", ""),
             ("level.action_clock() == clock.get()", "true"))
        self.exact(body(self.provider, "TimedLevel::capture() const"), """
            if (!settled()) { return std::nullopt; }
            const auto saved = level.capture_resume();
            auto timers = queue->capture();
            if (!saved || !timers || saved->tick() != timers->tick || timers->tick != clock->completed() ||
                    timers->duration != clock->duration()) { return std::nullopt; }
            return TimedLevelCheckpoint(*saved, std::move(*timers));
        """, ("if (!settled()) { return std::nullopt; }", ""),
             (" || saved->tick() != timers->tick", ""), (" || timers->tick != clock->completed()", ""),
             (" || timers->duration != clock->duration()", ""))

    def test_start_and_restore_bind_the_new_queue_after_private_publication(self):
        publish = "if (!ticket || !level.publish(ticket)) { return nullptr; }"
        candidate = """
            if (!step) { return nullptr; }
            auto result = std::unique_ptr<TimedLevel>(new TimedLevel(types, std::move(step)));
            auto &level = result->level;
        """
        start_bind = "result->queue = std::make_unique<TimerQueue>(*level.world(), *result->clock);"
        self.exact(body(self.provider, "TimedLevel::start("), f"""
            auto step = FixedStep::from_completed(duration, 1, completed);
            {candidate}
            const auto ticket = level.prepare_linked(draft, std::move(cells), rows, plan, initial);
            {publish}
            {start_bind}
            return result;
        """, ("duration, 1, completed", "duration, 2, completed"),
             (publish + start_bind, start_bind + publish),
             ("*level.world(), *result->clock", "*alternate_world, *result->clock"))
        restore_bind = "result->queue = TimerQueue::restore(*level.world(), *result->clock, saved.queue);"
        self.exact(body(self.provider, "TimedLevel::restore("), f"""
            if (saved.level.tick() != saved.queue.tick) {{ return nullptr; }}
            auto step = FixedStep::from_completed(saved.queue.duration, 1, saved.level.tick());
            {candidate}
            const auto ticket = level.prepare_resume_linked(saved.level, expected, policy);
            {publish}
            {restore_bind}
            if (!result->queue || result->queue->capture() != saved.queue) {{ return nullptr; }}
            return result;
        """, ("if (saved.level.tick() != saved.queue.tick) { return nullptr; }", ""),
             ("saved.level, expected, policy", "saved.level, expected, nullptr"),
             (publish + restore_bind, restore_bind + publish),
             ("*result->clock, saved.queue", "*alternate_clock, saved.queue"),
             (" || result->queue->capture() != saved.queue", ""))

    def test_schedule_uses_current_world_to_validate_both_handles(self):
        self.exact(body(self.provider, "TimedLevel::schedule("), """
            if (!settled()) { return 0; }
            const auto &world = *level.world();
            return queue->schedule(world.id(owner), world.id(target), version, cause, delay_ticks);
        """, ("world.id(owner)", "owner.id"), ("world.id(target)", "target.id"),
             ("*level.world()", "*alternate_world"))

    def test_unload_polls_only_after_departure_and_requires_silence(self):
        departure = "if (!settled() || !level.deactivate_for_resume_with_links(cell, scalar)) { return false; }"
        drain = "polling = true; const auto due = queue->poll();"
        self.exact(body(self.provider, "TimedLevel::unload("), f"""
            {departure}
            {drain}
            if (!due || !due->empty()) {{ return false; }}
            polling = false;
            return true;
        """, (departure + drain, drain + departure),
             (" || !due->empty()", ""), ("polling = true;", ""),
             ("if (!due || !due->empty()) { return false; } polling = false;",
              "polling = false; if (!due || !due->empty()) { return false; }"))

    def test_reload_owns_and_cancels_its_request_until_success(self):
        activate = "if (!level.activate_for_resume_with_links(level.world()->epoch(), cell, ticket, scalar)) { return false; }"
        self.exact(body(self.provider, "TimedLevel::reload("), f"""
            if (!settled()) {{ return false; }}
            auto &cells = *level.cells();
            const auto ticket = cells.prepare(cell);
            if (!ticket) {{ return false; }}
            struct Request {{
                CellLifecycle &cells;
                CellLifecycle::Ticket ticket;
                ~Request() {{ if (ticket) {{ (void)cells.cancel(ticket); }} }}
            }} request{{ cells, ticket }};
            {activate}
            request.ticket = 0;
            return true;
        """, ("(void)cells.cancel(ticket);", ""), ("level.world()->epoch()", "0"),
             (activate + "request.ticket = 0;", "request.ticket = 0;" + activate),
             ("request{ cells, ticket }", "request{ cells, 0 }"))

    def test_advance_drains_only_after_one_completed_step_and_latches_poll_failure(self):
        acknowledge = "if (!tick || !clock->complete_tick(tick)) { return std::nullopt; }"
        drain = "polling = true; auto due = queue->poll();"
        self.exact(body(self.provider, "TimedLevel::advance_one()"), f"""
            if (!settled() || !clock->advance(clock->duration())) {{ return std::nullopt; }}
            const auto tick = clock->begin_tick();
            {acknowledge}
            {drain}
            if (due) {{ polling = false; }}
            return due;
        """, ("!settled() || ", ""), ("clock->duration()", "1"),
             (" || !clock->complete_tick(tick)", ""),
             (acknowledge + drain, drain + acknowledge),
             ("if (due) { polling = false; }", "polling = false;"))
