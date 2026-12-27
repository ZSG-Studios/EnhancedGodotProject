"""Portable controls for FixedStep's terminal elapsed admission boundary."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXED_STEP = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world/fixed_step.cpp"
MAX_COUNT = (1 << 64) - 1


def project(step, scheduled, partial, elapsed_room, elapsed, *, clean_terminal=False):
    """Model admission arithmetic without dispatching ticks."""
    whole, fraction = divmod(elapsed, step)
    until_next = step - partial
    carry = fraction >= until_next
    tick_room = MAX_COUNT - scheduled
    if whole > tick_room or (whole == tick_room and carry):
        return None

    next_partial = fraction - until_next if carry else partial + fraction
    if clean_terminal and next_partial and tick_room - whole == carry:
        return None
    remaining = None
    if elapsed_room is not None:
        if elapsed > elapsed_room:
            return None
        remaining = elapsed_room - elapsed
        if next_partial and remaining < step - next_partial:
            return None
    return scheduled + whole + carry, next_partial, remaining


class FixedStepTerminalTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations, path=FIXED_STEP):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_terminal_admission_checks_before_synchronized_state_writes(self):
        def verify(source):
            self.assertEqual(body(source, "bool FixedStep::advance("), compact("""
                if (!valid() || begun_count != completed_count) { return false; }
                if (paused_flag) { return true; }

                const Count whole = elapsed / step;
                const Count fraction = elapsed % step;
                const Count until_next = step - partial;
                const bool carry = fraction >= until_next;
                const Count room = (std::numeric_limits<Count>::max)() - scheduled_count;
                if (whole > room || (whole == room && carry)) { return false; }

                const Count next_partial = carry ? fraction - until_next : partial + fraction;
                if (require_clean_terminal && next_partial && room - whole == static_cast<Count>(carry)) {
                    return false;
                }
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
            """))

        self.check_mutations(
            verify,
            ("if (paused_flag) { return true; }", ""),
            ("|| (whole == room && carry)", ""),
            ("require_clean_terminal && next_partial", "next_partial"),
            ("if (require_clean_terminal && next_partial",
             "partial = next_partial; if (require_clean_terminal && next_partial"),
            ("require_clean_terminal && next_partial &&", "require_clean_terminal &&"),
            ("room - whole == static_cast<Count>(carry)", "room == static_cast<Count>(carry)"),
            ("room - whole == static_cast<Count>(carry)", "room - whole == 0"),
            ("room - whole == static_cast<Count>(carry)", "room - whole >= static_cast<Count>(carry)"),
            ("if (require_clean_terminal && next_partial && room - whole == static_cast<Count>(carry)) { return false; }", ""),
            ("partial + fraction;", "partial + elapsed;"),
            ("if (elapsed > *elapsed_room) { return false; }", ""),
            ("const Count remaining = *elapsed_room - elapsed;",
             "const Count remaining = *elapsed_room - elapsed - partial;"),
            ("if (next_partial && remaining < step - next_partial) { return false; }", ""),
            ("remaining < step - next_partial", "remaining <= step - next_partial"),
            ("remaining < step - next_partial", "remaining < next_partial"),
            ("if (next_partial && remaining < step - next_partial) { return false; } *elapsed_room = remaining;",
             "*elapsed_room = remaining; if (next_partial && remaining < step - next_partial) { return false; }"),
            ("*elapsed_room = remaining;", ""),
            ("partial = next_partial; scheduled_count += whole + (carry ? 1 : 0);",
             "partial = next_partial; if (elapsed == 0) { return false; } scheduled_count += whole + (carry ? 1 : 0);"),
            ("budget = limit;", "if (elapsed) { budget = limit; }"),
        )

    def test_debt_dispatch_and_acknowledgement_do_not_charge_elapsed_room(self):
        def verify(source):
            self.assertEqual(body(source, "FixedStep::Count FixedStep::begin_tick()"), compact("""
                if (paused_flag || budget == 0 || begun_count != completed_count || begun_count == scheduled_count) {
                    return 0;
                }
                --budget;
                return ++begun_count;
            """))
            self.assertEqual(body(source, "bool FixedStep::complete_tick("), compact("""
                if (begun_count == completed_count || tick != begun_count) { return false; }
                completed_count = tick;
                return true;
            """))

        self.check_mutations(
            verify,
            ("--budget;", "--budget; if (elapsed_room) { *elapsed_room -= step; }"),
            ("|| begun_count == scheduled_count", ""),
            ("completed_count = tick; return true;", "completed_count = tick; if (elapsed_room) { *elapsed_room -= step; } return true;"),
        )

    def test_terminal_examples_preserve_a_reachable_barrier(self):
        now = MAX_COUNT - 3
        room = MAX_COUNT - now
        self.assertIsNone(project(2, 0, 0, room, 3))
        self.assertEqual(project(2, 0, 0, room, 2), (1, 0, 1))
        self.assertEqual(project(2, 1, 0, 1, 0), (1, 0, 1))
        self.assertEqual(project(1, 1, 0, 1, 1), (2, 0, 0))
        self.assertEqual(now + 2 + 1, MAX_COUNT)
        self.assertIsNone(project(1, 2, 0, 0, 1))

        self.assertEqual(project(4, 1, 0, 12, 11), (3, 3, 1))
        self.assertIsNone(project(4, 3, 3, 1, 2))
        self.assertEqual(project(4, 3, 3, 1, 0), (3, 3, 1))
        self.assertEqual(project(4, 3, 3, 1, 1), (4, 0, 0))
        self.assertIsNone(project(4, 4, 0, 0, 1))

    def test_split_arithmetic_matches_the_rounded_barrier_bound(self):
        for step in range(1, 17):
            for partial in range(step):
                for elapsed_room in range(17):
                    for elapsed in range(18):
                        total = partial + elapsed
                        rounded = ((total + step - 1) // step) * step
                        admissible = elapsed <= elapsed_room and rounded <= partial + elapsed_room
                        expected = (total // step, total % step, elapsed_room - elapsed) if admissible else None
                        self.assertEqual(project(step, 0, partial, elapsed_room, elapsed), expected)
        self.assertIsNone(project(MAX_COUNT, MAX_COUNT, MAX_COUNT - 1, 1, 1))
        self.assertEqual(project(MAX_COUNT, MAX_COUNT - 1, MAX_COUNT - 1, 1, 1), (MAX_COUNT, 0, 0))


    def test_only_successful_timer_owners_enable_private_terminal_policy(self):
        def verify_header(source):
            public, private = body(source, "class FixedStep").split("private:")
            self.assertNotIn("require_clean_terminal", public)
            self.assertNotRegex(private, r"public:|protected:")
            self.assertEqual(private.count("require_clean_terminal"), 1)
            require_order(private, "friend class RuntimeTimers;", "bool require_clean_terminal = false;")

        self.check_mutations(
            verify_header,
            ("bool require_clean_terminal = false;", "bool require_clean_terminal = true;"),
            ("bool require_clean_terminal = false;", "public: bool require_clean_terminal = false;"),
            ("bool require_clean_terminal = false;", ""),
            path=FIXED_STEP.with_suffix(".h"),
        )

        def verify_owner(source):
            self.assertEqual(source.count("require_clean_terminal"), 2)
            require_order(
                body(source, "RuntimeTimers::attach_impl("),
                """if (!owner->bind(*runtime.world(), *runtime.clock())) { return std::nullopt; }
                   RuntimeTimers result(*owner);
                   runtime.completion = std::move(owner);
                   runtime.timer->require_clean_terminal = true;
                   return result;""",
            )
            require_order(
                body(source, "RuntimeTimers::restore_impl("),
                """auto runtime = RestoredRuntime::create_impl(registry, saved.world(), clock, workers,
                       std::move(systems), std::move(policy), std::move(owner));
                   if (!runtime) { return std::nullopt; }
                   runtime->timer->elapsed_room = room;
                   runtime->timer->require_clean_terminal = true;
                   return TimedReceiver{ std::move(runtime), std::move(result) };""",
            )

        self.check_mutations(
            verify_owner,
            ("runtime.timer->require_clean_terminal = true;", ""),
            ("runtime->timer->require_clean_terminal = true;", "clock->require_clean_terminal = true;"),
            (
                "runtime.completion = std::move(owner); runtime.timer->require_clean_terminal = true;",
                "runtime.timer->require_clean_terminal = true; runtime.completion = std::move(owner);",
            ),
            (
                "if (!runtime) { return std::nullopt; } runtime->timer->elapsed_room = room;",
                "runtime->timer->elapsed_room = room; if (!runtime) { return std::nullopt; }",
            ),
            path=FIXED_STEP.with_name("runtime_timers.cpp"),
        )

    def test_last_ordinal_needs_a_clean_fraction_only_for_paired_clocks(self):
        for scheduled, partial, elapsed, ordinary, paired in (
            (MAX_COUNT, 0, 1, (MAX_COUNT, 1, None), None),
            (MAX_COUNT, 0, 0, (MAX_COUNT, 0, None), (MAX_COUNT, 0, None)),
            (MAX_COUNT - 1, 0, 5, (MAX_COUNT, 1, None), None),
            (MAX_COUNT - 1, 1, 4, (MAX_COUNT, 1, None), None),
            (MAX_COUNT - 1, 3, 2, (MAX_COUNT, 1, None), None),
            (MAX_COUNT - 1, 3, 1, (MAX_COUNT, 0, None), (MAX_COUNT, 0, None)),
            (MAX_COUNT - 1, 3, 5, None, None),
            (MAX_COUNT - 2, 1, 4, (MAX_COUNT - 1, 1, None), (MAX_COUNT - 1, 1, None)),
        ):
            with self.subTest(scheduled=scheduled, partial=partial, elapsed=elapsed):
                self.assertEqual(project(4, scheduled, partial, None, elapsed), ordinary)
                self.assertEqual(project(4, scheduled, partial, None, elapsed, clean_terminal=True), paired)

        # Debt already scheduled consumes ordinal room, even with budget left to drain.
        completed, debt, partial, room = MAX_COUNT - 3, 2, 3, 9
        scheduled = completed + debt
        self.assertIsNone(project(4, scheduled, partial, room, 2, clean_terminal=True))
        self.assertEqual(project(4, scheduled, partial, room, 0, clean_terminal=True), (scheduled, 3, 9))
        self.assertEqual(project(4, scheduled, partial, room, 1, clean_terminal=True), (MAX_COUNT, 0, 8))
        self.assertEqual(project(4, MAX_COUNT, 0, 8, 0, clean_terminal=True), (MAX_COUNT, 0, 8))

    def test_ordinal_guard_matches_floor_and_ceiling_bounds(self):
        for step in range(1, 9):
            for partial in range(step):
                for headroom in range(6):
                    scheduled = MAX_COUNT - headroom
                    for elapsed in range(17):
                        whole, remainder = divmod(partial + elapsed, step)
                        for paired in (False, True):
                            required = whole + int(paired and remainder != 0)
                            expected = (scheduled + whole, remainder, None) if required <= headroom else None
                            self.assertEqual(project(step, scheduled, partial, None, elapsed, clean_terminal=paired), expected)
        for paired in (False, True):
            self.assertEqual(
                project(MAX_COUNT, MAX_COUNT - 1, MAX_COUNT - 1, None, 1, clean_terminal=paired),
                (MAX_COUNT, 0, None),
            )
        self.assertIsNone(project(MAX_COUNT, MAX_COUNT - 1, MAX_COUNT - 1, None, 2, clean_terminal=True))


if __name__ == "__main__":
    unittest.main()
