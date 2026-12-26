"""Source-level omission controls for the integrated native World oracle."""

import re
import unittest

import test_native_world_graph as graph
from test_scheduler_parity_order import CASES, callback_queues, check_progress


ORACLE = graph.FIXTURES / "oracle_cases.h"


def body(source, function):
    match = re.search(rf"(?ms)^inline bool {function}\([^)]*\)\s*\{{(.*?)^\}}", source)
    if not match:
        raise AssertionError(f"missing real definition of {function}")
    return match[1]


def compact(text):
    return re.sub(r"\s+", "", text)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def omit(source, token):
    require(source.count(token) == 1, f"omission anchor must be unique: {token}")
    return source.replace(token, "", 1)


def check_trace_state(trace):
    trace = compact(trace)
    hashes = re.findall(r"hashes\[(\d+)\]=world\.state_hash\(\);", trace)
    require(hashes == list("0123456"), "all seven hashes must come from the route World")
    require(trace.count("Worldworld;") == 1 and trace.count("Schedulerscheduler(worker_count);") == 1,
            "a route must own a single World and scheduler")
    start = trace.find("probe_attached_snapshot(scheduler,world,attached,worker_count,reverse)")
    restore = trace.find("submit(scheduler,world,{Restore{saved}})")
    require(0 <= start < trace.find("hashes[1]=") < restore < trace.find("hashes[6]="),
            "attached probes and restore must share the route World in checkpoint order")
    require("world.epoch()!=original_epoch" in trace and "hashes[6]==hashes[5]" in trace,
            "restore must replace the epoch and preserve the saved checkpoint hash")
    require("world.events()==attached_events" in trace, "missing cycle rejection journal check")
    require("world.events()==expected_journal" in trace, "missing terminal journal check")
    journal = re.search(r"expected_journal\{(.*?)\};", trace)
    require(journal is not None and re.findall(r"\{(EventKind::\w+,[^{}]+)\}", journal[1]) == [
        "EventKind::Created,a,0", "EventKind::Created,b,a", "EventKind::Reparented,b,0",
        "EventKind::Destroyed,a,0", "EventKind::Created,c,0", "EventKind::Restored,0,0",
    ], "terminal journal must contain all six events in order")


def check_routes(runner):
    runner = compact(runner)
    routes = re.findall(r"run_trace\(([12]),(false|true),(\w+)\)", runner)
    require([(int(workers), int(reverse == "true")) for workers, reverse, _ in routes] == list(CASES),
            "oracle must exercise serial-left, parallel-left and parallel-right in that order")
    one, left, right = (output for _, _, output in routes)
    require(len({one, left, right}) == 3 and f"for(std::size_ti=0;i<{one}.size();++i)" in runner and
            f"{one}[i]!={left}[i]||{one}[i]!={right}[i]" in runner,
            "all three routes must compare complete checkpoint hash arrays")


def check_witnesses(probe):
    compact_probe = compact(probe)
    witness = re.search(r"constautowitness=.*?\};", compact_probe)
    require(witness is not None and "completion_order.push_back(index);" in witness[0] and
            compact_probe.count("completion_order.push_back(index);") == 1,
            "only a subsequent witness may append probe return order")
    require("witnesses[index]=std::this_thread::get_id();" in witness[0] and
            "workers==witnesses" in compact_probe, "verify each real witness's worker")
    require("index!=first&&!completed.wait_for(" in compact_probe and
            "return!completion_order.empty();" in compact_probe and "expect(!timed_out," in compact_probe,
            "a timeout must fail even if later witnesses run")
    require("completion_order==std::vector<std::size_t>{first,1-first}" in compact_probe,
            "validate the actual witness order")


def check_route_finish(trace):
    trace = compact(trace)
    finish, found, route = trace.partition("};")
    require(found and "constautofinish=[&](boolpassed)" in finish and
            "scheduler.stop();" in finish, "route finish must stop the real scheduler")
    require("scheduler.started()==worker_count&&scheduler.joined()==worker_count" in finish and
            "returnpassed&&joined;" in finish, "route finish must enforce started/joined balance")
    returns = re.findall(r"return([^;]+);", route)
    require(bool(returns) and returns[-1] == "finish(true)" and
            set(returns[:-1]) == {"finish(false)"},
            "every route return must pass through checked teardown")


class WorldOracleOrderTests(unittest.TestCase):
    def setUp(self):
        self.source = graph.cpp(ORACLE)

    def test_routes_compare_complete_independent_checkpoint_arrays(self):
        runner = compact(body(self.source, "run_oracle_cases"))
        check_routes(runner)
        routes = re.findall(r"run_trace\(([12]),(false|true),(\w+)\)", runner)
        one, _, right = (output for _, _, output in routes)
        with self.assertRaisesRegex(AssertionError, "parallel-right"):
            check_routes(omit(runner, f"run_trace(2,true,{right})"))
        with self.assertRaisesRegex(AssertionError, "complete checkpoint hash arrays"):
            check_routes(omit(runner, f"||{one}[i]!={right}[i]"))
        with self.assertRaisesRegex(AssertionError, "complete checkpoint hash arrays"):
            check_routes(runner.replace("for(std::size_ti=0;", "for(std::size_ti=1;", 1))

    def test_restore_and_all_seven_checkpoints_use_the_observed_world(self):
        check_trace_state(body(self.source, "run_trace"))

    def test_restore_hash_and_journal_omissions_are_rejected(self):
        trace = compact(body(self.source, "run_trace"))
        for token, diagnostic in (
            ("probe_attached_snapshot(scheduler,world,attached,worker_count,reverse)",
             "share the route World"),
            ("submit(scheduler,world,{Restore{saved}})", "share the route World"),
            ("hashes[2]=world.state_hash();", "all seven hashes"),
            ("hashes[6]==hashes[5]", "preserve the saved checkpoint hash"),
            ("world.events()==attached_events", "cycle rejection journal"),
            ("world.events()==expected_journal", "terminal journal"),
            ("{EventKind::Restored,0,0}", "six events"),
        ):
            with self.subTest(token=token), self.assertRaisesRegex(AssertionError, diagnostic):
                check_trace_state(omit(trace, token))


    def test_real_callbacks_prove_return_order_on_each_worker_route(self):
        scheduler = graph.cpp(graph.WORLD / "scheduler.cpp")
        self.assertIn("std::tie(a->phase, a->producer) < std::tie(b->phase, b->producer)", scheduler)
        self.assertIn("const std::size_t stride = threads.size();", scheduler)
        self.assertIn("for (std::size_t i = index; i < current.results.size(); i += stride)", scheduler)
        self.assertIn("current.jobs[i]->produce(current.view)", scheduler)
        probe = body(self.source, "probe_attached_snapshot")
        check_witnesses(probe)
        # The shared parity model names this parameter count.
        jobs = re.sub(r"\bworker_count\b", "count", probe)
        for workers, first in CASES:
            with self.subTest(workers=workers, first=first):
                check_progress(callback_queues(jobs, workers), first)

    def test_witness_and_serial_order_omissions_are_rejected(self):
        probe = body(self.source, "probe_attached_snapshot")
        for token, diagnostic in (
            ("completion_order.push_back(index);", "subsequent witness"),
            ("workers==witnesses", "witness's worker"),
            ("expect(!timed_out,", "timeout must fail"),
        ):
            with self.subTest(token=token), self.assertRaisesRegex(AssertionError, diagnostic):
                check_witnesses(omit(compact(probe), token))

        jobs = re.sub(r"\bworker_count\b", "count", probe)
        no_callback = re.sub(r"^.*return witness\(0\);.*\n", "", jobs, flags=re.M)
        with self.assertRaisesRegex(AssertionError, "one Decide probe and witness"):
            callback_queues(no_callback, 1)
        blocked = jobs.replace("count == 1 ? 15 : 30", "count == 1 ? 30 : 30")
        self.assertNotEqual(blocked, jobs)
        with self.assertRaisesRegex(AssertionError, "no progress before a witness"):
            check_progress(callback_queues(blocked, 1), 0)

    def test_each_route_checks_teardown_on_success_and_failure(self):
        trace = compact(body(self.source, "run_trace"))
        check_route_finish(trace)
        for changed, diagnostic in (
            (omit(trace, "scheduler.stop();"), "stop the real scheduler"),
            (omit(trace, "&&scheduler.joined()==worker_count"), "started/joined balance"),
            (trace.replace("returnfinish(false);", "returnfalse;", 1), "every route return"),
        ):
            with self.subTest(diagnostic=diagnostic), self.assertRaisesRegex(AssertionError, diagnostic):
                check_route_finish(changed)


if __name__ == "__main__":
    unittest.main()
