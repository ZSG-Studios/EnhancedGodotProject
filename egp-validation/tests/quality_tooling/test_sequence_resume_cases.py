"""Portable source controls for the restored sequence continuation fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "sequence_resume_cases.h"
PRODUCER = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world" / "behavior_sequence.cpp"


class SequenceResumeCasesTests(unittest.TestCase):
    def check_mutations(self, verify, *mutations, path=FIXTURE):
        source = compact(path.read_text(encoding="utf-8"))
        verify(source)
        for original, replacement in mutations:
            with self.subTest(mutation=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(replacement), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_independent_cooks_differ_only_by_ordered_definition_for_negative(self):
        def verify(source):
            require_order(
                body(source, "inline std::optional<CookedScene> cook("),
                """{ { SceneSequenceId{ "leaf" }, {}, {} },
                     { SceneSequenceId{ "alpha" }, { "leaf" }, {} },
                     { start, { "zeta", "alpha" }, {} },
                     { SceneSequenceId{ "zeta" }, { "leaf" }, {} } },""",
                "if (reversed) { auto &edges = roles.sequences[2].child_ids; std::swap(edges[0], edges[1]); }",
                """auto draft = Draft::rehydrate(std::move(scene), { { root, 40 }, { actor, 70 }, { target, 20 } }, {}, 70);
                if (!draft) { return {}; }
                const History history(std::move(*draft));
                return cook_entry(history, CookSelection(history, history.revision(), entry, instance, root, 40,
                       { { root, 40 }, { actor, 70 } }));""",
            )
            require_order(
                body(source, "inline bool fork_and_resume()"),
                "auto product = cook(false);",
                "auto fresh = cook(false); const auto reordered = cook(true);",
                """fresh->get() == product->get() || fresh->get()->scene != rows || reordered->get()->scene != rows""",
                "saved->resume(restored, *resumed_clock, *reordered, owner, actor, target)) { return false; }",
                "auto resumed = saved->resume(restored, *resumed_clock, *fresh, owner, actor, target);",
            )

        self.check_mutations(
            verify,
            ('{ start, { "zeta", "alpha" }, {} }', '{ start, { "alpha", "zeta" }, {} }'),
            ("std::swap(edges[0], edges[1]);", ""),
            ("roles.sequences[2].child_ids", "roles.sequences[1].child_ids"),
            ("{ { root, 40 }, { actor, 70 }, { target, 20 } }", "{ { root, 40 }, { actor, 20 }, { target, 70 } }"),
            ("auto fresh = cook(false);", "auto fresh = product;"),
            ("const auto reordered = cook(true);", "const auto reordered = cook(false);"),
            ("fresh->get() == product->get() ||", ""),
            ("|| reordered->get()->scene != rows", ""),
            ("*reordered, owner, actor, target", "*fresh, owner, actor, target"),
        )

    def test_restores_stable_actor_and_rejects_skipped_path_and_foreign_handles(self):
        def verify(source):
            require_order(
                body(source, "inline bool fork_and_resume()"),
                """const auto old_actor = original.find(70);
                const auto old_target = original.find(20);
                auto player = BehaviorSequence::bind(original, clock, *product, old_actor, actor, 2, old_target);
                if (!player || !step(original, clock, scheduler, *player, 1, Status::Running)) { return false; }""",
                """const auto saved = BehaviorSequenceState::capture(*player);
                if (!saved || saved->tick() != 1 || saved->next != 2 || saved->open != std::vector<std::size_t>{ 0, 1 } ||
                    saved->resume(original, clock, *product, old_actor, actor, old_target)) { return false; }""",
                """const auto rows = original.snapshot();
                const auto retired = original.retired_ids();
                World restored;
                const auto epoch = restored.epoch();
                auto resumed_clock = FixedStep::from_completed(10, 1, saved->tick());""",
                """!restored.spawn_batch(rows) || restored.snapshot() != rows ||
                    saved->resume(restored, *resumed_clock, *fresh, restored.find(70), actor, restored.find(20)) ||
                    !restored.restore_checkpoint(rows, retired) || restored.epoch() == epoch ||
                    restored.epoch() == original.epoch() || restored.alive(old_actor) || restored.alive(old_target)) { return false; }""",
                """const auto owner = restored.find(70);
                const auto target = restored.find(20);
                if (!restored.alive(owner) || !restored.alive(target) || restored.id(owner) != 70 || restored.id(target) != 20 ||
                    saved->resume(restored, *resumed_clock, *fresh, owner, root, target) ||
                    saved->resume(restored, *resumed_clock, *fresh, old_actor, actor, target) ||
                    saved->resume(restored, *resumed_clock, *fresh, owner, actor, old_target) ||
                    saved->resume(restored, *resumed_clock, *fresh, owner, actor) ||
                    saved->resume(restored, *resumed_clock, *fresh, owner, actor, restored.find(40)) ||
                    saved->resume(restored, *resumed_clock, *reordered, owner, actor, target)) { return false; }""",
                """auto wrong_path = *saved;
                wrong_path.open = { 0, 3 };
                auto skipped = wrong_path;
                skipped.next = 4;
                auto past_end = *saved;
                past_end.next = 6;
                if (wrong_path.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||
                    skipped.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||
                    past_end.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||
                    restored.snapshot() != rows || resumed_clock->begun() != 1 || resumed_clock->completed() != 1) {
                    return false;
                }""",
                """auto resumed = saved->resume(restored, *resumed_clock, *fresh, owner, actor, target);
                if (!resumed || resumed->actor() != owner || !same_progress(*player, *resumed)) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("const auto old_actor = original.find(70);", "const auto old_actor = original.find(40);"),
            ("|| saved->next != 2", ""),
            ("saved->resume(original, clock, *product, old_actor, actor, old_target)", "false"),
            ("saved->resume(restored, *resumed_clock, *fresh, restored.find(70), actor, restored.find(20)) ||", ""),
            ("!restored.restore_checkpoint(rows, retired)", "!restored.restore_checkpoint(rows, {})"),
            ("|| restored.epoch() == original.epoch()", ""),
            ("|| restored.alive(old_actor)", ""),
            ("|| restored.id(owner) != 70", ""),
            ("saved->resume(restored, *resumed_clock, *fresh, old_actor, actor, target) ||", ""),
            ("saved->resume(restored, *resumed_clock, *fresh, owner, actor) ||", ""),
            ("saved->resume(restored, *resumed_clock, *fresh, owner, actor, restored.find(40)) ||", ""),
            ("wrong_path.open = { 0, 3 };", "wrong_path.open = { 0, 1 };"),
            ("skipped.next = 4;", "skipped.next = 2;"),
            ("skipped.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||", ""),
            ("past_end.resume(restored, *resumed_clock, *fresh, owner, actor, target) ||", ""),
            ("|| resumed_clock->completed() != 1", ""),
            ("|| resumed->actor() != owner", ""),
        )

    def test_scheduled_target_loss_cancels_once_and_missing_target_refuses_resume(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool step("), compact("""
                return clock.advance(10) && clock.begin_tick() == tick &&
                    scheduler.run(world, {
                        { Phase::Simulate, 1, [retire_target](const Snapshot &) {
                            return retire_target ? Commands{ Destroy{ 20 } } : Commands{};
                        } },
                    }) && player.tick() == expected && player.last_tick() == tick && clock.complete_tick(tick);
            """))
            require_order(
                body(source, "inline bool fork_and_resume()"),
                """World lost;
                auto loss_clock = FixedStep::from_completed(10, 1, saved->tick());
                if (!loss_clock || !lost.restore_checkpoint(rows, retired)) { return false; }
                const auto doomed = lost.find(20);
                auto interrupted = saved->resume(lost, *loss_clock, *fresh, lost.find(70), actor, doomed);
                if (!interrupted || !step(lost, *loss_clock, scheduler, *interrupted, 2, Status::Cancelled, true) ||
                    lost.alive(doomed) || !lost.alive(interrupted->actor()) || interrupted->trace().size() != 3 ||
                    interrupted->trace().back() != SequenceTrace{ 2, Event::Cancelled, "zeta", 1 } ||
                    interrupted->cancel() || BehaviorSequenceState::capture(*interrupted)) { return false; }""",
                """World missing;
                if (!missing.restore_checkpoint(lost.snapshot(), lost.retired_ids()) || !missing.alive(missing.find(70)) ||
                    missing.alive(missing.find(20)) ||
                    saved->resume(missing, *resumed_clock, *fresh, missing.find(70), actor, missing.find(20))) { return false; }""",
            )

        self.check_mutations(
            verify,
            ("Commands{ Destroy{ 20 } }", "Commands{}"),
            ("Commands{ Destroy{ 20 } }", "Commands{ Destroy{ 70 } }"),
            ("player.tick() == expected", "player.status() == expected"),
            ("&& clock.complete_tick(tick)", ""),
            ("Status::Cancelled, true", "Status::Cancelled, false"),
            ("lost.alive(doomed) ||", ""),
            ("|| !lost.alive(interrupted->actor())", ""),
            ("|| interrupted->trace().size() != 3", ""),
            ('Event::Cancelled, "zeta", 1', 'Event::Cancelled, "start", 0'),
            ("interrupted->cancel() ||", ""),
            ("|| BehaviorSequenceState::capture(*interrupted)", ""),
            ("missing.restore_checkpoint(lost.snapshot(), lost.retired_ids())", "missing.restore_checkpoint(rows, retired)"),
            ("saved->resume(missing, *resumed_clock, *fresh, missing.find(70), actor, missing.find(20))", "false"),
        )

    def test_resumed_progress_agrees_until_success_and_terminal_capture_is_refused(self):
        def verify(source):
            self.assertEqual(body(source, "inline bool same_progress("), compact("""
                return original.status() == resumed.status() && original.last_tick() == resumed.last_tick() &&
                    std::equal(original.trace().begin(), original.trace().end(), resumed.trace().begin(), resumed.trace().end());
            """))
            run = body(source, "inline bool fork_and_resume()")
            self.assertNotIn("returntrue;", run)
            self.assertTrue(run.endswith(compact("""
                product.reset(); fresh.reset();
                if (!step(original, clock, scheduler, *player, 2, Status::Running) ||
                    !step(restored, *resumed_clock, scheduler, *resumed, 2, Status::Running) ||
                    !same_progress(*player, *resumed) || resumed->trace().size() != 6 ||
                    resumed->trace()[2] != SequenceTrace{ 2, Event::Entered, "leaf", 2 }) { return false; }
                const auto second = BehaviorSequenceState::capture(*resumed);
                return second && second->tick() == 2 && second->next == 4 && second->open == std::vector<std::size_t>{ 0, 3 } &&
                    step(original, clock, scheduler, *player, 3, Status::Succeeded) &&
                    step(restored, *resumed_clock, scheduler, *resumed, 3, Status::Succeeded) &&
                    same_progress(*player, *resumed) && resumed->trace().size() == 10 &&
                    resumed->trace().back() == SequenceTrace{ 3, Event::Succeeded, "start", 0 } &&
                    !BehaviorSequenceState::capture(*resumed) && original.snapshot() == restored.snapshot() &&
                    restored.alive(target) && !clock.outstanding() && !resumed_clock->outstanding();
            """)))
            self.assertEqual(body(source, "inline bool run_sequence_resume_cases()"),
                             "returnegp::native_world_test::sequence_resume_cases::fork_and_resume();")

        self.check_mutations(
            verify,
            ("original.status() == resumed.status() &&", ""),
            ("resumed.trace().begin(), resumed.trace().end()", "original.trace().begin(), original.trace().end()"),
            ("product.reset(); fresh.reset();", "product.reset();"),
            ("!step(restored, *resumed_clock, scheduler, *resumed, 2, Status::Running)", "false"),
            ("|| resumed->trace().size() != 6", ""),
            ("&& second->next == 4", ""),
            ("&& second->open == std::vector<std::size_t>{ 0, 3 }", ""),
            ("*resumed, 3, Status::Succeeded", "*resumed, 2, Status::Succeeded"),
            ('resumed->trace().back() == SequenceTrace{ 3, Event::Succeeded, "start", 0 }', "true"),
            ("!BehaviorSequenceState::capture(*resumed) &&", ""),
            ("&& original.snapshot() == restored.snapshot()", ""),
            ("const auto second = BehaviorSequenceState::capture(*resumed);",
             "return true; const auto second = BehaviorSequenceState::capture(*resumed);"),
            ("return egp::native_world_test::sequence_resume_cases::fork_and_resume();", "return true;"),
        )


    def test_terminal_guards_precede_any_additional_trace_output(self):
        def verify(source):
            tick = body(source, "SequenceStatus BehaviorSequence::tick()")
            guard = compact("""
                const auto current = clock.begun();
                if ((state != SequenceStatus::Ready && state != SequenceStatus::Running) ||
                    clock.completed() != last || current <= last || current > clock.scheduled()) {
                    return SequenceStatus::Rejected;
                }
            """)
            self.assertTrue(tick.startswith(guard))
            require_order(tick, "last = current;", "events.push_back({ current, SequenceEvent::Entered,")
            cancel = body(source, "bool BehaviorSequence::cancel()")
            self.assertTrue(cancel.startswith(compact("""
                if (state != SequenceStatus::Ready && state != SequenceStatus::Running) { return false; }
            """)))
            require_order(cancel, "events.push_back({ clock.begun(), SequenceEvent::Cancelled,",
                          "state = SequenceStatus::Cancelled;", "return true;")

        self.check_mutations(
            verify,
            ("(state != SequenceStatus::Ready && state != SequenceStatus::Running) ||", ""),
            ("return SequenceStatus::Rejected;",
             "events.push_back({ current, SequenceEvent::Entered, {}, 0 }); return SequenceStatus::Rejected;"),
            ("if (state != SequenceStatus::Ready && state != SequenceStatus::Running) { return false; }", ""),
            ("if (state != SequenceStatus::Ready && state != SequenceStatus::Running) { return false; }",
             "if (state != SequenceStatus::Ready && state != SequenceStatus::Running) { "
             "events.push_back({ clock.begun(), SequenceEvent::Cancelled, {}, 0 }); return false; }"),
            path=PRODUCER,
        )

if __name__ == "__main__":
    unittest.main()
