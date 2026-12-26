"""Check fixture progress under the native scheduler's sort-and-stride policy."""

import re
import unittest

import test_native_world_graph as graph


FIXTURE = graph.FIXTURES / "scheduler_parity_cases.h"
SCHEDULER = graph.WORLD / "scheduler.cpp"
CASES = ((1, 0), (2, 0), (2, 1))


def callback_queues(fixture, workers):
    """Read the literal callbacks and the worker-dependent producer ID."""
    entries = re.findall(
        r"\{\s*Phase::Decide,\s*(\w+),\s*\[&\]\(const Snapshot &\w*\)\s*"
        r"\{\s*return (probe|witness)\(([01])(?:,\s*\w+)?\);\s*\}\s*\}",
        fixture,
    )
    if sorted((kind, int(index)) for _, kind, index in entries) != [
        ("probe", 0), ("probe", 1), ("witness", 0), ("witness", 1)
    ]:
        raise AssertionError("expected exactly one Decide probe and witness for each side")
    jobs = []
    for producer, kind, index in entries:
        if not producer.isdecimal():
            assignment = re.search(
                rf"\bconst std::uint64_t {producer} = count == 1 \? (\d+) : (\d+);",
                fixture,
            )
            if assignment is None:
                raise AssertionError(f"unrecognized producer expression: {producer}")
            producer = assignment[1 if workers == 1 else 2]
        jobs.append((int(producer), kind, int(index)))
    if len({producer for producer, _, _ in jobs}) != len(jobs):
        raise AssertionError("native scheduler rejects duplicate producer IDs")
    ordered = sorted(jobs)
    return tuple(tuple(queue) for queue in (ordered[index::workers] for index in range(workers)))


def check_progress(queues, first):
    """Explore every enabled completion order without letting a wait time out."""
    for index in (0, 1):
        paired = [queue for queue in queues if any(side == index for _, _, side in queue)]
        if len(paired) != 1 or [kind for _, kind, side in paired[0] if side == index] != ["probe", "witness"]:
            raise AssertionError(f"witness {index} must follow its own probe on the same worker")

    def visit(remaining, witnessed):
        if not any(remaining):
            if witnessed != (first, 1 - first):
                raise AssertionError(f"unexpected witness order: {witnessed}")
            return
        enabled = False
        for worker, queue in enumerate(remaining):
            if not queue:
                continue
            _, kind, index = queue[0]
            if kind == "probe" and index != first and not witnessed:
                continue
            enabled = True
            after = remaining[:worker] + (queue[1:],) + remaining[worker + 1:]
            visit(after, witnessed + (index,) if kind == "witness" else witnessed)
        if not enabled:
            raise AssertionError(f"no progress before a witness: {remaining}")

    visit(queues, ())


class SchedulerParityOrderTests(unittest.TestCase):
    def test_source_matches_model_assumptions(self):
        scheduler = graph.cpp(SCHEDULER)
        self.assertIn("std::tie(a->phase, a->producer) < std::tie(b->phase, b->producer)", scheduler)
        self.assertIn("const std::size_t stride = threads.size();", scheduler)
        self.assertIn("for (std::size_t i = index; i < current.results.size(); i += stride)", scheduler)
        self.assertIn("current.jobs[i]->produce(current.view)", scheduler)

        fixture = graph.cpp(FIXTURE)
        self.assertRegex(
            fixture, r"index != first && !returned\.wait_for\([^;]+return !order\.empty\(\);",
        )
        self.assertEqual(len(re.findall(r"\border\.push_back\(index\)", fixture)), 1)
        self.assertRegex(fixture, r"(?s)const auto witness = .*?order\.push_back\(index\);")
        self.assertEqual(
            [(int(workers), int(first)) for workers, first in re.findall(r"!exercise\((\d+), (\d+),", fixture)],
            list(CASES),
        )

    def test_current_fixture_completes_every_order(self):
        fixture = graph.cpp(FIXTURE)
        for workers, first in CASES:
            with self.subTest(workers=workers, first=first):
                check_progress(callback_queues(fixture, workers), first)

    def test_regressions_catch_serial_wait_and_parallel_worker_mismatch(self):
        fixture = graph.cpp(FIXTURE)
        entry = "{ Phase::Decide, left_witness,"
        self.assertIn(entry, fixture)
        old_order = fixture.replace(entry, "{ Phase::Decide, 30,", 1)
        with self.assertRaisesRegex(AssertionError, "no progress before a witness"):
            check_progress(callback_queues(old_order, 1), 0)
        for first in (0, 1):
            with self.subTest(first=first):
                check_progress(callback_queues(old_order, 2), first)
                serial_order = fixture.replace(entry, "{ Phase::Decide, 15,", 1)
                with self.assertRaisesRegex(AssertionError, "same worker"):
                    check_progress(callback_queues(serial_order, 2), first)


if __name__ == "__main__":
    unittest.main()
