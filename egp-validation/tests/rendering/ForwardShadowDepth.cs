#nullable enable
using Godot;
using System;
using System.Threading;
using System.Threading.Tasks;

/// <summary>One dedicated camera, one armed draw. Keep the effect and viewport alive until completion.</summary>
public partial class ForwardShadowDepth : CompositorEffect
{
    private const int PostTransparent = 4; // EFFECT_CALLBACK_TYPE_POST_TRANSPARENT
    private static readonly Vector2I Extent = new(384, 288);
    private const int ByteCount = 384 * 288 * sizeof(float);
    private const string Kernel = """
        #version 450
        layout(local_size_x=8, local_size_y=8) in;
        layout(set=0,binding=0) uniform sampler2D scene_depth;
        layout(std430,set=0,binding=1) writeonly buffer Result { float z[]; };
        void main() {
            ivec2 p = ivec2(gl_GlobalInvocationID.xy);
            if (any(notEqual(textureSize(scene_depth, 0), ivec2(384,288)))) return;
            z[p.y*384+p.x] = texelFetch(scene_depth, p, 0).r;
        }
        """;

    public readonly record struct Ticket(Guid Session, long ViewportGeneration, long DrawSerial, string Phase);

    // No object identity, light state or final color frame number can be inferred from camera depth.
    public sealed record Capture(Ticket Draw, Vector2I Size, Projection ClipFromView,
        Transform3D WorldFromView, ReadOnlyMemory<float> ReverseZ, RenderingDevice.DataFormat SourceFormat,
        long FramesDrawnAtDispatch, Rid DispatchTarget)
    {
        public Vector3 WorldPoint(int x, int y)
        {
            if ((uint)x >= Size.X || (uint)y >= Size.Y)
                throw new ArgumentOutOfRangeException();
            var clip = new Vector4(2f * (x + 0.5f) / Size.X - 1f, 2f * (y + 0.5f) / Size.Y - 1f,
                ReverseZ.Span[y * Size.X + x], 1f);
            // RenderSceneData already includes the Vulkan Y and reverse-Z corrections.
            var view = ClipFromView.Inverse() * clip;
            Require(view.IsFinite() && view.W != 0, "Invalid inverse projection.");
            var point = WorldFromView * (new Vector3(view.X, view.Y, view.Z) / view.W);
            Require(point.IsFinite(), "Invalid world position.");
            return point;
        }
    }

    // One observer per CaptureAsync session. The color collector consumes the exact
    // observation handed to CompleteAsync, never the most recent available depth.
    public sealed class Observer : ForwardShadowPhases.IOneShotObserver
    {
        private readonly TimeSpan _deadline;
        private readonly CancellationToken _cancel;
        private ForwardShadowPhases.OneShotDraw? _draw;
        private ForwardShadowDepth? _effect;
        private Compositor? _compositor;
        private Task<Capture>? _pending;
        private ForwardShadowPhases.Observation? _color;
        private Capture? _paired;
        private Ticket _expected;
        private Exception? _reported;
        private bool _aborted;

        public Observer(TimeSpan deadline, CancellationToken cancel = default)
        {
            if (deadline <= TimeSpan.Zero) throw new ArgumentOutOfRangeException(nameof(deadline));
            _deadline = deadline;
            _cancel = cancel;
        }

        public void Arm(ForwardShadowPhases.OneShotDraw draw)
        {
            _cancel.ThrowIfCancellationRequested();
            Require(!_aborted && _draw is null && _paired is null, "Previous shadow draw still outstanding.");
            Require(draw.Viewport.RenderTargetUpdateMode == SubViewport.UpdateMode.Disabled &&
                draw.Viewport.GetCamera3D() == draw.Camera && draw.Camera.Compositor is null &&
                draw.Viewport.Size == Extent && draw.ShadowEnabled == (draw.Phase == "on"),
                "Expected a dedicated idle shadow camera.");
            var ticket = new Ticket(draw.Session, checked((long)draw.Viewport.GetInstanceId()),
                draw.DrawSerial, draw.Phase);
            Require(_expected == default || (ticket.Session == _expected.Session &&
                ticket.ViewportGeneration == _expected.ViewportGeneration &&
                ticket.DrawSerial > _expected.DrawSerial), "Stale or unrelated shadow ticket.");
            _expected = ticket;
            _draw = draw;
            _effect = new ForwardShadowDepth { _expectedCounter = draw.FramesDrawnBeforeRequest };
            _compositor = new Compositor();
            using var effects = new Godot.Collections.Array<CompositorEffect> { _effect };
            _compositor.CompositorEffects = effects;
            draw.Camera.Compositor = _compositor;
            _pending = _effect.Arm(ticket, draw.Viewport);
        }

        public async Task CompleteAsync(ForwardShadowPhases.OneShotDraw draw,
            ForwardShadowPhases.Observation observation)
        {
            var effect = _effect ?? throw new InvalidOperationException("No depth effect.");
            var task = _pending ?? throw new InvalidOperationException("No depth request.");
            Require(ReferenceEquals(draw, _draw) && observation.Phase == draw.Phase &&
                observation.ShadowEnabled == draw.ShadowEnabled && observation.ViewportSize == Extent &&
                observation.ReadbackSize == Extent &&
                observation.FrameIndex == checked(draw.FramesDrawnBeforeRequest + 1),
                "Color observation does not match the armed draw.");
            // Missing dispatch must fail here. A subsequent draw cannot repair this pair.
            Require(Volatile.Read(ref effect._callbacks) == 1, "Missing or repeated depth dispatch.");
            Capture capture;
            try
            {
                capture = await task.WaitAsync(_deadline, _cancel);
            }
            catch (Exception error)
            {
                _reported = error;
                throw;
            }
            _cancel.ThrowIfCancellationRequested();
            Require(!_aborted && ReferenceEquals(draw, _draw) && capture.Draw == _expected && capture.Size == observation.ReadbackSize &&
                capture.FramesDrawnAtDispatch == draw.FramesDrawnBeforeRequest &&
                capture.DispatchTarget.IsValid && capture.DispatchTarget == effect._expectedTarget &&
                capture.DispatchTarget == TargetOf(draw.Viewport) &&
                Volatile.Read(ref effect._callbacks) == 1 &&
                draw.Viewport.RenderTargetUpdateMode == SubViewport.UpdateMode.Disabled &&
                draw.Viewport.GetCamera3D() == draw.Camera && draw.Camera.Compositor == _compositor,
                "Depth delivery belongs to another draw or camera.");
            Detach();
            _color = observation;
            _paired = capture;
        }

        public Capture Take(ForwardShadowPhases.Observation observation)
        {
            var capture = _paired ?? throw new InvalidOperationException("No paired depth.");
            var expected = _color;
            _color = null;
            _paired = null;
            _cancel.ThrowIfCancellationRequested();
            Require(!_aborted && ReferenceEquals(observation, expected), "Wrong or expired color observation.");
            return capture;
        }

        public async Task AbortAsync(ForwardShadowPhases.OneShotDraw draw)
        {
            _color = null;
            _paired = null;
            _aborted = true;
            _effect?.Abandon();
            Exception? drainFailure = null;
            try
            {
                // No cancellation token here. The device may still own a pending transfer.
                if (_pending is { } task) await task;
            }
            catch (OperationCanceledException) { }
            catch (Exception error) when (ReferenceEquals(error, _reported)) { }
            catch (Exception error) { drainFailure = error; }
            try { Detach(); }
            catch (Exception cleanup) when (drainFailure is not null)
            {
                throw new AggregateException(drainFailure, cleanup);
            }
            if (drainFailure is not null)
                System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(drainFailure).Throw();
        }

        private void Detach()
        {
            var owner = _draw;
            var compositor = _compositor;
            var effect = _effect;
            _draw = null;
            _compositor = null;
            _effect = null;
            _pending = null;
            _reported = null;
            ReleaseAll(
                () => {
                    if (owner is not null && GodotObject.IsInstanceValid(owner.Camera) &&
                        compositor is not null && owner.Camera.Compositor == compositor)
                        owner.Camera.Compositor = null;
                },
                () => compositor?.Dispose(),
                () => effect?.Dispose());
        }
    }

    private static Rid TargetOf(SubViewport viewport)
    {
        Rid viewportRid = viewport.GetViewportRid();
        Require(viewportRid.IsValid, "Missing viewport RID.");
        Rid target = RenderingServer.ViewportGetRenderTarget(viewportRid);
        Require(target.IsValid, "Missing viewport render target.");
        return target;
    }

    private Rid _expectedTarget;
    private long? _expectedCounter;
    private int _callbacks;
    private readonly TaskCompletionSource<Capture> _result =
        new(TaskCreationOptions.RunContinuationsAsynchronously);
    private Ticket _ticket;
    private int _state; // 0 idle, 1 arming, 2 armed, 3 pending, 4 abandoned, 5 delivered

    public ForwardShadowDepth()
    {
        AccessResolvedDepth = true;
    }

    // Arm before enabling the one-shot viewport update. Never reuse an effect across tickets.
    public Task<Capture> Arm(Ticket ticket, SubViewport viewport)
    {
        if (ticket.Session == Guid.Empty || ticket.ViewportGeneration <= 0 || ticket.DrawSerial <= 0 ||
            ticket.Phase is not ("off" or "on" or "restored"))
            throw new ArgumentException("Missing shadow draw identity.", nameof(ticket));
        Require(GodotObject.IsInstanceValid(viewport) &&
            checked((long)viewport.GetInstanceId()) == ticket.ViewportGeneration,
            "Depth ticket does not belong to this viewport.");
        Rid expectedTarget = TargetOf(viewport);
        if (Interlocked.CompareExchange(ref _state, 1, 0) != 0)
            throw new InvalidOperationException("Depth effect already armed.");
        _expectedTarget = expectedTarget;
        _ticket = ticket;
        Volatile.Write(ref _state, 2);
        return _result.Task;
    }

    // A timeout before dispatch can cancel immediately. After dispatch, keep the draw
    // alive until delivery has released its resources, even if the caller stops waiting.
    public void Abandon()
    {
        if (Interlocked.CompareExchange(ref _state, 4, 2) == 2)
            _result.TrySetCanceled();
        else
            Interlocked.CompareExchange(ref _state, 4, 3);
    }

    private static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidOperationException(message);
    }

    // A failed release must not skip later independent cleanup attempts.
    private static void ReleaseAll(params Action[] steps)
    {
        System.Collections.Generic.List<Exception>? failures = null;
        foreach (var release in steps)
        {
            try { release(); }
            catch (Exception error) { (failures ??= new()).Add(error); }
        }
        if (failures is not null) throw new AggregateException("Depth cleanup failed.", failures);
    }

    private static void CheckCamera(Projection projection, Transform3D camera)
    {
        Require(projection.IsOrthogonal() && camera.IsFinite() &&
            camera.Origin.IsEqualApprox(new Vector3(0, 8, 0)) &&
            camera.Basis.X.IsEqualApprox(Vector3.Right) && camera.Basis.Y.IsEqualApprox(Vector3.Forward) &&
            camera.Basis.Z.IsEqualApprox(Vector3.Up), "Unexpected shadow camera.");
        // Near upper-left and far lower-right corners of the fixed 8 by 6 metre frustum.
        Require((projection * new Vector4(-4, 3, -0.1f, 1)).IsEqualApprox(new Vector4(-1, -1, 1, 1)) &&
            (projection * new Vector4(4, -3, -14, 1)).IsEqualApprox(new Vector4(1, 1, 0, 1)),
            "Unexpected depth range, orientation or projection.");
    }

    public override void _RenderCallback(int effectCallbackType, RenderData renderData)
    {
        Interlocked.Increment(ref _callbacks);
        int prior = Interlocked.CompareExchange(ref _state, 3, 2);
        if (prior != 2)
        {
            // A second draw before delivery breaks the one-shot pairing contract.
            if (prior == 3) Abandon();
            return;
        }
        try
        {
            Require(effectCallbackType == PostTransparent, "Wrong compositor stage.");
            // Single-threaded main.cpp increments after RenderingServer.draw returns.
            long counter = Engine.GetFramesDrawn();
            Require(_expectedCounter is null || counter == _expectedCounter,
                "Depth dispatch missed the requested frame.");
            var buffers = renderData.GetRenderSceneBuffers() as RenderSceneBuffersRD
                ?? throw new InvalidOperationException("Missing RD scene buffers.");
            // Snapshot the actual render target before issuing work. This is not a write generation.
            Rid dispatchTarget = buffers.GetRenderTarget();
            Require(dispatchTarget.IsValid && dispatchTarget == _expectedTarget,
                "Depth callback belongs to a different render target.");
            Vector2I size = buffers.GetInternalSize();
            Require(size == Extent && buffers.GetTargetSize() == size && buffers.GetViewCount() == 1 &&
                (int)buffers.GetMsaa3D() == 0, "Expected a single native 384x288 non-MSAA view.");
            var scene = renderData.GetRenderSceneData();
            var projection = scene.GetCamProjection();
            var camera = scene.GetCamTransform();
            CheckCamera(projection, camera);
            var device = RenderingServer.GetRenderingDevice()
                ?? throw new InvalidOperationException("Missing main rendering device.");
            Rid depth = buffers.GetDepthLayer(0, false);
            Require(depth.IsValid && device.TextureIsValid(depth), "No sampleable depth layer.");
            RenderingDevice.DataFormat sourceFormat;
            using (var format = device.TextureGetFormat(depth)
                ?? throw new InvalidOperationException("Missing depth attachment metadata."))
            {
                // Pinned RenderingDevice values D24_UNORM_S8_UINT and D32_SFLOAT_S8_UINT.
                Require((int)format.Format is 128 or 129 && (int)format.TextureType == 1 &&
                    (int)format.Samples == 0 && format.ArrayLayers == 1 && format.Depth == 1 &&
                    format.Width == size.X && format.Height == size.Y && ((long)format.UsageBits & 1) != 0,
                    "Unsupported depth format, sampling usage or layer extent.");
                sourceFormat = format.Format;
            }
            Read(device, depth, size, projection, camera, sourceFormat, counter, dispatchTarget);
        }
        catch (Exception error)
        {
            _result.TrySetException(error);
        }
    }

    private void Read(RenderingDevice rd, Rid depth, Vector2I size, Projection projection, Transform3D camera,
        RenderingDevice.DataFormat sourceFormat, long counter, Rid dispatchTarget)
    {
        Rid shader = default, pipeline = default, sampler = default, output = default, set = default;
        // Both submission and delivery run on the main device's render thread.
        void Release()
        {
            ReleaseAll(
                () => { if (set.IsValid && rd.UniformSetIsValid(set)) rd.FreeRid(set); },
                () => { if (pipeline.IsValid && rd.ComputePipelineIsValid(pipeline)) rd.FreeRid(pipeline); },
                () => { if (sampler.IsValid) rd.FreeRid(sampler); },
                () => { if (output.IsValid) rd.FreeRid(output); },
                () => { if (shader.IsValid) rd.FreeRid(shader); });
        }

        void Received(byte[] data)
        {
            try
            {
                Release();
                Require(data.Length == ByteCount, "Truncated depth readback.");
                float[] values = new float[ByteCount / sizeof(float)];
                Buffer.BlockCopy(data, 0, values, 0, ByteCount);
                // The fixed plane fills the view. Clear zero indicates missing geometry.
                foreach (float z in values)
                    Require(float.IsFinite(z) && z > 0 && z <= 1, "Invalid or uncovered depth pixel.");
                if (Interlocked.CompareExchange(ref _state, 5, 3) == 3)
                    _result.TrySetResult(new Capture(_ticket, size, projection, camera, values, sourceFormat, counter, dispatchTarget));
                else
                    _result.TrySetCanceled();
            }
            catch (Exception error)
            {
                _result.TrySetException(error);
            }
        }

        void Dispatch()
        {
            using var source = new RDShaderSource { SourceCompute = Kernel };
            using var spirv = rd.ShaderCompileSpirVFromSource(source, false)
                ?? throw new InvalidOperationException("No depth compute compiler.");
            string error = spirv.GetStageCompileError(RenderingDevice.ShaderStage.Compute);
            Require(string.IsNullOrEmpty(error), error);
            shader = rd.ShaderCreateFromSpirV(spirv, "ForwardShadowDepth");
            Require(shader.IsValid, "Depth shader unavailable.");
            pipeline = rd.ComputePipelineCreate(shader);
            Require(pipeline.IsValid && rd.ComputePipelineIsValid(pipeline), "Depth pipeline unavailable.");
            using var state = new RDSamplerState(); // Nearest, comparison disabled.
            sampler = rd.SamplerCreate(state);
            byte[] initial = new byte[ByteCount];
            System.Array.Fill(initial, (byte)0xff); // Unwritten words decode as NaN.
            output = rd.StorageBufferCreate(ByteCount, initial);
            Require(sampler.IsValid && output.IsValid, "Depth scratch resources unavailable.");
            using var input = new RDUniform { UniformType = RenderingDevice.UniformType.SamplerWithTexture, Binding = 0 };
            using var result = new RDUniform { UniformType = RenderingDevice.UniformType.StorageBuffer, Binding = 1 };
            input.AddId(sampler);
            input.AddId(depth);
            result.AddId(output);
            using var uniforms = new Godot.Collections.Array<RDUniform> { input, result };
            set = rd.UniformSetCreate(uniforms, shader, 0);
            Require(set.IsValid && rd.UniformSetIsValid(set), "Invalid depth descriptors.");
            long list = rd.ComputeListBegin();
            Require(list > 0, "Depth dispatch rejected.");
            try
            {
                rd.ComputeListBindComputePipeline(list, pipeline);
                rd.ComputeListBindUniformSet(list, set, 0);
                rd.ComputeListDispatch(list, 48, 36, 1);
            }
            finally
            {
                rd.ComputeListEnd();
            }
        }

        try
        {
            // Dispose temporary wrappers before transferring cleanup ownership.
            // After a successful enqueue only Received can finish the task.
            Dispatch();
            bool queued = rd.BufferGetDataAsync(output, Callable.From<byte[]>(Received), 0, ByteCount) == Error.Ok;
            Require(queued, "Depth readback rejected.");
        }
        catch (Exception submission)
        {
            try { Release(); }
            catch (Exception cleanup) { throw new AggregateException(submission, cleanup); }
            throw;
        }
    }
}
