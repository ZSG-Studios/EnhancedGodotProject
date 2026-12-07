using Godot;
using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading.Tasks;

public partial class VulkanCoreSmoke : Node
{
    private const uint Head = 0xA5C31E77u;
    private const uint Tail = 0x6BC8F209u;
    private readonly List<object> _compute = new();
    private readonly List<object> _captures = new();
    private readonly List<object> _resizeObservations = new();
    private readonly List<GodotObject> _owned = new();
    private string _output = "";
    private Control? _canvas;
    private ColorRect? _left;
    private ColorRect? _right;
    private SubViewport? _scene;
    private OmniLight3D? _light;
    private MeshInstance3D? _mesh;
    private WorldEnvironment? _worldEnvironment;
    private int _windowId;
    private ulong _nativeHandle;
    private string _driver = "";
    private string _method = "";
    private bool _sceneReleased;
    private bool _localDevicesReleased;
    private bool _resized;
    private bool _restored;
    private string? _failure;

    public override async void _Ready()
    {
        // Return from Ready before adding children to ancestors or resizing.
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        try
        {
            _output = System.Environment.GetEnvironmentVariable("EGP_VULKAN_SMOKE_OUTPUT") ?? "";
            Require(Path.IsPathFullyQualified(_output), "Set absolute EGP_VULKAN_SMOKE_OUTPUT");
            Directory.CreateDirectory(_output);
            string[] existingOutput = Directory.GetFileSystemEntries(_output);
            string providerTrace = Path.Combine(_output, "native-vulkan-trace.log.txt");
            bool onlyProviderTrace = existingOutput.Length == 1 && Path.GetFullPath(existingOutput[0]) == providerTrace &&
                    File.Exists(providerTrace) && (File.GetAttributes(providerTrace) & FileAttributes.ReparsePoint) == 0;
            Require(existingOutput.Length == 0 || onlyProviderTrace, "Output directory may contain only the new per-process Vulkan API-dump trace");
            _driver = RenderingServer.GetCurrentRenderingDriverName();
            _method = RenderingServer.GetCurrentRenderingMethod();
            Require(_driver == "vulkan" && _method == "forward_plus", "Requires Vulkan/Forward+; no headless/dummy/Mobile fallback");
            Require(DisplayServer.GetName() != "headless", "Actual native window required");
            _windowId = GetWindow().GetWindowId();
            _nativeHandle = unchecked((ulong)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, _windowId));
            Require(_nativeHandle != 0, "Missing native window handle");
            Require(DisplayServer.WindowGetFlag(DisplayServer.WindowFlags.NoFocus, _windowId), "Launch project NoFocus must already be enabled");
            DisplayServer.WindowSetTitle("EGP Vulkan validation — owned test window", _windowId);

            RunCompute("spirv");
            RunCompute("bytecode");
            _localDevicesReleased = true;
            BuildCanvas();
            await Resize(new Vector2I(384, 256));
            await Capture(GetWindow(), "2d-initial");
            _left!.Color = new Color(0, 0, 1, 1);
            _right!.Color = new Color(1, 1, 0, 1);
            await Resize(new Vector2I(512, 320));
            _resized = true;
            await Capture(GetWindow(), "2d-resized");
            _left.Color = new Color(1, 0, 1, 1);
            _right.Color = new Color(0, 1, 1, 1);
            await Resize(new Vector2I(384, 256));
            _restored = true;
            await Capture(GetWindow(), "2d-restored");

            BuildScene();
            foreach (var phase in new[] { "3d-off", "3d-on", "3d-restored" })
            {
                _light!.Visible = phase == "3d-on";
                await Settle(8);
                await Capture(_scene!, phase);
            }
        }
        catch (Exception error)
        {
            _failure = error.ToString();
            GD.PushError("VULKAN_CORE_FAIL " + _failure);
        }
        finally
        {
            try { await ReleaseScene(); }
            catch (Exception error)
            {
                _failure = (_failure ?? "") + " Cleanup: " + error;
                GD.PushError("VULKAN_CORE_CLEANUP_FAIL " + error);
            }
            if (!string.IsNullOrEmpty(_output) && Directory.Exists(_output))
            {
                WriteJson("result.json", new
                {
                    schema = "egp-vulkan-core-1", status = _failure is null ? "scene-pass" : "fail",
                    pid = OS.GetProcessId(), driver = _driver, method = _method,
                    windowId = _windowId, nativeHandle = _nativeHandle.ToString("x", CultureInfo.InvariantCulture),
                    compute = _compute, captures = _captures, resizeObservations = _resizeObservations,
                    cleanup = new { ownSceneReleased = _sceneReleased, localDevicesReleased = _localDevicesReleased, resized = _resized, restored = _restored },
                    error = _failure,
                    limitation = "Scene evidence only; owner must prove actual exit, native validation, guard and Vulkan teardown separately"
                });
            }
            GD.Print(_failure is null ? "VULKAN_CORE_SCENE_PASS" : "VULKAN_CORE_SCENE_FAIL");
            GetTree().Quit(_failure is null ? 0 : 1);
        }
    }

    private void RunCompute(string route)
    {
        RenderingDevice? rd = RenderingServer.CreateLocalRenderingDevice();
        Require(rd is not null, "Local RenderingDevice creation failed");
        Rid shader = default, pipeline = default, set = default, input = default, output = default, copied = default;
        try
        {
            uint[] words = { Head, 5, 11, 17, 23, Tail };
            byte[] upload = Bytes(words);
            uint[] initial = { Head, 0xCCCCCCCC, 0xCCCCCCCC, 0xCCCCCCCC, 0xCCCCCCCC, Tail };
            input = rd!.StorageBufferCreate((uint)upload.Length, upload);
            output = rd.StorageBufferCreate((uint)upload.Length, Bytes(initial));
            copied = rd.StorageBufferCreate((uint)upload.Length, Bytes(initial));
            Require(input.IsValid && output.IsValid && copied.IsValid, "Buffer allocation failed");
            using var source = new RDShaderSource { SourceCompute = File.ReadAllText(ProjectSettings.GlobalizePath("res://compute.glsl")) };
            using var spirv = rd.ShaderCompileSpirVFromSource(source, false);
            Require(spirv is not null, "SPIR-V compilation returned null");
            Require(string.IsNullOrEmpty(spirv!.GetStageCompileError(RenderingDevice.ShaderStage.Compute)), spirv.GetStageCompileError(RenderingDevice.ShaderStage.Compute));
            byte[] code = route == "bytecode" ? rd.ShaderCompileBinaryFromSpirV(spirv, "vulkan-core") : System.Array.Empty<byte>();
            Require(route != "bytecode" || code.Length > 0, "Empty compiled bytecode");
            shader = route == "bytecode" ? rd.ShaderCreateFromBytecode(code) : rd.ShaderCreateFromSpirV(spirv, "vulkan-core");
            Require(shader.IsValid, "Shader creation failed");
            using var a = new RDUniform { UniformType = RenderingDevice.UniformType.StorageBuffer, Binding = 0 };
            using var b = new RDUniform { UniformType = RenderingDevice.UniformType.StorageBuffer, Binding = 1 };
            a.AddId(input); b.AddId(output);
            var uniforms = new Godot.Collections.Array<RDUniform> { a, b };
            set = rd.UniformSetCreate(uniforms, shader, 0);
            pipeline = rd.ComputePipelineCreate(shader);
            Require(set.IsValid && rd.UniformSetIsValid(set) && pipeline.IsValid && rd.ComputePipelineIsValid(pipeline), "Pipeline/set creation failed");
            Require(rd.BufferCopy(input, copied, 0, 0, (uint)upload.Length) == Error.Ok, "Buffer copy rejected");
            long list = rd.ComputeListBegin();
            rd.ComputeListBindComputePipeline(list, pipeline);
            rd.ComputeListBindUniformSet(list, set, 0);
            rd.ComputeListDispatch(list, 1, 1, 1);
            rd.ComputeListEnd();
            rd.Submit(); rd.Sync();
            byte[] sourceBytes = rd.BufferGetData(input), copyBytes = rd.BufferGetData(copied), resultBytes = rd.BufferGetData(output);
            Require(sourceBytes.AsSpan().SequenceEqual(upload) && copyBytes.AsSpan().SequenceEqual(upload), "Upload/copy contents changed");
            uint[] got = Words(resultBytes);
            uint[] expected = { Head, 48, 103, 158, 213, Tail };
            Require(got.AsSpan().SequenceEqual(expected), "Compute/canary mismatch");
            string prefix = "compute-" + route;
            File.WriteAllBytes(Path.Combine(_output, prefix + "-input.bin"), sourceBytes);
            File.WriteAllBytes(Path.Combine(_output, prefix + "-copy.bin"), copyBytes);
            File.WriteAllBytes(Path.Combine(_output, prefix + "-output.bin"), resultBytes);
            _compute.Add(new { route, inputFile = prefix + "-input.bin", inputSha256 = Hash(sourceBytes), copyFile = prefix + "-copy.bin", copySha256 = Hash(copyBytes), outputFile = prefix + "-output.bin", outputSha256 = Hash(resultBytes), bytecodeBytes = code.Length });
        }
        finally
        {
            // Dependent objects precede shader/buffers. Sync is complete before this path on success.
            if (rd is not null)
            {
                if (set.IsValid) rd.FreeRid(set);
                if (pipeline.IsValid) rd.FreeRid(pipeline);
                if (shader.IsValid) rd.FreeRid(shader);
                if (copied.IsValid) rd.FreeRid(copied);
                if (output.IsValid) rd.FreeRid(output);
                if (input.IsValid) rd.FreeRid(input);
                rd.Free();
                rd.Dispose();
            }
        }
        GD.Print("VULKAN_CORE_LOCAL_DEVICE_FREED " + route);
    }

    private T Own<T>(T resource) where T : GodotObject { _owned.Add(resource); return resource; }

    private void BuildCanvas()
    {
        _canvas = Own(new Control());
        AddChild(_canvas);
        _canvas.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        var border = Own(new ColorRect { Color = Colors.White, MouseFilter = Control.MouseFilterEnum.Ignore });
        _canvas.AddChild(border); border.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        _left = Own(new ColorRect { Color = new Color(1, 0, 1, 1), MouseFilter = Control.MouseFilterEnum.Ignore });
        _right = Own(new ColorRect { Color = new Color(0, 1, 1, 1), MouseFilter = Control.MouseFilterEnum.Ignore });
        _canvas.AddChild(_left); _canvas.AddChild(_right);
        _left.AnchorRight = .5f; _left.AnchorBottom = 1; _left.OffsetLeft = 4; _left.OffsetTop = 4; _left.OffsetBottom = -4;
        _right.AnchorLeft = .5f; _right.AnchorRight = 1; _right.AnchorBottom = 1; _right.OffsetRight = -4; _right.OffsetTop = 4; _right.OffsetBottom = -4;
    }

    private void BuildScene()
    {
        _scene = Own(new SubViewport { Size = new Vector2I(128, 128), OwnWorld3D = true, TransparentBg = false, RenderTargetUpdateMode = SubViewport.UpdateMode.Always });
        AddChild(_scene);
        var environment = Own(new Godot.Environment
        {
            BackgroundMode = Godot.Environment.BGMode.Color, BackgroundColor = Colors.Black,
            AmbientLightSource = Godot.Environment.AmbientSource.Disabled,
            ReflectedLightSource = Godot.Environment.ReflectionSource.Disabled,
            TonemapMode = Godot.Environment.ToneMapper.Linear
        });
        _worldEnvironment = Own(new WorldEnvironment { Environment = environment });
        _scene.AddChild(_worldEnvironment);
        var camera = Own(new Camera3D { Projection = Camera3D.ProjectionType.Orthogonal, Size = 4, Position = new Vector3(0, 0, 3), Current = true });
        _scene.AddChild(camera);
        var quad = Own(new QuadMesh { Size = new Vector2(2, 2) });
        var material = Own(new StandardMaterial3D { AlbedoColor = Colors.White, Roughness = 1, Metallic = 0 });
        _mesh = Own(new MeshInstance3D { Mesh = quad, MaterialOverride = material });
        _scene.AddChild(_mesh);
        _light = Own(new OmniLight3D { Position = new Vector3(0, 0, 2), OmniRange = 8, LightEnergy = 2, ShadowEnabled = false, Visible = false });
        _scene.AddChild(_light);
    }

    private async Task Resize(Vector2I requested)
    {
        // Window.size is the scene-level API recommended by DisplayServer.xml.
        // It keeps the Window node's requested size and native window in sync.
        GetWindow().Size = requested;
        Vector2I displaySize = default;
        Vector2I windowSize = default;
        Vector2I viewportSize = default;
        for (int i = 0; i < 32; i++)
        {
            await Settle(1);
            displaySize = DisplayServer.WindowGetSize(_windowId);
            windowSize = GetWindow().Size;
            Vector2 visibleRectSize = GetWindow().GetVisibleRect().Size;
            viewportSize = new Vector2I((int)Math.Round(visibleRectSize.X), (int)Math.Round(visibleRectSize.Y));
            _resizeObservations.Add(new { requested = new[] { requested.X, requested.Y }, displayServer = new[] { displaySize.X, displaySize.Y }, windowNode = new[] { windowSize.X, windowSize.Y }, viewportVisibleRect = new[] { viewportSize.X, viewportSize.Y } });
            if (displaySize == requested && windowSize == requested) return;
        }
        throw new InvalidOperationException($"Owned window resize was not observed: requested={requested}, displayServer={displaySize}, windowNode={windowSize}, viewportVisibleRect={viewportSize}");
    }

    private async Task Settle(int frames)
    {
        for (int i = 0; i < frames; i++)
        {
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        }
    }

    private async Task Capture(Viewport viewport, string phase)
    {
        await Settle(4);
        using var texture = viewport.GetTexture();
        using var image = texture.GetImage();
        Require(image is not null && !image.IsEmpty(), "Capture returned no image");
        image!.Convert(Image.Format.Rgba8);
        byte[] data = image.GetData();
        int width = image.GetWidth(), height = image.GetHeight();
        Require(data.Length == width * height * 4, "Unexpected RGBA8 capture length");
        bool main = viewport == GetWindow();
        if (main) Require(new Vector2I(width, height) == DisplayServer.WindowGetSize(_windowId), "Window/readback extent mismatch");
        string raw = phase + ".rgba", png = phase + ".png";
        File.WriteAllBytes(Path.Combine(_output, raw), data);
        Require(image.SavePng(Path.Combine(_output, png)) == Error.Ok, "PNG save failed");
        Vector2I windowNodeSize = GetWindow().Size;
        Vector2 visibleRectSize = GetWindow().GetVisibleRect().Size;
        Vector2I viewportSize = new Vector2I((int)Math.Round(visibleRectSize.X), (int)Math.Round(visibleRectSize.Y));
        _captures.Add(new { phase, width, height, rawFile = raw, sha256 = Hash(data), pngFile = png, pngSha256 = Hash(File.ReadAllBytes(Path.Combine(_output, png))), windowSize = new[] { DisplayServer.WindowGetSize(_windowId).X, DisplayServer.WindowGetSize(_windowId).Y }, windowNodeSize = new[] { windowNodeSize.X, windowNodeSize.Y }, viewportVisibleRect = new[] { viewportSize.X, viewportSize.Y } });
        GD.Print("VULKAN_CORE_CAPTURE " + phase + " " + width + "x" + height);
    }

    private async Task ReleaseScene()
    {
        if (_scene is not null && GodotObject.IsInstanceValid(_scene))
        {
            _scene.RenderTargetUpdateMode = SubViewport.UpdateMode.Disabled;
            if (_mesh is not null && GodotObject.IsInstanceValid(_mesh)) { _mesh.MaterialOverride = null; _mesh.Mesh = null; }
            if (_worldEnvironment is not null && GodotObject.IsInstanceValid(_worldEnvironment)) _worldEnvironment.Environment = null;
            _scene.QueueFree();
        }
        if (_canvas is not null && GodotObject.IsInstanceValid(_canvas)) _canvas.QueueFree();
        if (IsInsideTree()) await Settle(4);
        Require(_scene is null || !GodotObject.IsInstanceValid(_scene), "3D scene did not leave deferred deletion");
        Require(_canvas is null || !GodotObject.IsInstanceValid(_canvas), "Canvas did not leave deferred deletion");
        for (int i = _owned.Count - 1; i >= 0; i--) _owned[i].Dispose();
        _owned.Clear(); _scene = null; _canvas = null; _mesh = null; _light = null; _worldEnvironment = null; _left = null; _right = null;
        _sceneReleased = true;
    }

    private void WriteJson(string name, object value) => File.WriteAllText(Path.Combine(_output, name), JsonSerializer.Serialize(value, new JsonSerializerOptions { WriteIndented = true }));
    private static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    private static void Require(bool yes, string error) { if (!yes) throw new InvalidOperationException(error); }
    private static byte[] Bytes(uint[] words) { byte[] bytes = new byte[words.Length * 4]; for (int i = 0; i < words.Length; i++) BinaryPrimitives.WriteUInt32LittleEndian(bytes.AsSpan(i * 4, 4), words[i]); return bytes; }
    private static uint[] Words(byte[] bytes) { Require(bytes.Length % 4 == 0, "Invalid word buffer"); uint[] words = new uint[bytes.Length / 4]; for (int i = 0; i < words.Length; i++) words[i] = BinaryPrimitives.ReadUInt32LittleEndian(bytes.AsSpan(i * 4, 4)); return words; }
}
