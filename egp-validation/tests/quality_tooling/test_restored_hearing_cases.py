"""Portable source controls for the forward restored-hearing fork fixture."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


FIXTURE = Path(__file__).resolve().parents[1] / "native_world" / "restored_hearing_cases.h"


class RestoredHearingCasesTests(unittest.TestCase):
    def assert_controls(self, check, *mutations):
        source = FIXTURE.read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_donor_captures_at_clean_tick_with_pending_input_then_expires(self):
        def check(source):
            require_order(body(source, "inline bool fork()"), """
                auto saved = [&]() -> std::optional<SequenceCapture> {
                    Standalone donor;
                    const auto product = behavior_sequence_cases::cook(behavior_sequence_cases::Shape::Ordered);
                    auto config = live::settings(1, live::Route::Normal);
                    config.types = { capture::unused, capture::marker };
                    config.components = { { 20, capture::marker.id, StableId{ 212 }, ComponentSwitch{ false } } };
                    config.tags = RuntimeTags{ { { capture::marked, capture::empty_tag }, 4 },
                                               { { capture::marked, 70 }, { capture::marked, 20 } } };
                    if (!product || !donor.start_cooked_with_sequences(*product, std::move(config), { { 70, 2 }, { 20, 1, 70 } }) ||
                            !donor.world()) {
                        return {};
                    }
                    old.emplace(*donor.world());
                    expired = donor.attach_hearing(old->listeners(), 2);
                    const std::vector<HearingPulse> first{ { 1, 8, 40, old->root, 7 } };
                    const std::vector<HearingPulse> pending{ { 2, 9, 40, old->root, 7 } };
                    if (!expired || !expired->stage(first) || !donor.advance(10) || !live::committed(donor, 1) ||
                            expired->completed() != expected(1, old->slow, old->fast, 1, first.front()) || !expired->stage(pending)) {
                        return {};
                    }
                    auto image = donor.capture_sequences();
                    if (!image || image->checkpoint().tick != 1 || image->rows().size() != 2 ||
                            !donor.advance(10) || !live::committed(donor, 2)) {
                        return {};
                    }
                    retained = expired->completed();
                    slow = donor.sequence(20);
                    fast = donor.sequence(70);
                    return image;
                }();
                if (!saved || !old || !expired || expired->completed() || expired->stage({}) ||
                        retained != expected(2, old->slow, old->fast, 1, HearingPulse{ 2, 9, 40, old->root, 7 }) ||
                        !slow || !fast || slow->last_tick != 2 || fast->last_tick != 2 ||
                        slow->status != SequenceStatus::Running || fast->status != SequenceStatus::Running) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("Standalone donor;", "static Standalone donor;"),
                             ("expired = donor.attach_hearing(old->listeners(), 2);", "expired.reset();"),
                             ("!live::committed(donor, 1)", "false"),
                             (" || !expired->stage(pending)", ""),
                             ("image->checkpoint().tick != 1", "false"),
                             ("expired->completed() || expired->stage({})", "false"),
                             ("retained != expected(2, old->slow, old->fast, 1, HearingPulse{ 2, 9, 40, old->root, 7 })", "false"))

    def test_fresh_receivers_install_their_own_listeners_before_capture_release(self):
        def check(source):
            require_order(body(source, "struct Actors"), """
                explicit Actors(const World &world) : slow(world.find(20)), fast(world.find(70)), root(world.find(40)) {}
                std::vector<HearingListener> listeners() const {
                    return { { 20, slow, 7, 2, 1 }, { 70, fast, 7, 2, 1 } };
                }
            """)
            require_order(body(source, "inline bool fork()"), """
                TypeRegistry types;
                if (types.register_type(capture::marker) != RegistrationResult::Added ||
                        types.register_type(capture::unused) != RegistrationResult::Added || !types.freeze() ||
                        !std::ranges::equal(types.view(), saved->schema())) {
                    return false;
                }
                const auto restore = [&] {
                    return RestoredRuntime::from_checkpoint(types, saved->checkpoint(), saved->duration(),
                            saved->max_ticks_per_batch(), 2, capture::systems(live::Route::Normal), saved->policy());
                };
                auto a = restore();
                auto b = restore();
                if (!a || !b || !a->world() || !b->world() || a->capture() != saved->checkpoint() ||
                        b->capture() != saved->checkpoint()) {
                    return false;
                }
                const Actors silent(*a->world()), replay(*b->world());
                if (silent.root.epoch == replay.root.epoch || silent.root.epoch == old->root.epoch ||
                        replay.root.epoch == old->root.epoch || a->world()->alive(old->slow) || b->world()->alive(old->fast)) {
                    return false;
                }
                const auto left = RestoredSequence::attach_with_hearing(*a, saved->product(), saved->rows(), silent.listeners(), 2);
                const auto right = RestoredSequence::attach_with_hearing(*b, saved->product(), saved->rows(), replay.listeners(), 2);
                if (!left || !right || left->feed.completed() || right->feed.completed()) {
                    return false;
                }
                saved.reset();
                const std::vector<HearingPulse> stale{ { 2, 9, 40, old->root, 7 } };
            """)

        self.assert_controls(check,
                             ("auto b = restore();", "auto b = std::move(a);"),
                             ("b->capture() != saved->checkpoint()", "false"),
                             ("silent.root.epoch == replay.root.epoch || ", ""),
                             ("replay.root.epoch == old->root.epoch || ", ""),
                             ("saved->rows(), silent.listeners(), 2", "saved->rows(), old->listeners(), 2"),
                             ("saved->rows(), replay.listeners(), 2", "saved->rows(), silent.listeners(), 2"),
                             ("|| left->feed.completed() || right->feed.completed()", ""),
                             ("saved.reset();", ""))

    def test_only_deliberately_restaged_receiver_emitter_hits(self):
        def check(source):
            self.assertEqual(body(source, "inline bool same("), compact("""
                const auto row = view.sequence(id);
                return row && row->actor == current && current.epoch != donor.actor.epoch &&
                       row->status == donor.status && row->last_tick == donor.last_tick && row->trace == donor.trace;
            """))
            require_order(body(source, "inline bool fork()"), """
                const std::vector<HearingPulse> stale{ { 2, 9, 40, old->root, 7 } };
                const std::vector<HearingPulse> sibling{ { 2, 9, 40, silent.root, 7 } };
                const std::vector<HearingPulse> fresh{ { 2, 11, 40, replay.root, 7 } };
                if (right->feed.stage(stale) || right->feed.stage(sibling) || !right->feed.stage(fresh) ||
                        !a->advance(4) || a->clock().completed() != 1 || a->clock().remainder() != 4 ||
                        left->feed.completed() || !a->advance(6) || !b->advance(10) ||
                        a->clock().completed() != 2 || b->clock().completed() != 2 ||
                        left->feed.completed() != expected(2, silent.slow, silent.fast, 0) ||
                        !same(left->sequences, 20, silent.slow, *slow) || !same(left->sequences, 70, silent.fast, *fast) ||
                        !same(right->sequences, 20, replay.slow, *slow) || !same(right->sequences, 70, replay.fast, *fast)) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("right->feed.stage(stale) || ", ""),
                             ("right->feed.stage(sibling) || ", ""),
                             ("!right->feed.stage(fresh)", "!right->feed.stage(sibling)"),
                             ("{ 2, 11, 40, replay.root, 7 }", "{ 2, 9, 40, replay.root, 7 }"),
                             ("left->feed.completed() || !a->advance(6)", "!a->advance(6)"),
                             ("left->feed.completed() != expected(2, silent.slow, silent.fast, 0)", "false"),
                             ("row->trace == donor.trace", "true"),
                             ("!same(right->sequences, 70, replay.fast, *fast)", "false"))

    def test_destroying_one_receiver_expires_views_and_preserves_owned_hit_and_other_receiver(self):
        def check(source):
            self.assertTrue(body(source, "inline bool fork()").endswith(compact("""
                const auto hit = right->feed.completed();
                const std::vector<HearingPulse> pending{ { 3, 12, 40, replay.root, 7 } };
                if (!right->feed.stage(pending)) { return false; }
                b.reset();
                return !right->feed.completed() && !right->feed.stage(pending) && !right->sequences.sequence(20) &&
                       hit == expected(2, replay.slow, replay.fast, 1, fresh.front()) && !expired->completed() &&
                       left->feed.completed() == expected(2, silent.slow, silent.fast, 0);
            """)))
            self.assertEqual(body(source, "inline bool run_restored_hearing_cases()"),
                             compact("return egp::native_world_test::restored_hearing_cases::fork();"))

        self.assert_controls(check,
                             ("if (!right->feed.stage(pending))", "if (false)"),
                             ("b.reset();", "a.reset();"),
                             ("!right->feed.completed() && !right->feed.stage(pending) && !right->sequences.sequence(20)", "true"),
                             ("hit == expected(2, replay.slow, replay.fast, 1, fresh.front())", "hit.has_value()"),
                             ("left->feed.completed() == expected(2, silent.slow, silent.fast, 0)", "true"),
                             ("return egp::native_world_test::restored_hearing_cases::fork();", "return true;"))


    def test_refusals_are_required_before_the_positive_forks(self):
        def check(source):
            require_order(body(source, "inline bool fork()"),
                          "return image; }();", "if (!saved || !old || !expired || expired->completed()",
                          "if (!refusals(*saved)) { return false; }", "auto a = restore();", "auto b = restore();")
            self.assertEqual(body(source, "inline bool refusals("), compact("""
                TypeRegistry registry;
                return registry.register_type(capture::marker) == RegistrationResult::Added &&
                       registry.register_type(capture::unused) == RegistrationResult::Added && registry.freeze() &&
                       std::ranges::equal(registry.view(), image.schema()) && invalid_cursor(registry, image) &&
                       failed_dispatch(registry, image);
            """))

        self.assert_controls(check,
                             ("if (!refusals(*saved))", "if (false)"),
                             ("&& invalid_cursor(registry, image)", ""),
                             ("&&\n\t\t\tfailed_dispatch(registry, image)", ""))

    def test_second_cursor_rejects_after_valid_listener_preflight_and_closes_receiver(self):
        def check(source):
            self.assertEqual(body(source, "inline bool closed("), compact("""
                return !runtime.running() && !runtime.world() && !runtime.components() && !runtime.tags() &&
                       !runtime.capture() && !runtime.advance(10) && runtime.clock().completed() == 1;
            """))
            self.assertEqual(body(source, "inline bool invalid_cursor("), compact("""
                auto receiver = RestoredRuntime::from_checkpoint(registry, image.checkpoint(), image.duration(),
                        image.max_ticks_per_batch(), 2, capture::systems(live::Route::Normal), image.policy());
                if (!receiver || !receiver->world() || receiver->capture() != image.checkpoint()) { return false; }
                const Actors actors(*receiver->world());
                const std::vector<HearingListener> listeners{ { 20, actors.slow, 7, 2, 1 } };
                auto rows = image.rows();
                if (rows.size() != 2 || rows[0].actor != 20 || rows[0].state.next != 1 ||
                        rows[1].actor != 70 || rows[1].state.next != 2) {
                    return false;
                }
                rows[1].state.next = 3;
                const auto rejected = RestoredSequence::attach_with_hearing(*receiver, image.product(), rows, listeners, 1);
                return !rejected && receiver->clock().begun() == 1 && closed(*receiver) &&
                       !RestoredSequence::attach_with_hearing(*receiver, image.product(), image.rows(), listeners, 1) &&
                       !RestoredSequence::attach(*receiver, image.product(), image.rows());
            """))

        self.assert_controls(check,
                             ("{ 20, actors.slow, 7, 2, 1 }", "{ 20, actors.fast, 7, 2, 1 }"),
                             ("auto rows = image.rows();", "auto rows = std::vector<SequenceContinuation>{ image.rows()[0] };"),
                             ("rows[1].actor != 70 || rows[1].state.next != 2", "false"),
                             ("rows[1].state.next = 3;", "rows[0].state.next = 3;"),
                             ("image.product(), rows, listeners, 1", "image.product(), image.rows(), listeners, 1"),
                             ("return !rejected &&", "return true &&"),
                             ("receiver->clock().begun() == 1 && closed(*receiver)", "true"),
                             ("!RestoredSequence::attach_with_hearing(*receiver, image.product(), image.rows(), listeners, 1) &&", "true &&"),
                             ("!RestoredSequence::attach(*receiver, image.product(), image.rows())", "true"),
                             ("&& !runtime.components() && !runtime.tags()", ""),
                             ("&&\n\t\t\t!runtime.capture() && !runtime.advance(10)", ""))

    def test_graph_failure_expires_bound_views_while_retained_trace_survives(self):
        def check(source):
            self.assertEqual(body(source, "inline bool failed_dispatch("), compact("""
                auto receiver = RestoredRuntime::from_checkpoint(registry, image.checkpoint(), image.duration(),
                        image.max_ticks_per_batch(), 2, capture::systems(live::Route::Fail), image.policy());
                if (!receiver || !receiver->world() || receiver->capture() != image.checkpoint() ||
                        receiver->world()->size() != 4 || !receiver->world()->alive(receiver->world()->find(103))) {
                    return false;
                }
                const Actors actors(*receiver->world());
                const auto installed = RestoredSequence::attach_with_hearing(*receiver, image.product(), image.rows(), actors.listeners(), 2);
                if (!installed || installed->feed.completed()) { return false; }
                const auto feed = installed->feed;
                const auto view = installed->sequences;
                const auto prior = view.sequence(70);
                const std::vector<HearingPulse> pulses{ { 2, 13, 40, actors.root, 7 } };
                if (!prior || prior->actor != actors.fast || prior->status != SequenceStatus::Running ||
                        prior->last_tick != 1 || !view.sequence(20) || !feed.stage(pulses)) {
                    return false;
                }
                return !receiver->advance(10) && receiver->clock().begun() == 2 && closed(*receiver) &&
                       !installed->feed.completed() && !feed.completed() && !feed.stage(pulses) &&
                       !installed->sequences.sequence(20) && !view.sequence(70) &&
                       prior->trace == live::Trace(live::fast.begin(), live::fast.begin() + 2);
            """))

        self.assert_controls(check,
                             ("capture::systems(live::Route::Fail)", "capture::systems(live::Route::Normal)"),
                             ("|| !receiver->world()->alive(receiver->world()->find(103))", ""),
                             ("!installed || installed->feed.completed()", "!installed"),
                             ("prior->last_tick != 1 || !view.sequence(20) || !feed.stage(pulses)", "prior->last_tick != 1"),
                             ("!receiver->advance(10) && receiver->clock().begun() == 2 && closed(*receiver)", "true"),
                             ("!installed->feed.completed() && !feed.completed() && !feed.stage(pulses)", "!feed.stage(pulses)"),
                             ("!installed->sequences.sequence(20) && !view.sequence(70)", "!view.sequence(70)"),
                             ("prior->trace == live::Trace(live::fast.begin(), live::fast.begin() + 2)", "prior.has_value()"))


    def test_foreign_listener_refusal_is_retryable_and_duplicate_keeps_staged_pulse(self):
        def check(source):
            require_order(body(source, "inline bool fork()"),
                          "if (!refusals(*saved)) { return false; }",
                          "if (!retry_and_isolation(*saved)) { return false; }",
                          "auto a = restore();", "auto b = restore();")
            require_order(body(source, "inline bool retry_and_isolation("), """
                TypeRegistry schema;
                if (schema.register_type(capture::marker) != RegistrationResult::Added ||
                        schema.register_type(capture::unused) != RegistrationResult::Added || !schema.freeze() ||
                        !std::ranges::equal(schema.view(), image.schema())) {
                    return false;
                }
                const auto make = [&](std::vector<TickSystem> jobs) {
                    return RestoredRuntime::from_checkpoint(schema, image.checkpoint(), image.duration(),
                            image.max_ticks_per_batch(), 2, std::move(jobs), image.policy());
                };
                auto jobs = capture::systems(live::Route::Normal);
                jobs.push_back({ Phase::Finish, 3, [](const TickInput &input) {
                    return input.tick == 3 ? Commands{ Destroy{ 999 } } : Commands{};
                }, {}, {}, {} });
                auto failing = make(std::move(jobs));
                auto sibling = make(capture::systems(live::Route::Normal));
                if (!failing || !sibling || !failing->world() || !sibling->world() ||
                        failing->capture() != image.checkpoint() || sibling->capture() != image.checkpoint()) {
                    return false;
                }
                const Actors x(*failing->world()), y(*sibling->world());
                const std::vector<HearingListener> local{ { 20, x.slow, 7, 2, 1 } };
                const std::vector<HearingListener> foreign{ { 20, y.slow, 7, 2, 1 } };
                const auto attach = [&](RestoredRuntime &target, const std::vector<HearingListener> &policy) {
                    return RestoredSequence::attach_with_hearing(target, image.product(), image.rows(), policy, 1);
                };
                if (!failing->world()->alive(x.slow) || !sibling->world()->alive(y.slow) || x.slow.epoch == y.slow.epoch ||
                        attach(*failing, foreign) || !failing->running() || failing->capture() != image.checkpoint() ||
                        failing->clock().begun() != 1 || failing->clock().completed() != 1 ||
                        failing->world()->find(20) != x.slow) {
                    return false;
                }
                const auto retried = attach(*failing, local);
                const auto independent = attach(*sibling, foreign);
                if (!retried || !independent || !retried->sequences.sequence(20) || !retried->sequences.sequence(70) ||
                        retried->feed.completed() || independent->feed.completed()) {
                    return false;
                }
                const auto failed_view = *retried;
                const auto survivor = *independent;
                const auto pulse = [](const Actors &actors, FixedStep::Count tick) {
                    return std::vector<HearingPulse>{ { tick, tick + 20, 40, actors.root, 7 } };
                };
                const auto heard = [&](const Actors &actors, FixedStep::Count tick) {
                    return hearing_feed_cases::Rows{ { tick, 20, actors.slow, HearingStatus::Hit, 1, pulse(actors, tick).front() } };
                };
                if (!failed_view.feed.stage(pulse(x, 2)) || attach(*failing, local) || !survivor.feed.stage(pulse(y, 2)) ||
                        !failing->advance(10) || !sibling->advance(10)) {
                    return false;
                }
            """)

        self.assert_controls(check,
                             ("!retry_and_isolation(*saved)", "false"),
                             ("input.tick == 3 ? Commands{ Destroy{ 999 } }", "input.tick == 2 ? Commands{ Destroy{ 999 } }"),
                             ("auto sibling = make(capture::systems(live::Route::Normal));", "auto sibling = make(std::move(jobs));"),
                             ("foreign{ { 20, y.slow, 7, 2, 1 } }", "foreign{ { 20, x.slow, 7, 2, 1 } }"),
                             ("attach(*failing, foreign) || !failing->running() || failing->capture() != image.checkpoint()", "false"),
                             ("failing->clock().begun() != 1 || failing->clock().completed() != 1", "false"),
                             ("failing->world()->find(20) != x.slow", "false"),
                             ("const auto retried = attach(*failing, local);", "const auto retried = attach(*sibling, local);"),
                             ("|| !retried->sequences.sequence(70)", ""),
                             ("|| attach(*failing, local) ||", "||"),
                             ("!failed_view.feed.stage(pulse(x, 2))", "false"))

    def test_late_failure_expires_acknowledged_views_and_preserves_healthy_sibling(self):
        def check(source):
            require_order(body(source, "inline bool retry_and_isolation("), """
                const auto sample = failed_view.feed.completed();
                const auto first = failed_view.sequences.sequence(20);
                const auto second = failed_view.sequences.sequence(70);
                const auto checkpoint = sibling->capture();
                const auto intact = [&] {
                    return sibling->capture() == checkpoint && survivor.feed.completed() == heard(y, 2) &&
                           same(survivor.sequences, 20, y.slow, *first) && same(survivor.sequences, 70, y.fast, *second);
                };
                if (!first || !second || first->actor != x.slow || second->actor != x.fast ||
                        first->last_tick != 2 || second->last_tick != 2 || first->status != SequenceStatus::Running ||
                        second->status != SequenceStatus::Running || sample != heard(x, 2) || !checkpoint || checkpoint->tick != 2 ||
                        !intact() || !failed_view.feed.stage(pulse(x, 3)) || !survivor.feed.stage(pulse(y, 3))) {
                    return false;
                }
                if (failing->advance(10) || failing->clock().begun() != 3 || failing->clock().completed() != 2 ||
                        failing->running() || failing->world() || failing->components() || failing->tags() || failing->capture() ||
                        failing->advance(10) || failed_view.feed.completed() || failed_view.feed.stage(pulse(x, 3)) ||
                        failed_view.sequences.sequence(20) || failed_view.sequences.sequence(70) ||
                        retried->feed.completed() || retried->sequences.sequence(20) || !intact()) {
                    return false;
                }
                return sample == heard(x, 2) && first->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2) &&
                       second->trace == live::Trace(live::fast.begin(), live::fast.begin() + 6) &&
                       sibling->advance(10) && sibling->clock().completed() == 3 && survivor.feed.completed() == heard(y, 3);
            """)

        self.assert_controls(check,
                             ("sample != heard(x, 2)", "!sample"),
                             ("sibling->capture() == checkpoint && survivor.feed.completed() == heard(y, 2)", "true"),
                             ("&& same(survivor.sequences, 70, y.fast, *second)", ""),
                             ("!failed_view.feed.stage(pulse(x, 3)) || !survivor.feed.stage(pulse(y, 3))",
                              "!failed_view.feed.stage(pulse(x, 3))"),
                             ("failing->clock().begun() != 3 || failing->clock().completed() != 2", "false"),
                             ("failing->components() || failing->tags() || failing->capture()", "false"),
                             ("|| failed_view.feed.completed() ||", "||"),
                             ("failed_view.sequences.sequence(20) || failed_view.sequences.sequence(70)", "false"),
                             ("retried->feed.completed() || retried->sequences.sequence(20) || !intact()", "retried->feed.completed()"),
                             ("sample == heard(x, 2) && first->trace == live::Trace(live::slow.begin(), live::slow.begin() + 2)", "true"),
                             ("sibling->advance(10) && sibling->clock().completed() == 3 && survivor.feed.completed() == heard(y, 3)", "true"))


if __name__ == "__main__":
    unittest.main()
