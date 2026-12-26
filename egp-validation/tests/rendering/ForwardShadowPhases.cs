using Godot;
using System;
using System.Threading.Tasks;

/// <summary>Opt-in managed driver for the isolated Forward+ shadow fixture.</summary>
public partial class ForwardShadowPhases : Node
{
    private const string FixturePath = "res://forward_shadow.tscn";
    private const int SettlingDraws = 4;
    private static readonly Vector2I Extent = new(384, 288);
    private bool _capturing;

    // The staging harness assigns the committed PackedScene as a local resource.
    [Export]
    public PackedScene? Fixture { get; set; }

    public sealed record Observation(
        string Phase,
        bool ShadowEnabled,
        long FrameIndex,
        Vector2I ViewportSize,
        Vector2I ReadbackSize,
        byte[] Rgba8);

    public sealed record OneShotDraw(
        Guid Session,
        int DrawSerial,
        string Phase,
        bool ShadowEnabled,
        long FramesDrawnBeforeRequest,
        SubViewport Viewport,
        Camera3D Camera);

    /// <summary>Controls a measured readback on the driver's actual camera and one-shot update.</summary>
    public interface IOneShotObserver
    {
        // Attach and arm synchronously. Leave the viewport update mode and authored scene state alone.
        void Arm(OneShotDraw draw);

        // Correlate the color observation with the armed draw, drain the readback, then detach.
        Task CompleteAsync(OneShotDraw draw, Observation observation);

        // Handle a partial Arm or CompleteAsync. Drain any outstanding readback before returning or throwing.
        Task AbortAsync(OneShotDraw draw);
    }

    // Call from the scene thread with a collector that does not mutate the fixture.
    public Task CaptureAsync(Action<Observation> collector) =>
        CaptureCoreAsync(collector, null);

    public async Task CaptureAsync(Action<Observation> collector, IOneShotObserver observer)
    {
        ArgumentNullException.ThrowIfNull(observer);
        await CaptureCoreAsync(collector, observer);
    }

    private async Task CaptureCoreAsync(Action<Observation> collector, IOneShotObserver? observer)
    {
        ArgumentNullException.ThrowIfNull(collector);
        if (observer is not null && (OS.GetThreadCallerId() != OS.GetMainThreadId() ||
            !RenderingServer.IsOnRenderThread()))
            throw new InvalidOperationException("One-shot observation requires the scene thread and single-threaded rendering.");
        if (_capturing || !IsInsideTree())
            throw new InvalidOperationException("An idle shadow driver must be in the scene tree.");
        if (Fixture is not { } fixture || fixture.ResourcePath != FixturePath)
            throw new InvalidOperationException($"Assign the staged {FixturePath} resource to Fixture.");
        if (RenderingServer.GetCurrentRenderingDriverName() != "vulkan" ||
            RenderingServer.GetCurrentRenderingMethod() != "forward_plus" ||
            DisplayServer.GetName() == "headless")
            throw new InvalidOperationException("Shadow capture requires native Vulkan Forward+.");

        _capturing = true;
        SubViewport? viewport = null;
        Exception? captureError = null;
        try
        {
            viewport = new SubViewport
            {
                Size = Extent,
                OwnWorld3D = true,
                TransparentBg = false,
                RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled,
            };

            // Bilinear at exactly 1.0 resolves to native size in RendererViewport.
            viewport.Set("scaling_3d_mode", 0);
            viewport.Set("scaling_3d_scale", 1.0f);
            viewport.Set("msaa_3d", 0);
            viewport.Set("screen_space_aa", 0);
            viewport.Set("use_taa", false);
            viewport.Set("use_hdr_2d", false);

            AddChild(viewport);
            var scene = fixture.Instantiate<Node3D>();
            viewport.AddChild(scene);

            var camera = scene.GetNode<Camera3D>("Camera");
            var light = scene.GetNode<DirectionalLight3D>("KeyLight");
            if (scene.Name.ToString() != "ForwardShadow" || viewport.GetCamera3D() != camera ||
                !light.ShadowEnabled || !light.IsVisibleInTree())
                throw new InvalidOperationException("The authored shadow camera and key light must be active.");

            long previousFrame = Engine.GetFramesDrawn();
            Guid session = observer is null ? Guid.Empty : Guid.NewGuid();
            int drawSerial = 0;
            foreach (var (phase, shadowsEnabled) in new[] { ("off", false), ("on", true), ("restored", false) })
            {
                light.ShadowEnabled = shadowsEnabled;
                viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Always;

                for (int draw = 0; draw < SettlingDraws; draw++)
                {
                    await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                    await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
                }

                // In the single-threaded renderer the engine increments its draw
                // counter after the post-draw callback returns.
                await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
                long frame = Engine.GetFramesDrawn();
                VerifyPhase(viewport, camera, light, phase, shadowsEnabled);
                if (frame <= previousFrame)
                    throw new InvalidOperationException($"No new frame observed for phase {phase}.");

                Observation observation;
                if (observer is null)
                {
                    observation = ReadColor(viewport, phase, shadowsEnabled, frame);
                    collector(observation);
                }
                else
                {
                    viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
                    var draw = new OneShotDraw(session, ++drawSerial, phase, shadowsEnabled, frame, viewport, camera);
                    observation = await ObserveOneShotAsync(draw, light, observer, collector);
                }

                previousFrame = observation.FrameIndex;
            }
        }
        catch (Exception error)
        {
            captureError = error;
            throw;
        }
        finally
        {
            try
            {
                if (viewport is not null && IsInstanceValid(viewport))
                {
                    try
                    {
                        viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
                    }
                    finally
                    {
                        if (IsInstanceValid(viewport))
                            viewport.QueueFree();
                    }
                }
            }
            catch (Exception cleanupError) when (captureError is not null)
            {
                throw new AggregateException("Shadow capture and viewport cleanup both failed.", captureError!, cleanupError);
            }
            finally
            {
                _capturing = false;
            }
        }
    }

    private async Task<Observation> ObserveOneShotAsync(
        OneShotDraw draw, DirectionalLight3D light, IOneShotObserver observer, Action<Observation> collector)
    {
        var viewport = draw.Viewport;
        try
        {
            observer.Arm(draw);
            VerifyPhase(viewport, draw.Camera, light, draw.Phase, draw.ShadowEnabled);
            if (viewport.RenderTargetUpdateMode != SubViewport.UpdateMode.Disabled)
                throw new InvalidOperationException("The observer must leave viewport updates disabled while arming.");

            viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Once;
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;

            long frame = Engine.GetFramesDrawn();
            if (frame != draw.FramesDrawnBeforeRequest + 1)
                throw new InvalidOperationException($"Expected exactly one new frame for phase {draw.Phase}.");

            VerifyPhase(viewport, draw.Camera, light, draw.Phase, draw.ShadowEnabled);
            var observation = ReadColor(viewport, draw.Phase, draw.ShadowEnabled, frame);
            await observer.CompleteAsync(draw, observation);
            collector(observation);
            return observation;
        }
        catch (Exception error)
        {
            Exception? resetError = null;
            try
            {
                if (IsInstanceValid(viewport))
                    viewport.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
            }
            catch (Exception disableError)
            {
                resetError = disableError;
            }

            try
            {
                await observer.AbortAsync(draw);
            }
            catch (Exception abortError)
            {
                if (resetError is not null)
                    throw new AggregateException("Shadow observation, viewport reset and abort failed.", error, resetError, abortError);

                throw new AggregateException("Shadow observation and abort both failed.", error, abortError);
            }

            if (resetError is not null)
                throw new AggregateException("Shadow observation and viewport reset both failed.", error, resetError);

            throw;
        }
    }

    private static void VerifyPhase(
        SubViewport viewport, Camera3D camera, DirectionalLight3D light, string phase, bool shadowsEnabled)
    {
        if (light.ShadowEnabled != shadowsEnabled || !light.IsVisibleInTree() || viewport.GetCamera3D() != camera)
            throw new InvalidOperationException($"Unexpected camera or light state for phase {phase}.");
    }

    private static Observation ReadColor(SubViewport viewport, string phase, bool shadowsEnabled, long frame)
    {
        using var texture = viewport.GetTexture();
        using var image = texture.GetImage();
        if (image is null || image.IsEmpty() || viewport.Size != Extent || image.GetSize() != Extent)
            throw new InvalidOperationException($"Phase {phase} requires a populated 384x288 readback.");

        image.Convert(Image.Format.Rgba8);
        byte[] rgba = image.GetData();
        if (rgba.Length != Extent.X * Extent.Y * 4)
            throw new InvalidOperationException($"Unexpected RGBA8 size for phase {phase}.");

        return new Observation(phase, shadowsEnabled, frame, viewport.Size, image.GetSize(), rgba);
    }
}
