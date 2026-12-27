"""Portable source controls for RuntimeTimers' private singleton delivery claim."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
DECLARATION = """bool claim_single(const RestoredRuntime &runtime, const TimerDelivery &expected,
    std::optional<TimerDelivery> &out) const noexcept"""
DEFINITION = DECLARATION.replace("bool claim_single", "bool RuntimeTimers::claim_single")


class CharacterSingleClaimTests(unittest.TestCase):
    def check(self, source, verify, *mutations):
        verify(source)
        for before, after in mutations:
            with self.subTest(mutation=before):
                needle = compact(before)
                self.assertEqual(source.count(needle), 1)
                changed = source.replace(needle, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_claim_is_private_to_runtime_timers_and_nonthrowing(self):
        declaration = f"[[nodiscard]] {DECLARATION};"
        friend = "friend class CharacterReceiver;"

        def verify(header):
            definition = header[header.index("classRuntimeTimers{"):]
            timer = body(definition, "class RuntimeTimers")
            self.assertEqual(timer.count("claim_single("), 1)
            self.assertEqual(timer.count(compact(friend)), 1)
            sections = re.split(r"(public|protected|private):", timer)
            private = [section for access, section in zip(sections[1::2], sections[2::2]) if access == "private"]
            self.assertEqual(sum(compact(f"{friend} {declaration} struct State;") in part for part in private), 1)
            self.assertEqual(body(header, "struct TimerDelivery"), compact("""
                FixedStep::Count tick;
                TimerEvent event;
                bool operator==(const TimerDelivery &) const = default;
            """))

        self.check(compact((WORLD / "runtime_timers.h").read_text(encoding="utf-8")), verify,
                   (f"private: {friend} {declaration}", f"{friend} {declaration} private:"),
                   (friend, ""),
                   (declaration, ""),
                   (declaration, declaration.replace("const noexcept", "const")),
                   (declaration, declaration.replace("const TimerDelivery &expected", "TimerDelivery expected")),
                   (declaration, f"{declaration} {declaration}"),
                   ("bool operator==(const TimerDelivery &) const = default;",
                    "bool operator==(const TimerDelivery &other) const { return tick == other.tick; }"))

    def test_claim_uses_the_exact_completed_clean_binding_and_capacity(self):
        source = compact((WORLD / "runtime_timers.cpp").read_text(encoding="utf-8"))
        self.assertIn(compact("#include <type_traits>"), source)
        self.assertEqual(body(source, "bool clean("), compact("""
            return clock.valid() && !clock.paused() && clock.begun() == clock.completed() &&
                !clock.outstanding() && !clock.remainder();
        """))
        self.assertEqual(body(source, "bool at_barrier() const"), compact("""
            return queue && clock->begun() == last && clock->completed() == last;
        """))
        expected = """
            if (out || !runtime.running() || runtime.dispatch != RestoredRuntime::DispatchState::Started ||
                !runtime.timer || !runtime.completion) { return false; }
            const auto state = view.lock();
            const auto &clock = runtime.clock();
            if (!state || state->slot != runtime.completion.get() || state->world != runtime.world() ||
                state->clock != &clock || !deliveries || state->due != deliveries || state->limit != 1 ||
                !state->at_barrier() || !clean(clock) || !state->last || state->last > expected.tick) { return false; }
            const auto &queue = *state->queue;
            if (&queue.world != state->world || &queue.clock != &clock || !queue.at_boundary() || queue.tick != state->last) {
                return false;
            }
        """

        def verify(claim):
            self.assertTrue(claim.startswith(compact(DEFINITION + "{" + expected)))

        bound = source[source.index(compact(DEFINITION)):]
        claim = compact(DEFINITION + "{") + body(bound, "RuntimeTimers::claim_single(") + "}"
        self.check(claim, verify,
                   (DEFINITION, DEFINITION.replace("const noexcept", "const")),
                   ("out || ", ""),
                   ("!runtime.running() || ", ""),
                   ("RestoredRuntime::DispatchState::Started", "RestoredRuntime::DispatchState::Completing"),
                   ("|| !runtime.timer", ""),
                   ("|| !runtime.completion", ""),
                   ("!state || ", ""),
                   ("state->slot != runtime.completion.get() || ", ""),
                   ("|| state->world != runtime.world()", ""),
                   ("state->clock != &clock || ", ""),
                   ("!deliveries || ", ""),
                   ("state->due != deliveries || ", ""),
                   ("state->limit != 1", "state->limit > 1"),
                   ("!state->at_barrier() || ", ""),
                   ("!clean(clock) || ", ""),
                   ("!state->last || ", ""),
                   ("state->last > expected.tick", "state->last >= expected.tick"),
                   ("&queue.world != state->world || ", ""),
                   ("&queue.clock != &clock || ", ""),
                   ("!queue.at_boundary() || ", ""),
                   ("|| queue.tick != state->last", ""))

    def test_silence_and_due_paths_have_no_partial_or_allocating_handoff(self):
        source = compact((WORLD / "runtime_timers.cpp").read_text(encoding="utf-8"))
        claim = body(source, "RuntimeTimers::claim_single(")
        prefix, separator, _ = claim.partition(compact("if (state->last < expected.tick)"))
        self.assertTrue(separator)
        expected = """
            if (state->last < expected.tick) {
                if (state->unread || !deliveries->empty() || queue.pending_count() != 1) { return false; }
                const auto &entry = queue.entries.front();
                const auto remaining = entry.timer.remaining;
                return queue.live(entry) && entry.timer.event == expected.event && remaining &&
                    1 + (remaining - 1) / clock.duration() == expected.tick - state->last;
            }
            if (queue.pending_count() || state->unread != 1 || deliveries->size() != 1) { return false; }
            const auto &batch = deliveries->front();
            if (batch.tick != state->last || batch.events.size() != 1) { return false; }
            const TimerDelivery observed{ batch.tick, batch.events.front() };
            if (observed != expected) { return false; }
            static_assert(std::is_nothrow_copy_constructible_v<TimerDelivery>);
            out.emplace(observed);
            deliveries->clear();
            state->unread = 0;
            return true;
        """

        def verify(candidate):
            self.assertEqual(candidate, prefix + compact(expected))

        self.check(claim, verify,
                   ("if (state->last < expected.tick)", "if (state->last <= expected.tick)"),
                   ("state->unread || !deliveries->empty() || queue.pending_count() != 1",
                    "queue.pending_count() != 1"),
                   ("queue.pending_count() != 1", "queue.pending_count() > 1"),
                   ("queue.live(entry) && ", ""),
                   ("entry.timer.event == expected.event && ", ""),
                   ("remaining && ", ""),
                   ("1 + (remaining - 1) / clock.duration()", "remaining / clock.duration()"),
                   ("queue.pending_count() || state->unread != 1", "state->unread != 1"),
                   ("state->unread != 1", "state->unread < 1"),
                   ("deliveries->size() != 1", "deliveries->empty()"),
                   ("batch.tick != state->last || ", ""),
                   ("batch.events.size() != 1", "batch.events.empty()"),
                   ("TimerDelivery observed{ batch.tick, batch.events.front() }", "TimerDelivery observed = expected"),
                   ("if (observed != expected) { return false; }",
                    "if (observed.tick != expected.tick) { return false; }"),
                   ("if (observed != expected) { return false; }",
                    "if (observed != expected) { deliveries->clear(); state->unread = 0; return false; }"),
                   ("if (observed != expected) { return false; }",
                    "if (state->last == std::numeric_limits<FixedStep::Count>::max() || observed != expected) { return false; }"),
                   ("if (observed != expected) { return false; }",
                    "if (clock.elapsed_room == 0 || observed != expected) { return false; }"),
                   ("static_assert(std::is_nothrow_copy_constructible_v<TimerDelivery>);", ""),
                   ("out.emplace(observed);", "out.emplace(expected);"),
                   ("out.emplace(observed); deliveries->clear();", "deliveries->clear(); out.emplace(observed);"),
                   ("out.emplace(observed);", "auto flattened = take_due(); out.emplace(observed);"),
                   ("state->unread = 0;", ""),
                   ("state->unread = 0; return true;", "state->unread = 0; return false;"))


if __name__ == "__main__":
    unittest.main()
