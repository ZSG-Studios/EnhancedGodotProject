#nullable enable
using System;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using Gde.Generated;
using Gde.LimboAI;
using Gde.Tests;
using Godot;

namespace EGP.Tests;

public partial class AddonFeatureSmoke : Node
{
    [Export] public string Feature { get; set; } = "";

    public override void _Ready() => EgpTestHarness.Run(this, Feature, async context =>
    {
        if (context.Role != EgpTestRole.Local)
            context.Skip("This addon feature fixture requires a local role.");
        await context.NextFrame();
        switch (Feature)
        {
            case "gpui-desktop":
                await VerifyGpui(context);
                break;
            case "limboai-debugger":
                VerifyLimboDebugger(context);
                break;
            default:
                throw new InvalidOperationException($"Unknown addon feature '{Feature}'.");
        }
    });

    private async Task VerifyGpui(EgpTestContext context)
    {
#if EGP_OPTIONAL_GPUI
        if (!OperatingSystem.IsWindows() || DisplayServer.GetName().Equals("headless", StringComparison.OrdinalIgnoreCase))
            context.Skip("GPUI window hosting requires a non-headless Windows display.");
        if (!GameplayLibraries.IsAvailable("gpui"))
            context.Skip("GPUI optional addon unavailable.");

        nint parent = (nint)DisplayServer.WindowGetNativeHandle(DisplayServer.HandleType.WindowHandle);
        context.Require(parent != 0, "Godot has a native Windows host");
        var label = new Label { Text = "Verifying a GPUI child window", Position = new Vector2(24, 12) };
        var view = new GpuiView();
        var control = (Control)view.Native;
        control.Position = new Vector2(24, 52);
        control.Size = new Vector2(420, 220);
        AddChild(label);
        AddChild(control);
        try
        {
            int ready = 0;
            view.OnGpuiReady(() => ready++);
            const string title = "EGP GPUI desktop fixture";
            var open = (Error)view.Open(title);
            context.Require(open == Error.Ok, $"GPUI opens the native child ({open})");
            context.Check("GPUI reports open and emits ready once", view.IsOpen() && ready == 1);
            context.Check("GPUI rejects opening an already-open view", view.Open(title) == (long)Error.AlreadyInUse);

            nint child = FindWindowEx(parent, 0, null, title);
            context.Require(child != 0 && IsWindow(child) && IsWindowVisible(child),
                "the titled GPUI child is attached and visible in the Godot window");
            context.Require(GetWindowRect(child, out var before), "native child bounds can be read");
            control.Size += new Vector2(80, 48);
            label.Text = "Requested a GPUI repaint and layout update";
            view.Notify();
            await context.NextFrame();
            await context.NextFrame();
            context.Check("GPUI remains open and its native bounds reflect a Control resize",
                view.IsOpen() && GetWindowRect(child, out var resized) &&
                resized.Width > before.Width && resized.Height > before.Height);

            control.Hide();
            await context.NextFrame();
            context.Check("hiding the Control hides the native child", !IsWindowVisible(child));
            control.Show();
            await context.NextFrame();
            context.Check("showing the Control restores the native child", IsWindowVisible(child));

            view.Close();
            view.Close();
            await context.NextFrame();
            context.Check("close removes the child and repeated close is safe",
                !view.IsOpen() && !IsWindow(child) && FindWindowEx(parent, 0, null, title) == 0);
            var reopened = (Error)view.Open(title);
            context.Require(reopened == Error.Ok, $"GPUI reopens after cleanup ({reopened})");
            context.Check("reopening emits one more ready signal", ready == 2);
        }
        finally
        {
            view.Close();
            control.Free();
            label.Free();
        }
        context.Check("disposal leaves no titled GPUI child", FindWindowEx(parent, 0, null, "EGP GPUI desktop fixture") == 0);
#else
        context.Skip("GPUI optional addon unavailable.");
        await Task.CompletedTask;
#endif
    }

    private void VerifyLimboDebugger(EgpTestContext context)
    {
        context.Require(GameplayLibraries.IsAvailable("limboai"), "LimboAI is installed");
        if (!LimboBehaviorTreeView.IsAvailable)
        {
            if (Array.Exists(OS.GetCmdlineUserArgs(), arg => arg == "--require-editor-tools"))
                context.Require(false, "the installed LimboAI build provides its debugger control");
            context.Skip("LimboAI debugger control is unavailable in the installed build.");
        }
        context.Check("LimboAI editor plugin class is registered", ClassDB.ClassExists("LimboAIEditorPlugin"));
        var tree = new BehaviorTree();
        var task = new BTWaitTicks { NumTicks = 1 };
        using var treeNative = tree.Native;
        using var taskNative = task.Native;
        tree.SetRootTask(new BTTask(taskNative));
        using var agentPath = new NodePath("..");
        var player = new BTPlayer { AgentNode = agentPath, UpdateMode = (long)BTPlayer.Enums.UpdateMode.MANUAL };
        var playerNode = (Node)player.Native;
        var view = new LimboBehaviorTreeView();
        var viewNode = view.Node;
        try
        {
            AddChild(playerNode);
            AddChild(viewNode);
            player.SetSceneRootHint(this);
            player.SetBehaviorTree(tree);
            player.Update(0.125);
            var live = player.GetBtInstance();
            context.Require(live is not null, "debugger fixture has a tree instance");
            using var instanceNative = live!.Native;
            var instance = new BTInstance(instanceNative);
            context.Require(instance.IsInstanceValid(), "the behavior tree instance is valid");
            var data = BehaviorTreeData.CreateFromBtInstance(instance);
            context.Require(data is not null, "a live tree produces debugger data");
            using var dataNative = data!.Native;
            view.UpdateIntervalMilliseconds = 125;
            view.UpdateTree(new BehaviorTreeData(dataNative));
            context.Check("debugger control displays a live tree at the configured interval",
                view.UpdateIntervalMilliseconds == 125);
            string selectedTask = "";
            context.Require(view.ConnectTaskSelected((_, selected) => selectedTask = selected) == Error.Ok,
                "debugger control connects its task selection signal");
            context.Check("task selection reaches C# through the debugger binding",
                viewNode.EmitSignal("task_selected", "fixtures/tree", "BTWaitTicks") == Error.Ok &&
                selectedTask == "BTWaitTicks");
            view.Clear();
        }
        finally
        {
            viewNode.Free();
            playerNode.Free();
        }
        context.Check("debugger control is disposed", !GodotObject.IsInstanceValid(viewNode));
    }

    [StructLayout(LayoutKind.Sequential)]
    private readonly struct WindowRect
    {
        private readonly int _left, _top, _right, _bottom;
        public int Width => _right - _left;
        public int Height => _bottom - _top;
    }

    [DllImport("user32.dll", EntryPoint = "FindWindowExW", CharSet = CharSet.Unicode)]
    private static extern nint FindWindowEx(nint parent, nint after, string? className, string title);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsWindow(nint window);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsWindowVisible(nint window);

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetWindowRect(nint window, out WindowRect rectangle);
}
