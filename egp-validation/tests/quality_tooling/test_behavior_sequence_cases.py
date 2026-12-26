"""Source controls for the ordered, bounded native sequence fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world/behavior_sequence_cases.h"

# Both actors traverse the same authored occurrences, but pace entry differently.
WALK = (
    ("Entered", "start", 0), ("Entered", "zeta", 1),
    ("Entered", "leaf", 2), ("Succeeded", "leaf", 2),
    ("Succeeded", "zeta", 1), ("Entered", "alpha", 1),
    ("Entered", "leaf", 2), ("Succeeded", "leaf", 2),
    ("Succeeded", "alpha", 1), ("Succeeded", "start", 0),
)


def trace(ticks):
    return ", ".join(
        f'{{ {tick}, Event::{event}, "{task}", {depth} }}'
        for tick, (event, task, depth) in zip(ticks, WALK, strict=True)
    )


class BehaviorSequenceCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = compact(FIXTURE.read_text(encoding="utf-8"))
        cls.ordered = body(cls.source, "bool ordered()")
        cls.cancellation = body(cls.source, "bool cancellation()")

    def reject_edits(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            before, after = compact(before), compact(after)
            with self.subTest(replacement=after):
                self.assertEqual(source.count(before), 1)
                self.assertNotEqual(before, after)
                with self.assertRaises(AssertionError):
                    verify(source.replace(before, after, 1))

    def test_authored_order_binding_refusals_and_distinct_budgets(self):
        authored = '{ start, { "zeta", "alpha" }, {} }'
        self.reject_edits(
            body(self.source, "std::optional<CookedScene> cook(Shape shape)"),
            lambda source: require_order(
                source, '{ SceneSequenceId{ "alpha" }, { "leaf" }, {} }', authored,
                '{ SceneSequenceId{ "zeta" }, { "leaf" }, {} }',
            ),
            (authored, '{ start, { "alpha", "zeta" }, {} }'),
        )

        def verify(source):
            require_order(
                source, "cook(Shape::Cycle) || cook(Shape::Missing)",
                "const Handle a = world.find(70), b = world.find(20);",
                "unsupported->get()->scene != world.snapshot() || "
                "BehaviorSequence::bind(world, clock, *unsupported, a, left, 2) || "
                "BehaviorSequence::bind(world, clock, *product, a, right, 2) || "
                "BehaviorSequence::bind(world, clock, *product, a, left, 0) || "
                "BehaviorSequence::bind(world, clock, *product, a, left, 4097)",
                "auto fast = BehaviorSequence::bind(world, clock, *product, a, left, 2); "
                "auto slow = BehaviorSequence::bind(world, clock, *product, b, right, 1); product.reset();",
                "!fast || !slow || fast->actor() != a || slow->actor() != b || a == b",
            )

        self.reject_edits(
            self.ordered, verify,
            ("|| cook(Shape::Missing)", ""),
            ("BehaviorSequence::bind(world, clock, *unsupported, a, left, 2) ||", ""),
            ("BehaviorSequence::bind(world, clock, *product, a, right, 2) ||", ""),
            ("BehaviorSequence::bind(world, clock, *product, a, left, 0) ||", ""),
            ("a, left, 4097", "a, left, 4096"),
            ("b, right, 1", "b, right, 2"),
            ("b, right, 1", "a, left, 1"),
            ("product.reset();", ""),
        )

    def test_exact_paths_and_independent_progress_on_open_ticks(self):
        def verify(source):
            fast = trace((1, 1, 2, 2, 2, 2, 3, 3, 3, 3))
            slow = trace((1, 2, 3, 3, 3, 4, 5, 5, 5, 5))
            require_order(
                source,
                f"const SequenceTrace fast_path[]{{ {fast}, }};",
                f"const SequenceTrace slow_path[]{{ {slow}, }};",
                "fast->tick() != Status::Rejected || !matches(*fast, Status::Ready, 0, {})",
                "clock.begin_tick() != 1 || fast->tick() != Status::Running || fast->tick() != Status::Rejected",
                "!matches(*fast, Status::Running, 1, x.first(2)) || !matches(*slow, Status::Ready, 0, {}) || "
                "slow->tick() != Status::Running || !matches(*slow, Status::Running, 1, y.first(1)) || !clock.complete_tick(1)",
                "clock.begin_tick() != 2 || slow->tick() != Status::Running || "
                "!matches(*slow, Status::Running, 2, y.first(2)) || !matches(*fast, Status::Running, 1, x.first(2)) || "
                "fast->tick() != Status::Running || !matches(*fast, Status::Running, 2, x.first(6))",
                "clock.begin_tick() != 3 || fast->tick() != Status::Succeeded || "
                "!matches(*fast, Status::Succeeded, 3, x) || slow->tick() != Status::Running || "
                "!matches(*slow, Status::Running, 3, y.first(5))",
                "return clock.begin_tick() == 4 && fast->tick() == Status::Rejected && !fast->cancel() && "
                "slow->tick() == Status::Running && matches(*slow, Status::Running, 4, y.first(6))",
                "slow->tick() == Status::Succeeded && clock.complete_tick(5) && !clock.outstanding() && "
                "!slow->cancel() && matches(*slow, Status::Succeeded, 5, y) && matches(*fast, Status::Succeeded, 3, x)",
            )
            self.assertEqual(source.count("return"), 5)

        self.reject_edits(
            self.ordered, verify,
            ('{ 2, Event::Succeeded, "zeta", 1 },', ""),
            ('{ 4, Event::Entered, "alpha", 1 }', '{ 3, Event::Entered, "alpha", 1 }'),
            ("Status::Running, 2, x.first(6)", "Status::Running, 2, x.first(5)"),
            ("fast->tick() != Status::Running || fast->tick() != Status::Rejected", "fast->tick() != Status::Running"),
            ("|| !matches(*fast, Status::Running, 1, x.first(2)) ||\n fast->tick()", "|| fast->tick()"),
            ("&& !fast->cancel() &&", "&&"),
            ("&& matches(*fast, Status::Succeeded, 3, x);", ";"),
            ("const SequenceTrace fast_path[]", "return true; const SequenceTrace fast_path[]"),
        )

    def test_full_trace_comparison_rejects_extra_or_wrong_events(self):
        expected = """
            const auto actual = player.trace();
            if (player.status() != state || player.last_tick() != tick || actual.size() != expected.size()) {
                return false;
            }
            for (std::size_t i = 0; i < actual.size(); ++i) {
                const auto &a = actual[i];
                const auto &b = expected[i];
                if (a.tick != b.tick || a.event != b.event || a.task != b.task || a.depth != b.depth) {
                    return false;
                }
            }
            return true;
        """

        def verify(source):
            self.assertEqual(source, compact(expected))

        self.reject_edits(
            body(self.source, "bool matches("), verify,
            ("actual.size() != expected.size()", "actual.size() < expected.size()"),
            ("a.tick != b.tick ||", ""),
            ("a.event != b.event ||", ""),
            ("a.task != b.task ||", ""),
            ("|| a.depth != b.depth", ""),
        )

    def test_actor_and_target_retirement_emit_one_terminal_event_each(self):
        def verify(source):
            require_order(
                source,
                'const SequenceTrace before_entry[]{ { 0, Event::Cancelled, "start", 0 } };',
                "!stopped->cancel() || stopped->cancel() || stopped->tick() != Status::Rejected || "
                "!matches(*stopped, Status::Cancelled, 0, before_entry)",
                "auto owner = BehaviorSequence::bind(world, clock, *product, a, left, 2); "
                "auto follower = BehaviorSequence::bind(world, clock, *product, b, right, 1, a);",
                "!clock.complete_tick(1) || clock.begin_tick() != 2",
                "if (!scheduler.run(world,",
                "return Commands{ Destroy{ 70 }, Spawn{ { { 71, 40, { 0, 1, 0 } } } } };",
                "const Handle replacement = world.find(71);",
                "world.alive(a) || !world.alive(replacement) || replacement.slot != a.slot || "
                "replacement.epoch != a.epoch || replacement.generation == a.generation || "
                "!world.alive(b) || world.find(20) != b || follower->tick() != Status::Cancelled || "
                "owner->tick() != Status::Cancelled || !clock.complete_tick(2)",
                'const SequenceTrace lost_actor[]{ { 1, Event::Entered, "start", 0 }, '
                '{ 1, Event::Entered, "zeta", 1 }, { 2, Event::Cancelled, "zeta", 1 }, };',
                'const SequenceTrace lost_target[]{ { 1, Event::Entered, "start", 0 }, '
                '{ 2, Event::Cancelled, "start", 0 }, };',
                "return matches(*owner, Status::Cancelled, 2, lost_actor) && "
                "matches(*follower, Status::Cancelled, 2, lost_target);",
                "return terminal() && !owner->cancel() && !follower->cancel() && "
                "clock.advance(10) && clock.begin_tick() == 3 && owner->tick() == Status::Rejected && "
                "follower->tick() == Status::Rejected && clock.complete_tick(3) && terminal();",
            )
            self.assertEqual(source.count("return"), 8)

        self.reject_edits(
            self.cancellation, verify,
            ("|| stopped->cancel()", ""),
            ("b, right, 1, a", "b, right, 1, b"),
            ("Destroy{ 70 }", "Destroy{ 20 }"),
            ("world.alive(a) ||", ""),
            ("replacement.generation == a.generation", "replacement.generation != a.generation"),
            ("!world.alive(b) ||", ""),
            ('{ 2, Event::Cancelled, "zeta", 1 }', '{ 2, Event::Cancelled, "start", 0 }'),
            ("&& !follower->cancel()", ""),
            ("&& clock.complete_tick(3) && terminal();", "&& clock.complete_tick(3);"),
            ("const SequenceTrace lost_actor[]", "return true; const SequenceTrace lost_actor[]"),
        )

    def test_wrapper_requires_both_cases_even_on_failure(self):
        def verify(source):
            self.assertEqual(body(source, "bool run_behavior_sequence_cases()"), compact("""
                const bool traversal = egp::native_world_test::behavior_sequence_cases::ordered();
                const bool retirement = egp::native_world_test::behavior_sequence_cases::cancellation();
                return traversal && retirement;
            """))

        self.reject_edits(
            self.source, verify,
            ("retirement = egp::", "retirement = traversal && egp::"),
            ("return traversal && retirement;", "return traversal;"),
            ("return traversal && retirement;", "return retirement;"),
        )
