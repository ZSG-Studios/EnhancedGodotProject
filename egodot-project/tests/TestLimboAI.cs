#nullable enable
using System;
using System.Collections.Generic;
using Gde.Generated;
using Gde.LimboAI;
using Godot;

public partial class TestLimboAI : Node
{
    private int _checks;
    private int _agentCalls;

    public override async void _Ready()
    {
        await ToSignal(GetTree(), SceneTree.SignalName.ProcessFrame);

        int exit = 0;
        try
        {
            VerifyBindings();
            VerifyBlackboard();
            VerifyBehaviorTree();
            VerifyStateMachine();
        }
        catch (Exception exception)
        {
            GD.PushError(exception.ToString());
            exit = 1;
        }

        GD.Print($"LimboAI: {_checks} checks passed, exit {exit}");
        GetTree().Quit(exit);
    }

    private void VerifyBindings()
    {
        var missing = new List<string>();
        int count = 0;
        var assembly = typeof(BTPlayer).Assembly;
        foreach (StringName name in ClassDB.GetClassList())
        {
            string type = name.ToString();
            if (!(type.StartsWith("BT", StringComparison.Ordinal) || type.StartsWith("BB", StringComparison.Ordinal) ||
                  type.StartsWith("Limbo", StringComparison.Ordinal) || type.StartsWith("Blackboard", StringComparison.Ordinal) ||
                  type.StartsWith("BehaviorTree", StringComparison.Ordinal)))
                continue;
            if (type is "BlackboardPlanEditor" or "LimboAIEditor" or "LimboAIEditorPlugin" or "LimboDebuggerPlugin" or "LimboDebuggerTab")
                continue;

            count++;
            if (type != "BehaviorTreeView" && assembly.GetType($"Gde.Generated.{type}") == null)
                missing.Add(type);
        }

        Require(count >= 91 && missing.Count == 0, $"C# bindings cover all {count} registered LimboAI classes ({string.Join(", ", missing)})");
        if (Array.Exists(OS.GetCmdlineUserArgs(), arg => arg == "--require-editor-tools"))
            Require(ClassDB.ClassExists("LimboAIEditorPlugin"), "LimboAI editor plugin class registers");
        Require(Engine.HasSingleton("LimboUtility") && LimboBindings.GetUtility().GetStatusName((long)BT.Enums.Status.SUCCESS) == "SUCCESS",
            "LimboUtility singleton exposes native status names");
        Require(LimboBindings.GetUtility().GetTaskIcon("BTSequence") is { } icon && icon.GetWidth() > 0,
            "LimboAI loads its installed task icon");
    }

    private void VerifyBlackboard()
    {
        var parent = new Blackboard();
        using var parentNative = parent.Native;
        var plan = new BlackboardPlan();
        using var planNative = plan.Native;
        parent.SetVar("energy", 7);

        var child = new Blackboard(plan.CreateBlackboard(this, parent)!.Native);
        using var childNative = child.Native;
        Require(child.GetVar("energy").AsInt32() == 7, "blackboard plan creates a scope with parent fallback");
        child.LinkVar("linked_energy", parent, "energy", create: true);
        child.SetVar("linked_energy", 12);
        Require(parent.GetVar("energy").AsInt32() == 12, "linked blackboard variable updates the parent");
        Require(child.GetVar("missing", 42, complain: false).AsInt32() == 42, "missing variables return the supplied default");
    }

    private void VerifyBehaviorTree()
    {
        var tree = new BehaviorTree();
        using var treeNative = tree.Native;
        var selectorResource = new BTSelector();
        using var selectorNative = selectorResource.Native;
        var sequenceResource = new BTSequence();
        using var sequenceNative = sequenceResource.Native;
        var fail = new BTFail();
        using var failNative = fail.Native;
        var wait = new BTWaitTicks { NumTicks = 1 };
        using var waitNative = wait.Native;
        var target = new BBNode();
        using var targetNative = target.Native;
        new BBParam(target.Native).SetSavedValue(new NodePath("."));
        var call = new BTCallMethod { Node = target, Method = nameof(RecordAiTick), ResultVar = "agent_result" };
        using var callNative = call.Native;

        var selector = new BTTask(selectorNative);
        var sequence = new BTTask(sequenceNative);
        sequence.AddChild(wait);
        sequence.AddChild(call);
        selector.AddChild(fail);
        selector.AddChild(sequence);
        tree.SetRootTask(selector);
        GodotObject? changedBranch = null;
        Error branchConnection = tree.ConnectBranchChanged(branch => changedBranch = branch?.Native);
        Require(branchConnection == Error.Ok && tree.Native.EmitSignal("branch_changed", selector.Native) == Error.Ok && changedBranch == selector.Native,
            "behavior tree branch signal delivers a native task to C#");

        var player = new BTPlayer { AgentNode = new NodePath(".."), UpdateMode = (long)BTPlayer.Enums.UpdateMode.MANUAL };
        var node = (Node)player.Native;
        try
        {
            player.SetSceneRootHint(this);
            player.SetBehaviorTree(tree);
            var updates = new List<long>();
            player.OnUpdated(updates.Add);
            AddChild(node);

            var instance = new BTInstance(player.GetBtInstance()!.Native);
            using var instanceNative = instance.Native;
            Require(instance.IsInstanceValid(), "BTPlayer instantiates a live tree in the scene");
            player.Update(0.016);
            Require(updates.Count == 1 && updates[0] == (long)BT.Enums.Status.RUNNING && _agentCalls == 0,
                "selector falls through to the running sequence without calling the agent early");
            player.Update(0.016);
            Require(updates.Count == 2 && updates[1] == (long)BT.Enums.Status.SUCCESS && _agentCalls == 1,
                "native task calls the C# agent and the player emits success");

            var blackboard = new Blackboard(player.GetBlackboard()!.Native);
            using var blackboardNative = blackboard.Native;
            Require(blackboard.GetVar("agent_result").AsInt64() == 23, "C# return value reaches the behavior tree blackboard");
            VerifyDebuggerView(instance);
        }
        finally
        {
            node.Free();
        }
    }

    private void VerifyDebuggerView(BTInstance instance)
    {
        if (!LimboBehaviorTreeView.IsAvailable)
        {
            Require(Array.Exists(OS.GetCmdlineUserArgs(), arg => arg == "--runtime-only"), "runtime-only addon omits the debugger view");
            return;
        }

        var view = new LimboBehaviorTreeView();
        try
        {
            var data = new BehaviorTreeData(BehaviorTreeData.CreateFromBtInstance(instance)!.Native);
            using var dataNative = data.Native;
            AddChild(view.Node);
            view.UpdateIntervalMilliseconds = 125;
            view.UpdateTree(data);
            Require(view.UpdateIntervalMilliseconds == 125 && view.ConnectTaskSelected((_, _) => { }) == Error.Ok,
                "debugger view accepts live tree data, interval and selection binding");
            view.Clear();
        }
        finally
        {
            view.Node.Free();
        }
    }

    private void VerifyStateMachine()
    {
        var machine = new LimboHSM { UpdateMode = (long)LimboHSM.Enums.UpdateMode.MANUAL };
        var machineNode = (Node)machine.Native;
        var first = new LimboState();
        var second = new LimboState();
        machineNode.AddChild((Node)first.Native);
        machineNode.AddChild((Node)second.Native);
        try
        {
            AddChild(machineNode);
            int entered = 0;
            int exited = 0;
            double deliveredDelta = 0;
            bool allowTransition = false;
            first.OnExited(() => exited++);
            second.OnEntered(() => entered++);
            second.OnUpdated(delta => deliveredDelta = delta);
            var transitions = new List<(GodotObject? Active, GodotObject? Previous)>();
            Error connected = machine.ConnectActiveStateChanged((active, previous) => transitions.Add((active?.Native, previous?.Native)));
            Require(connected == Error.Ok, "state machine transition callback connects");

            machine.SetInitialState(first);
            machine.AddTransition(first, second, "advance", Callable.From(() => allowTransition));
            machine.Initialize(this);
            machine.SetActive(true);
            Require(transitions.Count == 1 && transitions[0] == (first.Native, null), "activation reports a state with no predecessor");
            var root = new LimboState(machine.Native);
            Require(!root.Dispatch("advance") && machine.GetActiveState()?.Native == first.Native, "transition guard rejects the event");
            allowTransition = true;
            Require(root.Dispatch("advance") && machine.GetActiveState()?.Native == second.Native && entered == 1 && exited == 1,
                "accepted event changes state and fires enter and exit callbacks");
            Require(transitions.Count == 2 && transitions[1] == (second.Native, first.Native), "transition delivers both state objects to C#");
            machine.Update(0.125);
            Require(Math.Abs(deliveredDelta - 0.125) < 0.0001, "active state receives the manual tick");
            machine.SetActive(false);
            Require(transitions.Count == 3 && transitions[2] == (null, second.Native), "deactivation reports no active state");
        }
        finally
        {
            machineNode.Free();
        }
    }

    public long RecordAiTick()
    {
        _agentCalls++;
        return 23;
    }

    private void Require(bool condition, string description)
    {
        if (!condition)
            throw new InvalidOperationException(description);
        _checks++;
        GD.Print($"[PASS] {description}");
    }
}
