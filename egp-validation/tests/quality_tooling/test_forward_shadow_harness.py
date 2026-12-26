"""Source-only contracts for the Forward+ shadow harness and pair handshake."""

from pathlib import Path
import unittest

from test_world_driver_contracts import tokens, without_comments


ROOT = Path(__file__).resolve().parents[3]
RENDERING = ROOT / "egp-validation/tests/rendering"


def compact(source):
    return " ".join(tokens(without_comments(source)))


def read(name):
    return (RENDERING / f"{name}.cs").read_text(encoding="utf-8")


def section(source, start, end):
    return compact(source).split(compact(start), 1)[1].split(compact(end), 1)[0]


class ForwardShadowHarnessTests(unittest.TestCase):
    def ordered(self, source, *fragments):
        cursor = 0
        for fragment in fragments:
            expected = compact(fragment)
            position = source.find(expected, cursor)
            self.assertNotEqual(position, -1, fragment)
            cursor = position + len(expected)

    def assert_harness(self, source):
        code = compact(source)
        self.assertEqual(code.count(compact("new ForwardShadowPair(")), 1)
        self.assertEqual(code.count(compact("pair.TakeUnverified(")), 1)
        self.ordered(
            code,
            "cancellationToken.ThrowIfCancellationRequested();",
            "var pair = new ForwardShadowPair(readbackDeadline, cancellationToken);",
            "await phases.CaptureAsync(color => {",
            "observations.Add(new IncompleteObservation(pair.TakeUnverified(color)));",
            "}, pair);",
            'if (observations.Count != 3 || observations[2].Observation.Producer.Phase != "restored") throw',
            "cancellationToken.ThrowIfCancellationRequested();",
            "return observations.AsReadOnly();",
            "catch { observations.Clear(); throw; }",
        )

    def assert_consume(self, source):
        take = section(source, "public UnverifiedObservation TakeUnverified(", "public async Task AbortAsync(")
        self.ordered(
            take,
            "var observation = _candidate ?? throw",
            "var owner = _armed; _candidate = null; _armed = null;",
            "var expected = _color; _color = null;",
            "try { CheckOwner();",
            "Require(ReferenceEquals(color, expected) && owner is not null && "
            "_collectorTurn == Engine.GetProcessFrames() && "
            "GodotObject.IsInstanceValid(owner.Viewport) && !owner.Viewport.IsQueuedForDeletion() && "
            "GodotObject.IsInstanceValid(owner.Camera) && !owner.Camera.IsQueuedForDeletion() && "
            "Describe(owner) == observation.Producer,",
            'if (observation.Producer.Phase == "restored") _invalid = true;',
            "return observation;",
            "catch { _invalid = true; throw; }",
        )

    def assert_skipped_consumption_aborts(self, pair, phases):
        arm = section(pair, "public void Arm(", "public async Task CompleteAsync(")
        self.ordered(
            arm,
            "CheckOwner();",
            "Require(_armed is null && _candidate is null && !_completing,",
            "var next = Describe(draw);",
            "_armed = draw; _request = next; _depth.Arm(draw);",
        )
        observer = section(phases, "private async Task<Observation> ObserveOneShotAsync(", "private static void VerifyPhase(")
        self.ordered(observer, "try { observer.Arm(draw);",
                     "await observer.CompleteAsync(draw, observation); collector(observation);",
                     "catch (Exception error)", "await observer.AbortAsync(draw);")
        abort = compact(pair).split(compact("public async Task AbortAsync("), 1)[1]
        self.ordered(abort, "_invalid = true; _candidate = null; _color = null;",
                     "var pending = _armed ?? draw; _armed = null;", "await _depth.AbortAsync(pending);")
        self.assertNotIn(compact("ThrowIfCancellationRequested("), abort)

    def test_collector_consumes_precise_observation_and_never_returns_partial_list(self):
        self.assert_harness(read("ForwardShadowHarness"))

    def test_one_shot_rejects_duplicate_or_stale_color(self):
        pair = read("ForwardShadowPair")
        complete = section(pair, "public async Task CompleteAsync(", "public UnverifiedObservation TakeUnverified(")
        self.ordered(
            complete,
            "Require(ReferenceEquals(draw, _armed) && !_completing && Describe(draw) == _request,",
            "_completing = true;",
            "await _depth.CompleteAsync(draw, color); CheckOwner();",
            "Require(ReferenceEquals(draw, _armed) && Describe(draw) == _request,",
            "_collectorTurn = Engine.GetProcessFrames();",
            "_candidate = new UnverifiedObservation(_request, color.FrameIndex, bytes, depth);",
            "_color = color; _lastColor = color.FrameIndex; _completing = false;",
        )
        self.assert_consume(pair)

    def test_unconsumed_candidate_blocks_next_arm_and_drains_prior_draw(self):
        self.assert_skipped_consumption_aborts(read("ForwardShadowPair"), read("ForwardShadowPhases"))

    def assert_dispatch_target(self, depth, pair, harness):
        depth_code = compact(depth)
        self.ordered(
            depth_code,
            "Rid dispatchTarget = buffers.GetRenderTarget();",
            "Require(dispatchTarget.IsValid && dispatchTarget == _expectedTarget,",
            "Read(device, depth, size, projection, camera, sourceFormat, counter, dispatchTarget);",
            "_result.TrySetResult(new Capture(_ticket, size, projection, camera, values, "
            "sourceFormat, counter, dispatchTarget));",
        )
        pair_code = compact(pair)
        self.ordered(
            pair_code,
            "MatchesTarget(Request producer, ForwardShadowDepth.Capture depth) => "
            "depth.DispatchTarget.IsValid && depth.DispatchTarget == producer.ExpectedTarget;",
            "public MissingEvidence Missing => "
            "MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration | "
            "(MatchesTarget(Producer, Depth) ? 0 : MissingEvidence.DepthDispatchTarget);",
        )
        describe = section(pair, "private static Request Describe(", "public void Arm(")
        self.ordered(
            describe,
            "Rid target = RenderingServer.ViewportGetRenderTarget(viewportRid);",
            "Require(target.IsValid && texture.IsValid,",
            "target, texture, 0, viewport.Size, draw.FramesDrawnBeforeRequest);",
        )
        complete = section(pair, "public async Task CompleteAsync(", "public UnverifiedObservation TakeUnverified(")
        self.ordered(
            complete,
            "var depth = _depth.Take(color);",
            "Require(MatchesTarget(_request, depth),",
            "_candidate = new UnverifiedObservation(_request, color.FrameIndex, bytes, depth);",
        )
        self.assert_consume(pair)

        self.ordered(
            compact(harness),
            "public Rid? MatchedDispatchTarget { get {",
            "if ((Observation.Missing & ForwardShadowPair.MissingEvidence.DepthDispatchTarget) != 0) return null;",
            "Rid observed = Observation.Depth.DispatchTarget;",
            "return observed.IsValid && observed == Observation.Producer.ExpectedTarget ? observed : null;",
            "public MissingEvidence Missing { get {",
            "var missing = MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration | "
            "MissingEvidence.ReceiverMask | MissingEvidence.ColorEncoding;",
            "if (MatchedDispatchTarget is null) missing |= MissingEvidence.DepthDispatchTarget;",
            "return missing;",
        )

    def test_only_matching_observed_dispatch_target_reaches_harness(self):
        self.assert_dispatch_target(
            read("ForwardShadowDepth"), read("ForwardShadowPair"), read("ForwardShadowHarness"),
        )

    def test_dispatch_target_mutations_reject_wrong_missing_and_overclaimed_evidence(self):
        sources = (read("ForwardShadowDepth"), read("ForwardShadowPair"), read("ForwardShadowHarness"))
        for index, before, after in (
            (0, "sourceFormat, counter, dispatchTarget));", "sourceFormat, counter, _expectedTarget));"),
            (1, "depth.DispatchTarget == producer.ExpectedTarget", "depth.DispatchTarget != producer.ExpectedTarget"),
            (1, "depth.DispatchTarget.IsValid && ", ""),
            (1, "Require(MatchesTarget(_request, depth),", "Require(true,"),
            (1, "Require(target.IsValid && texture.IsValid,", "Require(texture.IsValid,"),
            (1, "Describe(owner) == observation.Producer", "true"),
            (1, "MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration |",
             "MissingEvidence.FinalColorWriteGeneration |"),
            (2, "? observed : null;", "? Observation.Producer.ExpectedTarget : null;"),
            (2, "MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration |",
             "MissingEvidence.DepthWriteGeneration |"),
        ):
            with self.subTest(mutation=before):
                self.assertIn(before, sources[index])
                altered = list(sources)
                altered[index] = sources[index].replace(before, after, 1)
                with self.assertRaises(AssertionError):
                    self.assert_dispatch_target(*altered)

    def assert_counter_consumers(self, pair, phases):
        pair_code = compact(pair)
        for declaration in ("private ulong _collectorTurn;", "private long _lastColor = -1;",
                            "long FramesBefore", "long ColorFrameIndex"):
            self.assertIn(f" {compact(declaration)} ", pair_code)
        self.assertIn(compact("_collectorTurn = Engine.GetProcessFrames();"), pair_code)
        self.assertIn(compact("_collectorTurn == Engine.GetProcessFrames()"), pair_code)

        phases_code = compact(phases)
        for declaration in ("long FrameIndex", "long FramesDrawnBeforeRequest",
                            "long previousFrame = Engine.GetFramesDrawn();"):
            self.assertIn(f" {compact(declaration)} ", phases_code)
        draw_assignment = compact("frame = Engine.GetFramesDrawn();")
        self.assertIn(f" long {draw_assignment} ", phases_code)
        self.assertEqual(phases_code.count(f" long {draw_assignment} "),
                         phases_code.count(f" {draw_assignment} "))

    def test_process_and_draw_counters_match_bound_engine_returns(self):
        engine = ROOT / "egp-engine"
        declarations = compact((engine / "core/core_bind.h").read_text(encoding="utf-8"))
        definitions = compact((engine / "core/core_bind.cpp").read_text(encoding="utf-8"))
        metadata = compact((engine / "core/variant/type_info.h").read_text(encoding="utf-8"))
        generator = compact((engine / "modules/mono/editor/bindings_generator.cpp").read_text(encoding="utf-8"))
        for method, native, qualifier, suffix, managed in (
            ("get_process_frames", "uint64_t", "const", "UINT64", "ulong"),
            ("get_frames_drawn", "int64_t", "", "INT64", "long"),
        ):
            with self.subTest(method=method):
                self.assertIn(compact(f"{native} {method}() {qualifier};"), declarations)
                self.assertIn(compact(f"{native} Engine::{method}() {qualifier} {{"), definitions)
                self.assertIn(compact(f'ClassDB::bind_method(D_METHOD("{method}"), &Engine::{method});'),
                              definitions)
                self.assertIn(compact(f"MAKE_TYPE_INFO_WITH_META({native}, Variant::INT, "
                                      f"GodotTypeInfo::METADATA_INT_IS_{suffix})"), metadata)
                self.assertIn(compact(f'case GodotTypeInfo::METADATA_INT_IS_{suffix}: return "{managed}";'),
                              generator)
        self.assert_counter_consumers(read("ForwardShadowPair"), read("ForwardShadowPhases"))

    def test_rejects_signed_process_counter_and_unsigned_draw_counter(self):
        pair = read("ForwardShadowPair")
        phases = read("ForwardShadowPhases")
        for bad_pair, bad_phases in (
            (pair.replace("ulong _collectorTurn", "long _collectorTurn", 1), phases),
            (pair, phases.replace("long frame = Engine.GetFramesDrawn()",
                                  "ulong frame = Engine.GetFramesDrawn()", 1)),
        ):
            with self.subTest(pair_changed=bad_pair != pair):
                self.assertNotEqual((bad_pair, bad_phases), (pair, phases))
                with self.assertRaises(AssertionError):
                    self.assert_counter_consumers(bad_pair, bad_phases)

    def test_mutations_reject_skips_stale_acceptance_and_missing_drain(self):
        harness = read("ForwardShadowHarness")
        pair = read("ForwardShadowPair")
        phases = read("ForwardShadowPhases")
        for original, before, after, check in (
            (harness, "observations.Add(new IncompleteObservation(pair.TakeUnverified(color)));",
             "", self.assert_harness),
            (pair, "ReferenceEquals(color, expected)", "color == expected", self.assert_consume),
            (pair, "_collectorTurn == Engine.GetProcessFrames() &&", "", self.assert_consume),
            (pair, "_candidate = null;", "", self.assert_consume),
            (pair, "&& _candidate is null", "",
             lambda mutated: self.assert_skipped_consumption_aborts(mutated, phases)),
            (phases, "await observer.AbortAsync(draw);", "",
             lambda mutated: self.assert_skipped_consumption_aborts(pair, mutated)),
        ):
            with self.subTest(mutation=before):
                self.assertIn(before, original)
                with self.assertRaises(AssertionError):
                    check(original.replace(before, after, 1))


if __name__ == "__main__":
    unittest.main()
