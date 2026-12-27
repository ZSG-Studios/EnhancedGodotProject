"""Portable source controls for the outer SessionHost owner."""

from pathlib import Path
import re
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
HEADER = "session_host.h"
SOURCE = "session_host.cpp"
UPDATE = "bool SessionHost::outer_update(FixedStep::Count now)"
DRAFT = "bool SessionHost::start(const documents::Draft &draft, const documents::Key &root,"
COOKED = "bool SessionHost::start_cooked(const documents::CookedScene &product,"
START_ARGS = " RuntimeConfig config, FixedStep::Count baseline)"
ADMIT = "if (!session.running() || now < previous) { return false; }"
EXHAUSTED = "if (last == (std::numeric_limits<std::uint64_t>::max)()) { return false; }"
FORWARD = "previous = now; return session.pump(next, elapsed);"
LATEST = "std::shared_ptr<const SessionSample> latest() const { return session.latest(); }"


class SessionHostTests(unittest.TestCase):
    def check(self, name, verify, *mutations):
        source = compact((WORLD / name).read_text(encoding="utf-8"))
        verify(source)
        for before, after in mutations:
            with self.subTest(file=name, mutation=before):
                old = compact(before)
                self.assertEqual(source.count(old), 1)
                changed = source.replace(old, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_both_successful_launch_routes_fix_the_session_baseline(self):
        def verify(source):
            for signature, invocation in (
                (DRAFT, "session.start(draft, root, std::move(config))"),
                (COOKED, "session.start_cooked(product, std::move(config))"),
            ):
                self.assertEqual(body(source, signature + START_ARGS), compact(
                    f"if (!{invocation}) {{ return false; }} previous = baseline; return true;"
                ))

        self.check(SOURCE, verify,
                   ("previous = baseline; return true; } bool SessionHost::start_cooked",
                    "return true; } bool SessionHost::start_cooked"),
                   ("previous = baseline; return true; } bool SessionHost::outer_update",
                    "previous = 0; return true; } bool SessionHost::outer_update"),
                   ("if (!session.start(draft, root, std::move(config))) { return false; }",
                    "if (!session.start(draft, root, std::move(config))) { previous = baseline; return false; }"),
                   ("if (!session.start_cooked(product, std::move(config))) { return false; }",
                    "if (!session.start_cooked(product, std::move(config))) { return true; }"))

    def test_reversal_busy_and_exhaustion_refuse_before_state_changes(self):
        def verify(source):
            self.assertEqual(body(source, UPDATE), compact(
                ADMIT + "const auto last = session.last_update();" + EXHAUSTED +
                "const auto next = last + 1; const auto elapsed = now - previous;" + FORWARD
            ))
            self.assertEqual(source.count("session.pump("), 1)
            self.assertEqual(re.findall(r'#include("[^"]+"|<[^>]+>)', source),
                             ['"session_host.h"', "<limits>", "<utility>"])

        self.check(SOURCE, verify,
                   (ADMIT, ADMIT.replace("now < previous", "now <= previous")),
                   (ADMIT, ADMIT.replace("!session.running() || ", "")),
                   (ADMIT, ADMIT.replace("return false;", "previous = now; return false;")),
                   (ADMIT, ADMIT.replace("now < previous", "false")),
                   (EXHAUSTED, ""),
                   ("const auto next = last + 1;", "const auto next = last;"),
                   ("now - previous", "now"),
                   ("now - previous", "Engine::get_singleton()->get_process_frames()"),
                   (FORWARD, "if (!session.pump(next, elapsed)) { return false; } previous = now; return true;"),
                   (FORWARD, "previous = now; session.pump(next, elapsed); return session.pump(next + 1, 0);"),
                   ('#include "session_host.h"', '#include "session_host.h"\n#include "servers/rendering_server.h"'))

    def test_observers_are_read_only_and_samples_own_their_lifetime(self):
        def verify(source):
            self.assertEqual(re.findall(r'#include("[^"]+"|<[^>]+>)', source),
                             ['"session_pump.h"', "<cstdint>", "<memory>", "<optional>"])
            host = body(source, "class SessionHost")
            self.assertIn(compact("SessionHost(const SessionHost &) = delete;"
                                  "SessionHost &operator=(const SessionHost &) = delete;"), host)
            self.assertEqual(host.partition("private:")[2],
                             compact("FixedStep::Count previous = 0; SessionPump session;"))
            for signature, result in (
                ("bool running() const", "return session.running();"),
                ("std::uint64_t last_update() const", "return session.last_update();"),
                ("std::optional<StandaloneOutcome> outcome() const", "return session.outcome();"),
                ("std::shared_ptr<const SessionSample> latest() const", "return session.latest();"),
                ("void stop() noexcept", "session.stop();"),
            ):
                self.assertEqual(body(host, signature), compact(result))
            self.assertNotIn("session.pump(", host)

        self.check(HEADER, verify,
                   (LATEST, LATEST.replace("return session.latest();", "outer_update(previous); return session.latest();")),
                   (LATEST, LATEST.replace("const SessionSample", "SessionSample")),
                   (LATEST, LATEST.replace("return session.latest();", "return {};")),
                   ("void stop() noexcept { session.stop(); }", "void stop() noexcept {}"),
                   ("private: FixedStep::Count previous = 0;", "public: FixedStep::Count previous = 0;"),
                   ("SessionPump session;", "SessionPump &session;"),
                   ("SessionHost(const SessionHost &) = delete;", "SessionHost(const SessionHost &) = default;"))

    def test_the_real_pump_owns_one_tick_budgets_and_terminal_cleanup(self):
        def verify_pump_header(source):
            owner = body(source, "class SessionPump")
            self.assertIn(compact("bool start_once(FixedStep::Count capacity, Launch launch, bool batched = false);"), owner)
            self.assertIn(compact("FixedStep::Count batch_limit = 0;"), owner)

        self.check("session_pump.h", verify_pump_header,
                   ("bool batched = false", "bool batched = true"),
                   ("FixedStep::Count batch_limit = 0;", "FixedStep::Count batch_limit = 1;"))

        def verify(source):
            require_order(body(source, "bool SessionPump::start_once(FixedStep::Count capacity, Launch launch, bool batched)"),
                          "if (state != State::Ready) { return false; }", "state = State::Busy;",
                          "const bool allowed = batched ? capacity > 0 && capacity <= SessionBatch{}.max_size() : capacity == 1;",
                          "if (allowed && launch()) { batch_limit = batched ? capacity : 0; state = State::Running; return true; }",
                          "close(); return false;")
            for name, launch in (
                ("start", "session.start(draft, root, std::move(config))"),
                ("start_cooked", "session.start_cooked(product, std::move(config))"),
            ):
                forwarding = f"return start_once(config.max_ticks_per_batch, [&] {{ return {launch}; }}"
                self.assertEqual(body(source, f"bool SessionPump::{name}("), compact(forwarding + ");"))
                self.assertEqual(body(source, f"bool SessionPump::{name}_batch("), compact(forwarding + ", true);"))
            require_order(body(source, "bool SessionPump::pump("),
                          "if (state != State::Running || update_id <= last) { return false; }",
                          "state = State::Busy; last = update_id;",
                          "if (batch_limit) { return advance_batch(elapsed); }",
                          "if (!session.advance(elapsed))",
                          "current->completed - previous > 1", "if (current->completed != previous)",
                          "sample = std::make_shared<const SessionSample>")
            self.assertEqual(source.count("session.advance("), 1)
            self.assertEqual(body(source, "SessionPump::~SessionPump()"), "stop();")
            self.assertEqual(body(source, "void SessionPump::close() noexcept"),
                             compact("state = State::Closed; batch.reset(); sample.reset(); session.stop();"))

        self.check("session_pump.cpp", verify,
                   ("capacity == 1", "capacity >= 1"),
                   ("capacity <= SessionBatch{}.max_size()", "true"),
                   ("batch_limit = batched ? capacity : 0;", "batch_limit = capacity;"),
                   ("session.start(draft, root, std::move(config)); });",
                    "session.start(draft, root, std::move(config)); }, true);"),
                   ("session.start_cooked(product, std::move(config)); });",
                    "session.start_cooked(product, std::move(config)); }, config.max_ticks_per_batch > 1);"),
                   ("session.start(draft, root, std::move(config)); }, true);",
                    "session.start(draft, root, std::move(config)); }, false);"),
                   ("session.start_cooked(product, std::move(config)); }, true);",
                    "session.start_cooked(product, std::move(config)); });"),
                   ("if (batch_limit) { return advance_batch(elapsed); }", "return advance_batch(elapsed);"),
                   ("if (!session.advance(elapsed))", "if (!session.advance(elapsed ? elapsed : 1))"),
                   ("if (!session.advance(elapsed))", "session.advance(0); if (!session.advance(elapsed))"),
                   ("current->completed - previous > 1", "current->completed - previous > 2"),
                   ("sample.reset();", ""),
                   ("batch.reset();", ""),
                   ("SessionPump::~SessionPump() { stop(); }", "SessionPump::~SessionPump() {}"))

        clock = compact((WORLD / "fixed_step.cpp").read_text(encoding="utf-8"))
        require_order(body(clock, "bool FixedStep::advance(Count elapsed)"), "budget = limit;")
        require_order(body(clock, "FixedStep::Count FixedStep::begin_tick()"),
                      "budget == 0", "--budget;", "return ++begun_count;")


if __name__ == "__main__":
    unittest.main()
