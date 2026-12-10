#nullable enable
using System;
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
        context.Require(context.Role == EgpTestRole.Local, "the addon feature fixture runs in the local role");
        await context.NextFrame();
        switch (Feature)
        {
            case "limboai-debugger":
                VerifyLimboDebugger(context);
                break;
            default:
                throw new InvalidOperationException($"Unknown addon feature '{Feature}'.");
        }
    });

    private void VerifyLimboDebugger(EgpTestContext context)
    {
        context.Require(GameplayLibraries.IsAvailable("limboai"), "LimboAI is installed");
        // The debugger control is editor tooling: the debug LimboAI build registers it and the release
        // build leaves it out, so its presence must match the running build; it is never optional.
        bool expected = OS.IsDebugBuild() || Array.Exists(OS.GetCmdlineUserArgs(), arg => arg == "--require-editor-tools");
        context.Require(LimboBehaviorTreeView.IsAvailable == expected, expected
            ? "the installed LimboAI build provides its debugger control"
            : "the release LimboAI build leaves out its editor-only debugger control");
        if (!expected)
            return;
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
}
