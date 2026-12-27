"""Portable controls for the live-to-restored sequence differential fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order
from test_native_record_driver import tokens


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "egp-validation/tests/native_world/sequence_capture_cases.h"
WORLD = ROOT / "egp-engine/core/egp_world"


class SequenceCaptureCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations, path=FIXTURE, normalize=compact):
        source = path.read_text(encoding="utf-8")
        original = normalize(source)
        check(original)
        for before, after in mutations:
            with self.subTest(path=path.name, mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = normalize(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_live_source_expires_before_receiver_and_uses_distinct_budgets(self):
        def check(source):
            require_order(body(source, "inline bool launch("),
                          "const auto product = fixture::cook(fixture::Shape::Ordered);",
                          "auto config = live::settings(1, route);",
                          "config.types = { unused, marker };",
                          "config.components = { { 20, marker.id, StableId{ 212 }, ComponentSwitch{ false } } };",
                          "config.tags = RuntimeTags{ { { marked, empty_tag }, 4 }, { { marked, 70 }, { marked, 20 } } };",
                          """
                return product && session.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) &&
                       session.advance(10) && live::committed(session, 1) &&
                       live::at(session, 70, session.world()->find(70), Status::Running, 1,
                                live::Trace(live::fast.begin(), live::fast.begin() + 2)) &&
                       live::at(session, 20, session.world()->find(20), Status::Running, 1,
                                live::Trace(live::slow.begin(), live::slow.begin() + 1));
            """)
            require_order(body(source, "inline bool fork("), """
                Handle old_fast{}, old_slow{};
                auto bundle = [&]() -> std::optional<SequenceCapture> {
                    Standalone source;
                    if (!launch(source, route)) { return {}; }
                    old_fast = source.world()->find(70);
                    old_slow = source.world()->find(20);
                    return source.capture_sequences();
                }();
                if (!bundle) { return false; }
            """, """
                Standalone control;
                auto runtime = RestoredRuntime::from_checkpoint(registry, image_at_one, bundle->duration(),
                        bundle->max_ticks_per_batch(), 2, systems(route), policy);
                if (!runtime || !runtime->world() || runtime->capture() != image_at_one || !launch(control, route)) {
                    return false;
                }
                const auto view = RestoredSequence::attach(*runtime, bundle->product(), rows);
                if (!view || !runtime->world()) { return false; }
                const auto fast = runtime->world()->find(70);
                const auto slow = runtime->world()->find(20);
                if (runtime->world()->alive(old_fast) || runtime->world()->alive(old_slow) ||
                        !runtime->world()->alive(fast) || !runtime->world()->alive(slow)) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("live::settings(1, route)", "live::settings(2, route)"),
                             ("{ 70, 2 }, { 20, 1, 70 }", "{ 70, 1 }, { 20, 1, 70 }"),
                             ("{ 20, 1, 70 }", "{ 20, 1 }"),
                             ("Standalone source;", "static Standalone source;"),
                             ("return source.capture_sequences();", "return {};"),
                             ("runtime->capture() != image_at_one", "false"),
                             ("bundle->max_ticks_per_batch(), 2, systems(route)", "bundle->max_ticks_per_batch(), 1, systems(route)"),
                             ("|| runtime->world()->alive(old_slow)", ""),
                             ("*runtime, bundle->product(), rows", "*runtime, bundle->product(), {}"))

    def test_bundle_is_released_before_replay_and_borrows_are_not_reused(self):
        loop = "for (FixedStep::Count tick = 1; tick <= 5; ++tick) {"

        def check(source_tokens):
            fork = source_tokens[source_tokens.index("fork"):]
            self.assertEqual(fork.count("reset"), 1)
            reset = fork.index("reset")
            release = tokens(f"bundle.reset(); {loop}")
            self.assertEqual(fork[reset - 2:reset - 2 + len(release)], release)
            before, after = fork[:reset], fork[reset + 1:]
            self.assertIn("attach", before)
            self.assertIn("advance", after)
            self.assertIn("matches", after)
            self.assertFalse({"advance", "matches"}.intersection(before))
            self.assertFalse({"bundle", "schema", "image_at_one", "policy", "rows"}.intersection(after))

        self.assert_controls(check,
                             ("bundle.reset();", ""),
                             (f"bundle.reset();\n\t{loop}", f"{loop}\n\t\tif (tick == 3) {{ bundle.reset(); }}"),
                             ("const auto image = runtime->capture();", "const auto image = image_at_one;"),
                             ("const auto a = view->sequence(70);", "(void)rows.size(); const auto a = view->sequence(70);"),
                             normalize=tokens)

    def test_capture_preserves_unused_schema_component_payload_and_empty_tag(self):
        def check(source):
            require_order(source, 'marker{ 41, "capture.marker", 2, ValueKind::StableId }',
                          'unused{ 42, "capture.unused", 1, ValueKind::Vec3 }',
                          "TagId marked{ 51 }, empty_tag{ 52 };")
            require_order(body(source, "inline bool fork("), """
                const auto &schema = bundle->schema();
                const auto &image_at_one = bundle->checkpoint();
                const auto &policy = bundle->policy();
                const auto &rows = bundle->rows();
                const ComponentSnapshot components{ { marker, { { 20, StableId{ 212 }, ComponentSwitch{ false } } } } };
                if (bundle->duration() != 10 || bundle->max_ticks_per_batch() != 2 || image_at_one.tick != 1 ||
                        image_at_one.components != components ||
                        image_at_one.tags != TagSnapshot{ { marked, { 20, 70 } }, { empty_tag, {} } } ||
                        !policy || policy->capacity != 4 || policy->declarations != std::vector<TagId>{ marked, empty_tag } ||
                        rows.size() != 2 || rows[0].actor != 20 || rows[0].target != 70 || rows[0].state.next != 1 ||
                        rows[1].actor != 70 || rows[1].target || rows[1].state.next != 2 ||
                        schema.size() != 4 || schema[2] != marker || schema[3] != unused) {
                    return false;
                }
                TypeRegistry registry;
                if (registry.register_type(schema[2]) != RegistrationResult::Added ||
                        registry.register_type(schema[3]) != RegistrationResult::Added || !registry.freeze() ||
                        !std::ranges::equal(registry.view(), schema)) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ('unused{ 42, "capture.unused"', 'unused{ 43, "capture.unused"'),
                             ("image_at_one.components != components", "false"),
                             ("image_at_one.tags != TagSnapshot{ { marked, { 20, 70 } }, { empty_tag, {} } }",
                              "image_at_one.tags != TagSnapshot{ { marked, { 20, 70 } } }"),
                             ("policy->capacity != 4", "false"),
                             ("rows[0].target != 70", "false"),
                             ("rows[1].state.next != 2", "rows[1].state.next != 1"),
                             ("schema[3] != unused", "false"),
                             ("registry.register_type(schema[3]) != RegistrationResult::Added || ", ""))

    def test_independent_clock_paths_compare_every_completed_tick_through_five(self):
        def check(source):
            require_order(body(source, "inline std::vector<TickSystem> systems("),
                          "auto config = live::settings(2, route);",
                          "[produce = std::move(system.job.produce)](const TickInput &input) { return produce(input.snapshot); }")
            require_order(body(source, "inline bool fork("), """
                for (FixedStep::Count tick = 1; tick <= 5; ++tick) {
                    if (tick == 2 && (!control.advance(5) || control.capture_sequences() || !live::committed(control, 1, 0, 5))) {
                        return false;
                    }
                    if (tick > 1 && (!control.advance(tick == 2 ? 5 : 10) || !runtime->advance(10))) {
                        return false;
                    }
                    if (tick == 3) {
                        const auto first = control.sequence(70);
                        const auto second = control.sequence(20);
                        if (!first || !second || !live::committed(control, 3)) { return false; }
                        if (route == Route::Normal) {
                            if (first->status != Status::Succeeded || second->status != Status::Running ||
                                    first->last_tick != 3 || second->last_tick != 3) {
                                return false;
                            }
                        } else if (first->status != Status::Cancelled || second->status != Status::Cancelled ||
                                   first->last_tick != 2 || second->last_tick != 2) {
                            return false;
                        }
                        if (control.capture_sequences()) { return false; }
                    }
                    const auto image = runtime->capture();
                    const bool lost = route == Route::Replace && tick >= 2;
                    const TagSnapshot tags{ { marked, lost ? std::vector<StableId>{ 20 } : std::vector<StableId>{ 20, 70 } },
                        { empty_tag, {} } };
                    if (!live::committed(control, tick) || !image || image->tick != tick ||
                            image->records != control.world()->snapshot() || image->retired_ids != control.world()->retired_ids() ||
                            image->components != components || image->tags != tags || !runtime->tags() ||
                            runtime->tags()->capacity() != 4 || !runtime->tags()->contains(slow, marked) ||
                            !runtime->world()->alive(slow) || runtime->world()->alive(fast) == lost ||
                            !matches(control, *view, 70, fast) || !matches(control, *view, 20, slow)) {
                        return false;
                    }
                }
            """)

        self.assert_controls(check,
                             ("return produce(input.snapshot);", "return Commands{};"),
                             ("tick <= 5", "tick < 5"),
                             ("control.capture_sequences() || !live::committed(control, 1, 0, 5)", "false"),
                             ("!runtime->advance(10)", "false"),
                             ("if (control.capture_sequences())", "if (false)"),
                             ("!first || !second || !live::committed(control, 3)", "!first || !second"),
                             ("first->status != Status::Succeeded", "first->status != Status::Running"),
                             ("second->status != Status::Running ||", "false ||"),
                             ("first->last_tick != 3 || second->last_tick != 3", "false"),
                             ("first->status != Status::Cancelled || second->status != Status::Cancelled",
                              "first->status != Status::Cancelled && second->status != Status::Cancelled"),
                             ("first->last_tick != 2 || second->last_tick != 2", "false"),
                             ("image->retired_ids != control.world()->retired_ids()", "false"),
                             ("image->tags != tags", "false"),
                             ("!matches(control, *view, 20, slow)", "false"))

    def test_target_loss_and_completion_require_exact_observations(self):
        def check(source):
            self.assertEqual(body(source, "inline bool matches("), compact("""
                const auto expected = control.sequence(id);
                const auto actual = view.sequence(id);
                return expected && actual && actual->actor == restored && actual->actor != expected->actor &&
                       actual->status == expected->status && actual->last_tick == expected->last_tick &&
                       actual->trace == expected->trace;
            """))
            self.assertTrue(body(source, "inline bool fork(").endswith(compact("""
                const auto a = view->sequence(70);
                const auto b = view->sequence(20);
                if (!a || !b) { return false; }
                if (route == Route::Replace) {
                    const auto replacement = runtime->world()->find(71);
                    return runtime->world()->alive(replacement) && replacement.slot == fast.slot &&
                           replacement.generation != fast.generation && !view->sequence(71) &&
                           a->status == Status::Cancelled && a->last_tick == 2 &&
                           a->trace == live::Trace{ live::fast[0], live::fast[1], { 2, Event::Cancelled, "zeta", 1 } } &&
                           b->status == Status::Cancelled && b->last_tick == 2 &&
                           b->trace == live::Trace{ live::slow[0], { 2, Event::Cancelled, "start", 0 } };
                }
                return a->status == Status::Succeeded && a->last_tick == 3 && a->trace == live::fast &&
                       b->status == Status::Succeeded && b->last_tick == 5 && b->trace == live::slow;
            """)))
            require_order(body(source, "inline bool run_sequence_capture_cases()"),
                          "const bool normal = cases::fork(cases::Route::Normal);",
                          "const bool loss = cases::fork(cases::Route::Replace);", "return normal && loss;")

        self.assert_controls(check,
                             ("actual->actor != expected->actor", "true"),
                             ("actual->trace == expected->trace", "true"),
                             ("replacement.generation != fast.generation", "true"),
                             ("&& !view->sequence(71)", ""),
                             ('{ 2, Event::Cancelled, "start", 0 }', '{ 2, Event::Cancelled, "zeta", 1 }'),
                             ("b->last_tick == 5", "b->last_tick == 3"),
                             ("return normal && loss;", "return normal;"))

    def test_both_observers_return_owned_trace_values(self):
        for file, signature, actor in (
            ("standalone_sequence.cpp", "Standalone::sequence(", "owner"),
            ("restored_sequence.cpp", "RestoredSequence::sequence(", "player"),
        ):
            def check(source):
                require_order(body(source, signature),
                              f"SequenceObservation result{{ {actor}.actor(), {actor}.status(), {actor}.last_tick(), {{}} }};",
                              f"for (const auto &event : {actor}.trace()) {{",
                              "result.trace.push_back({ event.tick, event.event, std::string(event.task), event.depth });",
                              "return result;")

            self.assert_controls(check, ("std::string(event.task)", 'std::string("")'), path=WORLD / file)


if __name__ == "__main__":
    unittest.main()
