using Godot;
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;

public partial class VulkanWindowLifecycle : Node
{
    private sealed class Surface
    {
        public required string Role;
        public required Window Window;
        public required Control Canvas;
        public required ColorRect Left;
        public required ColorRect Right;
        public int Id = -1;
        public ulong Handle;
    }

    // Counts the engine's present failure lines as it prints them; the engine may print them from the render thread.
    private sealed partial class PresentFailureLog : Logger
    {
        private const string Present = "Couldn't present to Vulkan queue (VkResult error ";
        private int _recreate, _stop, _other;
        public int Recreate => Volatile.Read(ref _recreate);
        public int Stop => Volatile.Read(ref _stop);
        public int Other => Volatile.Read(ref _other);

        public override void _LogError(string function, string file, int line, string code, string rationale, bool editorNotify, int errorType, Godot.Collections.Array<ScriptBacktrace> scriptBacktraces)
        {
            string message = string.IsNullOrEmpty(rationale) ? code : rationale;
            if (!message.StartsWith(Present, StringComparison.Ordinal)) return;
            if (message.EndsWith("). The swap chain will be recreated.", StringComparison.Ordinal)) Interlocked.Increment(ref _recreate);
            else if (message.Contains("). It failed several times in a row", StringComparison.Ordinal)) Interlocked.Increment(ref _stop);
            else Interlocked.Increment(ref _other);
        }
    }

    // Recreation lines a swap chain prints before its stop line when every present fails (PRESENT_FAILURE_RECREATE_LIMIT).
    private const int RecreationsPerSwapChain = 3;
    private Surface? _main, _a, _b;
    private readonly List<object> _windows = new();
    private readonly List<object> _captures = new();
    private readonly List<object> _events = new();
    private readonly List<object> _presentChains = new();
    private readonly PresentFailureLog _presentLog = new();
    private bool _presentTestFail;
    private int _presentRecreateSeen, _presentStopSeen;
    private string _output = "", _driver = "", _method = "";
    private string? _failure;
    private bool _aClosed, _cleanup, _outputReady;

    public override async void _Ready()
    {
        // EGP's present test layer in fail mode fails every present (gate R6-vulkan-present-recovery).
        _presentTestFail = System.Environment.GetEnvironmentVariable("EGP_VK_PRESENT_TEST") == "fail";
        OS.AddLogger(_presentLog);
        // Do not mutate an ancestor's child list while its Ready notification is active.
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
        try
        {
            _output = System.Environment.GetEnvironmentVariable("EGP_VULKAN_LIFECYCLE_OUTPUT") ?? "";
            Require(Path.IsPathFullyQualified(_output), "Set absolute EGP_VULKAN_LIFECYCLE_OUTPUT");
            Require(!Directory.Exists(_output) || Directory.GetFileSystemEntries(_output).Length == 0, "Evidence output must be empty");
            Directory.CreateDirectory(_output);
            _outputReady = true;
            _driver = RenderingServer.GetCurrentRenderingDriverName();
            _method = RenderingServer.GetCurrentRenderingMethod();
            Require(_driver == "vulkan" && _method == "forward_plus" && DisplayServer.GetName() != "headless", "Requires graphical Vulkan/Forward+");
            var mainWindow = GetWindow();
            Require(DisplayServer.WindowGetFlag(DisplayServer.WindowFlags.NoFocus, mainWindow.GetWindowId()), "Main NoFocus must precede engine startup");
            mainWindow.GuiEmbedSubwindows = false;
            mainWindow.Title = "EGP lifecycle: main (owned)";
            mainWindow.Position = new Vector2I(32, 64);
            _main = Attach("main", mainWindow, Colors.Magenta, Colors.Cyan);
            await AwaitPresentStop("main");
            _a = CreateChild("a", new Vector2I(448, 64), Colors.Red, new Color(0, 1, 0, 1));
            await AwaitPresentStop("a");
            _b = CreateChild("b", new Vector2I(448, 320), Colors.Blue, Colors.Yellow);
            await AwaitPresentStop("b");
            await Settle(4);
            Register(_main); Register(_a); Register(_b);
            Require(new[] { _main.Id, _a.Id, _b.Id }.Distinct().Count() == 3, "Native IDs aliased");
            Require(new[] { _main.Handle, _a.Handle, _b.Handle }.Distinct().Count() == 3, "Native handles aliased");
            await Resize(_main, new Vector2I(384, 256));
            await Capture(_main, "main-initial"); await Capture(_a, "a-initial"); await Capture(_b, "b-initial");

            Paint(_a, Colors.Yellow, Colors.Magenta);
            await Resize(_a, new Vector2I(320, 224));
            await Capture(_a, "a-resized");
            Paint(_main, Colors.Cyan, Colors.Blue); Paint(_b, new Color(0, 1, 0, 1), Colors.Red);
            await Capture(_main, "main-after-resize"); await Capture(_b, "b-after-resize");
            Paint(_a, Colors.Cyan, Colors.Red);
            await Resize(_a, new Vector2I(256, 192));
            await Capture(_a, "a-restored");

            _a.Window.QueueFree();
            await Settle(6);
            Require(!GodotObject.IsInstanceValid(_a.Window) && !DisplayServer.GetWindowList().Contains(_a.Id), "Closed child native window survives");
            _aClosed = true;
            _events.Add(new { kind = "a-native-removed", removedId = _a.Id, remaining = DisplayServer.GetWindowList(), frame = Engine.GetFramesDrawn() });
            // New colors after destruction require fresh survivor rendering, not cached images.
            Paint(_main, Colors.Blue, Colors.Yellow); Paint(_b, Colors.Magenta, new Color(0, 1, 0, 1));
            await Capture(_main, "main-survivor"); await Capture(_b, "b-survivor");
        }
        catch (Exception error) { _failure = error.ToString(); GD.PushError("VULKAN_LIFECYCLE_FAIL " + _failure); }
        finally
        {
            try { await Cleanup(); }
            catch (Exception error) { _failure = (_failure ?? "") + " Cleanup: " + error; GD.PushError("VULKAN_LIFECYCLE_CLEANUP_FAIL " + error); }
            int recreateSeen = _presentLog.Recreate, stopSeen = _presentLog.Stop, otherSeen = _presentLog.Other;
            OS.RemoveLogger(_presentLog);
            string? presentError = PresentLinesError(recreateSeen, stopSeen, otherSeen);
            if (presentError is not null)
            {
                _failure = (_failure is null ? "" : _failure + " ") + presentError;
                GD.PushError("VULKAN_LIFECYCLE_FAIL " + presentError);
            }
            if (_outputReady)
                File.WriteAllText(Path.Combine(_output, "result.json"), JsonSerializer.Serialize(new
                {
                    schema = "egp-vulkan-lifecycle-2", status = _failure is null ? "scene-pass" : "fail",
                    pid = OS.GetProcessId(), driver = _driver, method = _method, display = DisplayServer.GetName(),
                    windows = _windows, captures = _captures, events = _events,
                    cleanup = new { childAClosed = _aClosed, ownedChildrenReleased = _cleanup },
                    presentTest = new { mode = _presentTestFail ? "fail" : "off", chains = _presentChains, recreateSeen, stopSeen, otherSeen },
                    error = _failure
                }, new JsonSerializerOptions { WriteIndented = true }));
            GD.Print(_failure is null ? "VULKAN_LIFECYCLE_SCENE_PASS" : "VULKAN_LIFECYCLE_SCENE_FAIL");
            GetTree().Quit(_failure is null ? 0 : 1);
        }
    }

    // With every present failed, a swap chain prints RecreationsPerSwapChain recreation lines, one stop line, then
    // nothing. Each window is created only after the previous swap chain's stop line, so no two swap chains report in
    // the same present call and the run prints exactly that many lines per swap chain. The wait ends on the observed
    // stop line; its frame limit only fails a run that never gets there.
    private async Task AwaitPresentStop(string role)
    {
        if (!_presentTestFail) return;
        for (int frame = 0; frame < 600 && _presentLog.Stop == _presentStopSeen; frame++) await Settle(1);
        int recreate = _presentLog.Recreate - _presentRecreateSeen, stop = _presentLog.Stop - _presentStopSeen;
        // Only the boot splash presents before this script can log: one synchronous set_boot_image call in Main::setup2,
        // which presents once, or not at all if the main window cannot be drawn yet. Frames start in Main::iteration,
        // after this _Ready. So the main swap chain shows 2 or 3 recreation lines here, whatever the machine's speed.
        bool recreateOk = role == "main" ? recreate >= RecreationsPerSwapChain - 1 && recreate <= RecreationsPerSwapChain : recreate == RecreationsPerSwapChain;
        Require(stop == 1 && recreateOk, "Swap chain " + role + ": " + recreate + " recreation and " + stop + " stop lines");
        _presentRecreateSeen += recreate; _presentStopSeen += stop;
        _presentChains.Add(new { role, recreateSeen = recreate, stopSeen = stop, frame = Engine.GetFramesDrawn() });
    }

    // Lines after the last stop, or any line without the test layer, mean a swap chain reported outside its sequence.
    private string? PresentLinesError(int recreateSeen, int stopSeen, int otherSeen)
    {
        if (otherSeen != 0) return "Unexpected present failure lines: " + otherSeen;
        if (!_presentTestFail) return recreateSeen == 0 && stopSeen == 0 ? null : "Present failure lines without the present test layer";
        if (_failure is not null) return null;
        return recreateSeen == _presentRecreateSeen && stopSeen == _presentStopSeen && stopSeen == 3 ? null : "Present failure lines after the last stop line";
    }

    private Surface CreateChild(string role, Vector2I position, Color left, Color right)
    {
        // Visible=false MUST be first: force_native cannot be changed while displayed.
        var window = new Window { Visible = false, ForceNative = true, Unfocusable = true,
            Title = "EGP lifecycle: child " + role + " (owned)", Size = new Vector2I(256, 192), Position = position, TransparentBg = false };
        AddChild(window);
        var surface = Attach(role, window, left, right);
        window.Visible = true; // Native creation receives the previously set NoFocus flag.
        return surface;
    }

    private static Surface Attach(string role, Window window, Color left, Color right)
    {
        var canvas = new Control { MouseFilter = Control.MouseFilterEnum.Ignore };
        window.AddChild(canvas); canvas.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        var border = new ColorRect { Color = Colors.White, MouseFilter = Control.MouseFilterEnum.Ignore };
        canvas.AddChild(border); border.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.FullRect);
        var l = new ColorRect { Color = left, MouseFilter = Control.MouseFilterEnum.Ignore };
        var r = new ColorRect { Color = right, MouseFilter = Control.MouseFilterEnum.Ignore };
        canvas.AddChild(l); canvas.AddChild(r);
        l.AnchorRight = .5f; l.AnchorBottom = 1; l.OffsetLeft = 4; l.OffsetTop = 4; l.OffsetBottom = -4;
        r.AnchorLeft = .5f; r.AnchorRight = 1; r.AnchorBottom = 1; r.OffsetRight = -4; r.OffsetTop = 4; r.OffsetBottom = -4;
        return new Surface { Role = role, Window = window, Canvas = canvas, Left = l, Right = r };
    }
    private static void Paint(Surface s, Color left, Color right) { s.Left.Color = left; s.Right.Color = right; }
    private void Register(Surface s)
    {
        s.Id = s.Window.GetWindowId();
        s.Handle = Handle(s.Id);
        Require(!s.Window.IsEmbedded() && s.Id >= 0 && s.Handle != 0 && DisplayServer.GetWindowList().Contains(s.Id), "Not a genuine native window: " + s.Role);
        Require(DisplayServer.WindowGetFlag(DisplayServer.WindowFlags.NoFocus, s.Id), "Native NoFocus missing: " + s.Role);
        _windows.Add(new { role = s.Role, id = s.Id, handle = s.Handle.ToString("x", CultureInfo.InvariantCulture), embedded = false,
            noFocus = true, forceNative = s.Window.ForceNative });
    }
    private static ulong Handle(int id) => unchecked((ulong)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle, id));
    private async Task Resize(Surface s, Vector2I requested)
    {
        s.Window.Size = requested;
        for (int i = 0; i < 32; i++)
        {
            await Settle(1);
            if (s.Window.Size == requested && DisplayServer.WindowGetSize(s.Id) == requested) return;
        }
        throw new InvalidOperationException("Owned resize not observed: " + s.Role);
    }
    private async Task Settle(int count)
    {
        for (int i = 0; i < count; i++)
        {
            await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
        }
    }
    private async Task Capture(Surface s, string phase)
    {
        await Settle(4);
        Require(Handle(s.Id) == s.Handle && DisplayServer.GetWindowList().Contains(s.Id), "Surviving native identity changed");
        Require(DisplayServer.WindowGetFlag(DisplayServer.WindowFlags.NoFocus, s.Id), "NoFocus lost");
        using var texture = s.Window.GetTexture(); using var image = texture.GetImage();
        Require(!image.IsEmpty(), "Empty readback"); image.Convert(Image.Format.Rgba8);
        int w = image.GetWidth(), h = image.GetHeight(); byte[] data = image.GetData();
        var size = DisplayServer.WindowGetSize(s.Id); var position = DisplayServer.WindowGetPosition(s.Id);
        Require(size == new Vector2I(w, h) && data.Length == w * h * 4, "Window/readback extent mismatch");
        string raw = phase + ".rgba", png = phase + ".png";
        File.WriteAllBytes(Path.Combine(_output, raw), data);
        Require(image.SavePng(Path.Combine(_output, png)) == Error.Ok, "PNG write failed");
        _captures.Add(new { phase, role = s.Role, windowId = s.Id, nativeHandle = s.Handle.ToString("x", CultureInfo.InvariantCulture),
            noFocus = true, width = w, height = h, windowSize = new[] { size.X, size.Y }, position = new[] { position.X, position.Y },
            frame = Engine.GetFramesDrawn(), rawFile = raw, sha256 = Hash(data), pngFile = png, pngSha256 = Hash(File.ReadAllBytes(Path.Combine(_output, png))) });
        GD.Print("VULKAN_LIFECYCLE_CAPTURE " + phase);
    }
    private async Task Cleanup()
    {
        foreach (var s in new[] { _a, _b })
            if (s is not null && GodotObject.IsInstanceValid(s.Window)) s.Window.QueueFree();
        if (_main is not null && GodotObject.IsInstanceValid(_main.Canvas)) _main.Canvas.QueueFree();
        await Settle(4);
        foreach (var s in new[] { _a, _b })
            if (s is not null) Require(!GodotObject.IsInstanceValid(s.Window) && (s.Id < 0 || !DisplayServer.GetWindowList().Contains(s.Id)), "Owned child cleanup incomplete");
        Require(_main is null || !GodotObject.IsInstanceValid(_main.Canvas), "Owned canvas cleanup incomplete");
        _cleanup = true;
    }
    private static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    private static void Require(bool condition, string message) { if (!condition) throw new InvalidOperationException(message); }
}
