"""Static WorkerSession lifecycle contracts, not C++ scheduling or guest tests."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]


def clean(text):
    return re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)


def compact(text):
    return re.sub(r"\s+", "", clean(text))


def body(source, name):
    text = clean(source)
    signature = re.search(r"WorkerSession::" + re.escape(name) + r"\([^)]*\)[^{]*\{", text)
    if not signature:
        raise ValueError("method absent: " + name)
    start = signature.end()
    depth = 1
    for i in range(start, len(text)):
        depth += (text[i] == "{") - (text[i] == "}")
        if depth == 0:
            return compact(text[start:i])
    raise ValueError("unclosed method")


def need(ok, why):
    if not ok:
        raise ValueError(why)


def ordered(text, *parts):
    at = 0
    for part in parts:
        index = text.find(compact(part), at)
        need(index >= 0, "missing or reordered: " + part)
        at = index + len(compact(part))


def guard(header, source):
    pattern = r'#ifndef\s+EGP_PRIVATE_GUEST_WORKER\s+#error\s+"[^"\n]+"\s+#endif'
    need(all(re.search(pattern, clean(t)) for t in (header, source)), "private guard")


def ownership(header, source):
    h = compact(header)
    for declaration in ("const std::uint32_t owner_, generation_;", "const std::chrono::milliseconds epoch_period_;",
                        "WasmtimeScalar scalar_;", "std::thread ticker_;",
                        "WorkerSession(const WorkerSession &) = delete;", "WorkerSession(WorkerSession &&) = delete;",
                        "WorkerSession &operator=(const WorkerSession &) = delete;", "WorkerSession &operator=(WorkerSession &&) = delete;"):
        need(compact(declaration) in h, "single owner declaration")
    need(h.count("WasmtimeScalarscalar_;") == 1 and "staticWasmtimeScalar" not in h, "owned adapter")
    need(".detach(" not in compact(source), "detached ticker")


def startup(header, source):
    b = body(source, "start")
    ordered(b, "std::lock_guard<std::mutex> lock(lifecycle_);", "if (state_ != State::fresh) return out;",
            "if (cancelled_.load())", "!owner_ || !generation_ || epoch_period_.count() <= 0",
            "state_ = State::starting;", "scalar_.open(bytes, size)", "if (cancelled_.load())",
            "state_ = State::ready;")
    need("std::thread" not in b and "increment_epoch" not in b, "ticker during open")
    need("catch(...){retire();throw;}" in b, "startup exception retirement")
    need("State state_ = State::fresh;".replace(" ", "") in compact(header), "initial state")


def cancellation(header, source):
    need(body(source, "cancel") == "cancelled_.store(true);", "sticky mark only")
    need("cancelled_.store(false)" not in compact(source), "cancellation reset")
    ordered(body(source, "stop"), "cancel();", "lock(lifecycle_)", "retire();")


def wait_protocol(header, source):
    join = body(source, "join_ticker")
    need(join == compact('''{ std::lock_guard<std::mutex> lock(tick_mutex_);
        ticker_stop_.store(true); } tick_wake_.notify_all();
        if (ticker_.joinable()) ticker_.join();'''), "stop publication scope / join ordering")
    tick = body(source, "tick_loop")
    ordered(tick, "lock(tick_mutex_)", "wait_for(lock, epoch_period_, [this] { return ticker_stop_.load(); })",
            "lock.unlock();", "scalar_.increment_epoch();", "lock.lock();")
    need("lifecycle_" not in tick and "ticker_failed_.store(true);" in tick, "ticker error / lock ownership")


def retirement(header, source):
    ordered(body(source, "retire"), "state_ = State::stopping;", "join_ticker();", "scalar_.close();", "state_ = State::closed;")
    need(body(source, "~WorkerSession") == "stop();", "destructor stop")


def exchange(header, source):
    b = body(source, "exchange")
    ordered(b, "lock(lifecycle_)", "if (state_ != State::ready) return out;", "if (cancelled_.load())",
            "word(request, 0) != 48", "word(request, 4) != 2", "word(request, 8) != owner_",
            "word(request, 12) != generation_", "state_ = State::calling;", "ticker_stop_.store(false);",
            "ticker_ = std::thread", "scalar_.exchange(request, out.reply)", "join_ticker();", "if (cancelled_.load())")
    for fragment in ("out.code = Code::cancelled; out.reply.fill(0); retire();",
                     "out.code = Code::ticker_failed; out.reply.fill(0); retire();",
                     "out.code = Code::transport_failed; out.reply.fill(0); retire();",
                     "out.code = Code::rejected; out.reply.fill(0); state_ = State::ready;",
                     "catch (...) { retire(); throw; }"):
        need(compact(fragment) in b, "terminal/rejection distinction")
    need("scalar_.open" not in b, "reopen per call")


CHECKS = (guard, ownership, startup, cancellation, wait_protocol, retirement, exchange)


class PrivateWorkerSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.header = (ROOT / "egp-engine/core/egp_guest/worker_session.h").read_text(encoding="utf-8-sig")
        cls.source = (ROOT / "egp-engine/core/egp_guest/worker_session.cpp").read_text(encoding="utf-8-sig")

    def test_actual_lifecycle_contract(self):
        for check in CHECKS:
            with self.subTest(check=check.__name__):
                check(self.header, self.source)

    def test_unavailable_defaults_and_default_exclusion(self):
        h = compact(self.header)
        for fragment in ("Code code = Code::invalid_state;", "transport = WasmtimeScalar::Status::unavailable;",
                         "bool transport_attempted = false;", "Record reply{};"):
            self.assertIn(compact(fragment), h)
        graph = (ROOT / "egp-engine/xmake/graph.lua").read_text(encoding="utf-8-sig")
        self.assertIn('and not relative:find("^core/egp_guest/")', graph)

    def test_in_memory_mutations_are_refused(self):
        mutations = (
            (guard, "header", "#ifndef EGP_PRIVATE_GUEST_WORKER", "#ifdef EGP_PRIVATE_GUEST_WORKER"),
            (ownership, "header", "WasmtimeScalar scalar_;", "static WasmtimeScalar scalar_;"),
            (ownership, "header", "const std::uint32_t owner_, generation_;", "std::uint32_t owner_, generation_;"),
            (startup, "source", "state_ != State::fresh", "state_ != State::closed"),
            (startup, "source", "scalar_.open(bytes, size)", "scalar_.exchange(bytes, size)"),
            (cancellation, "source", "cancelled_.store(true)", "cancelled_.store(false)"),
            (cancellation, "source", "cancel();\n    std::lock_guard", "std::lock_guard"),
            (wait_protocol, "source", "lock(tick_mutex_);\n        ticker_stop_", "lock(lifecycle_);\n        ticker_stop_"),
            (wait_protocol, "source", "tick_wake_.notify_all();\n    if (ticker_.joinable()) ticker_.join();", "if (ticker_.joinable()) ticker_.join();\n    tick_wake_.notify_all();"),
            (wait_protocol, "source", "        std::lock_guard<std::mutex> lock(tick_mutex_);\n", ""),
            (wait_protocol, "source", "ticker_stop_.store(true);\n    }\n    tick_wake_.notify_all();\n    if (ticker_.joinable()) ticker_.join();", "ticker_stop_.store(true);\n        tick_wake_.notify_all();\n        if (ticker_.joinable()) ticker_.join();\n    }"),
            (retirement, "source", "join_ticker();\n    scalar_.close();", "scalar_.close();\n    join_ticker();"),
            (exchange, "source", "state_ != State::ready", "state_ != State::closed"),
            (exchange, "source", "word(request, 12) != generation_", "word(request, 12) != owner_"),
            (exchange, "source", "out.code = Code::cancelled; out.reply.fill(0); retire();", "out.code = Code::ok; state_ = State::ready;"),
        )
        for check, which, old, new in mutations:
            with self.subTest(check=check.__name__, mutation=old):
                original = getattr(self, which)
                self.assertEqual(original.count(old), 1, "mutation must target exactly one original site")
                changed = original.replace(old, new, 1)
                args = (changed, self.source) if which == "header" else (self.header, changed)
                with self.assertRaises(ValueError):
                    check(*args)


if __name__ == "__main__":
    unittest.main()
