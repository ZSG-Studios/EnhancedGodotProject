"""Portable source controls for the bounded, single-owner World session pump."""

from pathlib import Path
import unittest

from test_forward_shadow_writes import body, compact


WORLD = Path(__file__).resolve().parents[3] / "egp-engine" / "core" / "egp_world"
PUMP = "bool SessionPump::pump("
START_ONCE = "bool SessionPump::start_once("
EXCEPTIONS = "#if defined(__cpp_exceptions) || defined(_CPPUNWIND)"
ADMISSION = """
    if (state != State::Running || update_id <= last) { return false; }
    state = State::Busy;
    last = update_id;
"""
ADVANCE_FAILURE = """
    if (!session.advance(elapsed)) {
        if (session.running()) { state = State::Running; }
        else { close(); }
        return false;
    }
"""
PUBLICATION = """
    const auto current = session.outcome();
    const auto *world = session.world();
    const auto previous = sample ? sample->outcome.completed : 0;
    if (!current || !world || current->completed < previous || current->completed - previous > 1) {
        close();
        return false;
    }
    if (current->completed != previous) {
        sample = std::make_shared<const SessionSample>(SessionSample{
            update_id, world->epoch(), *current, world->snapshot(), world->events() });
    }
    state = State::Running;
    return true;
"""


def check_pump(source):
    expected = (
        ADMISSION, EXCEPTIONS, "try { #endif", "if (batch_limit) { return advance_batch(elapsed); }", ADVANCE_FAILURE, PUBLICATION,
        EXCEPTIONS, "} catch (...) { close(); return false; } #endif",
    )
    assert body(source, PUMP) == compact("\n".join(expected)), "pump admission, dispatch or publication changed"
    assert source.count(compact("session.advance(")) == 1, "extra session advance outside pump"
    assert source.count(compact("session.advance_observed(")) == 1, "extra observed advance"
    assert source.count(compact("advance_batch(")) == 2, "extra batch dispatch outside pump"


def check_batch(source):
    check_pump(source)
    assert body(source, "bool SessionPump::advance_batch(") == compact("""
        struct Collector final : CompletedTickSink {
            const std::uint64_t id;
            const FixedStep::Count limit;
            FixedStep::Count previous;
            SessionBatch pending;
            Collector(std::uint64_t update, FixedStep::Count capacity, FixedStep::Count completed) :
                    id(update), limit(capacity), previous(completed) {}
            bool observe(const World &world, const FixedStep &clock, FixedStep::Count tick) override {
                if (pending.size() >= limit || tick <= previous || tick - previous != 1 ||
                        clock.begun() != tick || clock.completed() != tick) { return false; }
                const StandaloneOutcome result{ clock.scheduled(), tick, clock.outstanding(),
                    clock.remainder(), world.state_hash() };
                pending.push_back(std::make_shared<const SessionSample>(SessionSample{
                    id, world.epoch(), result, world.snapshot(), world.events() }));
                previous = tick;
                return true;
            }
        };
        Collector collector(last, batch_limit, sample ? sample->outcome.completed : 0);
        if (!session.advance_observed(elapsed, collector)) {
            if (session.running()) { state = State::Running; } else { close(); }
            return false;
        }
        const auto current = session.outcome();
        if (!current || current->completed != collector.previous) { close(); return false; }
        batch = std::make_shared<const SessionBatch>(std::move(collector.pending));
        if (!batch->empty()) { sample = batch->back(); }
        state = State::Running;
        return true;
    """), "collector admission, failure or publication changed"


def check_lifecycle(source):
    expected = (
        ("SessionPump::~SessionPump()", "stop();"),
        ("void SessionPump::close() noexcept", "state = State::Closed; batch.reset(); sample.reset(); session.stop();"),
        ("void SessionPump::stop() noexcept", "if (state == State::Ready || state == State::Running) { close(); }"),
        (START_ONCE, f"""
            if (state != State::Ready) {{ return false; }}
            state = State::Busy;
            {EXCEPTIONS}
            try {{
            #endif
                const bool allowed = batched ? capacity > 0 && capacity <= SessionBatch{{}}.max_size() : capacity == 1;
                if (allowed && launch()) {{ batch_limit = batched ? capacity : 0; state = State::Running; return true; }}
            {EXCEPTIONS}
            }} catch (...) {{}}
            #endif
            close();
            return false;
        """),
        ("bool SessionPump::start(", """
            return start_once(config.max_ticks_per_batch, [&] { return session.start(draft, root, std::move(config)); });
        """),
        ("bool SessionPump::start_cooked(", """
            return start_once(config.max_ticks_per_batch, [&] { return session.start_cooked(product, std::move(config)); });
        """),
        ("SessionPump::outcome() const", "return running() ? session.outcome() : std::nullopt;"),
    )
    expected += (
        ("bool SessionPump::start_batch(", """
            return start_once(config.max_ticks_per_batch, [&] { return session.start(draft, root, std::move(config)); }, true);
        """),
        ("bool SessionPump::start_cooked_batch(", """
            return start_once(config.max_ticks_per_batch, [&] { return session.start_cooked(product, std::move(config)); }, true);
        """),
    )
    for signature, expected_body in expected:
        assert body(source, signature) == compact(expected_body), signature


def check_owner(header):
    owner = body(header, "class SessionPump")
    private = """
        friend class SessionBatchTimers;
        enum class State { Ready, Busy, Running, Closed };
        template <typename Launch> bool start_once(FixedStep::Count capacity, Launch launch, bool batched = false);
        bool advance_batch(FixedStep::Count elapsed);
        void close() noexcept;
        State state = State::Ready;
        std::uint64_t last = 0;
        std::shared_ptr<const SessionSample> sample;
        FixedStep::Count batch_limit = 0;
        std::shared_ptr<const SessionBatch> batch;
        Standalone session;
    """
    assert owner.partition("private:")[2] == compact(private), "one private Standalone, sample and ordinal required"
    assert compact("SessionPump(const SessionPump &) = delete;") in owner
    assert compact("SessionPump &operator=(const SessionPump &) = delete;") in owner
    assert body(owner, "bool running() const") == compact("return state == State::Running;")
    assert body(owner, "std::uint64_t last_update() const") == compact("return last;")
    assert body(owner, "std::shared_ptr<const SessionSample> latest() const") == compact("return sample;")
    assert compact("using SessionBatch = std::vector<std::shared_ptr<const SessionSample>>;") in header
    assert body(owner, "std::shared_ptr<const SessionBatch> latest_batch() const") == compact("return batch;")
    assert body(header, "struct SessionSample") == compact("""
        std::uint64_t update_id;
        std::uint64_t epoch;
        StandaloneOutcome outcome;
        Snapshot records;
        std::vector<Event> events;
    """), "sample must own its records and events"


class SessionPumpSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = compact((WORLD / "session_pump.h").read_text(encoding="utf-8"))
        cls.source = compact((WORLD / "session_pump.cpp").read_text(encoding="utf-8"))

    def reject_changes(self, text, check, changes):
        check(text)
        for original, replacement in changes:
            with self.subTest(original=original, replacement=replacement):
                needle = compact(original)
                self.assertEqual(text.count(needle), 1)
                changed = text.replace(needle, compact(replacement), 1)
                self.assertNotEqual(text, changed)
                with self.assertRaises(AssertionError):
                    check(changed)

    def test_one_owner_and_immutable_observers(self):
        self.reject_changes(self.header, check_owner, (
            ("Standalone session;", "Standalone session; FixedStep other_clock;"),
            ("SessionPump(const SessionPump &) = delete;", "SessionPump(const SessionPump &) = default;"),
            ("std::uint64_t last = 0;", "std::uint64_t last = 1;"),
            ("Snapshot records;", "const Snapshot &records;"),
            ("std::vector<Event> events;", "std::span<const Event> events;"),
            ("latest() const { return sample; }", "latest() const { session.advance(0); return sample; }"),
            ("std::shared_ptr<const SessionSample> latest()", "std::shared_ptr<SessionSample> latest()"),
        ))
        standalone = compact((WORLD / "standalone.h").read_text(encoding="utf-8"))
        self.assertEqual(body(standalone, "bool advance(FixedStep::Count elapsed)"), compact("return runtime.advance(elapsed);"))

    def test_admission_precedes_the_only_unmodified_elapsed_dispatch(self):
        self.reject_changes(self.source, check_pump, (
            ("update_id <= last", "update_id < last"),
            ("update_id <= last", "update_id == last"),
            ("state != State::Running || update_id <= last", "state == State::Closed || update_id <= last"),
            ("return false; } state = State::Busy; last = update_id;", "last = update_id; return false; } state = State::Busy;"),
            ("last = update_id;", ""),
            ("if (!session.advance(elapsed))", "if (elapsed == 0 || !session.advance(elapsed))"),
            ("if (!session.advance(elapsed))", "if (!session.advance(elapsed + 1))"),
            ("if (!session.advance(elapsed))", "session.advance(elapsed); if (!session.advance(elapsed))"),
        ))
        moved = self.source.replace(compact("last = update_id;"), "", 1).replace(
            compact("const auto current = session.outcome(); const auto *world"),
            compact("last = update_id; const auto current = session.outcome(); const auto *world"), 1,
        )
        self.assertIn(compact("last = update_id; const auto current"), moved)
        with self.assertRaises(AssertionError):
            check_pump(moved)

    def test_only_new_single_tick_publishes_and_dispatch_failures_are_bounded(self):
        self.reject_changes(self.source, check_pump, (
            ("if (!session.advance(elapsed)) { if (session.running()) { state = State::Running; }", "if (!session.advance(elapsed)) { if (session.running()) { sample.reset(); state = State::Running; }"),
            ("else { close(); } return false; } const auto current = session.outcome(); const auto *world", "else { state = State::Running; } return false; } const auto current = session.outcome(); const auto *world"),
            ("current->completed < previous ||", ""),
            ("current->completed - previous > 1", "current->completed - previous > 2"),
            ("if (current->completed != previous)", "if (current->completed >= previous)"),
            ("world->snapshot(), world->events()", "world->snapshot(), {}"),
            ("} catch (...) { close(); return false; }", "} catch (...) { state = State::Running; return false; }"),
        ))

    def test_startup_and_shutdown_do_not_admit_pending_or_closed_work(self):
        self.reject_changes(self.source, check_lifecycle, (
            ("max_size() : capacity == 1", "max_size() : capacity <= 1"),
            ("return start_once(config.max_ticks_per_batch, [&] { return session.start(draft, root, std::move(config)); });", "return start_once(1, [&] { return session.start(draft, root, std::move(config)); });"),
            ("return start_once(config.max_ticks_per_batch, [&] { return session.start_cooked(product, std::move(config)); });", "return start_once(1, [&] { return session.start_cooked(product, std::move(config)); });"),
            ("state != State::Ready", "state == State::Busy"),
            ("if (state == State::Ready || state == State::Running)", "if (state != State::Closed)"),
            ("state = State::Closed; batch.reset(); sample.reset(); session.stop();", "batch.reset(); sample.reset(); session.stop(); state = State::Closed;"),
            ("sample.reset(); session.stop();", "session.stop();"),
            ("return running() ? session.outcome() : std::nullopt;", "return session.outcome();"),
            ("SessionPump::~SessionPump() { stop(); }", "SessionPump::~SessionPump() {}"),
        ))


    def test_batch_launch_is_explicit_and_retains_the_single_tick_default(self):
        self.reject_changes(self.header, check_owner, (
            ("bool batched = false", "bool batched = true"),
            ("std::shared_ptr<const SessionBatch> latest_batch()", "std::shared_ptr<SessionBatch> latest_batch()"),
            ("latest_batch() const { return batch; }", "latest_batch() const { return std::move(batch); }"),
        ))
        self.reject_changes(self.source, check_lifecycle, (
            ("SessionBatch{}.max_size()", "capacity"),
            ("capacity > 0 &&", ""),
            ("batch_limit = batched ? capacity : 0;", "batch_limit = capacity;"),
            ("return session.start(draft, root, std::move(config)); }, true);", "return session.start(draft, root, std::move(config)); });"),
            ("return session.start_cooked(product, std::move(config)); });", "return session.start_cooked(product, std::move(config)); }, true);"),
            ("batch.reset(); sample.reset();", "sample.reset();"),
        ))

    def test_batch_dispatch_and_all_or_nothing_publication(self):
        self.reject_changes(self.source, check_batch, (
            ("return advance_batch(elapsed);", "advance_batch(elapsed);"),
            ("return advance_batch(elapsed);", "return advance_batch(0);"),
            ("if (!session.advance_observed(elapsed, collector))", "session.advance(elapsed); if (!session.advance_observed(elapsed, collector))"),
            ("pending.size() >= limit", "pending.size() > limit"),
            ("tick - previous != 1", "false"),
            ("clock.begun() != tick ||", ""),
            ("|| clock.completed() != tick", ""),
            ("std::make_shared<const SessionSample>(SessionSample{ id,", "std::make_shared<SessionSample>(SessionSample{ id,"),
            ("Collector collector(last, batch_limit, sample ? sample->outcome.completed : 0);", "Collector collector(last, batch_limit, 0);"),
            ("if (!session.advance_observed(elapsed, collector)) { if (session.running()) { state = State::Running; }", "if (!session.advance_observed(elapsed, collector)) { if (session.running()) { batch.reset(); state = State::Running; }"),
            ("|| current->completed != collector.previous", ""),
            ("if (!current || current->completed != collector.previous) { close(); return false; }", "if (!current || current->completed != collector.previous) { batch = std::make_shared<const SessionBatch>(std::move(collector.pending)); close(); return false; }"),
            ("if (!batch->empty()) { sample = batch->back(); }", "sample = batch->back();"),
            ("sample = batch->back();", "sample = std::make_shared<const SessionSample>(*batch->back());"),
        ))
        standalone = compact((WORLD / "standalone.h").read_text(encoding="utf-8"))
        self.assertEqual(body(standalone, "bool advance_observed("), compact("return runtime.advance_observed(elapsed, sink);"))


if __name__ == "__main__":
    unittest.main()
