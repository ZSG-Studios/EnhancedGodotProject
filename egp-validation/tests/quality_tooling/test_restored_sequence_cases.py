"""Source controls for the restored sequence scheduler fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "restored_sequence_cases.h"


def check_structural_fork(source):
    require_order(
        body(source, "inline bool structural_fork("),
        """
        const TickSystem retire{ Phase::Simulate, 1, [victim](const TickInput &input) {
            return input.tick == 2 ? Commands{ Destroy{ victim } } : Commands{};
        }, {}, {}, {} };
        auto runtime = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 2, { retire });
        """,
        """
        const auto target = runtime->world()->find(20);
        const auto view = RestoredSequence::attach(*runtime, fresh, rows);
        if (!view || !runtime->world()->alive(target) || !view->sequence(70)) { return false; }
        if (victim == 999) {
            return !runtime->advance(10) && runtime->clock().begun() == 2 && runtime->clock().completed() == 1 &&
                    !runtime->running() && !runtime->world() && !runtime->capture() && !view->sequence(70) &&
                    !runtime->advance(10);
        }
        if (!runtime->advance(10) || runtime->clock().completed() != 2 || runtime->world()->alive(target)) {
            return false;
        }
        const auto cancelled = view->sequence(70);
        if (!cancelled || !runtime->world()->alive(cancelled->actor) || cancelled->status != Status::Cancelled ||
                cancelled->last_tick != 2 || cancelled->trace.size() != 3 ||
                cancelled->trace.back() != SequenceObservationEvent{ 2, Event::Cancelled, "zeta", 1 } ||
                !runtime->advance(10) || runtime->clock().completed() != 3) {
            return false;
        }
        const auto terminal = view->sequence(70);
        return terminal && terminal->status == Status::Cancelled && terminal->last_tick == 2 &&
                terminal->actor == cancelled->actor && terminal->trace == cancelled->trace;
        """,
    )


def check_admission(source):
    require_order(
        body(source, "inline bool admission("),
        """
        return runtime && !RestoredSequence::attach(*runtime, product, batch) && !runtime->running() &&
                !runtime->world() && !runtime->capture() && !runtime->advance(10);
        """,
        "omitted.front().target.reset();",
        "reordered->get()->scene != checkpoint.records",
        "!missing.restore(checkpoint, checkpoint.tick) || !missing.world().destroy(missing.world().find(20))",
        """
        const auto absent = missing.capture(checkpoint.tick);
        if (!absent || !refused(*absent, fresh, rows) || !refused(checkpoint, fresh, omitted) ||
                !refused(checkpoint, fresh, {}) || !refused(checkpoint, fresh, { rows.front(), rows.front() }) ||
                !refused(checkpoint, *reordered, rows)) {
            return false;
        }
        """,
        """
        return late && late->advance(0) && late->clock().completed() == 1 &&
                !RestoredSequence::attach(*late, fresh, rows) && late->advance(10) && late->clock().completed() == 2;
        """,
    )


def check_forks_and_retention(source):
    case = body(source, "inline bool compare_forks(")
    for manual in ("runtime->clock().begin_tick(", "runtime->clock().complete_tick(", "returntrue;"):
        if manual in case:
            raise AssertionError(f"unexpected shortcut in automatic resume: {manual}")
    require_order(
        case,
        "const auto checkpoint = scene.capture(clock.completed());",
        "saved->tick() != 1 || saved->next != 2 || saved->open != std::vector<std::size_t>{ 0, 1 }",
        "fresh->get() == product->get() || fresh->get()->scene != checkpoint->records",
        """
        if (!admission(types, *checkpoint, *fresh, rows) || !structural_fork(types, *checkpoint, *fresh, rows, 20) ||
                !structural_fork(types, *checkpoint, *fresh, rows, 999) ||
                !observer_lifetime(types, *checkpoint, *fresh, rows) ||
                !without_observer(types, *checkpoint, *fresh, rows)) { return false; }
        """,
        """
        if (!runtime || runtime->capture() != checkpoint || !runtime->world() || runtime->world()->alive(actor) ||
                runtime->world()->alive(target) || runtime->world()->epoch() == world.epoch()) { return false; }
        const auto owner = runtime->world()->find(70);
        const auto view = RestoredSequence::attach(*runtime, *fresh, rows);
        if (!view || RestoredSequence::attach(*runtime, *fresh, rows) || view->sequence(20) ||
                !runtime->running() || !runtime->world()->alive(owner)) { return false; }
        fresh.reset();
        const auto first = view->sequence(70);
        if (!first || first->trace.size() != 2 || !matches(*first, *player, owner) ||
                !fork_fixture::step(world, clock, scheduler, *player, 2, Status::Running) ||
                !runtime->advance(10) || runtime->clock().completed() != 2) { return false; }
        const auto second = view->sequence(70);
        if (!second || !matches(*second, *player, owner) || second->trace.size() != 6 ||
                second->trace[2] != SequenceObservationEvent{ 2, Event::Entered, "leaf", 2 } ||
                !fork_fixture::step(world, clock, scheduler, *player, 3, Status::Succeeded) ||
                !runtime->advance(10) || runtime->clock().completed() != 3 || runtime->world()->snapshot() != world.snapshot()) {
            return false;
        }
        retained = view->sequence(70);
        runtime.reset();
        return !view->sequence(70) && retained && matches(*retained, *player, owner);
        """,
    )
    require_order(
        body(source, "inline bool matches("),
        "row.actor != actor || row.status != original.status() || row.last_tick != original.last_tick()",
        "row.trace.size() != trace.size()", "i < trace.size()",
        "a.tick != b.tick || a.event != b.event || a.task != b.task || a.depth != b.depth",
    )
    require_order(
        body(source, "inline bool retained_history()"),
        """
        return compare_forks(retained) && retained && retained->status == Status::Succeeded && retained->last_tick == 3 &&
                retained->trace == std::vector<SequenceObservationEvent>{
                    { 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
                    { 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
                    { 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
                    { 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
                    { 3, Event::Succeeded, "alpha", 1 }, { 3, Event::Succeeded, "start", 0 },
                };
        """,
    )
    if body(source, "inline bool run_restored_sequence_cases()") != compact(
        "return egp::native_world_test::restored_sequence_cases::retained_history();"
    ):
        raise AssertionError("fixture entry must return the independently retained history result")


def check_running_reset(source):
    case = body(source, "inline bool observer_lifetime(")
    if "returntrue;" in case:
        raise AssertionError("running reset must check the expired observer and retained rows")
    require_order(
        case,
        """
        auto runtime = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 1, {});
        if (!runtime) { return false; }
        const auto view = RestoredSequence::attach(*runtime, fresh, rows);
        if (!view || !runtime->advance(10) || !runtime->running() || runtime->clock().completed() != 2) {
            return false;
        }
        const auto actor = runtime->world()->find(70);
        const auto retained = view->sequence(70);
        if (!retained || retained->status != Status::Running || retained->last_tick != 2 || retained->actor != actor) {
            return false;
        }
        runtime.reset();
        return !view->sequence(70) && retained->actor == actor && retained->status == Status::Running &&
                retained->last_tick == 2 && retained->trace == std::vector<SequenceObservationEvent>{
                    { 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
                    { 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
                    { 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
                };
        """,
    )


def check_ticks_without_observer(source):
    case = body(source, "inline bool without_observer(")
    expected = compact("""
        auto runtime = RestoredRuntime::from_checkpoint(types, checkpoint, 10, 1, 1, {});
        if (!runtime) { return false; }
        {
            const auto only_view = RestoredSequence::attach(*runtime, fresh, rows);
            if (!only_view || !only_view->sequence(70)) { return false; }
        }
        if (RestoredSequence::attach(*runtime, fresh, rows)) { return false; }
        for (FixedStep::Count tick = 2; tick <= 3; ++tick) {
            if (!runtime->advance(10)) { return false; }
            const auto published = runtime->capture();
            if (!published || published->tick != tick || published->records != checkpoint.records ||
                    runtime->clock().completed() != tick) {
                return false;
            }
        }
        return true;
    """)
    if case != expected:
        raise AssertionError("checkpoint publication must follow real advances after the only observer exits scope")


class RestoredSequenceCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))

    def verify(self, check, mutations):
        check(self.source)
        for original, replacement in mutations:
            with self.subTest(original=original):
                needle = compact(original)
                self.assertEqual(self.source.count(needle), 1)
                with self.assertRaises(AssertionError):
                    check(self.source.replace(needle, compact(replacement), 1))

    def test_scheduler_target_loss_and_failed_commit(self):
        self.verify(check_structural_fork, (
            ("input.tick == 2 ? Commands{ Destroy{ victim } }", "input.tick == 1 ? Commands{ Destroy{ victim } }"),
            ("10, 1, 2, { retire }", "10, 1, 2, {}"),
            ("runtime->clock().begun() == 2 && runtime->clock().completed() == 1",
             "runtime->clock().begun() == 2 && runtime->clock().completed() == 2"),
            (" && !runtime->capture() && !view->sequence(70)", " && !runtime->capture()"),
            ("!view->sequence(70) && !runtime->advance(10);", "!view->sequence(70);"),
            ("|| runtime->world()->alive(target))", ")"),
            (" || cancelled->trace.size() != 3", ""),
            ('SequenceObservationEvent{ 2, Event::Cancelled, "zeta", 1 }',
             'SequenceObservationEvent{ 2, Event::Cancelled, "leaf", 2 }'),
            ("terminal->actor == cancelled->actor && terminal->trace == cancelled->trace",
             "terminal->actor == cancelled->actor"),
        ))

    def test_invalid_admission_and_late_installation(self):
        self.verify(check_admission, (
            ("!RestoredSequence::attach(*runtime, product, batch)", "RestoredSequence::attach(*runtime, product, batch)"),
            (" || !refused(*absent, fresh, rows)", ""),
            (" || !refused(checkpoint, fresh, { rows.front(), rows.front() })", ""),
            ("late->advance(0) &&", ""),
            ("!RestoredSequence::attach(*late, fresh, rows)", "RestoredSequence::attach(*late, fresh, rows)"),
            ("&& late->advance(10) && late->clock().completed() == 2", ""),
        ))

    def test_automatic_resume_and_observations_outlive_owners(self):
        self.verify(check_forks_and_retention, (
            (" || !structural_fork(types, *checkpoint, *fresh, rows, 999)", ""),
            (" || RestoredSequence::attach(*runtime, *fresh, rows)", ""),
            (" || runtime->world()->epoch() == world.epoch()", ""),
            ("fresh.reset();", ""),
            ("const auto second = view->sequence(70);", "runtime->clock().complete_tick(2); const auto second = view->sequence(70);"),
            (" || second->trace.size() != 6", ""),
            ("runtime.reset(); return !view->sequence(70) && retained && matches(*retained, *player, owner);",
             "return !view->sequence(70) && retained && matches(*retained, *player, owner);"),
            ("return !view->sequence(70) && retained && matches(*retained, *player, owner);",
             "return retained && matches(*retained, *player, owner);"),
            (" || a.depth != b.depth", ""),
            ('{ 3, Event::Succeeded, "start", 0 },', ""),
            ("return egp::native_world_test::restored_sequence_cases::retained_history();", "return true;"),
            (" || !observer_lifetime(types, *checkpoint, *fresh, rows)", ""),
            (" || !without_observer(types, *checkpoint, *fresh, rows)", ""),
        ))

    def test_running_runtime_reset_expires_observer_and_retains_rows(self):
        self.verify(check_running_reset, (
            (" || !runtime->running() || runtime->clock().completed() != 2", " || runtime->clock().completed() != 2"),
            ("!view || !runtime->advance(10) || !runtime->running()", "!view || !runtime->running()"),
            ("retained->status != Status::Running || retained->last_tick != 2",
             "retained->status != Status::Succeeded || retained->last_tick != 2"),
            ("runtime.reset(); return !view->sequence(70) && retained->actor == actor",
             "return !view->sequence(70) && retained->actor == actor"),
            ("return !view->sequence(70) && retained->actor == actor", "return retained->actor == actor"),
            ("retained->status == Status::Running && retained->last_tick == 2", "retained->last_tick == 2"),
            ("runtime.reset(); return !view->sequence(70) && retained->actor == actor",
             "return true; runtime.reset(); return !view->sequence(70) && retained->actor == actor"),
            ('{ 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 }, }',
             '{ 2, Event::Succeeded, "zeta", 1 }, }'),
        ))

    def test_checkpoint_ticks_continue_after_last_observer_exits(self):
        self.verify(check_ticks_without_observer, (
            ("{ const auto only_view = RestoredSequence::attach(*runtime, fresh, rows); "
             "if (!only_view || !only_view->sequence(70)) { return false; } }",
             "const auto only_view = RestoredSequence::attach(*runtime, fresh, rows); "
             "if (!only_view || !only_view->sequence(70)) { return false; }"),
            ("if (RestoredSequence::attach(*runtime, fresh, rows)) { return false; }", ""),
            ("FixedStep::Count tick = 2; tick <= 3;", "FixedStep::Count tick = 2; tick <= 2;"),
            ("if (!runtime->advance(10)) { return false; } const auto published = runtime->capture();",
             "const auto published = runtime->capture();"),
            (" || published->tick != tick", ""),
            (" || published->records != checkpoint.records", ""),
            (" || runtime->clock().completed() != tick", ""),
        ))


if __name__ == "__main__":
    unittest.main()
