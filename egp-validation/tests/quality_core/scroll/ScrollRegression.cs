using Godot;
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Threading.Tasks;

public partial class ScrollRegression : Node
{
    private readonly List<object> _cases = new();
    private async Task Settle()
    {
        for (int i = 0; i < 3; i++) await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);
    }
    private static void Require(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }
    public override async void _Ready()
    {
        string output = System.Environment.GetEnvironmentVariable("EGP_SCROLL_OUTPUT") ?? "";
        string? failure = null;
        await Settle();
        try
        {
            Require(Path.IsPathFullyQualified(output), "EGP_SCROLL_OUTPUT must be an absolute new file");
            Require(!File.Exists(output), "Refusing to overwrite prior result");
            // Device -1 is InputEvent::DEVICE_ID_EMULATION, emitted by Input's mouse-to-touch path.
            await RunTouch(0, "native-touch");
            await RunTouch(-1, "mouse-emulated-touch");
            await RunMouseControl();
        }
        catch (Exception error) { failure = error.ToString(); GD.PushError(failure); }
        if (Path.IsPathFullyQualified(output) && !File.Exists(output))
        {
            Directory.CreateDirectory(Path.GetDirectoryName(output)!);
            File.WriteAllText(output, JsonSerializer.Serialize(new { schema = 1, success = failure == null, failure, cases = _cases }));
        }
        GD.Print(failure == null ? "SCROLL_REGRESSION_PASS" : "SCROLL_REGRESSION_FAIL");
        GetTree().Quit(failure == null ? 0 : 1);
    }
    private async Task<(SubViewport View, ScrollContainer Scroll)> CreateCase()
    {
        var view = new SubViewport { Size = new Vector2I(256, 256), HandleInputLocally = true };
        AddChild(view);
        var scroll = new ScrollContainer { Size = new Vector2(128, 128), ScrollDeadzone = 8 };
        view.AddChild(scroll);
        scroll.AddChild(new Control { CustomMinimumSize = new Vector2(1000, 1000), MouseFilter = Control.MouseFilterEnum.Ignore });
        await Settle();
        view.NotifyMouseEntered();
        scroll.ScrollHorizontal = 200;
        scroll.ScrollVertical = 200;
        await Settle();
        return (view, scroll);
    }
    private async Task RunTouch(int device, string name)
    {
        var (view, scroll) = await CreateCase();
        int started = 0, ended = 0, delivered = 0;
        scroll.ScrollStarted += () => started++;
        scroll.ScrollEnded += () => ended++;
        scroll.GuiInput += ev => { if (ev.Device == device && (ev is InputEventScreenTouch || ev is InputEventScreenDrag)) delivered++; };
        int before = scroll.ScrollVertical;
        using (var press = new InputEventScreenTouch { Device = device, Index = 0, Pressed = true, Position = new Vector2(60, 60) }) view.PushInput(press, true);
        using (var drag = new InputEventScreenDrag { Device = device, Index = 0, Position = new Vector2(60, 36), Relative = new Vector2(0, -24) }) view.PushInput(drag, true);
        // Cancel gives a deterministic end without depending on velocity/deceleration timing.
        using (var release = new InputEventScreenTouch { Device = device, Index = 0, Pressed = false, Canceled = true, Position = new Vector2(60, 36) }) view.PushInput(release, true);
        int after = scroll.ScrollVertical;
        _cases.Add(new { name, device, before, after, started, ended, delivered });
        Require(delivered == 3, name + ": fixture must reach the GUI input handler");
        Require(after > before, name + ": content must scroll beyond the deadzone");
        Require(started == 1 && ended == 1, name + ": expected one start and one end");
        view.QueueFree();
        await Settle();
    }
    private async Task RunMouseControl()
    {
        var (view, scroll) = await CreateCase();
        int started = 0;
        scroll.ScrollStarted += () => started++;
        int before = scroll.ScrollVertical;
        using (var wheel = new InputEventMouseButton { Device = -1, Position = new Vector2(60, 60), GlobalPosition = new Vector2(60, 60), ButtonIndex = MouseButton.WheelDown, Pressed = true, Factor = 1 }) view.PushInput(wheel, true);
        int ignored = scroll.ScrollVertical;
        using (var wheel = new InputEventMouseButton { Device = 0, Position = new Vector2(60, 60), GlobalPosition = new Vector2(60, 60), ButtonIndex = MouseButton.WheelDown, Pressed = true, Factor = 1 }) view.PushInput(wheel, true);
        int after = scroll.ScrollVertical;
        _cases.Add(new { name = "wheel-emulation-guard", before, ignored, after, started });
        Require(ignored == before, "Emulated mouse wheel must remain ignored");
        Require(after > before && started == 0, "Native wheel must scroll without touch start");
        view.QueueFree();
        await Settle();
    }
}
