using Godot;
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading.Tasks;

// Resizes the main window three times and renders after each resize. The swap chain must be
// recreated at each new size and frames must keep reaching it; validate.py judges the captures
// and the swap chain lines of the EGP present test layer (observe mode) in the log.
public partial class VulkanResizeRecreation : Node
{
    // Frames rendered after each resize before its capture.
    private const int FramesAfterResize = 30;
    private static readonly (Vector2I Size, Color Left, Color Right)[] Steps =
    {
        (new Vector2I(512, 320), Colors.Red, new Color(0, 1, 0, 1)),
        (new Vector2I(256, 192), Colors.Blue, Colors.Yellow),
        (new Vector2I(384, 256), Colors.Cyan, Colors.Red),
    };
    private readonly List<object> _captures = new();
    private string _output = "", _driver = "", _method = "";
    private string? _failure;
    private bool _outputReady;
    private ColorRect? _left, _right;

    public override async void _Ready()
    {
        // Do not change the tree while the Ready notification is active.
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        try
        {
            _output = System.Environment.GetEnvironmentVariable("EGP_VULKAN_RESIZE_OUTPUT") ?? "";
            Require(Path.IsPathFullyQualified(_output), "Set absolute EGP_VULKAN_RESIZE_OUTPUT");
            Require(!Directory.Exists(_output) || Directory.GetFileSystemEntries(_output).Length == 0, "Evidence output must be empty");
            Directory.CreateDirectory(_output);
            _outputReady = true;
            _driver = RenderingServer.GetCurrentRenderingDriverName();
            _method = RenderingServer.GetCurrentRenderingMethod();
            Require(_driver == "vulkan" && _method == "forward_plus" && DisplayServer.GetName() != "headless", "Requires graphical Vulkan/Forward+");
            var window = GetWindow();
            Require(DisplayServer.WindowGetFlag(DisplayServer.WindowFlags.NoFocus, window.GetWindowId()), "Main NoFocus must precede engine startup");
            Build(window);
            Paint(Colors.Magenta, Colors.Cyan);
            await Settle(8);
            await Capture(window, "initial", new Vector2I(384, 256), Engine.GetFramesDrawn());
            int step = 0;
            foreach (var (size, left, right) in Steps)
            {
                step++;
                Paint(left, right);
                window.Size = size;
                ulong resized = await WaitForSize(window, size);
                await Settle(FramesAfterResize);
                await Capture(window, "resize-" + step, size, resized);
            }
        }
        catch (Exception error) { _failure = error.ToString(); GD.PushError("VULKAN_RESIZE_FAIL " + _failure); }
        finally
        {
            if (_outputReady)
                File.WriteAllText(Path.Combine(_output, "result.json"), JsonSerializer.Serialize(new
                {
                    schema = "egp-vulkan-resize-1", status = _failure is null ? "scene-pass" : "fail",
                    pid = OS.GetProcessId(), driver = _driver, method = _method, display = DisplayServer.GetName(),
                    framesAfterResize = FramesAfterResize, captures = _captures, error = _failure
                }, new JsonSerializerOptions { WriteIndented = true }));
            GD.Print(_failure is null ? "VULKAN_RESIZE_SCENE_PASS" : "VULKAN_RESIZE_SCENE_FAIL");
            GetTree().Quit(_failure is null ? 0 : 1);
        }
    }

    private void Build(Window window)
    {
        var canvas = new Control { MouseFilter = Control.MouseFilterEnum.Ignore };
        window.AddChild(canvas); canvas.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        var border = new ColorRect { Color = Colors.White, MouseFilter = Control.MouseFilterEnum.Ignore };
        canvas.AddChild(border); border.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        _left = new ColorRect { MouseFilter = Control.MouseFilterEnum.Ignore };
        _right = new ColorRect { MouseFilter = Control.MouseFilterEnum.Ignore };
        canvas.AddChild(_left); canvas.AddChild(_right);
        _left.AnchorRight = .5f; _left.AnchorBottom = 1; _left.OffsetLeft = 4; _left.OffsetTop = 4; _left.OffsetBottom = -4;
        _right.AnchorLeft = .5f; _right.AnchorRight = 1; _right.AnchorBottom = 1; _right.OffsetRight = -4; _right.OffsetTop = 4; _right.OffsetBottom = -4;
    }

    private void Paint(Color left, Color right) { _left!.Color = left; _right!.Color = right; }

    // Returns the frame count when the native window first reports the new size.
    private async Task<ulong> WaitForSize(Window window, Vector2I size)
    {
        for (int i = 0; i < 64; i++)
        {
            await Settle(1);
            if (window.Size == size && DisplayServer.WindowGetSize(window.GetWindowId()) == size) return Engine.GetFramesDrawn();
        }
        throw new InvalidOperationException("Resize to " + size + " not observed");
    }

    private async Task Settle(int count)
    {
        for (int i = 0; i < count; i++)
        {
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        }
    }

    private async Task Capture(Window window, string phase, Vector2I size, ulong since)
    {
        await Settle(1);
        using var texture = window.GetTexture(); using var image = texture.GetImage();
        Require(!image.IsEmpty(), "Empty readback"); image.Convert(Image.Format.Rgba8);
        int w = image.GetWidth(), h = image.GetHeight(); byte[] data = image.GetData();
        var windowSize = DisplayServer.WindowGetSize(window.GetWindowId());
        Require(windowSize == size && new Vector2I(w, h) == size && data.Length == w * h * 4, "Window/readback extent mismatch at " + phase);
        string raw = phase + ".rgba";
        File.WriteAllBytes(Path.Combine(_output, raw), data);
        ulong frame = Engine.GetFramesDrawn();
        _captures.Add(new { phase, width = w, height = h, windowSize = new[] { windowSize.X, windowSize.Y },
            frame, framesSinceResize = frame - since, rawFile = raw, sha256 = Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant() });
        GD.Print("VULKAN_RESIZE_CAPTURE " + phase + " " + w + "x" + h);
    }

    private static void Require(bool condition, string message) { if (!condition) throw new InvalidOperationException(message); }
}
