"""Source controls for the opt-in restored hearing adapter.

The shared RestoredSequence installation path has its own provider and tests.
"""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
ADAPTER = "restored_hearing.cpp"
HEADER = "restored_hearing.h"
ATTACH = (
    "std::optional<RestoredHearing> RestoredSequence::attach_with_hearing(RestoredRuntime &runtime, "
    "const documents::CookedScene &product, const std::vector<SequenceContinuation> &rows, "
    "std::span<const HearingListener> listeners, std::size_t shared_budget)"
)


class RestoredHearingTests(unittest.TestCase):
    def check_mutations(self, name, verify, *mutations):
        source = compact((WORLD / name).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before):
                original, replacement = compact(before), compact(after)
                self.assertEqual(source.count(original), 1)
                self.assertNotEqual(original, replacement)
                with self.assertRaises(AssertionError):
                    verify(source.replace(original, replacement, 1))

    def test_preflight_refuses_stopped_occupied_late_and_exhausted_receivers(self):
        def verify(source):
            attach = body(source, ATTACH)
            guard = """
                if (!runtime.running() || runtime.behavior || runtime.dispatch != RestoredRuntime::DispatchState::Ready ||
                    runtime.clock().completed() == (std::numeric_limits<FixedStep::Count>::max)()) {
                    return std::nullopt;
                }
            """
            self.assertTrue(attach.startswith(compact(guard)))
            require_order(attach, guard, "const auto &world = *runtime.world(); const auto &clock = runtime.clock();")
            self.assertNotIn("runtime.fail(", attach)
            self.assertNotIn("runtime.stop(", attach)

        self.check_mutations(
            ADAPTER, verify,
            ("!runtime.running() ||", ""),
            ("runtime.behavior ||", ""),
            ("runtime.dispatch != RestoredRuntime::DispatchState::Ready", "false"),
            ("runtime.clock().completed() == (std::numeric_limits<FixedStep::Count>::max)()", "false"),
            ("return std::nullopt; } const auto &world", "runtime.fail(); return std::nullopt; } const auto &world"),
        )

    def test_bind_uses_receiver_and_requires_each_listener_to_match_a_continuation(self):
        def verify(source):
            require_order(
                body(source, ATTACH),
                "const auto &world = *runtime.world(); const auto &clock = runtime.clock();",
                """auto owner = HearingFeedOwner::bind(world, clock, listeners, shared_budget);
                   if (!owner) { return std::nullopt; }""",
                """std::set<StableId> missing;
                   for (const auto &listener : listeners) { missing.insert(listener.id); }
                   for (const auto &row : rows) {
                       missing.erase(row.actor);
                       if (missing.empty()) { break; }
                   }
                   if (!missing.empty()) { return std::nullopt; }""",
                "auto feed = owner->feed();",
            )

        self.check_mutations(
            ADAPTER, verify,
            ("HearingFeedOwner::bind(world, clock, listeners, shared_budget)",
             "HearingFeedOwner::bind(donor, clock, listeners, shared_budget)"),
            ("HearingFeedOwner::bind(world, clock, listeners, shared_budget)",
             "HearingFeedOwner::bind(world, donor_clock, listeners, shared_budget)"),
            ("if (!owner) { return std::nullopt; }", "if (!owner) { runtime.fail(); return std::nullopt; }"),
            ("missing.insert(listener.id);", ""),
            ("missing.erase(row.actor);", "missing.erase(row.target.value_or(0));"),
            ("if (!missing.empty()) { return std::nullopt; }", ""),
        )

        def verify_handle_validation(source):
            require_order(
                body(source, "std::unique_ptr<Hearing> Hearing::bind("),
                "for (const auto &listener : listeners)",
                "listener.id <= previous || world.id(listener.owner) != listener.id",
                "return nullptr;",
                "previous = listener.id;",
            )

        self.check_mutations(
            "hearing.cpp", verify_handle_validation,
            ("listener.id <= previous || world.id(listener.owner) != listener.id", "listener.id <= previous"),
        )

    def test_single_owned_step_and_weak_receiver_views(self):
        def verify_step(source):
            step = body(source, "class RestoredHearingStep final : public BehaviorBatch")
            self.assertEqual(step.count("HearingFeedOwnerowner;"), 1)
            require_order(
                step,
                "RestoredHearingStep(const World &scene, const FixedStep &timer, HearingFeedOwner batch) : "
                "world(scene), clock(timer), owner(std::move(batch)) {}",
                "bool tick() override { return owner.tick(world, clock); }",
                "const World &world; const FixedStep &clock; HearingFeedOwner owner;",
            )

        self.check_mutations(
            ADAPTER, verify_step,
            ("owner(std::move(batch))", "owner(batch)"),
            ("HearingFeedOwner owner;", "HearingFeedOwner &owner;"),
            ("HearingFeedOwner owner;", "HearingFeedOwner owner; HearingFeedOwner owner;"),
            ("return owner.tick(world, clock);", "return true;"),
        )

        def verify_result(source):
            self.assertEqual(body(source, "struct RestoredHearing"), compact("RestoredSequence sequences; HearingFeed feed;"))

        self.check_mutations(
            HEADER, verify_result,
            ("HearingFeed feed;", "HearingFeed &feed;"),
            ("HearingFeed feed;", "HearingFeedOwner feed;"),
        )

        def verify_weak_feed(source):
            require_order(
                body(source, "class HearingFeed"),
                "explicit HearingFeed(const std::shared_ptr<State> &owner) : view(owner) {}",
                "std::weak_ptr<State> view;",
            )

        self.check_mutations(
            "hearing_feed.h", verify_weak_feed,
            ("std::weak_ptr<State> view;", "std::shared_ptr<State> view;"),
        )

    def test_shared_attachment_failure_returns_no_observers(self):
        def verify(source):
            attach = body(source, ATTACH)
            call = "attach_impl(runtime, product, rows, std::move(step))"
            self.assertEqual(attach.count(compact(call)), 1)
            self.assertEqual(attach.count("returnRestoredHearing{"), 1)
            self.assertNotIn("runtime.attach_behavior(", attach)
            self.assertNotIn("runtime.fail(", attach)
            require_order(
                attach,
                "try {",
                "auto feed = owner->feed();",
                "auto step = std::make_unique<RestoredHearingStep>(world, clock, std::move(*owner));",
                f"auto sequences = {call};",
                "if (sequences) { return RestoredHearing{ std::move(*sequences), std::move(feed) }; }",
                "catch (...) {}",
            )
            self.assertTrue(attach.endswith(compact("#endif return std::nullopt;")))

        self.check_mutations(
            ADAPTER, verify,
            ("std::move(*owner)", "*owner"),
            ("attach_impl(runtime, product, rows, std::move(step))", "attach(runtime, product, rows)"),
            ("attach_impl(runtime, product, rows, std::move(step))",
             "attach_impl(runtime, product, rows, nullptr)"),
            ("if (sequences) {", "if (true) {"),
            ("std::span<const HearingListener> listeners, std::size_t shared_budget)",
             "std::span<const HearingListener> listeners, std::size_t shared_budget, const HearingFeed &donor_feed)"),
            ("std::move(feed)", "donor_feed"),
            ("} catch (...) {", "} catch (...) { runtime.fail();"),
            ("#endif return std::nullopt; }", "#endif return RestoredHearing{}; }"),
        )

    def test_default_sequence_files_have_no_concrete_hearing_dependency(self):
        def verify(source):
            self.assertNotRegex(source, r'#include[<"][^">]*hearing[^">]*[">]')
            for concrete in ("HearingFeedOwner", "RestoredHearingStep", "Hearing::bind", "HearingFeed::stage"):
                self.assertNotIn(concrete, source)

        for name, anchor in (
            ("restored_sequence.h", '#include "behavior_sequence_state.h"'),
            ("restored_sequence.cpp", '#include "restored_sequence.h"'),
        ):
            self.check_mutations(
                name, verify,
                (anchor, anchor + '\n#include "restored_hearing.h"'),
                (anchor, anchor + '\n#include "hearing_feed.h"'),
                (anchor, anchor + "\nauto owner = HearingFeedOwner::bind(world, clock, listeners, budget);"),
            )


if __name__ == "__main__":
    unittest.main()
