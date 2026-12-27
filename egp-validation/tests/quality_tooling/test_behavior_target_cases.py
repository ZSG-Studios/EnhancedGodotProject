"""Portable source controls for the native authored behavior target fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "behavior_target_cases.h"
AUTHOR = "inline std::optional<BehaviorLaunch> author("
EXERCISE = "inline bool exercise("


class BehaviorTargetCasesTests(unittest.TestCase):
    def assert_mutations(self, check, *mutations):
        source = compact(FIXTURE.read_text(encoding="utf-8"))
        check(source)
        for old, new in mutations:
            with self.subTest(old=old, new=new):
                original, replacement = compact(old), compact(new)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    check(source.replace(original, replacement, 1))

    def test_shared_labels_and_positions_do_not_replace_distinct_full_target_bindings(self):
        def check(source):
            require_order(body(source, AUTHOR), """
                const Key first{ host, {}, Object{ 4 } }, second{ host, {}, Object{ 5 } };
                const SceneTreeId tree{ "shared" };
            """,
                '{ follower, "follower", SceneNodeRole::behavior_player, tree }',
                '{ neighbor, "neighbor", SceneNodeRole::behavior_player, tree }', """
                { first.object, root.object, { 3, 0, 0 }, "Target" },
                { second.object, root.object, { 3, 0, 0 }, "Target" },
            """, """
                const std::map<Key, StableId> assigned{ { root, 40 }, { follower, 20 }, { neighbor, 70 } };
                auto ids = assigned;
                ids.emplace(first, 90);
                ids.emplace(second, 89);
            """, """
                BehaviorBinding a{ follower, 20, tree, 1, TargetField{ first, 90 } };
                BehaviorBinding b{ neighbor, 70, tree, 1, TargetField{ second, 89 } };
                const auto accepts = [&](const BehaviorBinding &candidate) {
                    return cook_behavior(history, selection, { b, candidate }).has_value();
                };
            """, """
                if (cook_behavior(history, foreign, { b, a }) || cook_behavior(history, selection, { b }) || accepts(b) ||
                    cook_behavior(history, selection, { b, a, a }) || cook_behavior(history, selection, { b, a, unassigned }) ||
                    accepts(unassigned) || accepts({ follower, 70, tree, 1, a.target }) ||
                    accepts({ follower, 20, SceneTreeId{ "other" }, 1, a.target }) ||
                    accepts({ follower, 20, tree, 0, a.target }) ||
                    accepts({ follower, 20, tree, BehaviorSequence::max_visits + 1, a.target }) ||
                    accepts({ follower, 20, tree, 1, TargetField{ second, 90 } }) ||
                    accepts({ follower, 20, tree, 1, TargetField{ first, 89 } }) ||
                    accepts({ follower, 20, tree, 1, TargetField{ Key{ host, {}, Object{ 99 } }, 90 } }) ||
                    accepts({ follower, 20, tree, 1, TargetField{ Key{ Instance{ 8 }, {}, first.object }, 90 } })) {
                    return {};
                }
                if (route == Route::Swapped) { std::swap(a.target, b.target); }
                else if (route == Route::Disengaged) { a.target.reset(); }
                auto launch = cook_behavior(history, selection, { b, a });
            """)

        self.assert_mutations(
            check,
            ('{ second.object, root.object, { 3, 0, 0 }, "Target" }', '{ second.object, root.object, { 4, 0, 0 }, "Other" }'),
            ("ids.emplace(second, 89);", "ids.emplace(second, 90);"),
            ("cook_behavior(history, selection, { b, candidate })", "cook_behavior(history, selection, { candidate, b })"),
            ("cook_behavior(history, foreign, { b, a }) ||", ""),
            ("cook_behavior(history, selection, { b }) ||", ""),
            ("accepts({ follower, 20, tree, 0, a.target }) ||", ""),
            ("accepts({ follower, 20, tree, BehaviorSequence::max_visits + 1, a.target }) ||", ""),
            ("accepts({ follower, 20, tree, 1, TargetField{ second, 90 } }) ||", ""),
            ("accepts({ follower, 20, tree, 1, TargetField{ first, 89 } }) ||",
             "accepts({ follower, 20, tree, 1, TargetField{ second, 89 } }) ||"),
            ("std::swap(a.target, b.target);", "std::swap(a.target->expected, b.target->expected);"),
            ("a.target.reset();", "b.target.reset();"),
            ("auto launch = cook_behavior(history, selection, { b, a });",
             "auto launch = cook_behavior(history, selection, { a, b });"),
        )

    def test_valid_same_label_target_under_another_root_is_refused(self):
        def check(source):
            require_order(
                body(source, AUTHOR),
                """const Instance host{ 7 };
                const Key root{ host, {}, Object{ 1 } }, follower{ host, {}, Object{ 2 } }, neighbor{ host, {}, Object{ 3 } };
                const Key other_root{ host, {}, Object{ 6 } }, outside{ host, {}, Object{ 7 } };""",
                """{ first.object, root.object, { 3, 0, 0 }, "Target" },
                { second.object, root.object, { 3, 0, 0 }, "Target" },
                { other_root.object, {}, {}, "Other root" },
                { outside.object, other_root.object, { 3, 0, 0 }, "Target" },""",
                """const std::map<Key, StableId> assigned{ { root, 40 }, { follower, 20 }, { neighbor, 70 } };
                auto ids = assigned;
                ids.emplace(first, 90);
                ids.emplace(second, 89);
                ids.emplace(other_root, 80);
                ids.emplace(outside, 81);
                auto draft = Draft::rehydrate(std::move(scene), ids, {}, 90);
                if (!draft) { return {}; }
                History history(std::move(*draft));
                const CookSelection selection(history, history.revision(), entry, host, root, 40, assigned);""",
                """BehaviorBinding a{ follower, 20, tree, 1, TargetField{ first, 90 } };
                BehaviorBinding b{ neighbor, 70, tree, 1, TargetField{ second, 89 } };
                const auto accepts = [&](const BehaviorBinding &candidate) {
                    return cook_behavior(history, selection, { b, candidate }).has_value();
                };""",
                """const auto cooked = cook_entry(history, selection);
                const auto inside_member = history.current().member(90);
                const auto outside_member = history.current().member(81);
                if (!cooked || !cooked->get() || cooked->get()->root != 40 ||
                    history.current().id(first) != 90 || history.current().id(outside) != 81 ||
                    !inside_member || !outside_member || inside_member->owner != host || outside_member->owner != host ||
                    inside_member->placed_root != 40 || outside_member->placed_root != 80) { return {}; }""",
                """const auto &rows = cooked->get()->scene;
                const auto present = [&](Record expected) {
                    return std::find(rows.begin(), rows.end(), expected) != rows.end();
                };
                if (!present({ 80, 0, {} }) || !present({ 81, 80, { 3, 0, 0 } }) || !present({ 90, 40, { 3, 0, 0 } }) ||
                    !accepts(a) || accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })) { return {}; }""",
            )

        self.assert_mutations(
            check,
            ("outside{ host, {}, Object{ 7 } }", "outside{ Instance{ 8 }, {}, Object{ 7 } }"),
            ('{ other_root.object, {}, {}, "Other root" }', '{ other_root.object, root.object, {}, "Other root" }'),
            ('{ outside.object, other_root.object, { 3, 0, 0 }, "Target" }',
             '{ outside.object, root.object, { 3, 0, 0 }, "Target" }'),
            ('{ outside.object, other_root.object, { 3, 0, 0 }, "Target" }',
             '{ outside.object, other_root.object, { 4, 0, 0 }, "Other" }'),
            ("ids.emplace(outside, 81);", ""),
            ("|| history.current().id(outside) != 81", ""),
            ("|| outside_member->owner != host", ""),
            ("|| outside_member->placed_root != 80", ""),
            ("|| !present({ 81, 80, { 3, 0, 0 } })", ""),
            ("|| !present({ 90, 40, { 3, 0, 0 } })", ""),
            ("!accepts(a) || accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })",
             "accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })"),
            ("|| accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })", ""),
            ("|| accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })",
             "|| !accepts({ follower, 20, tree, 1, TargetField{ outside, 81 } })"),
            ("TargetField{ outside, 81 }", "TargetField{ Key{ host, {}, Object{ 99 } }, 81 }"),
            ("TargetField{ outside, 81 }", "TargetField{ outside, 90 }"),
            ("TargetField{ outside, 81 }", "std::nullopt"),
        )

    def test_edit_and_undo_leave_old_selection_stale_but_fresh_selection_works(self):
        def check(source):
            require_order(body(source, AUTHOR), """
                auto launch = cook_behavior(history, selection, { b, a });
                if (!launch || !history.commit(history.revision(), { Rename{ entry, first.object, "Changed" } }) ||
                    accepts(a) || !history.undo(history.revision()) || accepts(a)) { return {}; }
                const CookSelection current(history, history.revision(), entry, host, root, 40, assigned);
                if (!cook_behavior(history, current, { b, a })) { return {}; }
                return launch;
            """)

        self.assert_mutations(
            check,
            ('!history.commit(history.revision(), { Rename{ entry, first.object, "Changed" } }) ||', ""),
            ("accepts(a) || !history.undo(history.revision())", "!history.undo(history.revision())"),
            ("!history.undo(history.revision()) || accepts(a)", "!history.undo(history.revision())"),
            ("current(history, history.revision(), entry", "current(history, other.revision(), entry"),
            ("!cook_behavior(history, current, { b, a })", "!cook_behavior(history, selection, { b, a })"),
            ("return launch;", "return cook_behavior(history, current, { b, a });"),
        )

    def test_owned_launch_orders_actors_and_only_the_targeted_actor_cancels(self):
        def check(source):
            require_order(body(source, EXERCISE), """
                Standalone session;
                {
                    const auto launch = author(route);
                    if (!launch || launch->limits().size() != 2) { return false; }
                    const auto &a = launch->limits()[0];
                    const auto &b = launch->limits()[1];
                    const std::optional<StableId> expected = route == Route::Disengaged ? std::nullopt :
                        std::optional<StableId>{ route == Route::Swapped ? 89u : 90u };
                    if (a.actor != 20 || b.actor != 70 || a.budget != 1 || b.budget != 1 ||
                        a.target != expected || b.target != (route == Route::Swapped ? 90u : 89u)) { return false; }
            """, """
                if (!live(103)) { return Commands{ Spawn{ { { 103, 40, {} } } } }; }
                return live(90) ? Commands{ Destroy{ 90 }, Spawn{ { { 91, 40, { 3, 0, 0 } } } } } : Commands{};
            """, """
                    if (!launch->start(session, std::move(config)) || session.cooked_scene() != launch->product().get()) {
                        return false;
                    }
                }
                const auto *world = session.world();
                if (!world || session.sequence(89) || session.sequence(90)) { return false; }
                const auto actor = world->find(20), other = world->find(70);
                const auto doomed = world->find(90), survivor = world->find(89);
            """, '{ 5, Event::Succeeded, "alpha", 1 }, { 5, Event::Succeeded, "start", 0 }', """
                const Trace cancelled{ success.front(), { 2, Event::Cancelled, "start", 0 } };
                const auto matches = [&](const std::optional<SequenceObservation> &row, Handle owner, bool loses, FixedStep::Count tick) {
                    if (!row || row->actor != owner) { return false; }
                    if (loses && tick >= 2) {
                        return row->status == Status::Cancelled && row->last_tick == 2 && row->trace == cancelled;
                    }
                    const auto end = std::find_if(success.begin(), success.end(), [tick](const auto &event) { return event.tick > tick; });
                    return row->status == (tick >= 5 ? Status::Succeeded : Status::Running) &&
                        row->last_tick == (tick >= 5 ? 5 : tick) && row->trace == Trace(success.begin(), end);
                };
            """, """
                for (FixedStep::Count tick = 1; tick <= 6; ++tick) {
                    if (!session.advance(10) || session.world() != world || !world->alive(actor) || !world->alive(other) ||
                        !world->alive(survivor) || world->alive(doomed) != (tick == 1) ||
                        world->alive(world->find(91)) != (tick >= 2)) { return false; }
                    a = session.sequence(20);
                    b = session.sequence(70);
                    if (!matches(a, actor, route == Route::Original, tick) || !matches(b, other, route == Route::Swapped, tick)) {
                        return false;
                    }
                }
                session.stop();
                return !session.world() && !session.sequence(20) && !session.sequence(70) &&
                    matches(a, actor, route == Route::Original, 6) && matches(b, other, route == Route::Swapped, 6);
            """)

        self.assert_mutations(
            check,
            ("Standalone session; { const auto launch = author(route);",
             "Standalone session; const auto launch = author(route); {"),
            ("a.actor != 20 || b.actor != 70 ||", ""),
            ("a.budget != 1 || b.budget != 1 ||", ""),
            ("route == Route::Disengaged ? std::nullopt :", "false ? std::nullopt :"),
            ("route == Route::Swapped ? 89u : 90u", "90u"),
            ("b.target != (route == Route::Swapped ? 90u : 89u)", "b.target != 89u"),
            ("Destroy{ 90 }", "Destroy{ 89 }"),
            ("Spawn{ { { 91, 40, { 3, 0, 0 } } } }", "Spawn{ { { 91, 40, { 4, 0, 0 } } } }"),
            ("row->actor != owner", "false"),
            ("row->trace == cancelled", "true"),
            ("world->alive(doomed) != (tick == 1) ||", ""),
            ("tick <= 6", "tick <= 5"),
            ("!matches(a, actor, route == Route::Original, tick)", "!matches(a, actor, route == Route::Swapped, tick)"),
            ("!matches(b, other, route == Route::Swapped, tick)", "!matches(b, other, true, tick)"),
            ("&& matches(b, other, route == Route::Swapped, 6)", ""),
        )

    def test_wrapper_requires_original_swapped_and_disengaged_routes(self):
        def check(source):
            self.assertEqual(body(source, "inline bool run_behavior_target_cases()"), compact("""
                namespace cases = egp::native_world_test::behavior_target_cases;
                return cases::exercise(cases::Route::Original) && cases::exercise(cases::Route::Swapped) &&
                    cases::exercise(cases::Route::Disengaged);
            """))

        self.assert_mutations(
            check,
            ("&& cases::exercise(cases::Route::Swapped)", ""),
            ("&& cases::exercise(cases::Route::Disengaged)", ""),
            ("cases::exercise(cases::Route::Original) &&", "cases::exercise(cases::Route::Original) ||"),
        )


if __name__ == "__main__":
    unittest.main()
