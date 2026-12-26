#nullable enable
using Godot;
using System;
using System.Threading;
using System.Threading.Tasks;

/// <summary>
/// One CaptureAsync session on the shared scene/render thread. Correlates producer
/// observations only. Neither GetImage nor the depth callback supplies a write stamp.
/// </summary>
public sealed class ForwardShadowPair : ForwardShadowPhases.IOneShotObserver
{
    public readonly record struct Request(Guid Session, int DrawSerial, string Phase, bool ShadowEnabled,
        long ViewportGeneration, Rid Viewport, ulong CameraInstance, Rid Camera, Rid ExpectedTarget,
        Rid ColorTexture, int View, Vector2I Extent, long FramesBefore);

    [Flags]
    public enum MissingEvidence
    {
        DepthDispatchTarget = 1,
        DepthWriteGeneration = 2,
        FinalColorWriteGeneration = 4,
    }

    // The callback identifies the target, but its RID can persist across many writes.
    private static bool MatchesTarget(Request producer, ForwardShadowDepth.Capture depth) =>
        depth.DispatchTarget.IsValid && depth.DispatchTarget == producer.ExpectedTarget;

    public sealed record UnverifiedObservation(Request Producer, long ColorFrameIndex,
        ReadOnlyMemory<byte> Rgba8, ForwardShadowDepth.Capture Depth)
    {
        public MissingEvidence Missing =>
            MissingEvidence.DepthWriteGeneration | MissingEvidence.FinalColorWriteGeneration |
            (MatchesTarget(Producer, Depth) ? 0 : MissingEvidence.DepthDispatchTarget);
    }

    private static readonly Vector2I Extent = new(384, 288);
    private readonly CancellationToken _cancel;
    private readonly ForwardShadowDepth.Observer _depth;
    private ForwardShadowPhases.OneShotDraw? _armed;
    private ForwardShadowPhases.Observation? _color;
    private UnverifiedObservation? _candidate;
    private Request _request;
    private long _lastColor = -1;
    private bool _invalid;
    private ulong _collectorTurn;
    private bool _completing;

    public ForwardShadowPair(TimeSpan readbackDeadline, CancellationToken cancel = default)
    {
        _cancel = cancel;
        _depth = new ForwardShadowDepth.Observer(readbackDeadline, cancel);
    }

    private static void Require(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }

    private void CheckOwner()
    {
        Require(OS.GetThreadCallerId() == OS.GetMainThreadId() && RenderingServer.IsOnRenderThread(),
            "Shadow pairing requires the scene and rendering threads to coincide.");
        _cancel.ThrowIfCancellationRequested();
        Require(!_invalid, "This capture session was invalidated.");
    }

    private static Request Describe(ForwardShadowPhases.OneShotDraw draw)
    {
        var viewport = draw.Viewport;
        var camera = draw.Camera;
        Require(GodotObject.IsInstanceValid(viewport) && GodotObject.IsInstanceValid(camera) &&
            viewport.IsInsideTree() && camera.IsInsideTree() && viewport.GetCamera3D() == camera &&
            camera.GetViewport() == viewport && viewport.Size == Extent &&
            viewport.RenderTargetUpdateMode == SubViewport.UpdateMode.Disabled,
            "Camera or frozen viewport changed.");
        Rid viewportRid = viewport.GetViewportRid();
        Rid cameraRid = camera.GetCameraRid();
        Require(viewportRid.IsValid && cameraRid.IsValid, "Missing producer RID.");
        Rid target = RenderingServer.ViewportGetRenderTarget(viewportRid);
        Rid texture = RenderingServer.ViewportGetTexture(viewportRid);
        Require(target.IsValid && texture.IsValid, "Missing viewport output.");
        return new Request(draw.Session, draw.DrawSerial, draw.Phase, draw.ShadowEnabled,
            checked((long)viewport.GetInstanceId()), viewportRid, camera.GetInstanceId(), cameraRid,
            target, texture, 0, viewport.Size, draw.FramesDrawnBeforeRequest);
    }

    public void Arm(ForwardShadowPhases.OneShotDraw draw)
    {
        CheckOwner();
        Require(_armed is null && _candidate is null && !_completing, "Unconsumed shadow request.");
        var next = Describe(draw);
        string phase = next.DrawSerial switch { 1 => "off", 2 => "on", 3 => "restored", _ => "" };
        Require(next.Session != Guid.Empty && next.DrawSerial == _request.DrawSerial + 1 &&
            phase.Length != 0 && next.Phase == phase && next.ShadowEnabled == (phase == "on") &&
            next.FramesBefore > _lastColor && Engine.GetFramesDrawn() == next.FramesBefore,
            "Unexpected shadow phase, serial or request counter.");
        if (_request.DrawSerial != 0)
        {
            var expected = _request with { DrawSerial = next.DrawSerial, Phase = phase,
                ShadowEnabled = next.ShadowEnabled, FramesBefore = next.FramesBefore };
            Require(next == expected, "Capture session, camera, viewport or target replaced.");
        }
        _armed = draw;
        _request = next;
        _depth.Arm(draw);
    }

    public async Task CompleteAsync(ForwardShadowPhases.OneShotDraw draw, ForwardShadowPhases.Observation color)
    {
        CheckOwner();
        Require(ReferenceEquals(draw, _armed) && !_completing && Describe(draw) == _request,
            "Unrelated or duplicate shadow completion.");
        _completing = true;
        Require(color.Phase == _request.Phase && color.ShadowEnabled == _request.ShadowEnabled &&
            color.FrameIndex == checked(_request.FramesBefore + 1) && color.FrameIndex == Engine.GetFramesDrawn() &&
            color.ViewportSize == Extent && color.ReadbackSize == Extent &&
            color.Rgba8.Length == Extent.X * Extent.Y * 4, "Wrong color observation.");
        // Copy immediately. Later readback delivery can span unrelated global frames.
        byte[] bytes = (byte[])color.Rgba8.Clone();
        await _depth.CompleteAsync(draw, color);
        CheckOwner();
        Require(ReferenceEquals(draw, _armed) && Describe(draw) == _request, "Stale depth completion.");
        var depth = _depth.Take(color);
        Require(MatchesTarget(_request, depth), "Depth dispatch target differs from the armed render target.");
        var ticket = new ForwardShadowDepth.Ticket(_request.Session, _request.ViewportGeneration,
            _request.DrawSerial, _request.Phase);
        Require(depth.Draw == ticket && depth.FramesDrawnAtDispatch == _request.FramesBefore &&
            depth.Size == Extent && depth.ReverseZ.Length == Extent.X * Extent.Y,
            "Depth does not belong to this request.");
        // This is a consumption deadline only, never evidence of the captured draw.
        _collectorTurn = Engine.GetProcessFrames();
        _candidate = new UnverifiedObservation(_request, color.FrameIndex, bytes, depth);
        _color = color;
        _lastColor = color.FrameIndex;
        _completing = false;
    }

    // Call once in the synchronous color collector. Never substitute an equal record
    // or pair the latest available depth with a later color frame.
    public UnverifiedObservation TakeUnverified(ForwardShadowPhases.Observation color)
    {
        var observation = _candidate ?? throw new InvalidOperationException("No pending observation.");
        var owner = _armed;
        _candidate = null;
        _armed = null;
        var expected = _color;
        _color = null;
        try
        {
            CheckOwner();
            Require(ReferenceEquals(color, expected) && owner is not null &&
                _collectorTurn == Engine.GetProcessFrames() &&
                GodotObject.IsInstanceValid(owner.Viewport) && !owner.Viewport.IsQueuedForDeletion() &&
                GodotObject.IsInstanceValid(owner.Camera) && !owner.Camera.IsQueuedForDeletion() &&
                Describe(owner) == observation.Producer, "Wrong or expired color observation.");
            if (observation.Producer.Phase == "restored") _invalid = true;
            return observation;
        }
        catch
        {
            _invalid = true;
            throw;
        }
    }

    public async Task AbortAsync(ForwardShadowPhases.OneShotDraw draw)
    {
        // The phase owner awaits abort on every Arm/Complete failure, even partial Arm.
        // Invalidate first, then drain without allowing cancellation to skip cleanup.
        _invalid = true;
        _candidate = null;
        _color = null;
        var pending = _armed ?? draw;
        _armed = null;
        await _depth.AbortAsync(pending);
    }
}
