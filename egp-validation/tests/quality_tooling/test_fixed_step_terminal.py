"""Portable controls for FixedStep's terminal elapsed admission boundary."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


FIXED_STEP = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world/fixed_step.cpp"
MAX_COUNT = (1 << 64) - 1


def project(step, scheduled, partial, elapsed_room, elapsed):
    """Model admission arithmetic without dispatching ticks."""
    whole, fraction = divmod(elapsed, step)
    until_next = step - partial
    carry = fraction >= until_next
    tick_room = MAX_COUNT - scheduled
    if whole > tick_room or (whole == tick_room and carry):
        return None

    next_partial = fraction - until_next if carry else partial + fraction
    if elapsed > elapsed_room:
        return None
    remaining = elapsed_room - elapsed
    if next_partial and remaining < step - next_partial:
        return None
    return scheduled + whole + carry, next_partial, remaining


class FixedStepTerminalTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXED_STEP.read_text(encoding="utf-8"))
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


if __name__ == "__main__":
    unittest.main()
