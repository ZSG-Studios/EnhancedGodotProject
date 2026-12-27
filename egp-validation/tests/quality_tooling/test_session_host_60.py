"""Portable source and integer reference controls for SessionHost60."""

from fractions import Fraction
from pathlib import Path
import random
import unittest

from test_forward_shadow_writes import body, compact, require_order


WORLD = Path(__file__).resolve().parents[3] / "egp-engine/core/egp_world"
SOURCE = "session_host_60.cpp"
HEADER = "session_host_60.h"
MAX = (1 << 64) - 1
STAMP_CHECK = "delta > ((std::numeric_limits<FixedStep::Count>::max)() - stamp) / units_per_us"
CONSUME = "if (host.last_update() == before + 1) { watermark = raw; stamp = *next; }"


class SessionHost60Tests(unittest.TestCase):
    def check(self, name, verify, *changes):
        source = compact((WORLD / name).read_text(encoding="utf-8"))
        verify(source)
        for before, after in changes:
            with self.subTest(file=name, mutation=before):
                original = compact(before)
                self.assertEqual(source.count(original), 1)
                changed = source.replace(original, compact(after), 1)
                self.assertNotEqual(changed, source)
                with self.assertRaises(AssertionError):
                    verify(changed)

    def test_launch_keeps_capacity_and_seeds_origin_only_after_start(self):
        def header(source):
            owner = body(source, "class SessionHost60")
            self.assertIn(compact("static constexpr FixedStep::Count units_per_second = 3'000'000;"), owner)
            self.assertIn(compact("static constexpr FixedStep::Count duration = 50'000;"), owner)
            self.assertEqual(owner.partition("private:")[2], compact("""
                [[nodiscard]] std::optional<FixedStep::Count> timestamp(std::uint64_t raw) const;
                std::optional<std::uint64_t> watermark;
                FixedStep::Count stamp = 0;
                bool paused = false;
                SessionHost host;
            """))
            self.assertEqual(body(owner, "std::shared_ptr<const SessionSample> latest() const"),
                             "returnhost.latest();")

        self.check(HEADER, header,
                   ("units_per_second = 3'000'000", "units_per_second = 1'000'000"),
                   ("duration = 50'000", "duration = 16'667"),
                   ("FixedStep::Count stamp = 0;", "FixedStep::Count stamp = 1;"),
                   ("bool paused = false;", "bool paused = true;"),
                   ("SessionHost host;", "SessionHost &host;"),
                   ("return host.latest();", "outer_update_us(*watermark); return host.latest();"))

        def implementation(source):
            for method, args in (("start", "draft, root"), ("start_cooked", "product")):
                self.assertEqual(body(source, f"bool SessionHost60::{method}("), compact(
                    f"config.duration = duration; return host.{method}({args}, std::move(config), 0);"
                ))
            self.assertEqual(body(source, "bool SessionHost60::begin_us("), compact("""
                if (!host.running() || watermark) { return false; }
                watermark = raw; return true;
            """))

        self.check(SOURCE, implementation,
                   ("return host.start(draft, root, std::move(config), 0);",
                    "config.max_ticks_per_batch = 2; return host.start(draft, root, std::move(config), 0);"),
                   ("return host.start_cooked(product, std::move(config), 0);",
                    "return host.start_cooked(product, std::move(config), 1);"),
                   ("if (!host.running() || watermark)", "if (!host.running())"),
                   ("if (!host.running() || watermark)", "if (watermark)"))

    def test_conversion_checks_order_and_remaining_room_before_scaling(self):
        def verify(source):
            self.assertEqual(body(source, "SessionHost60::timestamp(std::uint64_t raw) const"), compact(f"""
                if (!host.running() || !watermark || raw < *watermark) {{ return std::nullopt; }}
                if (paused) {{ return stamp; }}
                constexpr FixedStep::Count units_per_us = 3;
                static_assert(units_per_us * 1'000'000 == units_per_second && duration * 60 == units_per_second);
                const auto delta = raw - *watermark;
                if ({STAMP_CHECK}) {{ return std::nullopt; }}
                return stamp + delta * units_per_us;
            """))

        self.check(SOURCE, verify,
                   ("raw < *watermark", "raw <= *watermark"),
                   ("raw < *watermark", "false"),
                   ("raw - *watermark", "raw"),
                   ("units_per_us = 3", "units_per_us = 1"),
                   (STAMP_CHECK, STAMP_CHECK.replace(" > ", " >= ")),
                   (STAMP_CHECK, STAMP_CHECK.replace(" - stamp", "")),
                   ("return stamp + delta * units_per_us;", "return delta * units_per_us;"))

    def test_accepted_failure_consumes_once_and_paused_updates_do_not_dispatch(self):
        def update(source):
            self.assertEqual(body(source, "bool SessionHost60::outer_update_us("), compact(f"""
                const auto next = timestamp(raw);
                if (!next) {{ return false; }}
                if (paused) {{ watermark = raw; return false; }}
                const auto before = host.last_update();
                if (before == (std::numeric_limits<std::uint64_t>::max)()) {{ return false; }}
                const bool advanced = host.outer_update(*next);
                {CONSUME}
                return advanced;
            """))
            self.assertEqual(source.count("host.outer_update("), 1)

        self.check(SOURCE, update,
                   ("if (paused) { watermark = raw; return false; }", ""),
                   ("if (paused) { watermark = raw; return false; }",
                    "if (paused) { watermark = raw; stamp = *next; return host.outer_update(*next); }"),
                   ("if (paused) { watermark = raw; return false; }", "if (paused) { return false; }"),
                   ("if (before == (std::numeric_limits<std::uint64_t>::max)()) { return false; }", ""),
                   ("host.last_update() == before + 1", "advanced"),
                   ("host.last_update() == before + 1", "true"),
                   ("const bool advanced = host.outer_update(*next);",
                    "const bool advanced = host.outer_update(*next); host.outer_update(*next);"),
                   ("return advanced;", "return true;"))

        host = compact((WORLD / "session_host.cpp").read_text(encoding="utf-8"))
        require_order(body(host, "bool SessionHost::outer_update("),
                      "previous = now;", "return session.pump(next, elapsed);")
        pump = compact((WORLD / "session_pump.cpp").read_text(encoding="utf-8"))
        require_order(body(pump, "bool SessionPump::pump("),
                      "state = State::Busy; last = update_id;",
                      "if (!session.advance(elapsed))",
                      "else { close(); } return false;")

    def test_pause_keeps_active_gap_and_resume_excludes_paused_interval(self):
        def verify(source):
            self.assertEqual(body(source, "bool SessionHost60::pause_solo_us("), compact("""
                if (paused) { return false; }
                const auto next = timestamp(raw);
                if (!next) { return false; }
                stamp = *next; watermark = raw; paused = true; return true;
            """))
            self.assertEqual(body(source, "bool SessionHost60::resume_solo_us("), compact("""
                if (!paused || !timestamp(raw)) { return false; }
                watermark = raw; paused = false; return true;
            """))

        self.check(SOURCE, verify,
                   ("stamp = *next; watermark = raw; paused = true;", "watermark = raw; paused = true;"),
                   ("stamp = *next; watermark = raw; paused = true;", "stamp = *next; paused = true;"),
                   ("if (!paused || !timestamp(raw))", "if (!paused)"),
                   ("watermark = raw; paused = false;", "paused = false;"),
                   ("watermark = raw; paused = false;", "watermark = raw; stamp = 0; paused = false;"))

    def test_sampled_integer_conversion_matches_rational_60_hz(self):
        rng = random.Random(60)
        ages = [rng.randrange(MAX // 3 + 1) for _ in range(256)]
        ages += [0, 16_666, 16_667, 66_667, 1_000_000, MAX // 3]
        for age in ages:
            with self.subTest(age=age):
                ticks, remainder = divmod(3 * age, 50_000)
                self.assertEqual(ticks + Fraction(remainder, 50_000), Fraction(age * 60, 1_000_000))
        self.assertEqual((MAX // 3) * 3, MAX)
        self.assertGreater((MAX // 3 + 1) * 3, MAX)
        origin = 18_000_000_000_000_000_000
        self.assertEqual([(raw - origin) * 3 for raw in (origin + 16_666, origin + 16_667)],
                         [49_998, 50_001])
        self.assertGreater(origin * 3, MAX)
        # A duplicate raw reading still admits one batch, without adding time.
        completed = 0
        checkpoints = []
        for age in (16_666, 16_667, 66_667, 66_667, 66_667):
            scheduled, remainder = divmod(age * 3, 50_000)
            completed = min(completed + 1, scheduled)
            checkpoints.append((scheduled, completed, scheduled - completed, remainder))
        self.assertEqual(checkpoints, [(0, 0, 0, 49_998), (1, 1, 0, 1),
                                       (4, 2, 2, 1), (4, 3, 1, 1), (4, 4, 0, 1)])
        # Keep the active gap at pause, then add only post-resume time.
        self.assertEqual(3 * (15_000 + (116_667 - 115_000)), 50_001)
        self.assertEqual(divmod(3 * (40_000 + (9_050_000 - 9_040_000)), 50_000), (3, 0))


if __name__ == "__main__":
    unittest.main()
