"""Portable checks for observations inside the native World oracle."""

import re
import unittest

from test_world_oracle_orders import ORACLE, body, compact, graph, omit, require


CHECKPOINT_OPERATIONS = (
    "Spawn{{{a,0,a_pose}}}",
    "Spawn{{{b,a,b_local}}}",
    "Reparent{a,b,Preserve::World}",
    "Reparent{b,0,Preserve::World}",
    "Destroy{a}",
    "Spawn{{{c,0,c_pose}}}",
    "Restore{saved}",
)
PHASES = ("Collect", "Prepare", "Decide", "Simulate", "Finish", "Publish")


def check_checkpoint_positions(trace):
    previous = -1
    for index, operation in enumerate(CHECKPOINT_OPERATIONS):
        submit = f"submit(scheduler,world,{{{operation}}})"
        sample = f"hashes[{index}]=world.state_hash();"
        require(trace.count(submit) == trace.count(sample) == 1,
                f"checkpoint {index} must have one operation and one sample")
        require(previous < trace.index(submit) < trace.index(sample),
                f"checkpoint {index} must sample after its operation")
        previous = trace.index(sample)

    cycle = trace[trace.index("hashes[1]="):trace.index("hashes[2]=")]
    require(re.search(
        r"if\(!expect\(!submit\(scheduler,world,\{Reparent\{a,b,Preserve::World\}\}\)"
        r"&&[^;]*world\.state_hash\(\)==hashes\[1\][^;]*\)\)\{returnfinish\(false\);\}",
        cycle,
    ), "cycle rejection must fail the route if the attached checkpoint hash changes")


def check_phase_observations(trace, phase_probe):
    require(re.search(
        r"\|\|!check_phase_order\(scheduler,world,saved_expected\)\)\{returnfinish\(false\);\}",
        trace,
    ), "the route must fail when the phase observation fails")
    require("for(inttick:{1,2})" in phase_probe and
            "observed.emplace_back(tick,phase);" in phase_probe and
            "scheduler.run(world,jobs)" in phase_probe,
            "the phase trace must record scheduler callbacks for both logical ticks")
    expected = re.search(r"expected_trace\{(.*?)\};", phase_probe)
    require(expected is not None and re.findall(r"\{([12]),Phase::(\w+)\}", expected[1]) ==
            [(tick, phase) for tick in ("1", "2") for phase in PHASES],
            "both expected ticks must contain the six phases in order")
    require('&&expect(observed==expected_trace,' in phase_probe,
            "the phase probe must reject an observed order mismatch")


def check_serial_pair(control, runner):
    require('conststd::vector<std::size_t>left_first{0,1};' in control and
            'RouteObservationaccepted;if(!expect(run_trace(1,false,hashes,&accepted)'
            '&&accepted.failure==RouteFailure::None&&accepted.observed==left_first'
            '&&accepted.started==1&&accepted.joined==1,' in control and
            re.search(r'accepted\.joined==1,"[^"]*"\)\)\{returnfalse;\}', control),
            "positive control must run serial-left, observe left first, and join")
    require('RouteObservationrejected;rejected.expected_first=1;'
            'returnexpect(!run_trace(1,false,hashes,&rejected)'
            '&&rejected.failure==RouteFailure::OrderMismatch&&rejected.observed==left_first'
            '&&rejected.started==1&&rejected.joined==1,' in control,
            "negative control must reject only the changed expectation on the same serial-left run")
    require(runner.endswith("returncheck_serial_order_control();"),
            "the oracle must require the paired control")


def check_mismatch_provenance(probe, trace):
    require("conststd::size_tfirst=reverse?1:0;if(index!=first&&!completed.wait_for(" in probe,
            "the expectation must never drive callback scheduling")
    validation, gate, outcome = probe.partition("if(!valid){returnfalse;}")
    checks = (
        "expect(scheduler.run(world,jobs),",
        "expect(!timed_out,",
        "expect(matched_view[0]&&matched_view[1],",
        "expect(workers==witnesses&&workers[0]!=caller&&workers[1]!=caller&&",
        "expect(ids==std::array<StableId,2>{1,2}&&positions[0]==Vec3{2,0,0}&&positions[1]==Vec3{2,3,0},",
        "expect(world.snapshot()==expected&&world.events()==journal&&world.state_hash()==hash,",
    )
    validity = validation.split("constboolvalid=", 1)[-1]
    require(gate and all(check in validity for check in checks) and "||" not in validity and
            "RouteFailure::OrderMismatch" not in validation,
            "dispatch, timeout, and other errors must fail before mismatch classification")
    require("first=observation?observation->expected_first:(reverse?1:0);"
            "constboolordered=completion_order==std::vector<std::size_t>{first,1-first};"
            "if(observation){observation->observed=completion_order;"
            "if(!ordered){observation->failure=RouteFailure::OrderMismatch;}"
            "returnordered;}" in outcome and probe.count("RouteFailure::OrderMismatch") == 1,
            "only the validated observed return order may classify a mismatch")
    require(trace.startswith("if(observation){observation->failure=RouteFailure::Other;"
                             "observation->observed.clear();}") and
            "!(observation?probe_attached_snapshot(scheduler,world,attached,worker_count,reverse,observation)" in trace and
            "scheduler.stop();" in trace and
            "observation->started=scheduler.started();observation->joined=scheduler.joined();"
            "if(!joined){observation->failure=RouteFailure::Other;}" in trace,
            "trace must reset failure and invalidate mismatch when real worker teardown fails")


class WorldOracleObservationTests(unittest.TestCase):
    def setUp(self):
        source = graph.cpp(ORACLE)
        self.trace = compact(body(source, "run_trace"))
        self.phase_probe = compact(body(source, "check_phase_order"))

    def test_observations_are_bound_to_operations_and_route_failure(self):
        check_checkpoint_positions(self.trace)
        check_phase_observations(self.trace, self.phase_probe)

    def test_misplaced_checkpoint_and_missing_cycle_hash_check_fail(self):
        for index in (2, 3, 4, 5):
            with self.subTest(index=index):
                sample = f"hashes[{index}]=world.state_hash();"
                previous = f"hashes[{index - 1}]=world.state_hash();"
                misplaced = omit(self.trace, sample).replace(previous, previous + sample, 1)
                with self.assertRaisesRegex(AssertionError, f"checkpoint {index}"):
                    check_checkpoint_positions(misplaced)
        without_hash_check = omit(self.trace, "world.state_hash()==hashes[1]&&")
        with self.assertRaisesRegex(AssertionError, "attached checkpoint hash"):
            check_checkpoint_positions(without_hash_check)

    def test_phase_omission_and_reordering_fail(self):
        without_phase_guard = omit(self.trace, "||!check_phase_order(scheduler,world,saved_expected)")
        with self.assertRaisesRegex(AssertionError, "route must fail"):
            check_phase_observations(without_phase_guard, self.phase_probe)

        first_pair = "{2,Phase::Collect},{2,Phase::Prepare}"
        self.assertEqual(self.phase_probe.count(first_pair), 1)
        for mutant, message in (
            (omit(self.phase_probe, "observed.emplace_back(tick,phase);"), "record scheduler callbacks"),
            (self.phase_probe.replace(first_pair, "{2,Phase::Prepare},{2,Phase::Collect}", 1),
             "six phases in order"),
            (self.phase_probe.replace("observed==expected_trace", "true", 1), "order mismatch"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(AssertionError, message):
                check_phase_observations(self.trace, mutant)


    def test_serial_control_requires_measured_success_and_order_only_rejection(self):
        source = graph.cpp(ORACLE)
        control = compact(body(source, "check_serial_order_control"))
        runner = compact(body(source, "run_oracle_cases"))
        check_serial_pair(control, runner)
        for old, replacement in (
            ("run_trace(1,false,hashes,&rejected)", "run_trace(1,true,hashes,&rejected)"),
            ("!run_trace(1,false,hashes,&rejected)", "run_trace(1,false,hashes,&rejected)"),
            ("{returnfalse;}", "{returntrue;}"),
            ("rejected.failure==RouteFailure::OrderMismatch", "rejected.failure!=RouteFailure::None"),
            *((f"&&{side}.{check}", "") for side in ("accepted", "rejected")
              for check in ("observed==left_first", "started==1", "joined==1")),
        ):
            self.assertEqual(control.count(old), 1)
            with self.subTest(old=old), self.assertRaises(AssertionError):
                check_serial_pair(control.replace(old, replacement, 1), runner)
        with self.assertRaisesRegex(AssertionError, "require the paired control"):
            check_serial_pair(control, runner.replace("returncheck_serial_order_control();", "returntrue;", 1))

    def test_timeout_and_other_failures_cannot_become_order_mismatch(self):
        probe = compact(body(graph.cpp(ORACLE), "probe_attached_snapshot"))
        check_mismatch_provenance(probe, self.trace)
        for old, replacement in (
            ("first=reverse?1:0", "first=observation?observation->expected_first:0"),
            ("expect(!timed_out,", "expect(true,"),
            ("expect(scheduler.run(world,jobs),", "expect(true,"),
            ("expect(matched_view[0]&&matched_view[1],", "expect(true,"),
            ("if(!valid){returnfalse;}", "if(!valid){returntrue;}"),
            ("observation->observed=completion_order;", "observation->observed={0,1};"),
        ):
            self.assertEqual(probe.count(old), 1)
            with self.subTest(old=old), self.assertRaises(AssertionError):
                check_mismatch_provenance(probe.replace(old, replacement, 1), self.trace)
        for old in (
            "observation->started=scheduler.started();",
            "observation->joined=scheduler.joined();",
            "if(!joined){observation->failure=RouteFailure::Other;}",
            "!(observation?probe_attached_snapshot(scheduler,world,attached,worker_count,reverse,observation)",
        ):
            with self.subTest(old=old), self.assertRaisesRegex(AssertionError, "worker teardown"):
                check_mismatch_provenance(probe, omit(self.trace, old))


if __name__ == "__main__":
    unittest.main()
