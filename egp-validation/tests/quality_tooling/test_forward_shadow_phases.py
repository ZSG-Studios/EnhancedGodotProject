"""Source-only contracts for the isolated Forward+ shadow phase driver."""

import unittest
import xml.etree.ElementTree as ET

from test_shadow_scene import HEIGHT, ROOT, SCENE, WIDTH, scene_sections
from test_world_driver_contracts import tokens, without_comments


DRIVER = SCENE.with_name("ForwardShadowPhases.cs")
ENGINE = ROOT / "egp-engine"


def compact(source):
    return " ".join(tokens(without_comments(source)))


class ForwardShadowPhasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.code = compact(DRIVER.read_text(encoding="utf-8"))
        _, core = cls.code.split(compact("private async Task CaptureCoreAsync("), 1)
        cls.capture_core, observer = core.split(compact("private async Task<Observation> ObserveOneShotAsync("), 1)
        cls.observe_one_shot, cls.verify_and_read = observer.split(compact("private static void VerifyPhase("), 1)

    def expect_order(self, code, *fragments):
        cursor = 0
        for fragment in fragments:
            expected = compact(fragment)
            index = code.find(expected, cursor)
            self.assertNotEqual(index, -1, fragment)
            cursor = index + len(expected)

    def test_caller_supplies_collector_and_original_scene(self):
        source = SCENE.read_text(encoding="utf-8")
        scene = scene_sections(source)
        self.assertNotIn("script =", source)
        self.assertEqual(scene["ForwardShadow"][0], "Node3D")
        self.assertEqual(scene["Camera"][0], "Camera3D")
        self.assertEqual(scene["Camera"][1]["current"], "true")
        self.assertEqual(scene["KeyLight"][0], "DirectionalLight3D")
        self.assertEqual(scene["KeyLight"][1]["shadow_enabled"], "true")
        self.expect_order(
            self.code,
            f'private const string FixturePath = "res://{SCENE.name}";',
            "public PackedScene? Fixture { get; set; }",
            "public Task CaptureAsync(Action<Observation> collector) => CaptureCoreAsync(collector, null);",
            "public async Task CaptureAsync(Action<Observation> collector, IOneShotObserver observer)",
            "await CaptureCoreAsync(collector, observer);",
            "private async Task CaptureCoreAsync(Action<Observation> collector, IOneShotObserver? observer)",
            "ArgumentNullException.ThrowIfNull(collector);",
            "if (_capturing || !IsInsideTree())",
            "if (Fixture is not { } fixture || fixture.ResourcePath != FixturePath)",
            'RenderingServer.GetCurrentRenderingDriverName() != "vulkan"',
            'RenderingServer.GetCurrentRenderingMethod() != "forward_plus"',
            'DisplayServer.GetName() == "headless"',
            "var scene = fixture.Instantiate<Node3D>();",
            "viewport.AddChild(scene);",
            'var camera = scene.GetNode<Camera3D>("Camera");',
            'var light = scene.GetNode<DirectionalLight3D>("KeyLight");',
            'scene.Name.ToString() != "ForwardShadow" || viewport.GetCamera3D() != camera',
            "!light.ShadowEnabled || !light.IsVisibleInTree()",
        )
        self.assertNotIn(compact("_Ready("), self.code)

    def test_isolated_native_extent_and_disabled_3d_antialiasing(self):
        self.expect_order(
            self.code,
            f"Vector2I Extent = new({WIDTH}, {HEIGHT});",
            "viewport = new SubViewport { Size = Extent, OwnWorld3D = true, TransparentBg = false, "
            "RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled, };",
            'viewport.Set("scaling_3d_mode", 0);',
            'viewport.Set("scaling_3d_scale", 1.0f);',
            'viewport.Set("msaa_3d", 0);',
            'viewport.Set("screen_space_aa", 0);',
            'viewport.Set("use_taa", false);',
            'viewport.Set("use_hdr_2d", false);',
            "AddChild(viewport);",
        )
        viewport = ET.parse(ENGINE / "doc/classes/Viewport.xml")
        for setting, value in (
            ("SCALING_3D_MODE_BILINEAR", "0"),
            ("MSAA_DISABLED", "0"),
            ("SCREEN_SPACE_AA_DISABLED", "0"),
        ):
            with self.subTest(setting=setting):
                constant = viewport.find(f"./constants/constant[@name='{setting}']")
                self.assertIsNotNone(constant)
                self.assertEqual(constant.get("value"), value)

    def test_phases_await_fresh_post_draw_signals_and_publish_advancing_frames(self):
        self.expect_order(
            self.code,
            "private const int SettlingDraws = 4;",
            "long previousFrame = Engine.GetFramesDrawn();",
            'foreach (var (phase, shadowsEnabled) in new[] { ("off", false), ("on", true), ("restored", false) }) {',
            "light.ShadowEnabled = shadowsEnabled;",
            "viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;",
            "for (int draw = 0; draw < SettlingDraws; draw++) { "
            "await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame); "
            "await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw); }",
            "await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);",
            "long frame = Engine.GetFramesDrawn();",
            "VerifyPhase(viewport, camera, light, phase, shadowsEnabled);",
            "if (frame <= previousFrame) throw",
            "if (observer is null) { observation = ReadColor(viewport, phase, shadowsEnabled, frame); "
            "collector(observation); }",
            "previousFrame = observation.FrameIndex;",
        )
        self.expect_order(
            self.verify_and_read,
            "if (light.ShadowEnabled != shadowsEnabled || !light.IsVisibleInTree() || "
            "viewport.GetCamera3D() != camera) throw",
            "using var texture = viewport.GetTexture();",
            "using var image = texture.GetImage();",
            "if (image is null || image.IsEmpty() || viewport.Size != Extent || image.GetSize() != Extent) throw",
            "image.Convert(Image.Format.Rgba8);",
            "byte[] rgba = image.GetData();",
            "if (rgba.Length != Extent.X * Extent.Y * 4) throw",
            "return new Observation(phase, shadowsEnabled, frame, viewport.Size, image.GetSize(), rgba);",
        )
        self.assertEqual(self.capture_core.count(compact("collector(")), 1)
        self.assertEqual(self.observe_one_shot.count(compact("collector(")), 1)

    def test_cleanup_covers_phase_and_collector_failure(self):
        self.expect_order(
            self.capture_core,
            "_capturing = true; SubViewport? viewport = null; Exception? captureError = null; "
            "try { viewport = new SubViewport",
            "collector(observation);",
            "previousFrame = observation.FrameIndex; } } "
            "catch (Exception error) { captureError = error; throw; } finally {",
            "if (viewport is not null && IsInstanceValid(viewport)) { "
            "try { viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled; } "
            "finally { if (IsInstanceValid(viewport)) viewport.QueueFree(); } }",
            'catch (Exception cleanupError) when (captureError is not null) { throw new AggregateException('
            '"Shadow capture and viewport cleanup both failed.", captureError!, cleanupError); }',
            "finally { _capturing = false; }",
        )

    def test_thrown_one_shot_collector_enters_abort_after_completion(self):
        self.expect_order(
            self.observe_one_shot,
            "var viewport = draw.Viewport; try { observer.Arm(draw);",
            "viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;",
            "await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);",
            "await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);",
            "viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;",
            "if (frame != draw.FramesDrawnBeforeRequest + 1) throw",
            "VerifyPhase(viewport, draw.Camera, light, draw.Phase, draw.ShadowEnabled);",
            "var observation = ReadColor(viewport, draw.Phase, draw.ShadowEnabled, frame);",
            "await observer.CompleteAsync(draw, observation); collector(observation); return observation; } "
            "catch (Exception error) {",
            "try { if (IsInstanceValid(viewport)) "
            "viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled; } "
            "catch (Exception disableError) { resetError = disableError; } "
            "try { await observer.AbortAsync(draw); }",
            'catch (Exception abortError) { if (resetError is not null) throw new AggregateException('
            '"Shadow observation, viewport reset and abort failed.", error, resetError, abortError);',
            'throw new AggregateException("Shadow observation and abort both failed.", error, abortError); }',
            'if (resetError is not null) throw new AggregateException('
            '"Shadow observation and viewport reset both failed.", error, resetError); throw;',
        )

    def test_delayed_abort_is_awaited_before_teardown_and_unlock(self):
        self.expect_order(
            self.capture_core,
            "observation = await ObserveOneShotAsync(draw, light, observer, collector);",
            "catch (Exception error) { captureError = error; throw; } finally {",
            "viewport.QueueFree();",
            "_capturing = false;",
        )
        depth = compact(DRIVER.with_name("ForwardShadowDepth.cs").read_text(encoding="utf-8"))
        _, abort = depth.split(compact("public async Task AbortAsync(ForwardShadowPhases.OneShotDraw draw)"), 1)
        abort, _ = abort.split(compact("private void Detach()"), 1)
        self.expect_order(
            abort,
            "_effect?.Abandon();",
            "try { if (_pending is { } task) await task; }",
            "catch (Exception error) { drainFailure = error; }",
            "try { Detach(); }",
        )

    def test_pinned_frame_binding_and_signal_awaiter_contract(self):
        core_bind = (ENGINE / "core/core_bind.cpp").read_text(encoding="utf-8")
        self.assertIn("int64_t Engine::get_frames_drawn()", core_bind)
        self.assertIn('ClassDB::bind_method(D_METHOD("get_frames_drawn"), &Engine::get_frames_drawn);', core_bind)
        mono = ENGINE / "modules/mono"
        generator = (mono / "editor/bindings_generator.cpp").read_text(encoding="utf-8")
        self.assertRegex(generator, r'case GodotTypeInfo::METADATA_INT_IS_INT64:\s+return "long";')
        awaiter = (mono / "signal_awaiter_utils.cpp").read_text(encoding="utf-8")
        self.assertIn("p_source->connect(p_signal, callable, Object::CONNECT_ONE_SHOT)", awaiter)
        for owner, signal in (("RenderingServer", "frame_post_draw"), ("SceneTree", "process_frame")):
            with self.subTest(owner=owner):
                api = ET.parse(ENGINE / f"doc/classes/{owner}.xml")
                declaration = api.find(f"./signals/signal[@name='{signal}']")
                self.assertIsNotNone(declaration)
                self.assertEqual(declaration.findall("param"), [])


if __name__ == "__main__":
    unittest.main()
