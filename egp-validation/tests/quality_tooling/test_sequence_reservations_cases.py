"""Portable source controls for the sequence reservation and retained trace fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "sequence_reservations_cases.h"
CAPTURE = (
    "inline std::optional<BehaviorSequenceState> capture(Scheduler &scheduler, Snapshot &rows, "
    "std::vector<StableId> &reservations)"
)
RESTORE = "inline std::unique_ptr<BehaviorSequence> restore(World &destination, FixedStep &clock, Scheduler &scheduler)"
RUN = "inline bool run()"
WRAPPER = "inline bool run_sequence_reservations_cases()"


class SequenceReservationsCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before, replacement=after):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_capture_retires_two_ids_without_changing_visible_rows(self):
        def verify(source):
            require_order(source, "inline constexpr StableId unloaded = 101;", "inline constexpr StableId destroyed = 200;")
            require_order(
                body(source, CAPTURE),
                "const auto actor = source.find(70); const auto target = source.find(20);",
                "if (!player || !base::step(source, clock, scheduler, *player, 1, Status::Running)) { return {}; }",
                "const Cell cell{ 7 };",
                "{ entry, {}, { { Placement{ 1 }, prefab, {}, cell } } },",
                "}, unloaded); CellLifecycle cells(source, draft); const auto ticket = cells.prepare(cell);",
                "if (!ticket || !cells.activate(ticket) || !cells.active(cell)) { return {}; }",
                "const auto placed = source.find(unloaded); const auto ordinary = source.create(destroyed);",
                """if (!source.alive(placed) || !source.alive(ordinary) || !source.destroy(ordinary) ||
                       !cells.deactivate(cell) || cells.active(cell) || source.alive(placed) || source.alive(ordinary) ||
                       source.find(70) != actor || source.find(20) != target) { return {}; }""",
                "rows = source.snapshot(); reservations = source.retired_ids();",
                """if (rows != product->get()->scene || reservations != std::vector<StableId>{ unloaded, destroyed }) {
                       return {};
                   } return BehaviorSequenceState::capture(*player);""",
            )

        self.check_mutations(
            verify,
            ("unloaded = 101", "unloaded = 0"),
            ("Placement{ 1 }, prefab, {}, cell", "Placement{ 1 }, prefab, {}, {}"),
            ("!cells.activate(ticket) ||", ""),
            ("!cells.deactivate(cell) ||", ""),
            ("!source.destroy(ordinary) ||", ""),
            ("source.find(20) != target", "false"),
            ("rows = source.snapshot();", "rows = product->get()->scene;"),
            ("reservations = source.retired_ids();", "reservations.clear();"),
            ("reservations != std::vector<StableId>{ unloaded, destroyed }", "reservations.empty()"),
        )

    def test_equal_rows_only_or_wrong_reservations_refuse_continuation(self):
        def verify(source):
            require_order(
                body(source, RESTORE),
                """if (!saved || saved->tick() != 1 || !equivalent || !equivalent->get() ||
                       equivalent->get()->scene != rows) { return {}; }""",
                """const auto refused = [&](World &world) {
                       const auto actor = world.find(70);
                       const auto target = world.find(20);
                       return world.snapshot() == rows && world.alive(actor) && world.alive(target) &&
                              !saved->resume(world, clock, *equivalent, actor, base::actor, target);
                   };""",
                """World bare, changed;
                   if (!bare.restore(rows) || !bare.retired_ids().empty() || !refused(bare) ||
                       !changed.restore_checkpoint(rows, { unloaded + 1, destroyed }) || !refused(changed) ||
                       !destination.restore_checkpoint(rows, reservations) || destination.snapshot() != rows ||
                       destination.retired_ids() != reservations) { return {}; }""",
                """return saved->resume(destination, clock, *equivalent,
                                        destination.find(70), base::actor, destination.find(20));""",
            )

        self.check_mutations(
            verify,
            ("world.snapshot() == rows &&", ""),
            ("world.alive(target) &&", ""),
            ("!saved->resume(world, clock", "saved->resume(world, clock"),
            ("!bare.retired_ids().empty() ||", ""),
            ("!refused(bare) ||", ""),
            ("unloaded + 1, destroyed", "unloaded, destroyed"),
            ("!refused(changed) ||", ""),
            ("!destination.restore_checkpoint(rows, reservations)", "!destination.restore(rows)"),
            ("destination.snapshot() != rows ||", ""),
            ("destination.retired_ids() != reservations", "false"),
            ("destination.find(70), base::actor, destination.find(20)", "bare.find(70), base::actor, bare.find(20)"),
        )

    def test_capture_and_resume_owners_expire_before_trace_observation(self):
        def verify(source):
            namespace = "namespace egp::native_world_test::sequence_reservations_cases"
            scoped = body(source, namespace)
            capture, restore, run = (body(scoped, signature) for signature in (CAPTURE, RESTORE, RUN))
            signatures = (CAPTURE, RESTORE, RUN)
            for signature in signatures:
                self.assertEqual(scoped.count(compact(signature)), 1)
            for function in (capture, restore, run):
                self.assertNotRegex(function, r"(?:^|[;{}])(?:thread_local|static)")
            require_order(capture, "World source; FixedStep clock(10, 1); const auto product = base::cook(false);",
                          "auto player = BehaviorSequence::bind(source, clock, *product, actor, base::actor, 2, target);",
                          "return BehaviorSequenceState::capture(*player);")
            require_order(restore, "Snapshot rows; std::vector<StableId> reservations;",
                          "const auto saved = capture(scheduler, rows, reservations);",
                          "const auto equivalent = base::cook(false);",
                          "return saved->resume(destination, clock, *equivalent,")
            require_order(run, "World world; auto clock = FixedStep::from_completed(10, 1, 1); Scheduler scheduler(2);",
                          "auto player = restore(world, *clock, scheduler);", "const auto trace = player->trace();")

        self.check_mutations(
            verify,
            ("World source;", "static World source;"),
            ("const auto product = base::cook(false);", "static const auto product = base::cook(false);"),
            ("auto player = BehaviorSequence::bind", "static auto player = BehaviorSequence::bind"),
            ("const auto saved = capture", "static const auto saved = capture"),
            ("const auto equivalent = base::cook(false);", "static const auto equivalent = base::cook(false);"),
            ("restore(world, *clock, scheduler)", "restore(world, *clock, scheduler, retained_owners)"),
        )

    def test_complete_trace_and_reservations_survive_to_terminal_state(self):
        def verify(source):
            require_order(
                body(source, RUN),
                """constexpr std::array<SequenceTrace, 10> expected{ {
                      { 1, Event::Entered, "start", 0 }, { 1, Event::Entered, "zeta", 1 },
                      { 2, Event::Entered, "leaf", 2 }, { 2, Event::Succeeded, "leaf", 2 },
                      { 2, Event::Succeeded, "zeta", 1 }, { 2, Event::Entered, "alpha", 1 },
                      { 3, Event::Entered, "leaf", 2 }, { 3, Event::Succeeded, "leaf", 2 },
                      { 3, Event::Succeeded, "alpha", 1 }, { 3, Event::Succeeded, "start", 0 },
                   } };""",
                """const auto prefix = [&](std::size_t count) {
                       const auto trace = player->trace();
                       return trace.size() == count &&
                              std::equal(trace.begin(), trace.end(), expected.begin(), expected.begin() + count);
                   };""",
                """return player && player->actor() == world.find(70) && player->status() == Status::Running &&
                          player->last_tick() == 1 && prefix(2) && world.create(unloaded) == Handle{} &&
                          world.create(destroyed) == Handle{} &&
                          base::step(world, *clock, scheduler, *player, 2, Status::Running) &&
                          prefix(6) && base::step(world, *clock, scheduler, *player, 3, Status::Succeeded) &&
                          prefix(10) && !BehaviorSequenceState::capture(*player) &&
                          world.retired_ids() == std::vector<StableId>{ unloaded, destroyed };""",
            )

        self.check_mutations(
            verify,
            ('{ 3, Event::Entered, "leaf", 2 }', '{ 3, Event::Entered, "leaf", 1 }'),
            ('{ 2, Event::Succeeded, "leaf", 2 }', '{ 2, Event::Entered, "leaf", 2 }'),
            ("std::equal(trace.begin(), trace.end(), expected.begin(), expected.begin() + count)", "true"),
            ("prefix(2) &&", ""),
            ("prefix(6) &&", ""),
            ("prefix(10) &&", ""),
            ("world.create(unloaded) == Handle{} &&", ""),
            ("world.create(destroyed) == Handle{} &&", ""),
            ("3, Status::Succeeded", "3, Status::Running"),
            ("!BehaviorSequenceState::capture(*player) &&", ""),
            ("world.retired_ids() == std::vector<StableId>{ unloaded, destroyed }", "true"),
        )

    def test_global_wrapper_propagates_the_fixture_result(self):
        def verify(source):
            self.assertEqual(source.count(compact(WRAPPER)), 1)
            namespace = "namespace egp::native_world_test::sequence_reservations_cases"
            self.assertNotIn(compact(WRAPPER), body(source, namespace))
            self.assertEqual(body(source, WRAPPER),
                             compact("return egp::native_world_test::sequence_reservations_cases::run();"))

        self.check_mutations(
            verify,
            ("return egp::native_world_test::sequence_reservations_cases::run();", "return true;"),
        )


if __name__ == "__main__":
    unittest.main()
