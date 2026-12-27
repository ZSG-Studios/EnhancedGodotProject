"""Portable source controls for the private typed hearing feed."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
HEADER = "hearing_feed.h"
IMPLEMENTATION = "hearing_feed.cpp"


class HearingFeedTests(unittest.TestCase):
    def assert_controls(self, name, check, *mutations):
        source = (WORLD / name).read_text(encoding="utf-8")
        original = compact(source)
        check(original)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before):
                self.assertEqual(source.count(before), 1)
                changed = compact(source.replace(before, after, 1))
                self.assertNotEqual(changed, original)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_feed_copies_are_weak_and_only_movable_owner_can_dispatch(self):
        def check(source):
            require_order(body(source, "class HearingFeed"),
                          "friend class HearingFeedOwner;",
                          "explicit HearingFeed(const std::shared_ptr<State> &owner) : view(owner) {}",
                          "std::weak_ptr<State> view;")
            owner = body(source[source.index("classHearingFeedOwner{"):], "class HearingFeedOwner")
            require_order(owner,
                          "HearingFeedOwner(const HearingFeedOwner &) = delete;",
                          "HearingFeedOwner &operator=(const HearingFeedOwner &) = delete;",
                          "HearingFeedOwner(HearingFeedOwner &&) noexcept = default;",
                          "HearingFeedOwner &operator=(HearingFeedOwner &&) noexcept = default;",
                          "HearingFeed feed() const { return HearingFeed(state); }",
                          "using Dispatch = bool (*)(State &, const World &, const FixedStep &);",
                          "state(std::move(owner)), dispatch(step)",
                          "std::shared_ptr<State> state;", "Dispatch dispatch;")
            self.assertEqual(body(owner, "bool tick("), compact("return state && dispatch(*state, world, clock);"))

        self.assert_controls(HEADER, check,
                             ("std::weak_ptr<State> view;", "std::shared_ptr<State> view;"),
                             ("HearingFeedOwner(const HearingFeedOwner &) = delete;", "HearingFeedOwner(const HearingFeedOwner &) = default;"),
                             ("HearingFeedOwner &operator=(const HearingFeedOwner &) = delete;",
                              "HearingFeedOwner &operator=(const HearingFeedOwner &) = default;"),
                             ("return HearingFeed(state);", "return HearingFeed({});"),
                             ("return state && dispatch(*state, world, clock);", "return dispatch(*state, world, clock);"),
                             ("dispatch(*state, world, clock)", "dispatch(*state, state->world, state->clock)"))

    def test_staging_reserves_one_slot_even_for_empty_and_preflights_the_entire_span(self):
        def check(source):
            require_order(body(source, "struct HearingFeed::State"),
                          "world(scene), clock(timer), epoch(scene.epoch()), hearing(std::move(batch)), last(timer.completed())",
                          "const World &world;", "const FixedStep &clock;", "const std::uint64_t epoch;",
                          "std::unique_ptr<Hearing> hearing;", "FixedStep::Count last;",
                          "std::optional<std::vector<HearingPulse>> pending;")
            self.assertEqual(body(source, "HearingFeed::stage("), compact("""
                const auto state = view.lock();
                if (!state || !state->at_barrier() || state->pending || pulses.size() > Hearing::max_pulses ||
                        state->last == (std::numeric_limits<FixedStep::Count>::max)()) {
                    return false;
                }
                const auto due = state->last + 1;
                std::uint64_t previous = 0;
                for (const auto &pulse : pulses) {
                    if (pulse.tick != due || pulse.ordinal <= previous || !pulse.category || !pulse.source ||
                            state->world.id(pulse.emitter) != pulse.source) {
                        return false;
                    }
                    previous = pulse.ordinal;
                }
                state->pending.emplace(pulses.begin(), pulses.end());
                return true;
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("std::optional<std::vector<HearingPulse>> pending;", "std::span<const HearingPulse> pending;"),
                             ("!state || !state->at_barrier() || state->pending", "!state->at_barrier() || state->pending"),
                             ("|| state->pending ||", "|| (state->pending && !state->pending->empty()) ||"),
                             (" || pulses.size() > Hearing::max_pulses", ""),
                             ("state->last == (std::numeric_limits<FixedStep::Count>::max)()", "false"),
                             ("const auto due = state->last + 1;", "const auto due = state->last;"),
                             ("pulse.ordinal <= previous", "pulse.ordinal < previous"),
                             ("!pulse.category || !pulse.source ||", ""),
                             ("state->world.id(pulse.emitter) != pulse.source", "false"),
                             ("previous = pulse.ordinal;", "previous = pulse.ordinal; break;"),
                             ("state->pending.emplace(pulses.begin(), pulses.end());",
                              "if (!pulses.empty()) { state->pending.emplace(pulses.begin(), pulses.end()); }"))

    def test_dispatch_only_consumes_on_success_and_unstaged_ticks_use_empty(self):
        def check(source):
            self.assertEqual(body(source, "HearingFeedOwner::bind("), compact("""
                auto batch = Hearing::bind(world, clock, listeners, shared_budget);
                if (!batch) { return std::nullopt; }
                return HearingFeedOwner(std::make_shared<State>(world, clock, std::move(batch)),
                        [](State &state, const World &scene, const FixedStep &timer) {
                            if (&scene != &state.world || &timer != &state.clock) { return false; }
                            std::span<const HearingPulse> pulses;
                            if (state.pending) { pulses = *state.pending; }
                            if (!state.hearing->observe(pulses)) { return false; }
                            state.pending.reset();
                            state.last = timer.begun();
                            return true;
                        });
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("if (!batch)", "if (false)"),
                             ("&scene != &state.world", "scene.epoch() != state.world.epoch()"),
                             ("&timer != &state.clock", "timer.begun() != state.clock.begun()"),
                             ("if (state.pending)", "if (true)"),
                             ("pulses = *state.pending;", "pulses = {};"),
                             ("if (!state.hearing->observe(pulses)) {\n\t\t\t\t\treturn false;",
                              "if (!state.hearing->observe(pulses)) {\n\t\t\t\t\tstate.pending.reset(); return false;"),
                             ("state.pending.reset();", ""),
                             ("std::span<const HearingPulse> pulses;", "state.pending.reset(); std::span<const HearingPulse> pulses;"),
                             ("state.last = timer.begun();", "state.last = timer.completed();"))

    def test_expired_or_unacknowledged_feed_cannot_publish(self):
        def check(source):
            self.assertEqual(body(source, "bool at_barrier() const"), compact("""
                return world.epoch() == epoch && clock.begun() == last && clock.completed() == last;
            """))
            self.assertEqual(body(source, "HearingFeed::completed()"), compact("""
                const auto state = view.lock();
                if (!state || !state->at_barrier()) { return std::nullopt; }
                return state->hearing->completed();
            """))

        self.assert_controls(IMPLEMENTATION, check,
                             ("world.epoch() == epoch && ", ""),
                             ("clock.begun() == last && ", ""),
                             (" && clock.completed() == last", ""),
                             ("const auto state = view.lock();\n\tif (!state || !state->at_barrier())",
                              "static const auto state = view.lock();\n\tif (!state || !state->at_barrier())"),
                             ("if (!state || !state->at_barrier())", "if (!state)"),
                             ("return state->hearing->completed();", "return std::vector<HearingObservation>{};"))


if __name__ == "__main__":
    unittest.main()
